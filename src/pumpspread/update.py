from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pyarrow as pa
import pyarrow.parquet as pq

from pumpspread.errors import PumpSpreadError, UpdateFailed
from pumpspread.inflation import inflation_path, update_inflation
from pumpspread.ingest import Outcome, find_sources, ingest
from pumpspread.published import History, read_history, read_results, write_files
from pumpspread.sources import (
    Fuel,
    Source,
    Tier,
    conflicts,
    half_years_between,
    period_range,
    select,
)
from pumpspread.store import BronzeStore, bronze_folder, read_manifest
from pumpspread.warehouse import build, warehouse_path

MONTHS_TO_REPAIR = 12
ACCEPTED = ("stored", "unchanged")
MONTHLY_PRODUCTS = {
    Fuel.GASOLINE_ETHANOL: {"gasoline", "gasoline_additive", "ethanol"},
    Fuel.DIESEL_CNG: {"diesel", "diesel_s10", "diesel_s50", "cng"},
    Fuel.LPG: {"lpg"},
}


@dataclass(frozen=True)
class UpdateReport:
    changed: bool
    last_survey_day: date
    outcomes: list[Outcome]
    attention: list[str] = field(default_factory=list)


def update(
    root: Path,
    history_folder: Path | None,
    output: Path,
    client: httpx.Client,
    *,
    half_years: Sequence[str],
    today: date,
    sleep: Callable[[float], None],
    use_stored: bool = False,
) -> UpdateReport:
    if output.exists():
        raise UpdateFailed(f"{output} already exists. Choose a new folder")
    stored_half_years = _stored_half_years(root) if use_stored else []
    if history_folder is None and not half_years and not stored_half_years:
        raise UpdateFailed("the first run needs at least one --half-year")
    history = read_history(history_folder) if history_folder else None
    with BronzeStore(root) as store:
        page = find_sources(store, client, sleep)
        sources = choose(page, history, half_years, stored_half_years)
        unclear = conflicts(sources)
        sources = [source for source in sources if source.name not in unclear]
        outcomes = ingest(sources, store, client, today=today, sleep=sleep)
    attention = [f"{name}: the ANP page has two different links, none was used" for name in unclear]
    attention += _check(outcomes) + _refresh_inflation(root, history, client, today, sleep)
    attention += build(root, today, history).warnings
    tables = read_results(warehouse_path(root))
    attention += _holes(tables["city_month_real_price"], outcomes)
    stored = list(read_manifest(bronze_folder(root)).values())
    changed = history is None or any(
        not table.equals(history.tables[name]) for name, table in tables.items()
    )
    if changed:
        write_files(output, tables, stored, datetime.now(UTC))
    last_day = max(date.fromisoformat(file.last_day) for file in stored)
    return UpdateReport(changed, last_day, outcomes, attention)


def _stored_half_years(root: Path) -> list[str]:
    stored = {file.source for file in read_manifest(bronze_folder(root)).values()}
    prefix = f"{Tier.HALF_YEAR}-"
    periods = {name.removeprefix(prefix)[:7] for name in stored if name.startswith(prefix)}
    if not periods:
        raise UpdateFailed("no half-year is stored yet")
    expected = half_years_between(min(periods), max(periods))
    names = [f"{prefix}{p}-{fuel}" for p in expected for fuel in (Fuel.AUTOMOTIVE, Fuel.LPG)]
    if missing := [name for name in names if name not in stored]:
        raise UpdateFailed(f"not stored yet: {', '.join(missing)}")
    return expected


def choose(
    page: list[Source],
    history: History | None,
    half_years: Sequence[str],
    stored_half_years: Sequence[str] = (),
) -> list[Source]:
    chosen = select(page, Tier.LAST_WEEKS, [])
    if half_years:
        chosen += select(page, Tier.HALF_YEAR, half_years)
    known = [*half_years, *stored_half_years]
    if history:
        newest = history.last_complete_month
        months = history.tables["city_month_real_price"]
        holes = {fuel: missing_months(months, fuel) for fuel in MONTHLY_PRODUCTS}
        first = {fuel: _before(months[0]) if months else newest for fuel, months in holes.items()}
    else:
        newest = max(period_range(Tier.HALF_YEAR, period)[1] for period in known)
        first = dict.fromkeys(MONTHLY_PRODUCTS, newest)
    return chosen + [
        source
        for source in page
        if source.tier is Tier.MONTH and (source.period or "") >= f"{first[source.fuel]:%Y-%m}"
    ]


def missing_months(table: pa.Table, fuel: Fuel) -> list[date]:
    found = table.select(["product_code", "month"]).group_by(["product_code", "month"])
    rows = found.aggregate([]).to_pylist()
    present = {row["month"] for row in rows if row["product_code"] in MONTHLY_PRODUCTS[fuel]}
    if not present:
        return []
    month = max(row["month"] for row in rows)
    expected: list[date] = []
    while month >= min(present) and len(expected) < MONTHS_TO_REPAIR:
        expected.append(month)
        month = _before(month)
    return sorted(set(expected) - present)


def _before(month: date) -> date:
    return (month - timedelta(days=1)).replace(day=1)


def _holes(months: pa.Table, outcomes: list[Outcome]) -> list[str]:
    read = {outcome.name for outcome in outcomes if outcome.status in ACCEPTED}
    missing = [
        f"{Tier.MONTH}-{month:%Y-%m}-{fuel}"
        for fuel in MONTHLY_PRODUCTS
        for month in missing_months(months, fuel)
    ]
    return [
        f"{name} is missing from the results. Every run asks for it again. "
        "If the ANP never publishes it, calculate its half-year by hand"
        for name in missing
        if name not in read
    ]


def _check(outcomes: list[Outcome]) -> list[str]:
    refused = [o for o in outcomes if o.status not in ACCEPTED]
    needed = [o for o in refused if not o.name.startswith(f"{Tier.MONTH}-")]
    if needed:
        raise UpdateFailed("; ".join(f"{o.name} {o.status}: {o.detail}" for o in needed))
    return [f"{o.name} {o.status}: {o.detail}" for o in refused]


def _refresh_inflation(
    root: Path,
    history: History | None,
    client: httpx.Client,
    today: date,
    sleep: Callable[[float], None],
) -> list[str]:
    path = inflation_path(root)
    if history and not path.exists():
        path.parent.mkdir(exist_ok=True)
        pq.write_table(history.tables["inflation_month"], path)
    try:
        update_inflation(root, client, today=today, sleep=sleep)
    except PumpSpreadError as error:
        if not path.exists():
            raise
        return [f"inflation not updated: {error}"]
    return []
