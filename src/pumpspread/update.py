from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pyarrow.parquet as pq

from pumpspread.errors import PumpSpreadError, UpdateFailed
from pumpspread.inflation import inflation_path, update_inflation
from pumpspread.ingest import Outcome, find_sources, ingest
from pumpspread.published import History, read_history, read_results, write_files
from pumpspread.sources import (
    Fuel,
    Source,
    Tier,
    half_years_between,
    period_range,
    select,
)
from pumpspread.store import BronzeStore, bronze_folder, read_manifest
from pumpspread.warehouse import build, warehouse_path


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
        outcomes = ingest(sources, store, client, today=today, sleep=sleep)
    attention = _check(outcomes) + _refresh_inflation(root, history, client, today, sleep)
    attention += build(root, today, history).warnings
    tables = read_results(warehouse_path(root))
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
        first = history.last_complete_month
    else:
        first = max(period_range(Tier.HALF_YEAR, period)[1] for period in known)
    months = [s for s in page if s.tier is Tier.MONTH and (s.period or "") >= f"{first:%Y-%m}"]
    return chosen + months


def _check(outcomes: list[Outcome]) -> list[str]:
    refused = [o for o in outcomes if o.status not in ("stored", "unchanged")]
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
