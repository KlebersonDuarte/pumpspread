import json
from datetime import date
from pathlib import Path

import httpx
import pytest

from pumpspread import cli
from pumpspread import ingest as ingest_module
from pumpspread.warehouse import BuildReport

from .factories import PAGE, client, csv_bytes, rows, serving
from .test_inflation import answer

TODAY = date(2026, 12, 30)
PRODUCTS = {
    "a.csv": {"Produto": "DIESEL"},
    "b.csv": {},
    "c.csv": {"Produto": "GLP", "Unidade de Medida": "R$ / 13 kg"},
}


def anp(request: httpx.Request) -> httpx.Response:
    name = request.url.path.rsplit("/", 1)[-1]
    if name in PRODUCTS:
        return httpx.Response(200, content=csv_bytes(rows(10, **PRODUCTS[name])))
    return httpx.Response(200, content=PAGE.encode())


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ingest_module, "MIN_ROWS", 3)
    monkeypatch.setattr(cli, "new_client", lambda: client(anp))
    monkeypatch.setattr(cli, "today", lambda: TODAY)
    monkeypatch.setattr(cli, "sleep", lambda _: None)


def test_ingest_and_audit(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["ingest", "--data-dir", str(tmp_path)]) == 0
    assert capsys.readouterr().out.count("stored") == 3
    assert cli.main(["ingest", "--data-dir", str(tmp_path)]) == 0
    assert capsys.readouterr().out.count("unchanged") == 3
    assert cli.main(["audit", "--data-dir", str(tmp_path)]) == 0
    assert "3 files" in capsys.readouterr().out


def test_missing_period_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["ingest", "--data-dir", str(tmp_path), "--tier", "month", "--period", "2019-05"]
    assert cli.main(args) == 1
    assert "2019-05" in capsys.readouterr().err


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["ingest", "--tier", "month"],
        ["ingest", "--period", "2026-11"],
        ["ingest", "--tier", "month", "--period", "november"],
    ],
)
def test_wrong_use(args: list[str]) -> None:
    with pytest.raises(SystemExit) as error:
        cli.main(args)
    assert error.value.code == 2


def test_source_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "new_client", lambda: client(lambda _: httpx.Response(503)))
    assert cli.main(["ingest", "--data-dir", str(tmp_path)]) == 1
    captured = capsys.readouterr()
    assert "Traceback" not in captured.err
    assert "503" in captured.err


def test_one_refused_file_fails_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setitem(PRODUCTS, "a.csv", {"Produto": "UNKNOWN"})
    assert cli.main(["ingest", "--data-dir", str(tmp_path)]) == 1
    output = capsys.readouterr().out
    assert output.count("stored") == 2
    assert output.count("refused") == 1


def test_manual_list_does_not_need_the_page(tmp_path: Path) -> None:
    listed = tmp_path / "sources.json"
    listed.write_text(
        json.dumps(
            [
                {
                    "url": "https://www.gov.br/anp/b.csv",
                    "tier": "last_weeks",
                    "fuel": "gasoline_ethanol",
                    "period": None,
                }
            ]
        )
    )
    args = ["ingest", "--data-dir", str(tmp_path / "data"), "--sources", str(listed)]
    assert cli.main(args) == 0


def test_audit_without_data_fails(tmp_path: Path) -> None:
    assert cli.main(["audit", "--data-dir", str(tmp_path)]) == 1


def test_inflation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "new_client", lambda: serving(answer()))
    assert cli.main(["inflation", "--data-dir", str(tmp_path)]) == 0
    assert "2026-11" in capsys.readouterr().out


def test_build_shows_warnings_and_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["build", "--data-dir", str(tmp_path)]) == 1
    assert "no data" in capsys.readouterr().err
    report = BuildReport(1000, 4, None, None, ["older_week_drop: product_code cng"])
    monkeypatch.setattr(cli, "build", lambda *_: report)
    assert cli.main(["build", "--data-dir", str(tmp_path)]) == 0
    captured = capsys.readouterr()
    assert "1,000 prices in 4 cities" in captured.out
    assert "cng" in captured.err
