import json
from datetime import date
from pathlib import Path

import pytest

from pumpspread.errors import SourceListError
from pumpspread.sources import (
    Fuel,
    Source,
    Tier,
    all_half_years,
    conflicts,
    discover,
    load_sources,
    select,
)

from .factories import PAGE

BASE = "https://www.gov.br/anp/pt-br/page"
TODAY = date(2026, 12, 30)


def test_finds_every_tier_fuel_and_period() -> None:
    found = {source.name: source.url for source in discover(PAGE, BASE)}
    root = "https://www.gov.br/anp/shpc/"
    assert found == {
        "half_year-2026-H1-automotive": root + "ca-2026-01.zip",
        "half_year-2022-H1-automotive": root + "precos-semestrais-ca.zip",
        "half_year-2021-H1-lpg": root + "glp2021-01.csv",
        "month-2026-04-diesel_cng": root + "04-diesel-gnv",
        "month-2026-02-gasoline_ethanol": root + "02-cados-abertos.csv",
        "month-2026-03-gasoline_ethanol": root + "03.csv",
        "month-2026-11-lpg": root + "11-glp.csv",
        "last_weeks-diesel_cng": root + "qus/a.csv",
        "last_weeks-gasoline_ethanol": root + "qus/b.csv",
        "last_weeks-lpg": root + "qus/c.csv",
    }


@pytest.mark.parametrize("page", ["", "<h1>Manutenção</h1>", "<h2>Quatro últimas semanas</h2>"])
def test_unknown_page_is_a_failure(page: str) -> None:
    with pytest.raises(SourceListError):
        discover(page, BASE)


def test_two_links_for_the_same_file_are_a_failure() -> None:
    extra = PAGE.replace("MARÇO DE 2026", "Fevereiro de 2026")
    page = discover(extra, BASE)
    assert conflicts(page) == ["month-2026-02-gasoline_ethanol"]
    with pytest.raises(SourceListError, match="month-2026-02-gasoline_ethanol"):
        select(page, Tier.MONTH, ["2026-02"])
    assert len(select(page, Tier.MONTH, ["2026-11"])) == 1


def test_the_same_link_twice_is_accepted() -> None:
    link = '<a href="https://www.gov.br/anp/shpc/11-glp.csv">Novembro de 2026</a>'
    assert len(discover(PAGE.replace(link, link * 2), BASE)) == 10


def test_date_range() -> None:
    ranges = {s.name: s.date_range(TODAY) for s in discover(PAGE, BASE)}
    assert ranges["half_year-2026-H1-automotive"] == (date(2026, 1, 1), date(2026, 6, 30))
    assert ranges["month-2026-02-gasoline_ethanol"] == (date(2026, 2, 1), date(2026, 2, 28))
    assert ranges["last_weeks-lpg"] == (date(2026, 9, 1), TODAY)


def test_select_reports_missing_period() -> None:
    sources = discover(PAGE, BASE)
    assert [s.fuel for s in select(sources, Tier.MONTH, ["2026-11"])] == [Fuel.LPG]
    assert len(select(sources, Tier.LAST_WEEKS, [])) == 3
    with pytest.raises(SourceListError, match="2019-05"):
        select(sources, Tier.MONTH, ["2026-11", "2019-05"])


def test_last_weeks_without_one_fuel_is_a_failure() -> None:
    page = PAGE.replace('<a href="https://www.gov.br/anp/shpc/qus/c.csv">GLP P13</a>', "")
    with pytest.raises(SourceListError, match="lpg"):
        select(discover(page, BASE), Tier.LAST_WEEKS, [])


def test_manual_list(tmp_path: Path) -> None:
    path = tmp_path / "sources.json"
    entry = {"url": "https://www.gov.br/x.csv", "tier": "month", "fuel": "lpg", "period": "2026-11"}
    path.write_text(json.dumps([entry]))
    assert load_sources(path)[0].name == "month-2026-11-lpg"


@pytest.mark.parametrize(
    "content",
    [
        "",
        "{}",
        "[]",
        '[{"url": "x"}]',
        '[{"url": "x", "tier": "month", "fuel": "lpg", "period": "2026-13"}]',
        '[{"url": "x", "tier": "month", "fuel": "lpg", "period": null}]',
        '[{"url": "x", "tier": "half_year", "fuel": "lpg", "period": "2026-H3"}]',
        '[{"url": "x", "tier": "week", "fuel": "lpg", "period": null}]',
    ],
)
def test_invalid_manual_list(tmp_path: Path, content: str) -> None:
    path = tmp_path / "sources.json"
    path.write_text(content)
    with pytest.raises(SourceListError):
        load_sources(path)


def _half_years(*periods: str) -> list[Source]:
    return [
        Source(f"https://www.gov.br/anp/shpc/{period}-{fuel}.csv", Tier.HALF_YEAR, fuel, period)
        for period in periods
        for fuel in (Fuel.AUTOMOTIVE, Fuel.LPG)
    ]


def test_half_years_in_order() -> None:
    page = _half_years("2005-H1", "2004-H1", "2004-H2")
    assert all_half_years(page) == ["2004-H1", "2004-H2", "2005-H1"]


@pytest.mark.parametrize(
    ("page", "missing"),
    [
        ([], "2004-H1 automotive, 2004-H1 lpg"),
        (_half_years("2004-H1", "2005-H1"), "2004-H2 automotive, 2004-H2 lpg"),
        (_half_years("2004-H1", "2004-H2")[:-1], "2004-H2 lpg"),
        (_half_years("2004-H2"), "2004-H1 automotive, 2004-H1 lpg"),
    ],
)
def test_half_year_missing_from_the_page(page: list[Source], missing: str) -> None:
    with pytest.raises(SourceListError, match=missing):
        all_half_years(page)
