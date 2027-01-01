import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pyarrow as pa
import pytest

from pumpspread.cli import main
from pumpspread.errors import BuildFailed, HistoryDamaged
from pumpspread.published import TABLES, write_files
from pumpspread.site import slug, write_site_data

from .test_published import SOURCE

NEWEST = date(2026, 12, 21)
CITIES = [
    (4106902, "Curitiba", "PR", "S"),
    (3553807, "Taquarituba", "SP", "SE"),
    (2900702, "Alagoinhas", "BA", "NE"),
    (1100015, "Alta Floresta D'Oeste", "RO", "N"),
]


def money(value: str) -> Decimal:
    return Decimal(value).quantize(Decimal("0.0001"))


def week(code: int, weeks_ago: int, product: str, stations: int, *prices: str) -> dict[str, Any]:
    low, mid, high = map(money, prices)
    return {
        "city_code": code,
        "week_start": NEWEST - timedelta(weeks=weeks_ago),
        "product_code": product,
        "stations": stations,
        "lowest_price": low,
        "median_price": mid,
        "highest_price": high,
        "enough_stations": stations >= 5,
        "spread": mid - low if stations >= 5 else None,
    }


def month(product: str, day: date, nominal: str, real: str | None) -> dict[str, Any]:
    return {
        "month": day,
        "product_code": product,
        "stations": 9,
        "cities": 300,
        "nominal_price": money(nominal),
        "real_price": money(real) if real else None,
        "base_month": date(2026, 11, 1) if real else None,
    }


def rows() -> dict[str, list[dict[str, Any]]]:
    series = [
        month("gasoline", date(2025, 12, 1), "6.1", "6.3"),
        month("gasoline", date(2026, 2, 1), "6.2", "6.25"),
        month("gasoline", date(2026, 3, 1), "6.29", None),
    ]
    return {
        "city_week_price": [
            week(4106902, 0, "gasoline", 48, "6.55", "6.99", "6.99"),
            week(4106902, 1, "gasoline", 40, "5.55", "5.99", "6.99"),
            week(4106902, 3, "diesel", 2, "6.39", "6.49", "6.59"),
            week(4106902, 4, "cng", 9, "4.39", "4.49", "4.59"),
            week(3553807, 0, "gasoline", 5, "6.09", "6.19", "6.29"),
            week(2900702, 120, "gasoline", 8, "5.09", "5.19", "5.29"),
        ],
        "city_week_ethanol": [
            {
                "city_code": 4106902,
                "week_start": NEWEST,
                "ethanol_price": money("4.99"),
                "gasoline_price": money("6.99"),
                "ethanol_ratio": money("0.7139"),
                "enough_stations": True,
            }
        ],
        "city_month_real_price": [{"city_code": 4106902, **row} for row in series],
        "national_month_price": series,
        "inflation_month": [{"month": date(2026, 11, 1), "index_number": Decimal("7000.0000")}],
        "dim_city": [
            dict(zip(("city_code", "name", "state", "region"), city, strict=True))
            for city in CITIES
        ],
        "dim_product": [
            {"product_code": "gasoline", "survey_name": "GASOLINA", "unit": "R$ / litro"}
        ],
    }


def publish(folder: Path, content: dict[str, list[dict[str, Any]]]) -> Path:
    tables = {
        name: pa.Table.from_pylist(content[name], schema=table.schema)
        for name, table in TABLES.items()
    }
    write_files(folder, tables, [SOURCE], datetime(2026, 12, 30, 12, tzinfo=UTC))
    return folder


@pytest.fixture
def site(tmp_path: Path) -> Path:
    write_site_data(publish(tmp_path / "files", rows()), tmp_path / "site")
    return tmp_path / "site"


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def test_city_has_the_newest_price_of_each_fuel(site: Path) -> None:
    city = read(site / "cities" / "curitiba-pr.json")
    assert (city["name"], city["state"], city["region"]) == ("Curitiba", "PR", "S")
    assert city["now"] == {
        "gasoline": {
            "week": "2026-12-21",
            "stations": 48,
            "low": 65500,
            "mid": 69900,
            "high": 69900,
            "spread": 4400,
        },
        "diesel": {
            "week": "2026-11-30",
            "stations": 2,
            "low": 63900,
            "mid": 64900,
            "high": 65900,
            "spread": None,
        },
    }
    assert city["ethanol"]["ratio"] == 7139


def test_weak_newest_week_gives_way_to_the_last_good_one(tmp_path: Path) -> None:
    content = rows()
    content["city_week_price"] += [
        week(4106902, 0, "ethanol", 2, "4.19", "4.29", "4.39"),
        week(4106902, 1, "ethanol", 3, "4.09", "4.29", "4.39"),
        week(4106902, 2, "ethanol", 5, "3.99", "4.29", "4.39"),
        week(4106902, 3, "ethanol", 9, "3.89", "4.29", "4.39"),
        week(3553807, 1, "ethanol", 3, "4.09", "4.19", "4.29"),
        week(3553807, 0, "ethanol", 2, "4.19", "4.29", "4.39"),
    ]
    write_site_data(publish(tmp_path / "files", content), tmp_path / "site")
    chosen = read(tmp_path / "site" / "cities" / "curitiba-pr.json")["now"]["ethanol"]
    assert (chosen["week"], chosen["spread"], chosen["newestStations"]) == ("2026-12-07", 3000, 2)
    never_enough = read(tmp_path / "site" / "cities" / "taquarituba-sp.json")["now"]["ethanol"]
    assert (never_enough["week"], never_enough["spread"]) == ("2026-12-21", None)
    assert "newestStations" not in never_enough
    assert "ethanol" not in read(tmp_path / "site" / "cities.json")[0]["spread"]


def test_fuel_with_a_late_file_keeps_its_own_newest_week(tmp_path: Path) -> None:
    content = rows()
    content["city_week_price"] += [
        week(4106902, 1, "lpg", 30, "99.9", "110", "120"),
        week(3553807, 1, "lpg", 6, "95", "100", "120"),
        week(3553807, 2, "cng", 6, "4.1", "4.2", "4.3"),
        week(4106902, 3, "cng", 6, "4.1", "4.2", "4.3"),
    ]
    write_site_data(publish(tmp_path / "files", content), tmp_path / "site")
    brazil = read(tmp_path / "site" / "brazil.json")["now"]
    assert (brazil["lpg"]["week"], brazil["lpg"]["cities"]) == ("2026-12-14", 2)
    assert [city["spread"]["lpg"] for city in read(tmp_path / "site" / "cities.json")] == [
        101000,
        50000,
    ]
    curitiba = read(tmp_path / "site" / "cities" / "curitiba-pr.json")["now"]
    assert "newestStations" not in curitiba["lpg"]
    assert curitiba["cng"]["newestStations"] == 0


def test_a_page_left_open_before_this_version_still_finds_the_week(tmp_path: Path) -> None:
    write_site_data(publish(tmp_path / "files", rows()), tmp_path / "site")
    assert read(tmp_path / "site" / "brazil.json")["week"] == "2026-12-21"


def test_months_without_survey_stay_empty(site: Path) -> None:
    history = read(site / "cities" / "curitiba-pr.json")["history"]["gasoline"]
    assert history == {
        "from": "2025-12",
        "nominal": [61000, None, 62000, 62900],
        "real": [63000, None, 62500, None],
    }


def test_city_out_of_the_survey_keeps_only_the_history(site: Path) -> None:
    city = read(site / "cities" / "alagoinhas-ba.json")
    assert (city["now"], city["ethanol"], city["lastWeek"]) == ({}, None, "2024-09-02")
    assert read(site / "other-cities.json") == [
        ["alagoinhas-ba", "Alagoinhas", "BA", "2024-09-02"],
        ["alta-floresta-d-oeste-ro", "Alta Floresta D'Oeste", "RO", None],
    ]
    assert not (site / "cities" / "alta-floresta-d-oeste-ro.json").exists()


def test_comparison_uses_only_the_newest_week(site: Path) -> None:
    assert read(site / "cities.json") == [
        {
            "slug": "curitiba-pr",
            "name": "Curitiba",
            "state": "PR",
            "spread": {"gasoline": 4400},
            "ratio": 7139,
        },
        {
            "slug": "taquarituba-sp",
            "name": "Taquarituba",
            "state": "SP",
            "spread": {"gasoline": 1000},
            "ratio": None,
        },
    ]
    assert read(site / "brazil.json")["now"] == {
        "gasoline": {"week": "2026-12-21", "cities": 2, "mid": 65900, "spread": 2700}
    }


def test_status_has_the_dates_of_the_publication(site: Path) -> None:
    assert read(site / "status.json") == {
        "version": "2026-12-30T12:00:00+00:00",
        "lastSurveyDay": "2026-12-26",
        "lastWeek": "2026-12-21",
        "lastMonth": "2026-03",
        "moneyOf": "2026-11",
    }


@pytest.mark.parametrize(
    ("name", "state", "expected"),
    [
        ("São José do Vale do Rio Preto", "RJ", "sao-jose-do-vale-do-rio-preto-rj"),
        ("Santa Bárbara d'Oeste", "SP", "santa-barbara-d-oeste-sp"),
        ("Embu-Guaçu", "SP", "embu-guacu-sp"),
    ],
)
def test_address_of_a_city(name: str, state: str, expected: str) -> None:
    assert slug(name, state) == expected


def test_same_address_for_two_cities_is_refused(tmp_path: Path) -> None:
    content = rows()
    content["dim_city"].append({"city_code": 1, "name": "CURITIBA", "state": "PR", "region": "S"})
    with pytest.raises(BuildFailed, match="same address"):
        write_site_data(publish(tmp_path / "files", content), tmp_path / "site")


def test_damaged_publication_and_used_folder_are_refused(tmp_path: Path) -> None:
    files = publish(tmp_path / "files", rows())
    with pytest.raises(BuildFailed, match="already exists"):
        write_site_data(files, tmp_path)
    (files / "dim_city.parquet").write_bytes(b"cut")
    with pytest.raises(HistoryDamaged):
        write_site_data(files, tmp_path / "site")
    assert not (tmp_path / "site").exists()


def test_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    files = publish(tmp_path / "files", rows())
    assert main(["site", "--history", str(files), "--output", str(tmp_path / "site")]) == 0
    assert capsys.readouterr().out == "3 cities, 2 in the survey up to 2026-12-21\n"
