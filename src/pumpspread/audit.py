from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from pumpspread.errors import StoreDamaged
from pumpspread.privacy import contains_identifier
from pumpspread.store import SCHEMA, bronze_folder, exclusive, read_manifest


def audit(root: Path) -> list[str]:
    if not root.is_dir():
        return [f"no data in {root}"]
    with exclusive(root):
        return find_problems(root)


def find_problems(root: Path) -> list[str]:
    folder = bronze_folder(root)
    if not folder.is_dir():
        return [f"no data in {root}"]
    try:
        files = read_manifest(folder)
    except StoreDamaged as error:
        return [str(error)]
    if not files:
        return [f"no data in {root}"]
    listed = {stored.file: stored.rows for stored in files.values()}
    extra = sorted({path.name for path in folder.glob("*.parquet")} - listed.keys())
    problems = [f"{name}: not listed in the manifest" for name in extra]
    for name, rows in listed.items():
        problems += [f"{name}: {problem}" for problem in _problems(folder / name, rows)]
    return problems


def _problems(path: Path, expected_rows: int) -> list[str]:
    try:
        table = pq.read_table(path)
    except (OSError, pa.ArrowException):
        return ["cannot be read"]
    if not table.schema.equals(SCHEMA):
        return ["columns differ from the contract"]
    problems = []
    if table.num_rows != expected_rows:
        problems.append(f"has {table.num_rows} rows, expected {expected_rows}")
    for column in ("state", "city_name", "product", "unit", "brand"):
        if any(contains_identifier(value) for value in pc.unique(table[column]).to_pylist()):
            problems.append(f"possible identification in {column}")
    return problems
