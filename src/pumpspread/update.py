from collections import defaultdict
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
MONTHS_TO_WARN = 4
DAYS_WITHOUT_MONTH = 120
ACCEPTED = ("stored", "unchanged")
PRODUCT_FILES = {
    "gasoline": Fuel.GASOLINE_ETHANOL,
    "gasoline_additive": Fuel.GASOLINE_ETHANOL,
    "ethanol": Fuel.GASOLINE_ETHANOL,
    "diesel": Fuel.DIESEL_CNG,
    "diesel_s10": Fuel.DIESEL_CNG,
    "cng": Fuel.DIESEL_CNG,
    "lpg": Fuel.LPG,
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
    attention += _late_months(tables["city_month_real_price"], today)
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
    holes: dict[str, list[date]] = {}
    if history:
        newest = history.last_complete_month
        holes = missing_months(history.tables["city_month_real_price"])
    else:
        newest = max(period_range(Tier.HALF_YEAR, period)[1] for period in known)
    asked = {
        (PRODUCT_FILES[product], f"{month:%Y-%m}")
        for product, months in holes.items()
        for month in months
    }
    return chosen + [
        source
        for source in page
        if source.tier is Tier.MONTH
        and ((source.period or "") >= f"{newest:%Y-%m}" or (source.fuel, source.period) in asked)
    ]


def missing_months(table: pa.Table) -> dict[str, list[date]]:
    found = table.select(["product_code", "month"]).group_by(["product_code", "month"])
    present = defaultdict(set)
    for row in found.aggregate([]).to_pylist():
        present[row["product_code"]].add(row["month"])
    if not present:
        return {}
    recent = _months_until(max(max(months) for months in present.values()), MONTHS_TO_REPAIR)
    missing = {}
    for product in PRODUCT_FILES:
        if months := present[product].intersection(recent):
            missing[product] = [m for m in recent if m > min(months) and m not in months]
    return missing


def _months_until(newest: date, count: int) -> list[date]:
    months = [newest]
    while len(months) < count:
        months.append((months[-1] - timedelta(days=1)).replace(day=1))
    return months[::-1]


def _late_months(table: pa.Table, today: date) -> list[str]:
    months = table["month"].to_pylist()
    if not months:
        return []
    newest = max(months)
    recent = _months_until(newest, MONTHS_TO_WARN)
    late = []
    for product, missing in missing_months(table).items():
        holes = [month for month in missing if month in recent]
        if len(holes) < len(recent):
            late += [
                f"{product} has no complete month of {month:%Y-%m}. Every run asks for its file "
                f"again while it is among the last {MONTHS_TO_REPAIR} months"
                for month in holes
            ]
    if (today - newest).days > DAYS_WITHOUT_MONTH:
        late.append(f"no product has a complete month after {newest:%Y-%m}")
    return late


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
