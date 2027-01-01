import pytest

from pumpspread.privacy import StationKey, contains_identifier


def test_same_station_same_code_only_with_the_same_key() -> None:
    first, second = StationKey(b"a" * 32), StationKey(b"b" * 32)
    assert first.code("00000000000191") == first.code("00000000000191")
    assert first.code("00000000000191") != first.code("00000000000272")
    assert first.code("00000000000191") != second.code("00000000000191")
    assert -(2**63) <= first.code("00000000000191") < 2**63


def test_key_is_not_shown() -> None:
    assert "aaaa" not in repr(StationKey(b"a" * 32))


@pytest.mark.parametrize(
    "text",
    [
        "FULANO 00000000191",
        "000.000.001-91",
        "000000001-91",
        "00.000.000/0001-91",
        "12.ABC.345/01DE-35",
        "12ABC34501DE35",
        "12ABC34501DE-35",
        "12ABC345 01DE-35",
        "12.ABC.345.01DE-35",
        "CNPJ12ABC34501DE35",
        "CNPJ: 12ABC34501DE35",
        "marca ABCDEFGHIJ1291",
        "x 00000000000191 y",
    ],
)
def test_detects_identifiers(text: str) -> None:
    assert contains_identifier(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "BRANCA",
        "VIBRA",
        "R$ / 13 kg",
        "SAO JOAO D'OESTE",
        "5G 2026",
        "SAO JOAO DEL REI 26",
        "DISTRIBUIDORA 26",
        "PETROBRAS DISTRIBUIDORA2026",
    ],
)
def test_ignores_normal_text(text: str) -> None:
    assert not contains_identifier(text)
