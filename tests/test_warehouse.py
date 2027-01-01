import os
import random
import subprocess
from collections import defaultdict
from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import median
from types import SimpleNamespace

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from pumpspread import ingest as ingest_module
from pumpspread import warehouse
from pumpspread.errors import AnotherRun, BuildFailed
from pumpspread.inflation import SCHEMA as INFLATION_SCHEMA
from pumpspread.inflation import inflation_path
from pumpspread.ingest import ingest
from pumpspread.published import read_results
from pumpspread.sources import Fuel, Source, Tier
from pumpspread.store import BronzeStore, StoredFile, exclusive
from pumpspread.transform import dbt_command
from pumpspread.warehouse import BuildReport, build, warehouse_path

from .factories import csv_bytes, row, serving

TODAY = date(2026, 12, 30)
CITIES = {
    ("PR", "CURITIBA"): (4106902, 9),
    ("SP", "SAO PAULO"): (3550308, 12),
    ("MT", "SANTO ANTONIO DO LEVERGER"): (5107800, 3),
    ("SP", "SANTA BARBARA D OESTE"): (3545803, 6),
}
PRODUCTS = {"GASOLINA": ("gasoline", 6.2), "ETANOL": ("ethanol", 4.3)}
NOVEMBER = Source("https://www.gov.br/m.csv", Tier.MONTH, Fuel.GASOLINE_ETHANOL, "2026-11")
LAST_WEEKS = Source("https://www.gov.br/w.csv", Tier.LAST_WEEKS, Fuel.GASOLINE_ETHANOL, None)
type Line = tuple[str, str, int, str, date, Decimal]


def survey(first: date, weeks: int) -> list[Line]:
    generator = random.Random(7)  # noqa: S311
    lines: list[Line] = []
    for week in range(weeks):
        for state, city in CITIES:
            code, stations = CITIES[state, city]
            for number in range(stations):
                day = first + timedelta(7 * week + generator.randrange(4))
                for product, (_, usual) in PRODUCTS.items():
                    price = Decimal(str(round(usual * generator.uniform(0.9, 1.2), 2)))
                    lines.append((state, city, code + number, product, day, price))
    return lines


def as_csv(lines: list[Line]) -> bytes:
    return csv_bytes(
        row(
            **{
                "Estado - Sigla": state,
                "Municipio": city,
                "CNPJ da Revenda": f"{station:014}",
                "Produto": product,
                "Data da Coleta": f"{day:%d/%m/%Y}",
                "Valor de Venda": str(price).replace(".", ","),
            }
        )
        for state, city, station, product, day, price in lines
    )


def store(root: Path, source: Source, lines: list[Line]) -> None:
    with BronzeStore(root) as opened:
        outcome = ingest(
            [source], opened, serving(as_csv(lines)), today=TODAY, sleep=lambda _: None
        )[0]
    assert outcome.status == "stored", outcome.detail


def store_inflation(root: Path) -> None:
    path = inflation_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    months = [date(2026, 10, 1), date(2026, 11, 1)]
    index = [Decimal("7000.0000"), Decimal("7070.0000")]
    pq.write_table(pa.table([months, index], schema=INFLATION_SCHEMA), path)


@pytest.fixture(scope="module", autouse=True)
def small_files() -> Iterator[None]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ingest_module, "MIN_ROWS", 3)
        yield


@pytest.fixture(scope="module")
def prices() -> list[Line]:
    return survey(date(2026, 10, 26), 8)


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory, prices: list[Line]) -> tuple[Path, BuildReport]:
    root = tmp_path_factory.mktemp("built")
    store(root, NOVEMBER, [line for line in prices if line[4].month == 11])
    store(root, LAST_WEEKS, [line for line in prices if line[4] >= date(2026, 11, 23)])
    store_inflation(root)
    return root, build(root, TODAY)


def query(root: Path, sql: str) -> list[tuple[object, ...]]:
    with duckdb.connect(str(warehouse_path(root)), read_only=True) as connection:
        return connection.execute(sql).fetchall()


def test_weekly_prices_match_separate_calculation(
    built: tuple[Path, BuildReport], prices: list[Line]
) -> None:
    groups: dict[tuple[int, date, str], list[Decimal]] = defaultdict(list)
    for state, city, _, product, day, price in prices:
        monday = day - timedelta(day.weekday())
        if monday >= date(2026, 11, 2):
            groups[CITIES[state, city][0], monday, PRODUCTS[product][0]].append(price)
    expected = {
        key: (len(v), min(v), median(v), max(v), median(v) - min(v) if len(v) >= 5 else None)
        for key, v in groups.items()
    }
    found = query(
        built[0],
        "select city_code, week_start, product_code, stations, lowest_price, median_price, "
        "highest_price, spread from gold.city_week_price",
    )
    assert {line[:3]: line[3:] for line in found} == expected


def test_monthly_real_price_matches_separate_calculation(
    built: tuple[Path, BuildReport], prices: list[Line]
) -> None:
    november = [
        p
        for _, city, _, fuel, day, p in prices
        if (city, fuel, day.month) == ("CURITIBA", "GASOLINA", 11)
    ]
    found = query(
        built[0],
        "select month, nominal_price, real_price, is_complete from gold.city_month_real_price "
        "where city_code = 4106902 and product_code = 'gasoline' order by month",
    )
    assert found[0] == (date(2026, 11, 1), median(november), median(november), True)
    assert found[1][2:] == (None, False)


def test_report(built: tuple[Path, BuildReport]) -> None:
    report = built[1]
    assert report.cities == 4
    assert report.last_complete_week == date(2026, 12, 14)
    assert report.last_inflation_month == date(2026, 11, 1)
    assert report.warnings == []


def test_views_work_after_the_replacement(built: tuple[Path, BuildReport]) -> None:
    assert query(built[0], "select count(*) from silver.selected_price") == [(built[1].prices,)]


def test_dbt_unit_tests(built: tuple[Path, BuildReport], tmp_path: Path) -> None:
    result = subprocess.run(  # noqa: S603
        dbt_command("test", "duckdb", tmp_path, "--select", "test_type:unit"),
        env=os.environ | {"PUMPSPREAD_DATABASE": str(warehouse_path(built[0])), "PYTHONUTF8": "1"},
        capture_output=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout[-4000:]
    assert "PASS=9" in result.stdout


def test_unknown_city_stops_and_keeps_the_last_result(tmp_path: Path, prices: list[Line]) -> None:
    warehouse_path(tmp_path).parent.mkdir(parents=True)
    warehouse_path(tmp_path).write_bytes(b"last good result")
    line = prices[-1]
    strange: Line = ("PR", "CIDADE INVENTADA", *line[2:])
    store(tmp_path, LAST_WEEKS, [*prices[-60:-1], strange])
    with pytest.raises(BuildFailed, match="known_city: state PR, city_name CIDADE INVENTADA"):
        build(tmp_path, TODAY)
    assert warehouse_path(tmp_path).read_bytes() == b"last good result"
    assert not warehouse_path(tmp_path).with_name("unfinished.duckdb").exists()


def test_many_unknown_cities_are_counted_but_not_shown(tmp_path: Path, prices: list[Line]) -> None:
    exchanged = [
        ("SP", f"REVENDA INVENTADA {number}", *line[2:]) for number, line in enumerate(prices[-20:])
    ]
    store(tmp_path, LAST_WEEKS, [*prices[-60:-20], *exchanged])
    with pytest.raises(BuildFailed, match="known_city: 20 unknown cities") as failure:
        build(tmp_path, TODAY)
    assert "INVENTADA" not in str(failure.value)


@pytest.mark.parametrize(
    ("name", "downloaded_at", "covered"),
    [
        (NOVEMBER.name, "2026-11-17T12:00:00+00:00", (date(2026, 11, 1), date(2026, 11, 17))),
        (NOVEMBER.name, "2026-12-10T12:00:00+00:00", (date(2026, 11, 1), date(2026, 11, 30))),
        ("last_weeks-x-lpg", "2026-11-12T12:00:00+00:00", (date(2026, 11, 2), date(2026, 11, 12))),
        ("last_weeks-x-lpg", "2026-11-18T12:00:00+00:00", (date(2026, 11, 2), date(2026, 11, 15))),
    ],
)
def test_file_downloaded_before_the_period_ends_covers_only_the_past(
    name: str, downloaded_at: str, covered: tuple[date, date]
) -> None:
    stored = StoredFile(
        file="f.parquet",
        source=NOVEMBER.name,
        url=NOVEMBER.url,
        sha256="a",
        contract=1,
        downloaded_at=downloaded_at,
        rows=1,
        first_day="2026-11-03",
        last_day="2026-11-12",
        rejections={},
        new_columns=[],
    )
    assert warehouse._source_row(name, stored)[4:6] == covered


def test_product_missing_in_the_newest_week_gives_a_warning(
    tmp_path: Path, prices: list[Line]
) -> None:
    late = [line for line in prices if line[3] == "GASOLINA" or line[4] < date(2026, 12, 14)]
    store(tmp_path, LAST_WEEKS, [line for line in late if line[4] >= date(2026, 11, 23)])
    report = build(tmp_path, TODAY)
    assert report.last_inflation_month is None
    assert report.warnings == ["late_product: product_code ethanol, last_week 2026-12-07"]


def test_old_data_gives_a_warning(tmp_path: Path, prices: list[Line]) -> None:
    store(tmp_path, LAST_WEEKS, [line for line in prices if line[4] >= date(2026, 11, 23)])
    report = build(tmp_path, date(2027, 1, 15))
    assert report.warnings == ["recent_data: last_survey_day 2026-12-17"]


def test_nothing_to_build(tmp_path: Path) -> None:
    with pytest.raises(BuildFailed, match="no data"):
        build(tmp_path, TODAY)


def test_damaged_parquet_stops_before_dbt(tmp_path: Path, prices: list[Line]) -> None:
    store(tmp_path, LAST_WEEKS, prices[-60:])
    next((tmp_path / "bronze").glob("*.parquet")).write_bytes(b"broken")
    with pytest.raises(BuildFailed, match="cannot be read"):
        build(tmp_path, TODAY)


def test_build_waits_for_nobody(tmp_path: Path) -> None:
    with exclusive(tmp_path), pytest.raises(AnotherRun):
        build(tmp_path, TODAY)


def test_result_open_in_another_program(
    tmp_path: Path, prices: list[Line], monkeypatch: pytest.MonkeyPatch
) -> None:
    store(tmp_path, LAST_WEEKS, prices[-60:])
    report = BuildReport(1, 1, None, None)
    monkeypatch.setattr(warehouse, "run_dbt", lambda *_: [])
    monkeypatch.setattr(warehouse, "_report", lambda *_: report)

    def in_use(source: Path, target: Path) -> Path:
        raise PermissionError(target)

    monkeypatch.setattr(Path, "replace", in_use)
    with pytest.raises(BuildFailed, match="open in another program"):
        build(tmp_path, TODAY)


def test_input_limited_to_the_last_months(tmp_path: Path, prices: list[Line]) -> None:
    store(tmp_path, NOVEMBER, [line for line in prices if line[4].month == 11])
    store(tmp_path, LAST_WEEKS, [line for line in prices if line[4] >= date(2026, 11, 23)])
    database = tmp_path / "limited.duckdb"
    warehouse._load_bronze(database, tmp_path, date(2026, 12, 1))
    with duckdb.connect(str(database), read_only=True) as connection:
        days = connection.execute("select min(collected_on) from bronze.price").fetchall()
        files = connection.execute("select tier, covered_from from bronze.source_file").fetchall()
    assert days[0][0] >= date(2026, 12, 1)
    assert files == [("last_weeks", date(2026, 12, 1))]


def test_calculation_in_steps_gives_the_same_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = survey(date(2025, 11, 3), 20)
    for period in ("2025-H2", "2026-H1"):
        source = Source(f"https://www.gov.br/{period}.csv", Tier.HALF_YEAR, Fuel.AUTOMOTIVE, period)
        store(tmp_path, source, [x for x in lines if x[4].year == int(period[:4])])
    store_inflation(tmp_path)
    build(tmp_path, TODAY)
    whole = read_results(warehouse_path(tmp_path))
    monkeypatch.setattr(warehouse, "YEARS_PER_STEP", 1)
    assert warehouse.calculation_steps(tmp_path) == [
        (date.min, date(2026, 1, 4)),
        (date(2025, 12, 29), date.max),
    ]
    build(tmp_path, TODAY)
    in_steps = read_results(warehouse_path(tmp_path))
    assert [name for name, table in whole.items() if not table.equals(in_steps[name])] == []
    assert query(tmp_path, "select min(week_start) from silver.fact_price") == [
        (date(2025, 12, 29),)
    ]


@pytest.mark.parametrize(
    ("first", "last", "starts"),
    [
        ("2024-01-02", "2026-12-26", []),
        ("2023-12-29", "2026-12-26", [2024]),
        ("2020-12-31", "2026-12-26", [2021, 2024]),
        ("2021-01-01", "2026-12-26", [2024]),
    ],
)
def test_steps_have_three_years_and_whole_weeks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, first: str, last: str, starts: list[int]
) -> None:
    stored = SimpleNamespace(first_day=first, last_day=last)
    monkeypatch.setattr(warehouse, "read_manifest", lambda _: {"file": stored})
    steps = warehouse.calculation_steps(tmp_path)
    assert (steps[0][0], steps[-1][1]) == (date.min, date.max)
    assert len(steps) == len(starts) + 1
    for (_, until), (since, _), year in zip(steps, steps[1:], starts, strict=False):
        assert (since.weekday(), until.weekday()) == (0, 6)
        assert since <= date(year, 1, 1) and until >= date(year - 1, 12, 31)
