import argparse
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from time import sleep

from pumpspread.audit import audit
from pumpspread.download import fetch, new_client
from pumpspread.errors import PumpSpreadError
from pumpspread.ingest import Outcome, ingest
from pumpspread.sources import PAGE_URL, Source, Tier, discover, load_sources, select, valid_period
from pumpspread.store import BronzeStore, bronze_folder, read_manifest


def today() -> date:
    return date.today()


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    options = parser.parse_args(argv)
    if options.command == "ingest":
        _check_periods(parser, options)
    try:
        return _ingest(options) if options.command == "ingest" else _audit(options.data_dir)
    except (PumpSpreadError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
    except KeyboardInterrupt:
        print("interrupted, the data already saved is intact", file=sys.stderr)
    return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pumpspread")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest_command = commands.add_parser("ingest", help="download, validate and store ANP files")
    audit_command = commands.add_parser("audit", help="look for personal data and damaged files")
    for command in (ingest_command, audit_command):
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
            page = fetch(client, PAGE_URL, store.incoming, sleep=sleep)
            html = page.path.read_text(encoding="utf-8", errors="replace")
            sources = select(discover(html, PAGE_URL), options.tier, options.period)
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


def _audit(root: Path) -> int:
    problems = audit(root)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    files = read_manifest(bronze_folder(root)).values()
    print(f"{len(files)} files, {sum(f.rows for f in files):,} rows, no problem found")
    return 0
