import argparse
import json
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from time import sleep

from pumpspread.audit import audit
from pumpspread.download import new_client
from pumpspread.errors import CloudRefused, PumpSpreadError
from pumpspread.inflation import update_inflation
from pumpspread.ingest import Outcome, find_sources, ingest
from pumpspread.site import write_site_data
from pumpspread.sources import (
    Source,
    Tier,
    all_half_years,
    load_sources,
    select,
    valid_period,
)
from pumpspread.store import BronzeStore, bronze_folder, read_manifest
from pumpspread.update import update
from pumpspread.warehouse import build, warehouse_path


def today() -> date:
    return date.today()


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    options = parser.parse_args(argv)
    if options.command == "ingest":
        _check_periods(parser, options)
    if options.command == "update":
        for period in options.half_year:
            if not valid_period(Tier.HALF_YEAR, period):
                parser.error(f"invalid half-year: {period}")
    try:
        return COMMANDS[options.command](options)
    except (PumpSpreadError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
    except KeyboardInterrupt:
        print("interrupted, the data already saved is intact", file=sys.stderr)
    return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pumpspread")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest_command = commands.add_parser("ingest", help="download, validate and store ANP files")
    commands.add_parser("audit", help="look for personal data and damaged files")
    commands.add_parser("half-years", help="list every half-year of the ANP page as JSON")
    commands.add_parser("inflation", help="download the IPCA index from IBGE")
    commands.add_parser("build", help="calculate the results and test them")
    update_command = commands.add_parser("update", help="refresh the published data")
    last_result = update_command.add_mutually_exclusive_group(required=True)
    last_result.add_argument("--history", type=Path, help="folder with the last published files")
    last_result.add_argument("--first", action="store_true", help="nothing was published yet")
    last_result.add_argument(
        "--stored", action="store_true", help="calculate from the half-years already downloaded"
    )
    update_command.add_argument("--output", type=Path, required=True, help="new folder")
    update_command.add_argument(
        "--half-year", action="append", default=[], help="2026-H1, can be repeated"
    )
    site_command = commands.add_parser("site", help="write the small files that the site reads")
    site_command.add_argument(
        "--history", type=Path, required=True, help="folder with the last published files"
    )
    site_command.add_argument("--output", type=Path, required=True, help="new folder")
    cloud_command = commands.add_parser("cloud", help="repeat the build in BigQuery and compare")
    cloud_command.add_argument("--project", required=True, help="ID of the Google Cloud project")
    for command in commands.choices.values():
        command.add_argument("--data-dir", type=Path, default=Path("data"))
    ingest_command.add_argument("--tier", type=Tier, choices=list(Tier), default=Tier.LAST_WEEKS)
    ingest_command.add_argument(
        "--period", action="append", default=[], help="2026-11 or 2026-H1, can be repeated"
    )
    ingest_command.add_argument(
        "--sources", type=Path, help="JSON list to use instead of the ANP page"
    )
    ingest_command.add_argument(
        "--allow-shrink", action="store_true", help="accept a new version with far fewer rows"
    )
    return parser


def _check_periods(parser: argparse.ArgumentParser, options: argparse.Namespace) -> None:
    if options.sources:
        if options.period or options.tier is not Tier.LAST_WEEKS:
            parser.error("--sources cannot be combined with --tier or --period")
        return
    if options.tier is Tier.LAST_WEEKS:
        if options.period:
            parser.error("--period needs --tier month or --tier half_year")
        return
    if not options.period:
        parser.error(f"--tier {options.tier} needs at least one --period")
    for period in options.period:
        if not valid_period(options.tier, period):
            parser.error(f"invalid period for {options.tier}: {period}")


def _ingest(options: argparse.Namespace) -> int:
    with BronzeStore(options.data_dir) as store, new_client() as client:
        if options.sources:
            sources = load_sources(options.sources)
        else:
            sources = select(find_sources(store, client, sleep), options.tier, options.period)
        outcomes = ingest(
            _newest_first(sources),
            store,
            client,
            today=today(),
            sleep=sleep,
            allow_shrink=options.allow_shrink,
        )
    for outcome in outcomes:
        print(_describe(outcome))
    return 0 if all(o.status in ("stored", "unchanged") for o in outcomes) else 1


def _newest_first(sources: list[Source]) -> list[Source]:
    return sorted(sources, key=lambda s: (s.period or "", s.fuel), reverse=True)


def _describe(outcome: Outcome) -> str:
    line = f"{outcome.status:<12}{outcome.name:<44}{outcome.rows:>9,} rows"
    if outcome.previous_rows is not None:
        line += f" (before: {outcome.previous_rows:,})"
    if outcome.rejected:
        line += f", {outcome.rejected:,} rejected"
    return f"{line}  {outcome.detail}".rstrip()


def _half_years(options: argparse.Namespace) -> int:
    with BronzeStore(options.data_dir) as store, new_client() as client:
        print(json.dumps(all_half_years(find_sources(store, client, sleep))))
    return 0


def _inflation(options: argparse.Namespace) -> int:
    with new_client() as client:
        month = update_inflation(options.data_dir, client, today=today(), sleep=sleep)
    print(f"inflation up to {month:%Y-%m}")
    return 0


def _build(options: argparse.Namespace) -> int:
    report = build(options.data_dir, today())
    for warning in report.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    inflation = report.last_inflation_month
    print(f"{report.prices:,} prices in {report.cities} cities")
    print(f"last complete week starts on {report.last_complete_week or 'none'}")
    print(f"inflation up to {f'{inflation:%Y-%m}' if inflation else 'none, run: inflation'}")
    print(f"saved in {warehouse_path(options.data_dir)}")
    return 0


def _update(options: argparse.Namespace) -> int:
    with new_client() as client:
        report = update(
            options.data_dir,
            options.history,
            options.output / "files",
            client,
            half_years=options.half_year,
            today=today(),
            sleep=sleep,
            use_stored=options.stored,
        )
    for outcome in report.outcomes:
        print(_describe(outcome))
    for problem in report.attention:
        print(f"attention: {problem}", file=sys.stderr)
    if report.attention:
        options.output.mkdir(parents=True, exist_ok=True)
        text = "\n".join(report.attention) + "\n"
        (options.output / "attention.txt").write_text(text, encoding="utf-8")
    print(f"survey up to {report.last_survey_day}")
    print(f"new data in {options.output}" if report.changed else "nothing changed")
    return 0


def _site(options: argparse.Namespace) -> int:
    report = write_site_data(options.history, options.output)
    print(f"{report.cities} cities, {report.current} in the survey up to {report.newest_week}")
    return 0


def _cloud(options: argparse.Namespace) -> int:
    try:
        from pumpspread.cloud import MEBIBYTE, build_in_cloud
    except ImportError as error:
        raise CloudRefused("BigQuery is optional. Run: uv sync --extra bigquery") from error

    report = build_in_cloud(options.data_dir, options.project, today())
    for warning in report.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    print(f"built in {options.project} with prices since {report.since}")
    for table, rows in report.compared.items():
        print(f"{table:<22} {rows:>8,} rows equal to DuckDB")
    stored, total = report.stored_bytes / MEBIBYTE, report.total_bytes / MEBIBYTE
    print(f"stored {stored:,.0f} MiB now, {total:,.0f} MiB of 10,240 MiB since the beginning")
    return 0


def _audit(options: argparse.Namespace) -> int:
    root = options.data_dir
    problems = audit(root)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    files = read_manifest(bronze_folder(root)).values()
    print(f"{len(files)} files, {sum(f.rows for f in files):,} rows, no problem found")
    return 0


COMMANDS = {
    "ingest": _ingest,
    "audit": _audit,
    "half-years": _half_years,
    "inflation": _inflation,
    "build": _build,
    "update": _update,
    "site": _site,
    "cloud": _cloud,
}
