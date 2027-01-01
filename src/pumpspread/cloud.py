import json
import warnings
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import duckdb
import pyarrow as pa
from google.api_core.exceptions import GoogleAPIError
from google.auth.exceptions import DefaultCredentialsError, GoogleAuthError, RefreshError
from google.cloud import bigquery

from pumpspread.errors import CloudRefused
from pumpspread.store import bronze_folder, exclusive, read_manifest
from pumpspread.transform import run_dbt
from pumpspread.warehouse import build_database, check_stored_prices, delete_database

LOCATION = "southamerica-east1"
DATASETS = ("bronze", "silver", "gold")
MONTHS = 24
MEBIBYTE = 1024**2
BUILD_RESERVE = 300 * MEBIBYTE
MAX_STORED = 8 * 1024 * MEBIBYTE
MAX_QUERY_BYTES = 2 * 1024 * MEBIBYTE
LOGIN_COMMAND = "gcloud auth application-default login"
BRONZE_QUERIES = {
    "price": "select left(source_sha256, 12) as source_sha256, state, city_name, station_key, "
    "product, collected_on, price from bronze.price",
    "source_file": "select * replace (left(sha256, 12) as sha256) from bronze.source_file",
    "inflation_month": "select * from bronze.inflation_month",
}
GOLD_TABLES = (
    "city_week_price",
    "city_week_ethanol",
    "city_month_real_price",
    "national_month_price",
    "data_status",
)


@dataclass(frozen=True)
class StorageUse:
    day: str
    stored_bytes: int


@dataclass(frozen=True)
class CloudReport:
    since: date
    compared: dict[str, int]
    stored_bytes: int
    total_bytes: int
    warnings: list[str]


class StorageRecord:
    def __init__(self, folder: Path, project: str) -> None:
        self._path = folder / f"storage-{project}.json"

    def exists(self) -> bool:
        return self._path.exists()

    def total(self) -> int:
        return sum(use.stored_bytes for use in self._read())

    def create(self) -> None:
        self._write([])

    def reserve(self, day: date) -> None:
        self._write([*self._read(), StorageUse(day.isoformat(), BUILD_RESERVE)])

    def settle(self, stored_bytes: int) -> None:
        *earlier, last = self._read()
        self._write([*earlier, StorageUse(last.day, stored_bytes)])

    def _read(self) -> list[StorageUse]:
        try:
            uses = [StorageUse(**use) for use in json.loads(self._path.read_text("utf-8"))]
            if any(type(use.stored_bytes) is not int or use.stored_bytes < 0 for use in uses):
                raise ValueError("invalid size")
        except (OSError, ValueError, TypeError) as error:
            raise CloudRefused(
                f"cannot read {self._path}, so the used storage is unknown"
            ) from error
        return uses

    def _write(self, uses: list[StorageUse]) -> None:
        partial = self._path.with_suffix(".partial")
        partial.write_text(json.dumps([asdict(use) for use in uses], indent=2), "utf-8")
        partial.replace(self._path)


def build_in_cloud(root: Path, project: str, today: date) -> CloudReport:
    folder = (root / "cloud").resolve()
    local = folder / "local.duckdb"
    with exclusive(root), _explained_errors(project):
        check_stored_prices(root)
        folder.mkdir(exist_ok=True)
        client = _sign_in(project)
        record = StorageRecord(folder, project)
        open_datasets(client, record)
        check_storage(record)
        since = first_month(root)
        try:
            build_database(local, root, today, since)
            record.reserve(today)
            load_bronze(client, local)
            messages = run_dbt(
                "bigquery",
                folder / "dbt",
                {"PUMPSPREAD_PROJECT": project, "PUMPSPREAD_LOCATION": LOCATION},
                lambda sql: _examples(client, sql),
                today,
            )
            stored = stored_bytes(client)
            record.settle(stored)
            compared = compare(client, local)
        finally:
            delete_database(local)
    return CloudReport(since, compared, stored, record.total(), messages)


def _sign_in(project: str) -> bigquery.Client:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=".*without a quota project")
        return bigquery.Client(project=project, location=LOCATION)


def open_datasets(client: bigquery.Client, record: StorageRecord) -> None:
    existing = {dataset.dataset_id for dataset in client.list_datasets()}
    if not record.exists():
        if existing.intersection(DATASETS):
            raise CloudRefused(
                "the project already has data but the storage record is missing, "
                "so the used storage is unknown"
            )
        record.create()
    for name in DATASETS:
        if name not in existing:
            dataset = bigquery.Dataset(f"{client.project}.{name}")
            dataset.location = LOCATION
            client.create_dataset(dataset)
        opened = client.get_dataset(name)
        if opened.location.lower() != LOCATION:
            raise CloudRefused(f"dataset {name} is in {opened.location}, expected {LOCATION}")
        if opened.default_table_expiration_ms is None:
            raise CloudRefused(
                f"dataset {name} never expires, a sign that the project is not in the free "
                "sandbox. Nothing was loaded, to avoid any charge"
            )


def check_storage(record: StorageRecord) -> None:
    total = record.total()
    if total + BUILD_RESERVE > MAX_STORED:
        raise CloudRefused(
            f"{total / MEBIBYTE:,.0f} MiB already used of the 10 GiB that the sandbox gives for "
            "life. Keep only the local results, or use a new project"
        )


def first_month(root: Path) -> date:
    files = read_manifest(bronze_folder(root)).values()
    newest = max(date.fromisoformat(stored.last_day) for stored in files)
    months = newest.year * 12 + newest.month - MONTHS
    return date(months // 12, months % 12 + 1, 1)


def load_bronze(client: bigquery.Client, local: Path) -> None:
    config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )
    parquet = local.with_name("load.parquet")
    try:
        for table, query in BRONZE_QUERIES.items():
            with duckdb.connect(str(local), read_only=True) as connection:
                connection.sql(query).write_parquet(str(parquet))
            with parquet.open("rb") as content:
                job = client.load_table_from_file(content, f"bronze.{table}", job_config=config)
            job.result()
    finally:
        parquet.unlink(missing_ok=True)


def stored_bytes(client: bigquery.Client) -> int:
    return sum(
        client.get_table(table.reference).num_bytes or 0
        for name in DATASETS
        for table in client.list_tables(name)
        if table.table_type == "TABLE"
    )


def compare(client: bigquery.Client, local: Path) -> dict[str, int]:
    compared = {}
    differences = []
    with duckdb.connect(str(local), read_only=True) as connection:
        for table in GOLD_TABLES:
            rows = client.list_rows(client.get_table(f"gold.{table}"))
            cloud = rows.to_arrow(create_bqstorage_client=False)
            compared[table] = cloud.num_rows
            if difference := find_difference(connection, table, cloud):
                differences.append(f"gold.{table}: {difference}")
    if differences:
        raise CloudRefused("BigQuery and DuckDB differ:\n" + "\n".join(differences))
    return compared


def find_difference(
    connection: duckdb.DuckDBPyConnection, table: str, cloud: pa.Table
) -> str | None:
    connection.register("cloud_rows", cloud)
    columns = [row[0] for row in connection.execute(f"describe gold.{table}").fetchall()]
    if sorted(columns) != sorted(cloud.column_names):
        return f"columns {sorted(cloud.column_names)} in BigQuery, {sorted(columns)} in DuckDB"
    names = ", ".join(columns)
    local_rows = f"select {names} from gold.{table}"  # noqa: S608
    cloud_rows = f"select {names} from cloud_rows"  # noqa: S608
    for place, one, other in (
        ("DuckDB", local_rows, cloud_rows),
        ("BigQuery", cloud_rows, local_rows),
    ):
        only = connection.execute(f"{one} except all {other}").fetchall()
        if only:
            return f"{len(only)} rows only in {place}, such as {only[0]}"
    return None


def _examples(client: bigquery.Client, sql: str) -> list[Mapping[str, object]]:
    config = bigquery.QueryJobConfig(maximum_bytes_billed=MAX_QUERY_BYTES)
    return [dict(row.items()) for row in client.query(sql, config).result(max_results=5)]


@contextmanager
def _explained_errors(project: str) -> Iterator[None]:
    try:
        yield
    except (DefaultCredentialsError, RefreshError) as error:
        raise CloudRefused(f"not signed in to Google Cloud. Run: {LOGIN_COMMAND}") from error
    except (GoogleAPIError, GoogleAuthError) as error:
        message = getattr(error, "message", None) or str(error)
        raise CloudRefused(f"BigQuery refused project {project}: {message}") from error
