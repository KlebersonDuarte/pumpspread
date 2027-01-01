import json
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import median
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc

from pumpspread.errors import BuildFailed
from pumpspread.published import STATUS_FILE, read_history

CURRENT_WEEKS = 4
SCALE = 10_000
MONTH_COLUMNS = ["city_code", "product_code", "month", "nominal_price", "real_price"]

type Row = dict[str, Any]
type Json = dict[str, Any]


@dataclass(frozen=True)
class SiteReport:
    cities: int
    current: int
    newest_week: date


def write_site_data(history: Path, output: Path) -> SiteReport:
    if output.exists():
        raise BuildFailed(f"{output} already exists. Choose a new folder")
    tables = read_history(history).tables
    published = json.loads((history / STATUS_FILE).read_text(encoding="utf-8"))
    cities = {row["city_code"]: row for row in tables["dim_city"].to_pylist()}
    slugs = _slugs(cities)
    last_seen = _last_weeks(tables["city_week_price"])
    newest = max(last_seen.values())
    oldest = newest - timedelta(weeks=CURRENT_WEEKS - 1)
    recent = _since(tables["city_week_price"], oldest)
    newest_of = _newest_weeks(recent)
    in_newest = {
        (row["city_code"], row["product_code"]): row
        for row in recent
        if row["week_start"] == newest_of[row["product_code"]]
    }
    prices = _best_by_city(recent, "product_code")
    recent_ratios = _since(tables["city_week_ethanol"], oldest)
    newest_ratio = max((row["week_start"] for row in recent_ratios), default=None)
    ratios = _best_by_city(recent_ratios)
    months = _by_city(tables["city_month_real_price"].select(MONTH_COLUMNS).to_pylist())

    (output / "cities").mkdir(parents=True)
    listed, others = [], []
    for code, city in cities.items():
        name = {"slug": slugs[code], "name": city["name"], "state": city["state"]}
        if code not in last_seen:
            others.append([*name.values(), None])
            continue
        now = {
            row["product_code"]: _price(row, in_newest.get((code, row["product_code"])))
            for row in prices.get(code, [])
        }
        ratio = next(iter(ratios.get(code, [])), None)
        content = {
            **name,
            "region": city["region"],
            "lastWeek": str(last_seen[code]),
            "now": now,
            "ethanol": _ratio(ratio) if ratio else None,
            "history": _histories(months.get(code, [])),
        }
        _write(output / "cities" / f"{slugs[code]}.json", content)
        if now:
            listed.append({**name, **_comparison(prices[code], ratio, newest_of, newest_ratio)})
        else:
            others.append([*name.values(), str(last_seen[code])])

    _write(output / "cities.json", listed)
    _write(output / "other-cities.json", others)
    _write(
        output / "brazil.json",
        {
            "week": str(newest),
            "now": _typical_city(in_newest.values()),
            "history": _histories(tables["national_month_price"].to_pylist()),
        },
    )
    _write(
        output / "status.json",
        {
            "version": published["published_at"],
            "lastSurveyDay": published["last_survey_day"],
            "lastWeek": str(newest),
            "lastMonth": published["last_complete_month"][:7],
            "moneyOf": published["last_inflation_month"][:7],
        },
    )
    return SiteReport(len(last_seen), len(listed), newest)


def slug(name: str, state: str) -> str:
    plain = unicodedata.normalize("NFKD", f"{name} {state}").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def _slugs(cities: Mapping[int, Row]) -> dict[int, str]:
    slugs = {code: slug(str(city["name"]), str(city["state"])) for code, city in cities.items()}
    if len(set(slugs.values())) != len(slugs):
        raise BuildFailed("two cities have the same address in the site")
    return slugs


def _last_weeks(prices: pa.Table) -> dict[int, date]:
    grouped = prices.group_by("city_code").aggregate([("week_start", "max")])
    return dict(
        zip(grouped["city_code"].to_pylist(), grouped["week_start_max"].to_pylist(), strict=True)
    )


def _newest_weeks(rows: Iterable[Row]) -> dict[str, date]:
    newest: dict[str, date] = {}
    for row in rows:
        product = row["product_code"]
        newest[product] = max(row["week_start"], newest.get(product, date.min))
    return newest


def _since(table: pa.Table, oldest: date) -> list[Row]:
    rows: list[Row] = table.filter(pc.field("week_start") >= pa.scalar(oldest)).to_pylist()
    return rows


def _by_city(rows: Iterable[Row]) -> dict[int, list[Row]]:
    groups = defaultdict(list)
    for row in rows:
        groups[row["city_code"]].append(row)
    return groups


def _best_by_city(rows: Iterable[Row], *keys: str) -> dict[int, list[Row]]:
    best: dict[tuple[object, ...], Row] = {}
    for row in rows:
        key = (row["city_code"], *(row[name] for name in keys))
        if key not in best or _usefulness(row) > _usefulness(best[key]):
            best[key] = row
    return _by_city(best.values())


def _usefulness(row: Row) -> tuple[bool, date]:
    return row["enough_stations"], row["week_start"]


def _units(value: Decimal | None) -> int | None:
    return None if value is None else int(value * SCALE)


def _price(row: Row, in_newest: Row | None) -> Json:
    content = {
        "week": str(row["week_start"]),
        "stations": row["stations"],
        "low": _units(row["lowest_price"]),
        "mid": _units(row["median_price"]),
        "high": _units(row["highest_price"]),
        "spread": _units(row["spread"]),
    }
    if row is not in_newest:
        content["newestStations"] = in_newest["stations"] if in_newest else 0
    return content


def _ratio(row: Row) -> Json:
    return {
        "week": str(row["week_start"]),
        "ethanol": _units(row["ethanol_price"]),
        "gasoline": _units(row["gasoline_price"]),
        "ratio": _units(row["ethanol_ratio"]),
        "enough": row["enough_stations"],
    }


def _comparison(
    prices: Iterable[Row],
    ratio: Row | None,
    newest_of: Mapping[str, date],
    newest_ratio: date | None,
) -> Json:
    same_week = [row for row in prices if row["week_start"] == newest_of[row["product_code"]]]
    return {
        "spread": {
            row["product_code"]: _units(row["spread"])
            for row in same_week
            if row["spread"] is not None
        },
        "ratio": _units(ratio["ethanol_ratio"])
        if ratio and ratio["week_start"] == newest_ratio and ratio["enough_stations"]
        else None,
    }


def _typical_city(rows: Iterable[Row]) -> Json:
    groups = defaultdict(list)
    for row in rows:
        if row["spread"] is not None:
            groups[row["product_code"]].append(row)
    return {
        product: {
            "week": str(group[0]["week_start"]),
            "cities": len(group),
            "mid": _units(median(row["median_price"] for row in group)),
            "spread": _units(median(row["spread"] for row in group)),
        }
        for product, group in sorted(groups.items())
    }


def _histories(rows: Iterable[Row]) -> Json:
    products: dict[str, dict[int, Row]] = defaultdict(dict)
    for row in rows:
        products[row["product_code"]][_month_number(row["month"])] = row
    histories = {}
    for product, months in sorted(products.items()):
        first = min(months)
        span = range(first, max(months) + 1)
        histories[product] = {
            "from": f"{first // 12}-{first % 12 + 1:02}",
            "nominal": [_units(months[m]["nominal_price"]) if m in months else None for m in span],
            "real": [_units(months[m]["real_price"]) if m in months else None for m in span],
        }
    return histories


def _month_number(month: date) -> int:
    return month.year * 12 + month.month - 1


def _write(path: Path, content: object) -> None:
    text = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
    path.write_text(text, encoding="utf-8", newline="\n")
