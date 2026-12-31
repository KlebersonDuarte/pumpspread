import json
from collections.abc import Callable
from datetime import date
from decimal import Decimal, InvalidOperation
from itertools import pairwise
from pathlib import Path

import httpx
import pyarrow as pa
import pyarrow.parquet as pq

from pumpspread.download import fetch
from pumpspread.errors import RefusedFile
from pumpspread.store import exclusive

INFLATION_URL = (
    "https://servicodados.ibge.gov.br/api/v3/agregados/1737/periodos/all"
    "/variaveis/2266?localidades=N1%5Ball%5D"
)
FIRST_MONTH = date(2004, 1, 1)
MIN_MONTHS = 240
MONTHLY_CHANGE = (Decimal("0.95"), Decimal("1.10"))
SCHEMA = pa.schema(
    [
        pa.field("month", pa.date32(), nullable=False),
        pa.field("index_number", pa.decimal128(12, 4), nullable=False),
    ]
)


def inflation_path(root: Path) -> Path:
    return root / "reference" / "inflation.parquet"


def update_inflation(
    root: Path, client: httpx.Client, *, today: date, sleep: Callable[[float], None]
) -> date:
    target = inflation_path(root)
    with exclusive(root):
        incoming = root / "tmp"
        incoming.mkdir(exist_ok=True)
        target.parent.mkdir(exist_ok=True)
        answer = fetch(client, INFLATION_URL, incoming, sleep=sleep).path
        partial = answer.with_suffix(".parquet")
        try:
            index = parse_inflation(answer.read_bytes(), today)
            if target.exists() and pq.read_metadata(target).num_rows > len(index):
                raise RefusedFile("the new inflation series has fewer months than the current one")
            pq.write_table(pa.table([list(index), list(index.values())], schema=SCHEMA), partial)
            partial.replace(target)
        finally:
            answer.unlink(missing_ok=True)
            partial.unlink(missing_ok=True)
    return max(index)


def parse_inflation(content: bytes, today: date) -> dict[date, Decimal]:
    try:
        series = json.loads(content)[0]["resultados"][0]["series"][0]["serie"]
        index = {
            date(int(month[:4]), int(month[4:]), 1): Decimal(value).quantize(Decimal("0.0001"))
            for month, value in sorted(series.items())
            if month >= f"{FIRST_MONTH:%Y%m}" and value[:1].isdigit()
        }
    except (ValueError, LookupError, TypeError, AttributeError, InvalidOperation) as error:
        raise RefusedFile("the inflation answer has an unexpected format") from error
    if len(index) < MIN_MONTHS or min(index) != FIRST_MONTH or max(index) > today:
        raise RefusedFile("the inflation series has an unexpected period")
    lowest, highest = MONTHLY_CHANGE
    for (month, value), (next_month, next_value) in pairwise(index.items()):
        if (next_month.year - month.year) * 12 + next_month.month - month.month != 1:
            raise RefusedFile(f"the inflation series has a gap after {month:%Y-%m}")
        if not value or not lowest <= next_value / value <= highest:
            raise RefusedFile(f"implausible inflation in {next_month:%Y-%m}")
    return index
