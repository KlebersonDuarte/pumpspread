from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from pumpspread.contract import Price, Rejection, open_price_file
from pumpspread.errors import RefusedFile
from pumpspread.sources import Fuel

from .factories import HEADER, csv_bytes, row, write, zip_bytes

FIRST, LAST = date(2026, 12, 1), date(2026, 12, 30)


def read(
    path: Path, fuel: Fuel = Fuel.GASOLINE_ETHANOL, confirmed: bool = True
) -> list[Price | Rejection]:
    with open_price_file(path, size_confirmed=confirmed) as opened:
        return list(opened.prices(fuel, FIRST, LAST))


def read_bytes(tmp_path: Path, content: bytes, confirmed: bool = True) -> list[Price | Rejection]:
    return read(write(tmp_path / "file", content), confirmed=confirmed)


def test_reads_a_price(tmp_path: Path) -> None:
    assert read_bytes(tmp_path, csv_bytes([row(Municipio="  SAO  PAULO ")])) == [
        Price(
            state="PR",
            city_name="SAO PAULO",
            cnpj="00000000000191",
            product="GASOLINA",
            collected_on=date(2026, 12, 14),
            price=Decimal("6.19"),
            unit="R$ / litro",
            brand="BRANCA",
        )
    ]


def test_price_never_shows_the_reseller_in_text(tmp_path: Path) -> None:
    assert "00000000000191" not in repr(read_bytes(tmp_path, csv_bytes([row()])))


def test_accepts_alphanumeric_cnpj(tmp_path: Path) -> None:
    price = read_bytes(tmp_path, csv_bytes([row(**{"CNPJ da Revenda": "12.abc.345/01de-35"})]))[0]
    assert isinstance(price, Price)
    assert price.cnpj == "12ABC34501DE35"


def test_reads_zip_whatever_its_name(tmp_path: Path) -> None:
    assert len(read_bytes(tmp_path, zip_bytes(Preços_csv=csv_bytes([row(), row()])))) == 2


def test_columns_are_found_by_name(tmp_path: Path) -> None:
    header = [*reversed(HEADER), "Nova Coluna"]
    path = write(tmp_path / "file", csv_bytes([[*reversed(row()), "x"]], header))
    with open_price_file(path, size_confirmed=True) as opened:
        assert opened.new_columns == ("nova coluna",)
        assert isinstance(next(iter(opened.prices(Fuel.GASOLINE_ETHANOL, FIRST, LAST))), Price)


def windows_1252(rows: list[list[str]]) -> bytes:
    return csv_bytes(rows).decode("utf-8-sig").encode("cp1252")


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"Estado - Sigla": "XX"}, "state"),
        ({"Municipio": " "}, "city"),
        ({"CNPJ da Revenda": "123"}, "station"),
        ({"Produto": "QUEROSENE"}, "product"),
        ({"Produto": "GLP", "Unidade de Medida": "R$ / 13 kg"}, "product"),
        ({"Unidade de Medida": "R$ / m³"}, "unit"),
        ({"Data da Coleta": "2026-12-14"}, "date"),
        ({"Data da Coleta": "31/02/2026"}, "date"),
        ({"Data da Coleta": "30/11/2026"}, "period"),
        ({"Data da Coleta": "31/12/2026"}, "period"),
        ({"Valor de Venda": ""}, "price"),
        ({"Valor de Venda": "0,00"}, "price"),
        ({"Valor de Venda": "-6,19"}, "price"),
        ({"Valor de Venda": "6.19"}, "price"),
        ({"Valor de Venda": "1e3"}, "price"),
        ({"Valor de Venda": "٦,19"}, "price"),
        ({"Revenda": "NOME; COM SEPARADOR"}, "columns"),
    ],
)
def test_rejects_rows_without_showing_them(
    tmp_path: Path, changes: dict[str, str], reason: str
) -> None:
    result = read_bytes(tmp_path, csv_bytes([row(), row(**changes), row()]))
    assert [r.reason for r in result if isinstance(r, Rejection)] == [reason]
    assert len(result) == 3


def test_both_spellings_of_cubic_metre_are_stored_as_one(tmp_path: Path) -> None:
    gas = [row(Produto="GNV", **{"Unidade de Medida": unit}) for unit in ("R$ / m³", "R$ / m3")]
    result = read(write(tmp_path / "file", csv_bytes(gas)), Fuel.DIESEL_CNG)
    assert [r.unit for r in result if isinstance(r, Price)] == ["R$ / m³", "R$ / m³"]


def test_reads_a_file_entirely_in_windows_1252(tmp_path: Path) -> None:
    gas = {"Produto": "GNV", "Unidade de Medida": "R$ / m³", "Bandeira": "PETRÓLEO"}
    path = write(tmp_path / "file", windows_1252([row(Municipio="SÃO PAULO", **gas)]))
    prices = [r for r in read(path, Fuel.DIESEL_CNG) if isinstance(r, Price)]
    assert [(p.city_name, p.unit, p.brand) for p in prices] == [
        ("SÃO PAULO", "R$ / m³", "PETRÓLEO")
    ]


def test_empty_spreadsheet_rows_are_ignored(tmp_path: Path) -> None:
    blank = [""] * len(HEADER)
    result = read_bytes(tmp_path, csv_bytes([row(), blank, [" "] * len(HEADER), [""], row()]))
    assert [type(r) for r in result] == [Price, Price]


def test_open_quote_does_not_hide_rows(tmp_path: Path) -> None:
    lines = [row(), row(Revenda='"ABERTA'), row(), row(Revenda='"FECHA"'), row()]
    result = read_bytes(tmp_path, csv_bytes(lines))
    accepted = [r for r in result if isinstance(r, Price)]
    rejected = sum(isinstance(r, Rejection) for r in result)
    assert len(accepted) + rejected == 5
    assert rejected >= 1


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "empty"),
        (b"<!DOCTYPE html><html></html>", "HTML"),
        (b"\n  <html>", "HTML"),
        (csv_bytes([row()]).decode("utf-8-sig").encode("utf-16"), "UTF-8"),
        (windows_1252([row(Municipio="SÃO PAULO")]) + "SÃO PAULO".encode(), "UTF-8"),
        (csv_bytes([row(), row(Municipio="SÃO PAULO")]).replace(b"\xc3\x83", b"\xc3"), "UTF-8"),
        (windows_1252([row(Municipio="SÃO PAULO")]).replace(b"\xc3", b"\x81"), "UTF-8"),
        (csv_bytes([row()], [h for h in HEADER if h != "Produto"]), "produto"),
        (csv_bytes([row()], ["Fuel" if h == "Produto" else h for h in HEADER]), "produto"),
        (csv_bytes([row()], [*HEADER, "Produto"]), "produto"),
        (b"PK\x03\x04 broken", "ZIP"),
        (zip_bytes(a_csv=csv_bytes([row()]), b_csv=csv_bytes([row()])), "ZIP"),
        (zip_bytes(readme=b"x"), "ZIP"),
        (zip_bytes(a_csv=csv_bytes([row()] * 500))[:-30], "ZIP"),
    ],
)
def test_refuses_files(tmp_path: Path, content: bytes, message: str) -> None:
    with pytest.raises(RefusedFile, match=message):
        read_bytes(tmp_path, content)


def test_refuses_cut_file_when_size_is_unknown(tmp_path: Path) -> None:
    cut = csv_bytes([row(), row()])[:-4]
    with pytest.raises(RefusedFile, match="incomplete"):
        read_bytes(tmp_path, cut, confirmed=False)
    assert len(read_bytes(tmp_path, cut, confirmed=True)) == 2


def test_refuses_damaged_zip_content(tmp_path: Path) -> None:
    content = bytearray(zip_bytes(a_csv=csv_bytes([row(Bandeira=str(n)) for n in range(500)])))
    content[300] ^= 0xFF
    with pytest.raises(RefusedFile, match="ZIP"):
        read_bytes(tmp_path, bytes(content))


def test_refuses_zip_bomb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pumpspread.contract.MAX_CSV_BYTES", 1000)
    with pytest.raises(RefusedFile, match="ZIP"):
        read_bytes(tmp_path, zip_bytes(a_csv=csv_bytes([row()] * 100)))
