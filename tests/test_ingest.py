import json
import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import pyarrow.parquet as pq
import pytest

from pumpspread import ingest as module
from pumpspread.audit import audit
from pumpspread.errors import AnotherRun, NotEnoughSpace, StoreDamaged
from pumpspread.ingest import Outcome, ingest
from pumpspread.sources import Fuel, Source, Tier
from pumpspread.store import BronzeStore

from .factories import GASOLINE, HEADER, RESELLER, STREET, client, csv_bytes, row, rows, serving

TODAY = date(2026, 12, 30)
LPG = Source("https://www.gov.br/anp/lpg.csv", Tier.LAST_WEEKS, Fuel.LPG, None)


@pytest.fixture(autouse=True)
def small_files(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "MIN_ROWS", 3)
    monkeypatch.setattr(module, "BATCH_ROWS", 4)


def run(
    root: Path, content: bytes, source: Source = GASOLINE, allow_shrink: bool = False
) -> Outcome:
    with BronzeStore(root) as store:
        return ingest(
            [source],
            store,
            serving(content),
            today=TODAY,
            sleep=lambda _: None,
            allow_shrink=allow_shrink,
        )[0]


def table(root: Path) -> list[dict[str, object]]:
    return [
        line
        for path in sorted((root / "bronze").glob("*.parquet"))
        for line in pq.read_table(path).to_pylist()
    ]


def snapshot(root: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in (root / "bronze").iterdir() if p.is_file()}


def test_stores_typed_rows(tmp_path: Path) -> None:
    outcome = run(tmp_path, csv_bytes(rows(10)))
    assert (outcome.status, outcome.rows, outcome.rejected) == ("stored", 10, 0)
    assert outcome.name == "last_weeks-2026-12-14-gasoline_ethanol"
    stored = table(tmp_path)
    assert len(stored) == 10
    assert stored[0]["price"] == Decimal("6.1900")
    assert stored[0]["collected_on"] == date(2026, 12, 14)
    assert len({line["station_key"] for line in stored}) == 10


def test_nothing_that_identifies_is_stored(tmp_path: Path) -> None:
    run(tmp_path, csv_bytes(rows(10)))
    assert "tmp" not in {p.name for p in tmp_path.iterdir()} or not list(
        (tmp_path / "tmp").iterdir()
    )
    text = json.dumps(table(tmp_path), default=str) + (
        tmp_path / "bronze" / "manifest.json"
    ).read_text(encoding="utf-8")
    for secret in (RESELLER, STREET, "00000-000", "0001-91", "000000000191"):
        assert secret not in text
    assert audit(tmp_path) == []


def test_same_file_twice_changes_nothing(tmp_path: Path) -> None:
    content = csv_bytes(rows(10))
    run(tmp_path, content)
    before = snapshot(tmp_path)
    assert run(tmp_path, content).status == "unchanged"
    assert snapshot(tmp_path) == before


def test_corrected_file_replaces_only_itself(tmp_path: Path) -> None:
    run(tmp_path, csv_bytes(rows(10)))
    older = csv_bytes(rows(10, **{"Data da Coleta": "07/12/2026"}))
    run(tmp_path, older)
    outcome = run(tmp_path, csv_bytes(rows(9, **{"Valor de Venda": "5,99"})))
    assert (outcome.status, outcome.previous_rows) == ("stored", 10)
    assert len(table(tmp_path)) == 19
    assert len(list((tmp_path / "bronze").glob("*.parquet"))) == 2


def test_file_that_shrinks_too_much_is_refused(tmp_path: Path) -> None:
    run(tmp_path, csv_bytes(rows(10)))
    before = snapshot(tmp_path)
    small = csv_bytes(rows(5))
    assert run(tmp_path, small).status == "refused"
    assert snapshot(tmp_path) == before
    assert run(tmp_path, small, allow_shrink=True).status == "stored"


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html>",
        csv_bytes(rows(2)),
        csv_bytes([]),
        csv_bytes(rows(10), [h for h in HEADER if h != "Bandeira"]),
        csv_bytes([*rows(10), row(Produto="QUEROSENE")]),
        csv_bytes([*rows(10), row(Bandeira="FULANO 00000000191")]),
        csv_bytes([*rows(10), row(Municipio="000.000.001-91")]),
    ],
)
def test_bad_file_keeps_the_last_good_data(tmp_path: Path, content: bytes) -> None:
    run(tmp_path, csv_bytes(rows(10)))
    before = snapshot(tmp_path)
    outcome = run(tmp_path, content)
    assert outcome.status == "refused"
    assert "FULANO" not in outcome.detail
    assert "191" not in outcome.detail
    assert snapshot(tmp_path) == before
    assert not list((tmp_path / "tmp").iterdir())


def test_few_rejected_rows_are_counted_by_reason(tmp_path: Path) -> None:
    lines = [*rows(99), *rows(99), *rows(99), row(**{"Valor de Venda": "x"})]
    outcome = run(tmp_path, csv_bytes(lines))
    assert (outcome.status, outcome.rows, outcome.rejected) == ("stored", 297, 1)
    manifest = json.loads((tmp_path / "bronze" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["files"][outcome.name]["rejections"] == {"price": 1}


def test_new_product_name_is_reported_only_when_frequent(tmp_path: Path) -> None:
    frequent = run(tmp_path, csv_bytes([*rows(20), *rows(20, Produto="GASOLINA E35")]))
    assert "GASOLINA E35" in frequent.detail
    rare = run(tmp_path, csv_bytes([*rows(20), *rows(5, Produto="FULANO DE TAL")]))
    assert "FULANO" not in rare.detail
    number = run(tmp_path, csv_bytes([*rows(20), *rows(20, Produto="FULANO 00000000191")]))
    assert "FULANO" not in number.detail


def test_one_unavailable_file_does_not_stop_the_others(tmp_path: Path) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if "lpg" in request.url.path:
            return httpx.Response(503)
        return httpx.Response(200, content=csv_bytes(rows(10)))

    with BronzeStore(tmp_path) as store:
        outcomes = ingest([LPG, GASOLINE], store, client(answer), today=TODAY, sleep=lambda _: None)
    assert [o.status for o in outcomes] == ["unavailable", "stored"]


@pytest.mark.parametrize("today", [date(2020, 1, 1), date(2031, 1, 1)])
def test_wrong_clock_changes_nothing(tmp_path: Path, today: date) -> None:
    with BronzeStore(tmp_path) as store:
        content = csv_bytes(rows(10))
        outcome = ingest([GASOLINE], store, serving(content), today=today, sleep=lambda _: None)[0]
    assert outcome.status == "refused"
    assert table(tmp_path) == []


@pytest.mark.parametrize("failing_call", [1, 2])
def test_interruption_never_leaves_half_a_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing_call: int
) -> None:
    run(tmp_path, csv_bytes(rows(10)))
    manifest = (tmp_path / "bronze" / "manifest.json").read_bytes()
    original, calls = Path.replace, 0

    def interrupted(source: Path, target: Path) -> Path:
        nonlocal calls
        calls += 1
        if calls == failing_call:
            raise KeyboardInterrupt
        return original(source, target)

    monkeypatch.setattr(Path, "replace", interrupted)
    corrected = csv_bytes(rows(9))
    with pytest.raises(KeyboardInterrupt):
        run(tmp_path, corrected)
    monkeypatch.undo()
    monkeypatch.setattr(module, "MIN_ROWS", 3)
    assert (tmp_path / "bronze" / "manifest.json").read_bytes() == manifest
    with BronzeStore(tmp_path):
        assert len(table(tmp_path)) == 10
    assert run(tmp_path, corrected).status == "stored"
    assert len(table(tmp_path)) == 9
    assert audit(tmp_path) == []


@pytest.mark.parametrize("failing_call", [1, 2, 3, 4])
def test_interruption_of_the_first_run_can_be_repeated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing_call: int
) -> None:
    original, calls = Path.replace, 0

    def interrupted(source: Path, target: Path) -> Path:
        nonlocal calls
        calls += 1
        if calls == failing_call:
            raise KeyboardInterrupt
        return original(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", interrupted)
        with pytest.raises(KeyboardInterrupt):
            run(tmp_path, csv_bytes(rows(10)))
    assert run(tmp_path, csv_bytes(rows(10))).status == "stored"
    assert audit(tmp_path) == []


def test_raw_file_left_by_a_killed_run_is_deleted(tmp_path: Path) -> None:
    run(tmp_path, csv_bytes(rows(10)))
    leftover = tmp_path / "tmp" / "raw"
    leftover.write_bytes(csv_bytes(rows(10)))
    with BronzeStore(tmp_path):
        assert not leftover.exists()


def test_old_version_in_use_by_a_reader_does_not_fail_the_run(tmp_path: Path) -> None:
    run(tmp_path, csv_bytes(rows(10)))
    old = next((tmp_path / "bronze").glob("*.parquet"))
    with old.open("rb"):
        assert run(tmp_path, csv_bytes(rows(9))).status == "stored"
    with BronzeStore(tmp_path):
        pass
    assert not old.exists()
    assert audit(tmp_path) == []


def test_file_without_header_never_shows_its_first_row(tmp_path: Path) -> None:
    outcome = run(tmp_path, csv_bytes(rows(10), header=row()))
    assert outcome.status == "refused"
    assert "fulano" not in outcome.detail.lower()


def test_second_run_at_the_same_time_is_refused(tmp_path: Path) -> None:
    with BronzeStore(tmp_path), pytest.raises(AnotherRun), BronzeStore(tmp_path):
        pass


def test_lack_of_space_is_noticed_before_starting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    usage = shutil.disk_usage(tmp_path)
    monkeypatch.setattr(
        "pumpspread.store.shutil.disk_usage", lambda _: usage._replace(free=1024**2)
    )
    with pytest.raises(NotEnoughSpace), BronzeStore(tmp_path):
        pass


@pytest.mark.parametrize(
    "content", ["", "{", "[]", '{"version": 99, "files": {}}', '{"version": 1}']
)
def test_damaged_manifest_deletes_nothing(tmp_path: Path, content: str) -> None:
    run(tmp_path, csv_bytes(rows(10)))
    (tmp_path / "bronze" / "manifest.json").write_text(content)
    with pytest.raises(StoreDamaged), BronzeStore(tmp_path):
        pass
    assert len(table(tmp_path)) == 10


def test_missing_manifest_with_data_deletes_nothing(tmp_path: Path) -> None:
    run(tmp_path, csv_bytes(rows(10)))
    (tmp_path / "bronze" / "manifest.json").unlink()
    with pytest.raises(StoreDamaged), BronzeStore(tmp_path):
        pass
    assert len(table(tmp_path)) == 10


def test_missing_key_stops_the_run(tmp_path: Path) -> None:
    run(tmp_path, csv_bytes(rows(10)))
    (tmp_path / "bronze" / "station.key").unlink()
    with pytest.raises(StoreDamaged, match="key"), BronzeStore(tmp_path):
        pass


def test_missing_parquet_is_downloaded_again(tmp_path: Path) -> None:
    content = csv_bytes(rows(10))
    run(tmp_path, content)
    next((tmp_path / "bronze").glob("*.parquet")).unlink()
    assert run(tmp_path, content).status == "stored"
    assert len(table(tmp_path)) == 10


def test_new_contract_version_processes_the_same_file_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = csv_bytes(rows(10))
    run(tmp_path, content)
    monkeypatch.setattr("pumpspread.store.CONTRACT_VERSION", 999)
    assert run(tmp_path, content).status == "stored"
    assert len(table(tmp_path)) == 10


def test_audit_finds_problems(tmp_path: Path) -> None:
    assert audit(tmp_path) != []
    run(tmp_path, csv_bytes(rows(10)))
    path = next((tmp_path / "bronze").glob("*.parquet"))
    data = pq.read_table(path)
    column = data.schema.get_field_index("brand")
    leaked = data.set_column(column, data.field(column), [["FULANO 00000000191"] * 10])
    pq.write_table(leaked, path)
    problems = audit(tmp_path)
    assert any("identif" in problem for problem in problems)
    assert "FULANO" not in " ".join(problems)
    pq.write_table(data.slice(0, 5), path)
    assert any("rows" in problem for problem in audit(tmp_path))
    pq.write_table(data.append_column("reseller", [["x"] * 10]), path)
    assert any("columns" in problem for problem in audit(tmp_path))
    path.write_bytes(b"broken")
    assert any("read" in problem for problem in audit(tmp_path))


def test_unknown_names_are_shown_only_when_they_are_few() -> None:
    content = module._Content()
    content.unknown_names.update({"GASOLINA E30": 40, "FULANO 00000000191": 40, "raro": 2})
    assert content.describe() == "unknown names: 'GASOLINA E30'"
    content.unknown_names.update({f"REVENDA {number}": 40 for number in range(10)})
    assert content.describe() == ""
