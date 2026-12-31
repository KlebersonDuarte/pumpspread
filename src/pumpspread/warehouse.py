import json
import os
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import pyarrow.parquet as pq

from pumpspread.audit import find_problems
from pumpspread.errors import BuildFailed
from pumpspread.inflation import SCHEMA as INFLATION_SCHEMA
from pumpspread.inflation import inflation_path
from pumpspread.sources import Tier, period_range
from pumpspread.store import StoredFile, bronze_folder, exclusive, read_manifest

EXPLAINED_TESTS = {
    "known_city",
    "newest_week_drop",
    "older_week_drop",
    "late_product",
    "recent_data",
}
DUCKDB_LIMITS = {"memory_limit": "2GB", "preserve_insertion_order": "false"}
TRANSFORM_FOLDER = Path(__file__).parents[2] / "transform"


@dataclass(frozen=True)
class BuildReport:
    prices: int
    cities: int
    last_complete_week: date | None
    last_inflation_month: date | None
    warnings: list[str] = field(default_factory=list)


def warehouse_path(root: Path) -> Path:
    return root / "warehouse" / "pumpspread.duckdb"


def build(root: Path) -> BuildReport:
    target = warehouse_path(root).resolve()
    unfinished = target.with_name("unfinished.duckdb")
    with exclusive(root):
        if problems := find_problems(root):
            raise BuildFailed("the stored prices have problems:\n" + "\n".join(problems))
        target.parent.mkdir(exist_ok=True)
        _delete(unfinished)
        try:
            _load_bronze(unfinished, root)
            warnings = _run_dbt(unfinished)
            report = _report(unfinished, warnings)
            _replace(unfinished, target)
        finally:
            _delete(unfinished)
    return report


def _load_bronze(database: Path, root: Path) -> None:
    folder = bronze_folder(root)
    files = read_manifest(folder)
    with duckdb.connect(str(database), config={**DUCKDB_LIMITS}) as connection:
        connection.execute("create schema bronze")
        connection.read_parquet([str(folder / f.file) for f in files.values()]).to_table(
            "bronze.price"
        )
        connection.execute(
            "create table bronze.source_file (sha256 varchar, url varchar, tier varchar, "
            "downloaded_at varchar, covered_from date, covered_to date, last_day date, "
            "accepted_rows integer, rejected_rows integer)"
        )
        connection.executemany(
            "insert into bronze.source_file values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [_source_row(name, stored) for name, stored in files.items()],
        )
        inflation = inflation_path(root)
        index = pq.read_table(inflation) if inflation.exists() else INFLATION_SCHEMA.empty_table()
        connection.from_arrow(index).to_table("bronze.inflation_month")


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


def dbt_environment(database: Path) -> dict[str, str]:
    return os.environ | {"PUMPSPREAD_DATABASE": str(database), "PYTHONUTF8": "1"}


def _run_dbt(database: Path) -> list[str]:
    output = database.parent / "dbt"
    results = output / "run_results.json"
    results.unlink(missing_ok=True)
    command = [
        *(sys.executable, "-m", "dbt.cli.main", "build", "--exclude-resource-type", "unit_test"),
        *("--project-dir", str(TRANSFORM_FOLDER), "--profiles-dir", str(TRANSFORM_FOLDER)),
        *("--target-path", str(output), "--log-path", str(output)),
    ]
    finished = subprocess.run(  # noqa: S603
        command,
        env=dbt_environment(database),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    messages = _messages(results, ("error", "fail", "runtime error"), database)
    if finished.returncode != 0:
        raise BuildFailed("\n".join(messages) or finished.stdout[-2000:] or finished.stderr[-2000:])
    return _messages(results, ("warn",), database)


def _messages(results: Path, statuses: Iterable[str], database: Path) -> list[str]:
    if not results.exists():
        return []
    messages = []
    for result in json.loads(results.read_text(encoding="utf-8"))["results"]:
        if result["status"] in statuses:
            name = result["unique_id"].split(".")[2]
            explained = name in EXPLAINED_TESTS and result["failures"]
            detail = _examples(database, result["compiled_code"]) if explained else ""
            messages.append(f"{name}: {detail or result['message']}")
    return messages


def _examples(database: Path, sql: str) -> str:
    with duckdb.connect(str(database), read_only=True) as connection:
        cursor = connection.execute(sql)
        names = [column[0] for column in cursor.description or []]
        rows = cursor.fetchmany(5)
    return "; ".join(
        ", ".join(f"{name} {value}" for name, value in zip(names, row, strict=True)) for row in rows
    )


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


def _delete(database: Path) -> None:
    for path in (database, database.with_name(f"{database.name}.wal")):
        path.unlink(missing_ok=True)
