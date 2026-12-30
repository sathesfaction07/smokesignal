"""The early warning that starts a recall.

  python early.py watch reviews.csv --lots lots.csv --out cases
  python early.py approve cases/B0EXAMPLE.json --by "R. Vale" --class I --lots L24-118

`watch` reads the reviews in the order they came, with the free word rules. One report of harm asks
a person to look. A second report of the same kind within 90 days opens a case: what happened, in
the customers' own words, since when, and which lots it points at.

`approve` is a person's decision. It turns a case into a recall notice, in the form that Stopsale,
a separate project that isn't public yet, reads. Nothing here makes that decision by itself.
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from math import comb
from pathlib import Path

from agents.rules import read_review

WINDOW = 90
"""Days within which two reports of the same kind belong together."""
CHANCE = 0.01
"""The reports point at one lot only if chance would do that less often than this."""
CLASSES = {
    "I": "could cause serious harm or death",
    "II": "could cause harm that passes, or serious harm in rare cases",
    "III": "not likely to cause harm",
}


class CaseError(ValueError):
    """Something a person has to put right, in one sentence."""


@dataclass
class Report:
    day: date
    kind: str
    words: str
    stars: float
    lot: str


@dataclass
class Product:
    code: str
    name: str
    firm: str = ""
    reviews: int = 0
    stars: float = 0.0
    repeated: int = 0
    unread: int = 0
    reports: list[Report] = field(default_factory=list)
    opened: Report | None = None
    """The report that opened the case."""

    @property
    def kind(self) -> str:
        return self.opened.kind if self.opened else ""

    @property
    def same_kind(self) -> list[Report]:
        return [r for r in self.reports if r.kind == self.kind]


# -- reading -------------------------------------------------------------------------------------


def _rows(path: Path, needed: set) -> list[tuple[int, dict]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        missing = needed - set(rows.fieldnames or [])
        if missing:
            raise CaseError(f"{path.name} has no column {', '.join(sorted(missing))}")
        return [(n, {k: (v or "").strip() for k, v in row.items() if k})
                for n, row in enumerate(rows, 2)]  # fmt: skip


def read_reviews(path: Path) -> list[dict]:
    rows = []
    for n, row in _rows(path, {"asin", "date", "body"}):
        try:
            row["day"] = date.fromisoformat(row["date"])
        except ValueError:
            raise CaseError(f"{path.name}, row {n}: not a date like 2026-03-31: {row['date']!r}"
                            ) from None  # fmt: skip
        try:
            row["rating"] = float(row.get("rating") or 0)
        except ValueError:
            raise CaseError(f"{path.name}, row {n}: rating is not a number") from None
        rows.append(row)
    return sorted(rows, key=lambda r: r["day"])


def read_lots(path: Path) -> dict[str, dict[str, dict]]:
    """For each product, its lots: how many were sold, and what is printed on them."""
    lots: dict[str, dict[str, dict]] = {}
    for n, row in _rows(path, {"asin", "lot", "units"}):
        if not row["units"].isdigit() or not row["lot"]:
            raise CaseError(f"{path.name}, row {n}: needs a lot and a whole number of units")
        lots.setdefault(row["asin"], {})[row["lot"]] = row | {"units": int(row["units"])}
    return lots


def _lot(row: dict, known: dict[str, dict]) -> str:
    """The lot the shop has on record for this order, or one the customer copied from the pack."""
    if row.get("lot"):
        return row["lot"]
    text = f"{row.get('title', '')} {row['body']}".upper()
    named = [x for x in known if re.search(rf"(?<![\w-]){re.escape(x.upper())}(?![\w-])", text)]
    return named[0] if len(named) == 1 else ""


# -- watching ------------------------------------------------------------------------------------


def watch(reviews: list[dict], lots: dict | None = None, window: int = WINDOW) -> list[Product]:
    products: dict[str, Product] = {}
    seen: set[tuple[str, str]] = set()
    for row in reviews:
        product = products.setdefault(
            row["asin"], Product(row["asin"], row.get("product_name") or row["asin"])
        )
        product.reviews += 1
        product.stars += row["rating"]
        read = read_review(row)
        product.unread += read["unread_language"]
        if not read["incident"]:
            continue
        # The same words twice are one report: a review posted again, or someone stirring.
        words = " ".join(re.findall(r"\w+", f"{row.get('title', '')} {row['body']}".lower()))
        if (row["asin"], words) in seen:
            product.repeated += 1
            continue
        seen.add((row["asin"], words))
        report = Report(row["day"], read["kind"], row["body"], row["rating"],
                        _lot(row, (lots or {}).get(row["asin"], {})))  # fmt: skip
        since = report.day - timedelta(window)
        if not product.opened and any(
            r.kind == report.kind and r.day >= since for r in product.reports
        ):
            product.opened = report
        product.reports.append(report)
    return list(products.values())


def points_at(product: Product, lots: dict[str, dict]) -> tuple[str, float]:
    """The lot that has more of the reports than its share of sales explains, and the odds.

    With several lots, one of them stands out by chance more easily, so the odds are multiplied by
    the number of lots.
    """
    named = Counter(r.lot for r in product.same_kind if r.lot in lots)
    total, units = sum(named.values()), sum(x["units"] for x in lots.values())
    if len(lots) < 2 or total < 2 or not units:
        return "", 1.0
    lot, hits = named.most_common(1)[0]
    share = lots[lot]["units"] / units
    odds = sum(comb(total, k) * share**k * (1 - share) ** (total - k)
               for k in range(hits, total + 1))  # fmt: skip
    odds = min(1.0, odds * len(lots))
    return (lot, odds) if odds < CHANCE else ("", odds)


def to_case(product: Product, lots: dict[str, dict]) -> dict:
    found = product.same_kind
    lot, odds = points_at(product, lots)
    with_lot = Counter(r.lot for r in found if r.lot)
    unknown = [
        "Whether the reports are true. Nobody has looked at a returned product yet.",
        "What causes it.",
    ]
    if sum(with_lot.values()) < len(found):
        unknown.append(f"The lot of {len(found) - sum(with_lot.values())} of the reports.")
    return {
        "status": "waiting for a person",
        "asin": product.code,
        "product": product.name,
        "firm": next((x["firm"] for x in lots.values() if x.get("firm")), ""),
        "what": product.kind,
        "opened": product.opened.day.isoformat(),
        "first_report": min(r.day for r in found).isoformat(),
        "stars": round(product.stars / product.reviews, 1),
        "reviews": product.reviews,
        "reports": [
            {"date": r.day.isoformat(), "stars": r.stars, "lot": r.lot, "words": r.words}
            for r in found
        ],
        "other_harm": [
            {"date": r.day.isoformat(), "kind": r.kind, "lot": r.lot, "words": r.words}
            for r in product.reports
            if r.kind != product.kind
        ],
        "points_at_lot": lot,
        "chance": round(odds, 5),
        "lots": [
            {"lot": name, "units": x["units"], "best_by": x.get("best_by", ""),
             "reports": with_lot[name]}
            for name, x in lots.items()
        ],
        "unknown": unknown,
    }  # fmt: skip


def as_text(products: list[Product], lots: dict) -> str:
    lines = []
    for p in sorted(products, key=lambda p: (not p.opened, not p.reports, p.code)):
        lines.append(f"{p.code}  {p.name}  ({p.stars / p.reviews:.1f} stars, {p.reviews} reviews)")
        if p.opened:
            case = to_case(p, lots.get(p.code, {}))
            lines.append(f"  CASE OPENED on {p.opened.day}: {p.kind}, {len(p.same_kind)} reports")
            lines += [f'    {r.day}  {r.stars:g} stars  {r.lot or "lot unknown"}: "{r.words}"'
                      for r in p.same_kind[:3]]  # fmt: skip
            if len(p.same_kind) > 3:
                lines.append(f"    and {len(p.same_kind) - 3} more, in the case file")
            if case["points_at_lot"]:
                lot = next(x for x in case["lots"] if x["lot"] == case["points_at_lot"])
                units = sum(x["units"] for x in case["lots"])
                lines.append(f"  Points at lot {lot['lot']}: {lot['reports']} of the reports, but "
                             f"only {lot['units'] / units:.0%} of what was sold")  # fmt: skip
            else:
                lines.append("  The reports don't point at one lot, so think of all of them")
        elif p.reports:
            r = p.reports[-1]
            lines.append(f"  LOOK: {len(p.reports)} report(s) of harm, no two alike in {WINDOW} "
                         f'days. The last: "{r.words}"')  # fmt: skip
        else:
            lines.append("  nothing to report")
        if p.repeated:
            lines.append(f"  {p.repeated} report(s) with the same words as another, not counted")
        if p.unread:
            lines.append(f"  {p.unread} review(s) in a language the rules can't read")
        lines.append("")
    return "\n".join(lines).rstrip()


# -- deciding ------------------------------------------------------------------------------------


def approve(case: dict, by: str, level: str, lots: list[str], every_lot: bool, why: str) -> dict:
    """A recall notice with the fields of the public FDA entries, which is what Stopsale reads."""
    if not by.strip():
        raise CaseError("a notice needs the name of the person who decided")
    if bool(lots) == every_lot:
        raise CaseError("say which lots with --lots, or --all-lots if it may be any of them")
    known = {x["lot"]: x for x in case["lots"]}
    if strange := [x for x in lots if x not in known]:
        raise CaseError(f"this product has no lot {', '.join(strange)}")
    left = sorted({r["lot"] for r in case["reports"] if r["lot"]} - set(lots))
    if lots and left and not why.strip():
        raise CaseError(f"there are also reports about lot {', '.join(left)}. "
                        "Add it, or say with --why it is left out")  # fmt: skip
    if every_lot:
        codes = "All lots"
    else:
        codes = "; ".join(
            f"Lot {x}" + (f", Best By {known[x]['best_by']}" if known[x]["best_by"] else "")
            for x in lots
        )
    n = len(case["reports"])
    return {
        "recall_number": f"DRAFT-{case['asin']}",
        "classification": f"Class {level}",
        "recalling_firm": case["firm"],
        "product_description": case["product"],
        "code_info": codes,
        "more_code_info": "",
        "reason_for_recall": f"{n} customers reported {case['what']}. "
        f"First report {case['first_report']}.",
        "decided_by": by.strip(),
        "left_out": {"lots": left, "why": why.strip()} if lots and left else {},
    }


# -- the command ---------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The early warning that starts a recall.")
    steps = parser.add_subparsers(dest="step", required=True)
    w = steps.add_parser("watch", help="read reviews and open cases")
    w.add_argument("reviews", type=Path, help="CSV: asin, date, body, and if you have them "
                   "product_name, rating, title, lot")  # fmt: skip
    w.add_argument("--lots", type=Path, help="CSV: asin, lot, units, and best_by and firm")
    w.add_argument("--out", type=Path, help="folder for the case files")
    a = steps.add_parser("approve", help="a person turns a case into a recall notice")
    a.add_argument("case", type=Path)
    a.add_argument("--by", required=True, help="who decided")
    a.add_argument("--class", dest="level", required=True, choices=CLASSES,
                   help="; ".join(f"{k}: {v}" for k, v in CLASSES.items()))  # fmt: skip
    a.add_argument("--lots", nargs="+", default=[])
    a.add_argument("--all-lots", action="store_true")
    a.add_argument("--why", default="", help="why a lot with reports is left out")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        if args.step == "approve":
            case = json.loads(args.case.read_text(encoding="utf-8"))
            notice = approve(case, args.by, args.level, args.lots, args.all_lots, args.why)
            path = args.case.with_name(args.case.stem + "-notice.json")
            _write(path, notice)
            print(f"{notice['product_description']}: {notice['code_info']}\nwrote {path}")
            return 0
        lots = read_lots(args.lots) if args.lots else {}
        products = watch(read_reviews(args.reviews), lots)
        if not products:
            raise CaseError(f"{args.reviews.name} has no reviews")
        print(as_text(products, lots))
        for p in products:
            if args.out and p.opened:
                path = args.out / f"{re.sub(r'[^A-Za-z0-9_-]', '_', p.code)}.json"
                args.out.mkdir(parents=True, exist_ok=True)
                _write(path, to_case(p, lots.get(p.code, {})))
                print(f"\nwrote {path}")
    except (OSError, ValueError, KeyError) as error:
        said = f"not a case file: no {error}" if isinstance(error, KeyError) else error
        print(said, file=sys.stderr)
        return 2
    return 0


def _write(path: Path, what: dict) -> None:
    path.write_text(json.dumps(what, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
