import csv
import re
import zipfile
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from functools import lru_cache
from io import TextIOWrapper
from pathlib import Path
from typing import IO

from pumpspread.errors import RefusedFile
from pumpspread.privacy import contains_identifier
from pumpspread.sources import Fuel
from pumpspread.text import collapse, fold

CONTRACT_VERSION = 1
MAX_CSV_BYTES = 2 * 1024**3
MAX_LINE = 20_000
UNKNOWN_ENCODING = "the text is neither UTF-8 nor Windows-1252"

STATE = "estado - sigla"
CITY = "municipio"
CNPJ = "cnpj da revenda"
PRODUCT = "produto"
DATE = "data da coleta"
PRICE = "valor de venda"
UNIT = "unidade de medida"
BRAND = "bandeira"
USED_COLUMNS = (STATE, CITY, CNPJ, PRODUCT, DATE, PRICE, UNIT, BRAND)
DROPPED_COLUMNS = frozenset(
    {
        "regiao - sigla",
        "revenda",
        "nome da rua",
        "numero rua",
        "complemento",
        "bairro",
        "cep",
        "valor de compra",
    }
)

STATES = {
    *("AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA"),
    *("PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO"),
}
LITRE, CUBIC_METRE, CYLINDER = "R$ / litro", "R$ / m³", "R$ / 13 kg"
UNIT_SPELLINGS = {"R$ / m3": CUBIC_METRE}
UNITS = {
    Fuel.GASOLINE_ETHANOL: {"GASOLINA": LITRE, "GASOLINA ADITIVADA": LITRE, "ETANOL": LITRE},
    Fuel.DIESEL_CNG: {
        "DIESEL": LITRE,
        "DIESEL S50": LITRE,
        "DIESEL S10": LITRE,
        "GNV": CUBIC_METRE,
    },
    Fuel.LPG: {"GLP": CYLINDER},
}
UNITS[Fuel.AUTOMOTIVE] = UNITS[Fuel.GASOLINE_ETHANOL] | UNITS[Fuel.DIESEL_CNG]

CNPJ_PUNCTUATION = str.maketrans("", "", "./- ")
CNPJ_FORMAT = re.compile(r"[0-9A-Z]{12}\d{2}", re.ASCII)
DATE_FORMAT = re.compile(r"(\d{2})/(\d{2})/(\d{4})", re.ASCII)
PRICE_FORMAT = re.compile(r"\d{1,4}(,\d{1,4})?", re.ASCII)


@dataclass(frozen=True, slots=True)
class Price:
    state: str
    city_name: str
    cnpj: str = field(repr=False)
    product: str
    collected_on: date
    price: Decimal
    unit: str
    brand: str


@dataclass(frozen=True, slots=True)
class Rejection:
    reason: str
    unknown_name: str | None = field(default=None, repr=False)


class PriceFile:
    def __init__(self, lines: TextIOWrapper) -> None:
        self._lines = lines
        header = [fold(name) for name in _split(self._read_line()) or []]
        for column in USED_COLUMNS:
            if header.count(column) != 1:
                raise RefusedFile(
                    f"expected one column named '{column}', found {header.count(column)}"
                )
        self._width = len(header)
        self._positions = [header.index(column) for column in USED_COLUMNS]
        self.new_columns = tuple(
            name for name in header if name and name not in DROPPED_COLUMNS.union(USED_COLUMNS)
        )

    def prices(self, fuel: Fuel, first: date, last: date) -> Iterator[Price | Rejection]:
        units = UNITS[fuel]
        while line := self._read_line():
            if not line.strip("; \t\r\n"):
                continue
            values = _split(line)
            if values is None or len(values) != self._width:
                yield Rejection("columns")
                continue
            yield _parse([collapse(values[i]) for i in self._positions], units, first, last)

    def _read_line(self) -> str:
        try:
            return self._lines.readline(MAX_LINE)
        except UnicodeDecodeError:
            raise RefusedFile(UNKNOWN_ENCODING) from None
        except (zipfile.BadZipFile, zlib.error, EOFError) as error:
            raise RefusedFile("damaged ZIP") from error


@contextmanager
def open_price_file(path: Path, *, size_confirmed: bool) -> Iterator[PriceFile]:
    with path.open("rb") as file:
        start = file.read(512)
        if not start.strip():
            raise RefusedFile("empty file")
        if start.startswith(b"PK"):
            with _open_zip(path) as member:
                yield _read_text(member)
            return
        if start.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<"):
            raise RefusedFile("received an HTML page instead of data")
        if not size_confirmed:
            file.seek(-1, 2)
            if file.read(1) != b"\n":
                raise RefusedFile("incomplete last line, the download may have been cut")
        file.seek(0)
        yield _read_text(file)


def _read_text(file: IO[bytes]) -> PriceFile:
    encoding = _encoding(file)
    file.seek(0)
    return PriceFile(TextIOWrapper(file, encoding=encoding, newline=None))


def _encoding(file: IO[bytes]) -> str:
    accented_as_utf8 = other = False
    while line := file.readline(MAX_LINE):
        if b"\0" in line:
            raise RefusedFile(UNKNOWN_ENCODING)
        if line.isascii():
            continue
        try:
            line.decode("utf-8")
            accented_as_utf8 = True
        except UnicodeDecodeError:
            other = True
    if other and accented_as_utf8:
        raise RefusedFile(UNKNOWN_ENCODING)
    return "cp1252" if other else "utf-8-sig"


@contextmanager
def _open_zip(path: Path) -> Iterator[IO[bytes]]:
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as error:
        raise RefusedFile("damaged ZIP") from error
    with archive:
        members = [m for m in archive.infolist() if m.filename.lower().endswith(".csv")]
        if len(members) != 1:
            raise RefusedFile(f"expected one CSV in the ZIP, found {len(members)}")
        if members[0].file_size > MAX_CSV_BYTES:
            raise RefusedFile("the ZIP expands beyond the limit")
        try:
            with archive.open(members[0]) as content:
                while content.read(1024**2):
                    pass
            member = archive.open(members[0])
        except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError) as error:
            raise RefusedFile("damaged ZIP") from error
        with member:
            yield member


def _split(line: str) -> list[str] | None:
    if '"' not in line:
        return line.rstrip("\n").split(";")
    try:
        return next(csv.reader([line], delimiter=";", strict=True), None)
    except csv.Error:
        return None


def _parse(values: list[str], units: dict[str, str], first: date, last: date) -> Price | Rejection:
    state, city, cnpj, product, day, price, unit, brand = values
    if state not in STATES:
        return Rejection("state")
    if not city:
        return Rejection("city")
    station = cnpj.translate(CNPJ_PUNCTUATION).upper()
    if not CNPJ_FORMAT.fullmatch(station):
        return Rejection("station")
    if product not in units:
        return Rejection("product", product)
    unit = UNIT_SPELLINGS.get(unit, unit)
    if unit != units[product]:
        return Rejection("unit", unit)
    collected_on = _date(day)
    if collected_on is None:
        return Rejection("date")
    if not first <= collected_on <= last:
        return Rejection("period")
    amount = _price(price)
    if amount is None:
        return Rejection("price")
    if _is_identifier(city) or _is_identifier(brand):
        raise RefusedFile("a kept column contains something that looks like a CPF or CNPJ")
    return Price(state, city, station, product, collected_on, amount, unit, brand)


@lru_cache(maxsize=10_000)
def _is_identifier(text: str) -> bool:
    return contains_identifier(text)


@lru_cache(maxsize=10_000)
def _date(text: str) -> date | None:
    match = DATE_FORMAT.fullmatch(text)
    if not match:
        return None
    day, month, year = (int(part) for part in match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None


@lru_cache(maxsize=10_000)
def _price(text: str) -> Decimal | None:
    if not PRICE_FORMAT.fullmatch(text):
        return None
    return Decimal(text.replace(",", ".")) or None
