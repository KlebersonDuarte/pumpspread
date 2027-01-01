import json
import os
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path

from pumpspread.errors import BuildFailed

TRANSFORM_FOLDER = Path(__file__).parents[2] / "transform"
EXPLAINED_TESTS = {
    "known_city",
    "newest_week_drop",
    "older_week_drop",
    "late_product",
    "recalculated_week_drop",
    "recent_data",
}
MAX_UNKNOWN_CITIES = 5
FAILURES = ("error", "fail", "runtime error")

type Examples = Callable[[str], list[Mapping[str, object]]]


def run_dbt(
    target: str,
    output: Path,
    settings: Mapping[str, str],
    examples: Examples,
    today: date,
    skipped_tests: Sequence[str] = (),
) -> list[str]:
    results = output / "run_results.json"
    results.unlink(missing_ok=True)
    finished = subprocess.run(  # noqa: S603
        dbt_command(
            "build",
            target,
            output,
            *("--exclude-resource-type", "unit_test"),
            *(option for name in skipped_tests for option in ("--exclude", name)),
        ),
        env=os.environ | settings | {"PUMPSPREAD_TODAY": today.isoformat(), "PYTHONUTF8": "1"},
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if finished.returncode != 0:
        messages = _messages(results, FAILURES, examples)
        raise BuildFailed("\n".join(messages) or finished.stdout[-2000:] or finished.stderr[-2000:])
    return _messages(results, ("warn",), examples)


def dbt_command(action: str, target: str, output: Path, *options: str) -> list[str]:
    return [
        *(sys.executable, "-m", "dbt.cli.main", action, "--target", target, *options),
        *("--project-dir", str(TRANSFORM_FOLDER), "--profiles-dir", str(TRANSFORM_FOLDER)),
        *("--target-path", str(output), "--log-path", str(output)),
    ]


def _messages(results: Path, statuses: tuple[str, ...], examples: Examples) -> list[str]:
    if not results.exists():
        return []
    messages = []
    for result in json.loads(results.read_text(encoding="utf-8"))["results"]:
        if result["status"] in statuses:
            name = result["unique_id"].split(".")[2]
            if name == "known_city" and (result["failures"] or 0) > MAX_UNKNOWN_CITIES:
                messages.append(
                    f"{name}: {result['failures']} unknown cities. The columns of a file may be "
                    "exchanged, so the names are not shown"
                )
                continue
            explained = name in EXPLAINED_TESTS and result["failures"]
            detail = _describe(examples(result["compiled_code"])) if explained else ""
            messages.append(f"{name}: {detail or result['message']}")
    return messages


def _describe(rows: list[Mapping[str, object]]) -> str:
    return "; ".join(", ".join(f"{name} {value}" for name, value in row.items()) for row in rows)
