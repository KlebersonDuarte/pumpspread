import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq

from pumpspread.errors import BuildFailed, HistoryDamaged
from pumpspread.privacy import contains_identifier
from pumpspread.store import StoredFile

FORMAT_VERSION = 1
STATUS_FILE = "status.json"
DICTIONARY_FILE = "data-dictionary.md"
CREDITS = (
    "Fuel price survey: ANP. Municipalities and IPCA: IBGE. "
    "Calculated by PumpSpread, not endorsed by either of them."
)


def _column(name: str, kind: pa.DataType, description: str, *, optional: bool = False) -> pa.Field:
    return pa.field(name, kind, nullable=optional, metadata={"description": description})


PRICE = pa.decimal128(9, 4)
CITY = _column("city_code", pa.int32(), "IBGE code of the city, see dim_city")
PRODUCT = _column("product_code", pa.string(), "Product, see dim_product")
WEEK = _column("week_start", pa.date32(), "Monday of the survey week")
MONTH = _column("month", pa.date32(), "First day of the month")
STATIONS = _column("stations", pa.int64(), "Stations with a valid price")
ENOUGH = _column("enough_stations", pa.bool_(), "True with five stations or more")
REAL_PRICE = _column(
    "real_price",
    PRICE,
    "Nominal price in money of base_month, by the IPCA. Empty while the index is pending",
    optional=True,
)
BASE_MONTH = _column(
    "base_month", pa.date32(), "Month of the money used in real_price", optional=True
)


@dataclass(frozen=True)
class Table:
    description: str
    query: str
    order: str
    columns: list[pa.Field]

    @property
    def schema(self) -> pa.Schema:
        return pa.schema(self.columns)


TABLES = {
    "city_week_price": Table(
        "Prices of a city in a week, from the last price of each station. "
        "Prices are in reais, in the unit of the product.",
        "gold.city_week_price",
        "product_code, week_start, city_code",
        [
            CITY,
            WEEK,
            PRODUCT,
            STATIONS,
            _column("lowest_price", PRICE, "Lowest price found"),
            _column("median_price", PRICE, "Typical price: the median of the stations"),
            _column("highest_price", PRICE, "Highest price found"),
            ENOUGH,
            _column(
                "spread",
                pa.decimal128(10, 4),
                "Median minus lowest price. Empty with fewer than five stations",
                optional=True,
            ),
        ],
    ),
    "city_week_ethanol": Table(
        "Ethanol against regular gasoline in a city and week.",
        "gold.city_week_ethanol",
        "week_start, city_code",
        [
            CITY,
            WEEK,
            _column("ethanol_price", PRICE, "Median price of ethanol"),
            _column("gasoline_price", PRICE, "Median price of regular gasoline"),
            _column("ethanol_ratio", PRICE, "Ethanol price divided by gasoline price"),
            _column(
                "enough_stations", pa.bool_(), "True with five stations or more for both products"
            ),
        ],
    ),
    "city_month_real_price": Table(
        "Median of all prices of a city in a complete month.",
        "gold.city_month_real_price where is_complete",
        "product_code, month, city_code",
        [
            CITY,
            MONTH,
            PRODUCT,
            STATIONS,
            _column("nominal_price", PRICE, "Median price in the money of the month"),
            REAL_PRICE,
            BASE_MONTH,
        ],
    ),
    "national_month_price": Table(
        "Median of the cities surveyed in at least 90% of the months. Not all of them appear in "
        "every month, and the column cities says how many did. A month with few cities can move "
        "the median by itself, so compare years instead of neighboring months.",
        "gold.national_month_price",
        "product_code, month",
        [
            MONTH,
            PRODUCT,
            _column("cities", pa.int64(), "Cities of the fixed group with a price in the month"),
            _column("nominal_price", PRICE, "Median of the city prices in the money of the month"),
            REAL_PRICE,
            BASE_MONTH,
        ],
    ),
    "inflation_month": Table(
        "National IPCA of IBGE.",
        "bronze.inflation_month",
        "month",
        [
            MONTH,
            _column("index_number", pa.decimal128(12, 4), "Index number, December 1993 = 100"),
        ],
    ),
    "dim_city": Table(
        "Brazilian municipalities, by IBGE.",
        "silver.dim_city",
        "city_code",
        [
            CITY,
            _column("name", pa.string(), "Name of the city"),
            _column("state", pa.string(), "State, two letters"),
            _column("region", pa.string(), "Region: N, NE, CO, SE or S"),
        ],
    ),
    "dim_product": Table(
        "Products of the survey.",
        "silver.dim_product",
        "product_code",
        [
            PRODUCT,
            _column("survey_name", pa.string(), "Name used by the ANP"),
            _column("unit", pa.string(), "Unit of the prices"),
        ],
    ),
}


@dataclass(frozen=True)
class History:
    tables: dict[str, pa.Table]
    last_complete_month: date


def read_history(folder: Path) -> History:
    try:
        status = json.loads((folder / STATUS_FILE).read_text(encoding="utf-8"))
        if status["version"] != FORMAT_VERSION:
            raise ValueError("unknown version")
        hashes = {name: entry["sha256"] for name, entry in status["files"].items()}
        tables = {name: _read_table(folder, name, hashes) for name in TABLES}
        month = date.fromisoformat(status["last_complete_month"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, pa.ArrowException) as error:
        raise HistoryDamaged(f"the published data in {folder} cannot be used: {error}") from error
    return History(tables, month)


def _read_table(folder: Path, name: str, hashes: dict[str, str]) -> pa.Table:
    path = folder / f"{name}.parquet"
    if _sha256(path) != hashes[path.name]:
        raise ValueError(f"{path.name} is different from the published file")
    table = pq.read_table(path)
    if not table.schema.equals(TABLES[name].schema):
        raise ValueError(f"{path.name} has other columns")
    return table


def read_results(database: Path) -> dict[str, pa.Table]:
    with duckdb.connect(str(database), read_only=True) as connection:
        return {name: _read_result(connection, name) for name in TABLES}


def _read_result(connection: duckdb.DuckDBPyConnection, name: str) -> pa.Table:
    wanted = TABLES[name]
    columns = ", ".join(field.name for field in wanted.columns)
    result = connection.sql(f"select {columns} from {wanted.query} order by {wanted.order}")  # noqa: S608
    table: pa.Table = result.to_arrow_reader().read_all().cast(wanted.schema)
    for field in wanted.columns:
        if field.type == pa.string():
            values = pc.unique(table[field.name]).to_pylist()
            if any(contains_identifier(value) for value in values):
                raise BuildFailed(f"possible identification in {name}.{field.name}")
        if not field.nullable and table[field.name].null_count:
            raise BuildFailed(f"{name}.{field.name} has empty values")
    return table


def write_files(
    folder: Path, tables: dict[str, pa.Table], sources: Iterable[StoredFile], now: datetime
) -> None:
    folder.mkdir(parents=True)
    for name, table in tables.items():
        pq.write_table(table, folder / f"{name}.parquet", compression="zstd")
        with pa.CompressedOutputStream(str(folder / f"{name}.csv.gz"), "gzip") as file:
            pa_csv.write_csv(table, file, pa_csv.WriteOptions(quoting_style="needed"))
    (folder / DICTIONARY_FILE).write_text(dictionary(), encoding="utf-8", newline="\n")
    files = {
        path.name: {"sha256": _sha256(path), "bytes": path.stat().st_size}
        for path in sorted(folder.iterdir())
    }
    weeks, months = tables["city_week_price"], tables["city_month_real_price"]
    survey = sorted(sources, key=lambda stored: stored.source)
    status = {
        "version": FORMAT_VERSION,
        "published_at": now.astimezone(UTC).isoformat(timespec="seconds"),
        "last_survey_day": max(stored.last_day for stored in survey),
        "first_week": _limit(weeks["week_start"], "min"),
        "last_complete_week": _limit(weeks["week_start"], "max"),
        "last_complete_month": _limit(months["month"], "max"),
        "last_inflation_month": _limit(tables["inflation_month"]["month"], "max"),
        "credits": CREDITS,
        "sources": [
            {
                "url": stored.url,
                "sha256": stored.sha256,
                "downloaded_at": stored.downloaded_at,
                "first_day": stored.first_day,
                "last_day": stored.last_day,
                "rows": stored.rows,
            }
            for stored in survey
        ],
        "files": files,
    }
    text = json.dumps(status, indent=2, ensure_ascii=False) + "\n"
    (folder / STATUS_FILE).write_text(text, encoding="utf-8", newline="\n")


def _limit(column: pa.ChunkedArray, side: str) -> str:
    value = pc.min_max(column)[side].as_py()
    if value is None:
        raise BuildFailed("there is no complete week or month to publish")
    return str(value)


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def dictionary() -> str:
    lines = [
        "# Data dictionary",
        "",
        CREDITS,
        "",
        "Every table is available as Parquet and as compressed CSV: UTF-8, comma between "
        "columns, point in decimals and dates as YYYY-MM-DD.",
    ]
    for name, table in TABLES.items():
        lines += ["", f"## {name}", "", table.description, ""]
        lines += ["| Column | Type | Meaning |", "|---|---|---|"]
        for field in table.columns:
            meaning = (field.metadata or {})[b"description"].decode()
            lines.append(f"| {field.name} | {field.type} | {meaning} |")
    return "\n".join(lines) + "\n"
