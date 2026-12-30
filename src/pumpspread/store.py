import json
import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass
from pathlib import Path
from types import TracebackType
from typing import Self

import pyarrow as pa
from filelock import FileLock, Timeout

from pumpspread.contract import CONTRACT_VERSION
from pumpspread.errors import AnotherRun, NotEnoughSpace, StoreDamaged
from pumpspread.privacy import StationKey

MANIFEST_VERSION = 1
MIN_FREE_BYTES = 1024**3
SCHEMA = pa.schema(
    [
        pa.field("source_sha256", pa.string(), nullable=False),
        pa.field("state", pa.string(), nullable=False),
        pa.field("city_name", pa.string(), nullable=False),
        pa.field("station_key", pa.int64(), nullable=False),
        pa.field("product", pa.string(), nullable=False),
        pa.field("collected_on", pa.date32(), nullable=False),
        pa.field("price", pa.decimal128(9, 4), nullable=False),
        pa.field("unit", pa.string(), nullable=False),
        pa.field("brand", pa.string(), nullable=False),
    ]
)


@dataclass(frozen=True)
class StoredFile:
    file: str
    source: str
    url: str
    sha256: str
    contract: int
    downloaded_at: str
    rows: int
    first_day: str
    last_day: str
    rejections: dict[str, int]
    new_columns: list[str]


def bronze_folder(root: Path) -> Path:
    return root / "bronze"


def read_manifest(folder: Path) -> dict[str, StoredFile]:
    try:
        content = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        if content["version"] != MANIFEST_VERSION:
            raise ValueError("unknown version")
        return {name: StoredFile(**entry) for name, entry in content["files"].items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise StoreDamaged(
            f"cannot read {folder / 'manifest.json'}. Nothing was deleted. "
            "Restore the file, or delete the whole bronze folder to download everything again"
        ) from error


@contextmanager
def exclusive(root: Path) -> Iterator[None]:
    root.mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(root / ".lock", timeout=0):
            yield
    except Timeout as error:
        raise AnotherRun(f"another run is using {root}") from error


class BronzeStore:
    def __init__(self, root: Path) -> None:
        self.incoming = root / "tmp"
        self._root = root
        self._folder = bronze_folder(root)
        self._exclusive = exclusive(root)
        self._files: dict[str, StoredFile] = {}
        self._key: StationKey | None = None

    def __enter__(self) -> Self:
        self._exclusive.__enter__()
        try:
            self._open()
        except BaseException:
            self._exclusive.__exit__(None, None, None)
            raise
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        try:
            self._delete_leftovers()
        finally:
            self._exclusive.__exit__(None, None, None)

    @property
    def key(self) -> StationKey:
        if self._key is None:
            raise RuntimeError("the store is not open")
        return self._key

    def file(self, name: str) -> StoredFile | None:
        return self._files.get(name)

    def find_processed(self, source: str, sha256: str) -> tuple[str, StoredFile] | None:
        for name, stored in self._files.items():
            if (
                (stored.source, stored.sha256) == (source, sha256)
                and stored.contract == CONTRACT_VERSION
                and (self._folder / stored.file).is_file()
            ):
                return name, stored
        return None

    def add(self, name: str, parquet: Path, stored: StoredFile) -> None:
        parquet.replace(self._folder / stored.file)
        self._write_manifest(self._files | {name: stored})
        self._delete_leftovers()

    def _open(self) -> None:
        self._folder.mkdir(exist_ok=True)
        self.incoming.mkdir(exist_ok=True)
        if shutil.disk_usage(self._root).free < MIN_FREE_BYTES:
            raise NotEnoughSpace(f"less than {MIN_FREE_BYTES // 1024**2} MB free for {self._root}")
        has_manifest = (self._folder / "manifest.json").exists()
        if has_manifest or any(self._folder.glob("*.parquet")):
            self._files = read_manifest(self._folder)
        self._key = self._load_key()
        if not has_manifest:
            self._write_manifest({})
        self._delete_leftovers()

    def _load_key(self) -> StationKey:
        path = self._folder / "station.key"
        if not path.exists() and not self._files:
            self._write(path, StationKey.random().secret)
        try:
            return StationKey(path.read_bytes())
        except (OSError, ValueError) as error:
            raise StoreDamaged(
                f"the station key {path} is missing or invalid, and new data would not match the "
                "stored data. Restore it, or delete the whole bronze folder to start again"
            ) from error

    def _write_manifest(self, files: dict[str, StoredFile]) -> None:
        content = {
            "version": MANIFEST_VERSION,
            "files": {name: asdict(files[name]) for name in sorted(files)},
        }
        text = json.dumps(content, indent=2, ensure_ascii=False) + "\n"
        self._write(self._folder / "manifest.json", text.encode())
        self._files = files

    def _write(self, path: Path, content: bytes) -> None:
        partial = self.incoming / path.name
        with partial.open("wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        partial.replace(path)

    def _delete_leftovers(self) -> None:
        current = {stored.file for stored in self._files.values()}
        old = [path for path in self._folder.glob("*.parquet") if path.name not in current]
        for path in [*old, *self.incoming.iterdir()]:
            with suppress(PermissionError):
                path.unlink()
