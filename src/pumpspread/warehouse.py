from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import pyarrow.parquet as pq

from pumpspread.audit import find_problems
from pumpspread.errors import BuildFailed
from pumpspread.inflation import SCHEMA as INFLATION_SCHEMA
from pumpspread.inflation import inflation_path
from pumpspread.published import TABLES, History
from pumpspread.sources import Tier, period_range
from pumpspread.store import StoredFile, bronze_folder, exclusive, read_manifest
from pumpspread.transform import run_dbt

DUCKDB_LIMITS = {"memory_limit": "2GB", "preserve_insertion_order": "false"}


@dataclass(frozen=True)
class BuildReport:
    prices: int
    cities: int
    last_complete_week: date | None
    last_inflation_month: date | None
    warnings: list[str] = field(default_factory=list)


def warehouse_path(root: Path) -> Path:
    return root / "warehouse" / "pumpspread.duckdb"


def build(root: Path, history: History | None = None) -> BuildReport:
    target = warehouse_path(root).resolve()
    unfinished = target.with_name("unfinished.duckdb")
    with exclusive(root):
        check_stored_prices(root)
        target.parent.mkdir(exist_ok=True)
        try:
            warnings = build_database(unfinished, root, history=history)
            report = _report(unfinished, warnings)
            _replace(unfinished, target)
        finally:
            delete_database(unfinished)
    return report


def check_stored_prices(root: Path) -> None:
    if problems := find_problems(root):
        raise BuildFailed("the stored prices have problems:\n" + "\n".join(problems))


def build_database(
    database: Path, root: Path, since: date = date.min, history: History | None = None
) -> list[str]:
    delete_database(database)
    _load_bronze(database, root, since)
    _load_history(database, history)
    return run_dbt(
        "duckdb",
        database.parent / "dbt",
        {"PUMPSPREAD_DATABASE": str(database)},
        lambda sql: _examples(database, sql),
    )


def delete_database(database: Path) -> None:
    for path in (database, database.with_name(f"{database.name}.wal")):
        path.unlink(missing_ok=True)


def _load_bronze(database: Path, root: Path, since: date) -> None:
    folder = bronze_folder(root)
    files = [_source_row(name, stored) for name, stored in read_manifest(folder).items()]
    paths = [str(folder / stored.file) for stored in read_manifest(folder).values()]
    with duckdb.connect(str(database), config={**DUCKDB_LIMITS}) as connection:
        connection.execute("create schema bronze")
        connection.execute(
            "create table bronze.price as "
            "select * from read_parquet($paths) where collected_on >= $since",
            {"paths": paths, "since": since},
        )
        connection.execute(
            "create table bronze.source_file (sha256 varchar, url varchar, tier varchar, "
            "downloaded_at varchar, covered_from date, covered_to date, last_day date, "
            "accepted_rows integer, rejected_rows integer)"
        )
        connection.executemany(
            "insert into bronze.source_file values (?, ?, ?, ?, ?, ?, ?, ?, ?)", files
        )
        connection.execute("delete from bronze.source_file where covered_to < $1", [since])
        connection.execute(
            "update bronze.source_file set covered_from = $1 where covered_from < $1", [since]
        )
        inflation = inflation_path(root)
        index = pq.read_table(inflation) if inflation.exists() else INFLATION_SCHEMA.empty_table()
        connection.from_arrow(index).to_table("bronze.inflation_month")


def _load_history(database: Path, history: History | None) -> None:
    with duckdb.connect(str(database), config={**DUCKDB_LIMITS}) as connection:
        connection.execute("create schema published")
        for name in ("city_week_price", "city_month_real_price"):
            table = history.tables[name] if history else TABLES[name].schema.empty_table()
            connection.from_arrow(table).to_table(f"published.{name}")


def _source_row(name: str, stored: StoredFile) -> tuple[object, ...]:
    tier = Tier(name.split("-")[0])
    first, last = date.fromisoformat(stored.first_day), date.fromisoformat(stored.last_day)
    if tier is Tier.LAST_WEEKS:
        start, end = first - timedelta(first.weekday()), last + timedelta(6 - last.weekday())
    else:
        start, end = period_range(tier, stored.source.removeprefix(f"{tier}-").rsplit("-", 1)[0])
    downloaded_on = datetime.fromisoformat(stored.downloaded_at).date()
    rejected = sum(stored.rejections.values())
    return (
        stored.sha256,
        stored.url,
        tier.value,
        stored.downloaded_at,
        start,
        min(end, downloaded_on),
        last,
        stored.rows,
        rejected,
    )


def _examples(database: Path, sql: str) -> list[Mapping[str, object]]:
    with duckdb.connect(str(database), read_only=True) as connection:
        cursor = connection.execute(sql)
        names = [column[0] for column in cursor.description or []]
        return [dict(zip(names, row, strict=True)) for row in cursor.fetchmany(5)]


def _report(database: Path, warnings: list[str]) -> BuildReport:
    with duckdb.connect(str(database), read_only=True) as connection:
        row = connection.execute(
            "select prices, cities, last_complete_week, last_inflation_month from gold.data_status"
        ).fetchone()
    if row is None:
        raise BuildFailed("the result has no status")
    prices, cities, week, month = row
    return BuildReport(prices, cities, week, month, warnings)


def _replace(unfinished: Path, target: Path) -> None:
    try:
        unfinished.replace(target)
    except PermissionError as error:
        raise BuildFailed(
            f"{target} is open in another program. Close it and build again"
        ) from error
