from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import duckdb
import pyarrow as pa
import pytest

pytest.importorskip("google.cloud.bigquery")

from google.api_core.exceptions import Forbidden
from google.auth.exceptions import DefaultCredentialsError

from pumpspread import cloud
from pumpspread.cloud import (
    BUILD_RESERVE,
    DATASETS,
    LOCATION,
    MAX_STORED,
    StorageRecord,
    check_storage,
    find_difference,
    open_datasets,
)
from pumpspread.errors import CloudRefused

SIXTY_DAYS = 60 * 24 * 60 * 60 * 1000
TODAY = date(2026, 12, 31)


@dataclass
class FakeClient:
    expiration: int | None = SIXTY_DAYS
    location: str = LOCATION
    project: str = "demo"
    datasets: list[str] = field(default_factory=list)

    def list_datasets(self) -> list[Any]:
        return [SimpleNamespace(dataset_id=name) for name in self.datasets]

    def create_dataset(self, dataset: Any) -> None:
        self.datasets.append(dataset.dataset_id)

    def get_dataset(self, _: str) -> Any:
        return SimpleNamespace(default_table_expiration_ms=self.expiration, location=self.location)


@pytest.fixture
def record(tmp_path: Path) -> StorageRecord:
    return StorageRecord(tmp_path, "demo")


def opened(client: FakeClient, record: StorageRecord) -> None:
    open_datasets(client, record)  # type: ignore[arg-type]


def test_first_run_creates_datasets_and_record(record: StorageRecord) -> None:
    client = FakeClient()
    opened(client, record)
    opened(client, record)
    assert client.datasets == list(DATASETS)
    assert record.total() == 0


def test_project_with_billing_is_refused(record: StorageRecord) -> None:
    with pytest.raises(CloudRefused, match="not in the free sandbox"):
        opened(FakeClient(expiration=None), record)


def test_dataset_in_another_region_is_refused(record: StorageRecord) -> None:
    with pytest.raises(CloudRefused, match="is in US"):
        opened(FakeClient(location="US"), record)


def test_missing_record_with_existing_data_is_refused(record: StorageRecord) -> None:
    with pytest.raises(CloudRefused, match="storage record is missing"):
        opened(FakeClient(datasets=["gold"]), record)


def test_interrupted_run_keeps_the_reserve(record: StorageRecord) -> None:
    record.create()
    record.reserve(TODAY)
    record.settle(100)
    record.reserve(TODAY)
    assert record.total() == 100 + BUILD_RESERVE


def test_storage_is_reserved_before_the_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, record: StorageRecord
) -> None:
    def interrupted(*_: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(cloud, "check_stored_prices", lambda _: None)
    monkeypatch.setattr(cloud, "first_month", lambda _: TODAY)
    monkeypatch.setattr(cloud, "_sign_in", lambda _: FakeClient())
    monkeypatch.setattr(cloud, "build_database", lambda *_: [])
    monkeypatch.setattr(cloud, "load_bronze", interrupted)
    with pytest.raises(KeyboardInterrupt):
        cloud.build_in_cloud(tmp_path, "demo", TODAY)
    assert StorageRecord(tmp_path / "cloud", "demo").total() == BUILD_RESERVE


@pytest.mark.parametrize(("used", "refused"), [(0, False), (BUILD_RESERVE, True)])
def test_storage_guard(record: StorageRecord, used: int, refused: bool) -> None:
    record.create()
    record.reserve(TODAY)
    record.settle(MAX_STORED - 2 * BUILD_RESERVE + used + (1 if refused else 0))
    if refused:
        with pytest.raises(CloudRefused, match="10 GiB"):
            check_storage(record)
    else:
        check_storage(record)


@pytest.mark.parametrize(
    "content", ["", "{}x", "[1]", '[{"day": "2026-12-31", "stored_bytes": -1}]']
)
def test_damaged_record_is_refused(tmp_path: Path, record: StorageRecord, content: str) -> None:
    (tmp_path / "storage-demo.json").write_text(content, encoding="utf-8")
    with pytest.raises(CloudRefused, match="storage is unknown"):
        record.total()


@pytest.mark.parametrize(
    ("last_day", "expected"),
    [("2026-12-26", date(2025, 1, 1)), ("2027-01-05", date(2025, 2, 1))],
)
def test_first_month(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, last_day: str, expected: date
) -> None:
    files = {"a": SimpleNamespace(last_day="2004-06-30"), "b": SimpleNamespace(last_day=last_day)}
    monkeypatch.setattr(cloud, "read_manifest", lambda _: files)
    assert cloud.first_month(tmp_path) == expected


@pytest.fixture
def connection() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as opened_connection:
        opened_connection.execute("create schema gold")
        opened_connection.execute(
            "create table gold.t as select * from "
            "(values (1, 6.5000::decimal(9, 4)), (2, null)) as t(city_code, spread)"
        )
        yield opened_connection


def cloud_rows(*rows: tuple[int, str | None]) -> pa.Table:
    prices = [None if price is None else Decimal(price) for _, price in rows]
    return pa.table(
        {
            "spread": pa.array(prices, pa.decimal128(38, 9)),
            "city_code": pa.array([city for city, _ in rows], pa.int64()),
        }
    )


def test_equal_rows_in_any_order(connection: duckdb.DuckDBPyConnection) -> None:
    assert find_difference(connection, "t", cloud_rows((2, None), (1, "6.5"))) is None


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([(1, "6.5001"), (2, None)], "1 rows only in DuckDB"),
        ([(1, "6.5")], "1 rows only in DuckDB"),
        ([(1, "6.5"), (2, None), (2, None)], "1 rows only in BigQuery"),
        ([(1, "6.5"), (2, "0")], "1 rows only in DuckDB"),
    ],
)
def test_different_rows(
    connection: duckdb.DuckDBPyConnection, rows: list[tuple[int, str | None]], expected: str
) -> None:
    assert expected in (find_difference(connection, "t", cloud_rows(*rows)) or "")


def test_different_columns(connection: duckdb.DuckDBPyConnection) -> None:
    table = cloud_rows((1, "6.5")).drop_columns("spread")
    assert "columns" in (find_difference(connection, "t", table) or "")


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (
            DefaultCredentialsError("no file"),  # type: ignore[no-untyped-call]
            "gcloud auth application-default login",
        ),
        (
            Forbidden("no access"),  # type: ignore[no-untyped-call]
            "refused project demo: no access",
        ),
    ],
)
def test_login_and_permission_errors_are_explained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception, message: str
) -> None:
    def refused(**_: object) -> None:
        raise error

    monkeypatch.setattr(cloud, "check_stored_prices", lambda _: None)
    monkeypatch.setattr("google.cloud.bigquery.Client", refused)
    with pytest.raises(CloudRefused, match=message):
        cloud.build_in_cloud(tmp_path, "demo", TODAY)
    assert not (tmp_path / "cloud" / "storage-demo.json").exists()
