import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import pyarrow as pa
import pytest

from pumpspread import cli
from pumpspread import ingest as ingest_module
from pumpspread.published import TABLES, History, read_history
from pumpspread.sources import Fuel, Source, Tier
from pumpspread.update import _late_months, choose, missing_months

from .factories import client
from .test_inflation import answer
from .test_warehouse import Line, as_csv, survey

TODAY = date(2026, 12, 30)
PAGE = """
<h2>agrupados por semestre</h2><h3>Combustíveis automotivos</h3>
<a href="https://www.gov.br/anp/shpc/half.csv">1º semestre de 2026</a>
<h2>agrupados mensalmente</h2><h3>Etanol Hidratado + Gasolina C</h3>
<a href="https://www.gov.br/anp/shpc/july.csv">Julho de 2026</a>
<a href="https://www.gov.br/anp/shpc/august.csv">Agosto 2026</a>
<a href="https://www.gov.br/anp/shpc/september.csv">Setembro de 2026</a>
<a href="https://www.gov.br/anp/shpc/october.csv">Outubro de 2026</a>
<a href="https://www.gov.br/anp/shpc/november.csv">Novembro de 2026</a>
<h2>Quatro últimas semanas</h2>
<a href="https://www.gov.br/anp/shpc/diesel.csv">Óleo Diesel (S-500 e S-10) + GNV</a>
<a href="https://www.gov.br/anp/shpc/gasoline.csv">Etanol Hidratado + Gasolina C</a>
<a href="https://www.gov.br/anp/shpc/lpg.csv">GLP P13</a>
"""
LPG_HALF = """
<h3>GLP P13</h3><a href="https://www.gov.br/anp/shpc/half-lpg.csv">1º semestre de 2026</a>
"""


def _as_product(lines: list[Line], product: str) -> list[Line]:
    return [(*line[:3], product, *line[4:]) for line in lines if line[3] == "GASOLINA"]


def _in_boxes(content: bytes) -> bytes:
    return content.replace(b"R$ / litro", b"R$ / 13 kg")


class Anp:
    def __init__(self) -> None:
        self.prices = survey(date(2026, 6, 1), 30)
        self.broken: dict[str, httpx.Response] = {}
        self.last_day = date(2026, 12, 27)
        self.with_lpg_half = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        if name in self.broken:
            return self.broken[name]
        if request.url.host != "www.gov.br":
            return httpx.Response(200, content=answer())
        recent = [line for line in self.prices if date(2026, 11, 30) <= line[4] <= self.last_day]
        files = {
            "half.csv": lambda: as_csv([x for x in self.prices if x[4] <= date(2026, 6, 30)]),
            "july.csv": lambda: self._month(7),
            "august.csv": lambda: self._month(8),
            "september.csv": lambda: self._month(9),
            "october.csv": lambda: self._month(10),
            "november.csv": lambda: self._month(11),
            "gasoline.csv": lambda: as_csv(recent),
            "diesel.csv": lambda: as_csv(_as_product(recent, "DIESEL")),
            "lpg.csv": lambda: _in_boxes(as_csv(_as_product(recent, "GLP"))),
        }
        if self.with_lpg_half:
            half = [x for x in self.prices if x[4] <= date(2026, 6, 30)]
            files["half-lpg.csv"] = lambda: _in_boxes(as_csv(_as_product(half, "GLP")))
        page = PAGE.replace("<h2>agrupados mensalmente", LPG_HALF + "<h2>agrupados mensalmente")
        content = (
            files[name]() if name in files else (page if self.with_lpg_half else PAGE).encode()
        )
        return httpx.Response(200, content=content)

    def _month(self, number: int) -> bytes:
        return as_csv([line for line in self.prices if line[4].month == number])


@pytest.fixture
def anp(monkeypatch: pytest.MonkeyPatch) -> Anp:
    source = Anp()
    monkeypatch.setattr(ingest_module, "MIN_ROWS", 3)
    monkeypatch.setattr(cli, "new_client", lambda: client(source))
    monkeypatch.setattr(cli, "today", lambda: TODAY)
    monkeypatch.setattr(cli, "sleep", lambda _: None)
    return source


def run(root: Path, name: str, *options: str) -> tuple[int, Path]:
    output = root / name
    code = cli.main(
        ["update", "--data-dir", str(root / f"{name}-data"), "--output", str(output), *options]
    )
    return code, output


def test_first_run_then_nothing_new_then_a_new_week(
    anp: Anp, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    anp.last_day = date(2026, 12, 20)
    code, first = run(tmp_path, "first", "--first", "--half-year", "2026-H1")
    assert code == 0, capsys.readouterr().err
    before = read_history(first / "files")
    assert before.last_complete_month == date(2026, 11, 1)

    code, same = run(tmp_path, "same", "--history", str(first / "files"))
    assert code == 0, capsys.readouterr().err
    assert not same.exists()
    assert "nothing changed" in capsys.readouterr().out

    anp.last_day = date(2026, 12, 27)
    anp.broken["november.csv"] = httpx.Response(404)
    anp.broken["2266"] = httpx.Response(404)
    code, new = run(tmp_path, "new", "--history", str(first / "files"))
    assert code == 0, capsys.readouterr().err
    attention = (new / "attention.txt").read_text(encoding="utf-8")
    assert "month-2026-11-gasoline_ethanol unavailable" in attention
    assert "inflation not updated" in attention
    after = read_history(new / "files")
    for name in ("city_month_real_price", "national_month_price", "inflation_month"):
        assert after.tables[name].equals(before.tables[name])
    old, current = (t.tables["city_week_price"].to_pylist() for t in (before, after))
    assert [x for x in current if x["week_start"] < date(2026, 12, 21)] == old
    assert {x["week_start"] for x in current} - {x["week_start"] for x in old} == {
        date(2026, 12, 21)
    }
    status = json.loads((new / "files" / "status.json").read_text(encoding="utf-8"))
    assert status["last_complete_week"] == "2026-12-21"

    del anp.broken["november.csv"], anp.broken["2266"]
    anp.prices = [x for x in anp.prices if x[4].month == 11 or x[2] % 3 == 0]
    code, _ = run(tmp_path, "shrunk", "--history", str(new / "files"))
    assert code == 1
    assert "recalculated_week_drop" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["gasoline.csv", "half.csv"])
def test_needed_file_missing_stops_the_run(
    anp: Anp, tmp_path: Path, name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    anp.broken[name] = httpx.Response(404)
    code, output = run(tmp_path, "first", "--first", "--half-year", "2026-H1")
    assert code == 1
    assert "unavailable" in capsys.readouterr().err
    assert not output.exists()


def test_first_run_must_be_explicit(
    anp: Anp, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, "a", "--first")[0] == 1
    assert "at least one --half-year" in capsys.readouterr().err
    assert run(tmp_path, "b", "--history", str(tmp_path / "missing"))[0] == 1
    assert "cannot be used" in capsys.readouterr().err
    for options in ([], ["--first", "--half-year", "2026-H3"], ["--first", "--half-year", "$(id)"]):
        with pytest.raises(SystemExit):
            run(tmp_path, "c", *options)


def test_result_folder_is_never_overwritten(
    anp: Anp, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "used" / "files").mkdir(parents=True)
    assert run(tmp_path, "used", "--first", "--half-year", "2026-H1")[0] == 1
    assert "already exists" in capsys.readouterr().err


def test_months_after_the_first_half_years() -> None:
    page = [
        Source(f"https://www.gov.br/{fuel}", Tier.LAST_WEEKS, fuel, None)
        for fuel in (Fuel.GASOLINE_ETHANOL, Fuel.DIESEL_CNG, Fuel.LPG)
    ]
    page += [
        Source(f"https://www.gov.br/{month}", Tier.MONTH, Fuel.LPG, month)
        for month in ("2025-12", "2026-06", "2026-07", "2026-11")
    ]
    page.append(Source("https://www.gov.br/h", Tier.HALF_YEAR, Fuel.LPG, "2026-H1"))
    chosen = [s.period for s in choose(page, None, ["2026-H1"])]
    assert chosen == [None, None, None, "2026-H1", "2026-06", "2026-07", "2026-11"]


def history_with(months: dict[str, list[str]]) -> History:
    rows = [
        {
            "city_code": 1,
            "month": date.fromisoformat(f"{month}-01"),
            "product_code": product,
            "stations": 9,
            "nominal_price": Decimal("6.0000"),
        }
        for product, published in months.items()
        for month in published
    ]
    table = pa.Table.from_pylist(rows, schema=TABLES["city_month_real_price"].schema)
    newest = date.fromisoformat(f"{max(max(month) for month in months.values())}-01")
    return History({"city_month_real_price": table}, newest)


def monthly(fuel: Fuel, *months: str) -> list[Source]:
    return [Source(f"https://www.gov.br/{m}-{fuel}", Tier.MONTH, fuel, m) for m in months]


def test_only_the_missing_months_are_asked_again() -> None:
    history = history_with(
        {
            "gasoline": ["2026-08", "2026-09", "2026-10", "2026-11", "2026-12"],
            "ethanol": ["2026-08", "2026-10", "2026-11", "2026-12"],
            "diesel": ["2026-08", "2026-10", "2026-12"],
            "lpg": ["2026-08", "2026-09", "2026-10", "2026-11"],
        }
    )
    fuels = (Fuel.GASOLINE_ETHANOL, Fuel.DIESEL_CNG, Fuel.LPG)
    page = [Source(f"https://www.gov.br/{fuel}", Tier.LAST_WEEKS, fuel, None) for fuel in fuels]
    for fuel in fuels:
        page += monthly(fuel, *(f"2026-{month:02}" for month in range(8, 13)))
    asked = [s.name for s in choose(page, history, []) if s.period]
    assert asked == [
        "month-2026-09-gasoline_ethanol",
        "month-2026-12-gasoline_ethanol",
        "month-2026-09-diesel_cng",
        "month-2026-11-diesel_cng",
        "month-2026-12-diesel_cng",
        "month-2026-12-lpg",
    ]


def months_between(first: int, last: int) -> list[str]:
    return [f"{2024 + index // 12}-{index % 12 + 1:02}" for index in range(first, last)]


def test_a_month_without_survey_stops_warning_after_a_while() -> None:
    def warnings(last: int) -> list[str]:
        months = [month for month in months_between(0, last) if month != "2024-08"]
        table = history_with({"gasoline": months}).tables["city_month_real_price"]
        return _late_months(table, date.fromisoformat(f"{months[-1]}-28"))

    assert len(warnings(9)) == 1
    assert "gasoline has no complete month of 2024-08" in warnings(11)[0]
    assert warnings(12) == []


def test_a_fuel_that_ended_stops_warning_and_then_asking() -> None:
    def table(last: int) -> pa.Table:
        content = {"gasoline": months_between(0, last), "lpg": months_between(0, 6)}
        return history_with(content).tables["city_month_real_price"]

    assert len(_late_months(table(8), date(2024, 9, 1))) == 2
    assert _late_months(table(10), date(2024, 11, 1)) == []
    assert len(missing_months(table(10))["lpg"]) == 4
    assert "lpg" not in missing_months(table(18))


def test_no_new_month_for_a_long_time_is_a_warning() -> None:
    table = history_with({"gasoline": months_between(0, 6)}).tables["city_month_real_price"]
    assert _late_months(table, date(2024, 9, 20)) == []
    assert _late_months(table, date(2024, 10, 20)) == [
        "no product has a complete month after 2024-06"
    ]


def test_two_links_for_one_month_do_not_stop_the_weeks(
    anp: Anp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, first = run(tmp_path, "first", "--first", "--half-year", "2026-H1")
    assert code == 0
    other = '<a href="https://www.gov.br/anp/shpc/other.csv">{}</a>\n'
    links = other.format("Novembro de 2026") + other.format("Março de 2023") * 2
    page = PAGE.replace("<h2>Quatro", links + "<h2>Quatro")
    monkeypatch.setattr(f"{__name__}.PAGE", page)
    code, later = run(tmp_path, "later", "--history", str(first / "files"))
    assert code == 0
    attention = (later / "attention.txt").read_text(encoding="utf-8").splitlines()
    assert attention == [
        "month-2026-11-gasoline_ethanol: the ANP page has two different links, none was used"
    ]


def test_a_month_that_never_arrived_keeps_asking_for_attention(
    anp: Anp, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    anp.broken["october.csv"] = httpx.Response(404)
    assert run(tmp_path, "first", "--first", "--half-year", "2026-H1")[0] == 0
    attention = (tmp_path / "first" / "attention.txt").read_text(encoding="utf-8")
    assert "gasoline has no complete month of 2026-10" in attention

    del anp.broken["october.csv"]
    code, repaired = run(tmp_path, "fixed", "--history", str(tmp_path / "first" / "files"))
    assert code == 0, capsys.readouterr().err
    months = read_history(repaired / "files").tables["city_month_real_price"]
    assert date(2026, 10, 1) in months["month"].to_pylist()
    assert not (tmp_path / "fixed" / "attention.txt").exists()


def test_stored_half_years_give_the_same_result_as_the_first_run(anp: Anp, tmp_path: Path) -> None:
    anp.with_lpg_half = True
    data = str(tmp_path / "stored-data")
    ingest = ["ingest", "--data-dir", data, "--tier", "half_year", "--period", "2026-H1"]
    assert cli.main(ingest) == 0
    code, stored = run(tmp_path, "stored", "--stored")
    assert code == 0
    code, first = run(tmp_path, "first", "--first", "--half-year=2026-H1")
    assert code == 0
    expected = read_history(first / "files").tables
    actual = read_history(stored / "files").tables
    assert all(actual[name].equals(table) for name, table in expected.items())


def test_stored_history_with_a_hole_is_refused(
    anp: Anp, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = str(tmp_path / "hole-data")
    ingest = ["ingest", "--data-dir", data, "--tier", "half_year", "--period", "2026-H1"]
    assert cli.main(ingest) == 0
    code, output = run(tmp_path, "hole", "--stored")
    assert code == 1
    assert "not stored yet: half_year-2026-H1-lpg" in capsys.readouterr().err
    assert not output.exists()


def test_stored_needs_a_half_year(
    anp: Anp, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["ingest", "--data-dir", str(tmp_path / "none-data")]) == 0
    code, _ = run(tmp_path, "none", "--stored")
    assert code == 1
    assert "no half-year is stored yet" in capsys.readouterr().err
