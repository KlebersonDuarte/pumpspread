import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import pyarrow.parquet as pq
import pytest

from pumpspread.errors import RefusedFile, SourceUnavailable
from pumpspread.inflation import inflation_path, parse_inflation, update_inflation

from .factories import client, serving

TODAY = date(2026, 12, 30)


def answer(changes: dict[str, str] | None = None, months: int = 275) -> bytes:
    values = {
        f"{2004 + n // 12}{n % 12 + 1:02}": f"{2000 + n}.5000000000000" for n in range(months)
    }
    values = {"200312": "0.0000000076183"} | values | (changes or {})
    return json.dumps([{"resultados": [{"series": [{"serie": values}]}]}]).encode()


def test_reads_months_since_2004() -> None:
    index = parse_inflation(answer(), TODAY)
    assert len(index) == 275
    assert index[date(2004, 1, 1)] == Decimal("2000.5000")
    assert max(index) == date(2026, 11, 1)


def test_month_not_published_yet_is_absent() -> None:
    assert max(parse_inflation(answer({"202612": "..."}), TODAY)) == date(2026, 11, 1)


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html>",
        b"[]",
        b"{}",
        b"\xff\xfe",
        answer(months=10),
        answer({"201005": "..."}),
        answer({"201005": "0"}),
        answer({"201005": "-5"}),
        answer({"201005": "NaN"}),
        answer({"201005": "9999"}),
        answer({"202612": "2275.5", "202701": "2276.5"}),
        answer({"2026": "2275.5"}),
    ],
)
def test_refuses_strange_answers(content: bytes) -> None:
    with pytest.raises(RefusedFile):
        parse_inflation(content, TODAY)


def update(root: Path, content: bytes) -> date:
    return update_inflation(root, serving(content), today=TODAY, sleep=lambda _: None)


def test_stores_and_keeps_the_last_good_version(tmp_path: Path) -> None:
    assert update(tmp_path, answer()) == date(2026, 11, 1)
    before = inflation_path(tmp_path).read_bytes()
    assert pq.read_table(inflation_path(tmp_path)).num_rows == 275
    for bad in (b"<html>", answer(months=274)):
        with pytest.raises(RefusedFile):
            update(tmp_path, bad)
    offline = client(lambda _: httpx.Response(503))
    with pytest.raises(SourceUnavailable):
        update_inflation(tmp_path, offline, today=TODAY, sleep=lambda _: None)
    assert inflation_path(tmp_path).read_bytes() == before
    assert not list((tmp_path / "tmp").iterdir())
