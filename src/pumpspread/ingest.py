from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pyarrow as pa
import pyarrow.parquet as pq

from pumpspread.contract import CONTRACT_VERSION, PriceFile, Rejection, open_price_file
from pumpspread.download import Download, fetch
from pumpspread.errors import RefusedFile, SourceUnavailable
from pumpspread.privacy import StationKey, contains_identifier
from pumpspread.sources import PAGE_URL, Source, discover
from pumpspread.store import SCHEMA, BronzeStore, StoredFile

MIN_ROWS = 500
BATCH_ROWS = 50_000
MAX_REJECTED_SHARE = 0.01
MIN_SHARE_OF_PREVIOUS = 0.6
FREQUENT_NAME_ROWS = 20
MAX_NAME_LENGTH = 40
MAX_UNKNOWN_NAMES = 10


@dataclass(frozen=True)
class Outcome:
    name: str
    status: str
    rows: int = 0
    rejected: int = 0
    previous_rows: int | None = None
    detail: str = ""


@dataclass
class _Content:
    rows: int = 0
    first_day: date = date.max
    last_day: date = date.min
    rejections: Counter[str] = field(default_factory=Counter)
    unknown_names: Counter[str] = field(default_factory=Counter)

    @property
    def rejected(self) -> int:
        return self.rejections.total()

    def describe(self) -> str:
        parts = [f"{reason}: {count}" for reason, count in sorted(self.rejections.items())]
        names = sorted(
            f"{name!a}"
            for name, count in self.unknown_names.items()
            if count >= FREQUENT_NAME_ROWS
            and len(name) <= MAX_NAME_LENGTH
            and not contains_identifier(name)
        )
        if names and len(self.unknown_names) <= MAX_UNKNOWN_NAMES:
            parts.append(f"unknown names: {', '.join(names)}")
        return "; ".join(parts)


def find_sources(
    store: BronzeStore, client: httpx.Client, sleep: Callable[[float], None]
) -> list[Source]:
    page = fetch(client, PAGE_URL, store.incoming, sleep=sleep)
    return discover(page.path.read_text(encoding="utf-8", errors="replace"), PAGE_URL)


def ingest(
    sources: Iterable[Source],
    store: BronzeStore,
    client: httpx.Client,
    *,
    today: date,
    sleep: Callable[[float], None],
    allow_shrink: bool = False,
) -> list[Outcome]:
    outcomes = []
    for source in sources:
        try:
            download = fetch(client, source.url, store.incoming, sleep=sleep)
            outcome = _process(source, download, store, today, allow_shrink)
        except RefusedFile as error:
            outcome = Outcome(source.name, "refused", detail=str(error))
        except SourceUnavailable as error:
            outcome = Outcome(source.name, "unavailable", detail=str(error))
        outcomes.append(outcome)
    return outcomes


def _process(
    source: Source, download: Download, store: BronzeStore, today: date, allow_shrink: bool
) -> Outcome:
    parquet = download.path.with_suffix(".parquet")
    try:
        if processed := store.find_processed(source.name, download.sha256):
            return Outcome(processed[0], "unchanged", processed[1].rows)
        with open_price_file(download.path, size_confirmed=download.size_confirmed) as opened:
            content = _convert(opened, source, download.sha256, store.key, today, parquet)
            new_columns = [name for name in opened.new_columns if not contains_identifier(name)]
        _check(content)
        name = _stored_name(source, content)
        previous = store.file(name)
        if previous and not allow_shrink and content.rows < previous.rows * MIN_SHARE_OF_PREVIOUS:
            raise RefusedFile(
                f"{content.rows} rows, but the current version has {previous.rows}. "
                "Use --allow-shrink if this is expected"
            )
        stored = StoredFile(
            file=f"{name}.v{CONTRACT_VERSION}-{download.sha256[:12]}.parquet",
            source=source.name,
            url=source.url,
            sha256=download.sha256,
            contract=CONTRACT_VERSION,
            downloaded_at=datetime.now(UTC).isoformat(timespec="seconds"),
            rows=content.rows,
            first_day=content.first_day.isoformat(),
            last_day=content.last_day.isoformat(),
            rejections=dict(sorted(content.rejections.items())),
            new_columns=new_columns,
        )
        store.add(name, parquet, stored)
        return Outcome(
            name,
            "stored",
            content.rows,
            content.rejected,
            previous.rows if previous else None,
            content.describe(),
        )
    finally:
        download.path.unlink(missing_ok=True)
        parquet.unlink(missing_ok=True)


def _convert(
    opened: PriceFile, source: Source, sha256: str, key: StationKey, today: date, target: Path
) -> _Content:
    content = _Content()
    batch: list[tuple[object, ...]] = []
    with pq.ParquetWriter(target, SCHEMA, compression="zstd") as writer:
        for item in opened.prices(source.fuel, *source.date_range(today)):
            if isinstance(item, Rejection):
                content.rejections[item.reason] += 1
                if item.unknown_name:
                    content.unknown_names[item.unknown_name] += 1
                continue
            content.rows += 1
            content.first_day = min(content.first_day, item.collected_on)
            content.last_day = max(content.last_day, item.collected_on)
            batch.append(
                (
                    sha256,
                    item.state,
                    item.city_name,
                    key.code(item.cnpj),
                    item.product,
                    item.collected_on,
                    item.price,
                    item.unit,
                    item.brand,
                )
            )
            if len(batch) == BATCH_ROWS:
                _write(writer, batch)
        if batch:
            _write(writer, batch)
    return content


def _write(writer: pq.ParquetWriter, batch: list[tuple[object, ...]]) -> None:
    columns = zip(*batch, strict=True)
    arrays = [pa.array(values, item.type) for values, item in zip(columns, SCHEMA, strict=True)]
    writer.write_table(pa.Table.from_arrays(arrays, schema=SCHEMA))
    batch.clear()


def _check(content: _Content) -> None:
    total = content.rows + content.rejected
    if content.rejected > total * MAX_REJECTED_SHARE:
        raise RefusedFile(f"{content.rejected} of {total} rows are invalid ({content.describe()})")
    if content.rows < MIN_ROWS:
        raise RefusedFile(f"only {content.rows} rows, the minimum is {MIN_ROWS}")


def _stored_name(source: Source, content: _Content) -> str:
    if source.period:
        return source.name
    return f"{source.tier}-{content.last_day}-{source.fuel}"
