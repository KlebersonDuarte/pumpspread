import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest

from pumpspread.errors import BuildFailed, HistoryDamaged
from pumpspread.published import (
    DICTIONARY_FILE,
    STATUS_FILE,
    TABLES,
    read_history,
    read_results,
    write_files,
)
from pumpspread.store import StoredFile

NOW = datetime(2026, 12, 30, 12, tzinfo=UTC)
SOURCE = StoredFile(
    file="f.parquet",
    source="last_weeks-lpg",
    url="https://www.gov.br/c.csv",
    sha256="abc",
    contract=1,
    downloaded_at="2026-12-30T12:00:00+00:00",
    rows=10,
    first_day="2026-11-30",
    last_day="2026-12-26",
    rejections={},
    new_columns=[],
)
VALUES: dict[object, object] = {
    pa.int32(): 4106902,
    pa.int64(): 7,
    pa.bool_(): True,
    pa.date32(): date(2026, 11, 1),
    pa.string(): "gasoline",
}


def tables() -> dict[str, pa.Table]:
    return {
        name: pa.table(
            [[VALUES.get(field.type, Decimal("6.1900"))] for field in table.columns],
            schema=table.schema,
        )
        for name, table in TABLES.items()
    }


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    write_files(tmp_path / "files", tables(), [SOURCE], NOW)
    return tmp_path / "files"


def test_published_files_can_be_read_back(folder: Path) -> None:
    history = read_history(folder)
    assert history.last_complete_month == date(2026, 11, 1)
    assert all(history.tables[name].equals(table) for name, table in tables().items())


def test_status_describes_the_publication(folder: Path) -> None:
    status = json.loads((folder / STATUS_FILE).read_text(encoding="utf-8"))
    assert status["last_survey_day"] == "2026-12-26"
    assert status["last_complete_week"] == "2026-11-01"
    assert status["sources"][0]["url"] == SOURCE.url
    assert set(status["files"]) == {p.name for p in folder.iterdir()} - {STATUS_FILE}


def test_csv_and_parquet_have_the_same_rows(folder: Path) -> None:
    for name, table in TABLES.items():
        types = pa_csv.ConvertOptions(column_types=table.schema)
        found = pa_csv.read_csv(folder / f"{name}.csv.gz", convert_options=types)
        assert found.to_pylist() == pq.read_table(folder / f"{name}.parquet").to_pylist()


def test_dictionary_explains_every_column(folder: Path) -> None:
    text = (folder / DICTIONARY_FILE).read_text(encoding="utf-8")
    for name, table in TABLES.items():
        section = text.split(f"## {name}\n")[1].split("\n## ")[0]
        assert all(f"| {field.name} |" in section for field in table.columns)


def _change_file(folder: Path) -> None:
    pq.write_table(tables()["city_week_price"].slice(0, 0), folder / "city_week_price.parquet")


def _cut_status(folder: Path) -> None:
    (folder / STATUS_FILE).write_text('{"version": 1', encoding="utf-8")


def _future_version(folder: Path) -> None:
    status = json.loads((folder / STATUS_FILE).read_text(encoding="utf-8"))
    (folder / STATUS_FILE).write_text(json.dumps(status | {"version": 2}), encoding="utf-8")


def _delete_table(folder: Path) -> None:
    (folder / "inflation_month.parquet").unlink()


@pytest.mark.parametrize("damage", [_change_file, _cut_status, _future_version, _delete_table])
def test_damaged_history_is_refused(folder: Path, damage: object) -> None:
    assert callable(damage)
    damage(folder)
    with pytest.raises(HistoryDamaged):
        read_history(folder)


def test_history_with_other_columns_is_refused(tmp_path: Path) -> None:
    other = tables()
    other["dim_product"] = other["dim_product"].drop_columns(["unit"])
    write_files(tmp_path / "files", other, [SOURCE], NOW)
    with pytest.raises(HistoryDamaged, match="other columns"):
        read_history(tmp_path / "files")


def test_nothing_complete_is_not_published(tmp_path: Path) -> None:
    empty = tables()
    empty["city_week_price"] = empty["city_week_price"].slice(0, 0)
    with pytest.raises(BuildFailed, match="no complete week"):
        write_files(tmp_path / "files", empty, [SOURCE], NOW)


def _database(path: Path, product: str) -> Path:
    results = tables()
    results["dim_product"] = pa.table(
        [["gasoline"], [product], ["R$ / litro"]], schema=TABLES["dim_product"].schema
    )
    with duckdb.connect(str(path)) as connection:
        for name in ("bronze", "silver", "gold"):
            connection.execute(f"create schema {name}")
        for name, table in results.items():
            target = TABLES[name].query.split()[0]
            connection.from_arrow(table).to_table(target)
        connection.execute("alter table gold.city_month_real_price add is_complete boolean")
        connection.execute("update gold.city_month_real_price set is_complete = true")
    return path


def test_identification_is_never_exported(tmp_path: Path) -> None:
    assert read_results(_database(tmp_path / "good.duckdb", "GASOLINA"))["dim_product"].num_rows
    with pytest.raises(BuildFailed, match=r"identification in dim_product\.survey_name"):
        read_results(_database(tmp_path / "bad.duckdb", "FULANO 00000000191"))
