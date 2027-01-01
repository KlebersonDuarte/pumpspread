import json
import re
from calendar import monthrange
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

from pumpspread.errors import SourceListError
from pumpspread.text import fold

PAGE_URL = (
    "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/"
    "serie-historica-de-precos-de-combustiveis"
)
FILES_FOLDER = "/shpc/"
FIRST_HALF_YEAR = "2004-H1"
LAST_WEEKS_MAX_AGE = timedelta(days=120)


class Tier(StrEnum):
    LAST_WEEKS = "last_weeks"
    MONTH = "month"
    HALF_YEAR = "half_year"


class Fuel(StrEnum):
    AUTOMOTIVE = "automotive"
    GASOLINE_ETHANOL = "gasoline_ethanol"
    DIESEL_CNG = "diesel_cng"
    LPG = "lpg"


PERIOD_FORMATS = {
    Tier.MONTH: re.compile(r"20\d\d-(0[1-9]|1[0-2])", re.ASCII),
    Tier.HALF_YEAR: re.compile(r"20\d\d-H[12]", re.ASCII),
}
LAST_WEEKS_FUELS = (Fuel.GASOLINE_ETHANOL, Fuel.DIESEL_CNG, Fuel.LPG)
SECTIONS = {
    "agrupados por semestre": Tier.HALF_YEAR,
    "agrupados mensalmente": Tier.MONTH,
    "ultimas semanas": Tier.LAST_WEEKS,
}
FUEL_WORDS = {
    "combustiveis automotivos": Fuel.AUTOMOTIVE,
    "diesel": Fuel.DIESEL_CNG,
    "etanol": Fuel.GASOLINE_ETHANOL,
    "glp": Fuel.LPG,
}
MONTHS = (
    "janeiro",
    "fevereiro",
    "marco",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)
MONTH_LABEL = re.compile(rf"({'|'.join(MONTHS)})\W+(?:de\W+)?(20\d\d)", re.ASCII)
HALF_YEAR_LABEL = re.compile(r"([12])\D{0,3}semestre\W+(?:de\W+)?(20\d\d)", re.ASCII)


def valid_period(tier: Tier, period: str | None) -> bool:
    if tier is Tier.LAST_WEEKS:
        return period is None
    return period is not None and PERIOD_FORMATS[tier].fullmatch(period) is not None


def half_years_between(first: str, last: str) -> list[str]:
    periods = [f"{year}-{half}" for year in range(2000, 2100) for half in ("H1", "H2")]
    return periods[periods.index(first) : periods.index(last) + 1]


def all_half_years(page: Iterable["Source"]) -> list[str]:
    half_years = [source for source in page if source.tier is Tier.HALF_YEAR and source.period]
    listed = {(source.period, source.fuel) for source in half_years}
    last = max((source.period for source in half_years if source.period), default=FIRST_HALF_YEAR)
    expected = half_years_between(FIRST_HALF_YEAR, max(last, FIRST_HALF_YEAR))
    missing = [
        f"{period} {fuel}"
        for period in expected
        for fuel in (Fuel.AUTOMOTIVE, Fuel.LPG)
        if (period, fuel) not in listed
    ]
    if missing:
        raise SourceListError(f"the page does not list: {', '.join(missing)}")
    return expected


def period_range(tier: Tier, period: str) -> tuple[date, date]:
    year, part = period.split("-")
    if tier is Tier.MONTH:
        first_month = last_month = int(part)
    else:
        first_month, last_month = (1, 6) if part == "H1" else (7, 12)
    last_day = monthrange(int(year), last_month)[1]
    return date(int(year), first_month, 1), date(int(year), last_month, last_day)


@dataclass(frozen=True)
class Source:
    url: str
    tier: Tier
    fuel: Fuel
    period: str | None

    def __post_init__(self) -> None:
        if not valid_period(self.tier, self.period):
            raise ValueError(f"invalid period for {self.tier}")

    @property
    def name(self) -> str:
        return "-".join(part for part in (self.tier, self.period, self.fuel) if part)

    def date_range(self, today: date) -> tuple[date, date]:
        if self.period is None:
            return today - LAST_WEEKS_MAX_AGE, today
        first, last = period_range(self.tier, self.period)
        return first, min(last, today)


class _PageReader(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.sources: list[Source] = []
        self._base_url = base_url
        self._tier: Tier | None = None
        self._fuel: Fuel | None = None
        self._href: str | None = None
        self._text: dict[str, list[str]] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("h2", "h3", "a"):
            self._text[tag] = []
        if tag == "a":
            self._href = dict(attrs).get("href")

    def handle_data(self, data: str) -> None:
        for parts in self._text.values():
            parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag not in self._text:
            return
        label = fold("".join(self._text.pop(tag)))
        if not label:
            return
        if tag == "h2":
            self._tier = _find(SECTIONS, label)
            self._fuel = None
        elif tag == "h3":
            self._fuel = _find(FUEL_WORDS, label)
        elif self._href and self._tier:
            self._add_link(self._tier, urljoin(self._base_url, self._href), label)

    def _add_link(self, tier: Tier, url: str, label: str) -> None:
        fuel = _find(FUEL_WORDS, label) if tier is Tier.LAST_WEEKS else self._fuel
        period = _period(tier, label)
        if fuel and FILES_FOLDER in url and valid_period(tier, period):
            self.sources.append(Source(url, tier, fuel, period))


def _find[T](options: dict[str, T], label: str) -> T | None:
    return next((value for words, value in options.items() if words in label), None)


def _period(tier: Tier, label: str) -> str | None:
    if tier is Tier.MONTH and (match := MONTH_LABEL.search(label)):
        return f"{match[2]}-{MONTHS.index(match[1]) + 1:02}"
    if tier is Tier.HALF_YEAR and (match := HALF_YEAR_LABEL.search(label)):
        return f"{match[2]}-H{match[1]}"
    return None


def conflicts(sources: Iterable[Source]) -> list[str]:
    links = defaultdict(set)
    for source in sources:
        links[source.name].add(source.url)
    return sorted(name for name, urls in links.items() if len(urls) > 1)


def _without_conflicts(sources: list[Source]) -> list[Source]:
    if names := conflicts(sources):
        raise SourceListError(f"two different links for {', '.join(names)}")
    return sources


def discover(html: str, base_url: str) -> list[Source]:
    reader = _PageReader(base_url)
    reader.feed(html)
    reader.close()
    if not reader.sources:
        raise SourceListError(
            "no price file was found on the ANP page, its layout may have changed"
        )
    return list(dict.fromkeys(reader.sources))


def select(sources: Iterable[Source], tier: Tier, periods: Sequence[str]) -> list[Source]:
    chosen = [s for s in sources if s.tier is tier]
    if tier is Tier.LAST_WEEKS:
        missing = [fuel.value for fuel in LAST_WEEKS_FUELS if fuel not in {s.fuel for s in chosen}]
    else:
        chosen = [s for s in chosen if s.period in periods]
        missing = [period for period in periods if period not in {s.period for s in chosen}]
    if missing:
        raise SourceListError(f"the ANP page has no {tier} file for: {', '.join(missing)}")
    return _without_conflicts(chosen)


def load_sources(path: Path) -> list[Source]:
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(entries, list) or not entries:
            raise ValueError("expected a list with at least one source")
        sources = [
            Source(str(e["url"]), Tier(e["tier"]), Fuel(e["fuel"]), e["period"]) for e in entries
        ]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SourceListError(f"invalid list of sources in {path.name}: {error}") from error
    return _without_conflicts(sources)
