"""
How early is the warning, and how often is it for nothing?

    python scripts/how_early.py [seed]

A made-up shop sells 40 of a product a day for a year, in lots of 1,200. In half of the runs one lot
is bad. The reviews are the labelled ones in sample_data/, so harm that the word rules can't read is
missed here too. The rest is assumption, listed under WORLD below. Two usual ways of watching stars
see the same reviews.
"""

import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from early import points_at, watch  # noqa: E402

WORLD = {
    "a day": 40, "in a lot": 1200, "days": 360,
    "review it": 0.03,  # of all buyers
    "own fault": 0.001,  # of ordinary reviews tell of harm that isn't the product's fault
    "hurt and write": 0.3,  # of buyers with a bad unit
}  # fmt: skip
FOOD = json.loads((ROOT / "sample_data" / "food_reviews.json").read_text(encoding="utf-8"))
SHOP = json.loads((ROOT / "sample_data" / "labelled_reviews.json").read_text(encoding="utf-8"))
HARM = [r for r in FOOD if r["label"] == "foreign object"]
MISSED = [{"text": "Spat it out, there was something in there.", "rating": 1},
          {"text": "Ouch. My tooth. Not buying this again.", "rating": 1}]  # fmt: skip
FINE = [r for r in SHOP if r["label"] == "fine"] + [r for r in FOOD if r["label"] == "none"]
MOAN = [r for r in SHOP if r["label"] == "complaint"]


def year(rng: random.Random, bad_share: float) -> tuple[list[dict], dict, int]:
    """(reviews in order, lots, the day on which the bad lot goes on sale)"""
    reviews, units = [], WORLD["a day"] * WORLD["days"]
    lots = {f"L{k:02}": {"units": WORLD["in a lot"]} for k in range(units // WORLD["in a lot"])}
    bad = rng.randrange(3, 8) if bad_share else -1
    for n in range(units):
        day, lot = n // WORLD["a day"], n // WORLD["in a lot"]
        if lot == bad and rng.random() < bad_share:
            if rng.random() > WORLD["hurt and write"]:
                continue
            # One in four describes the harm in words that the rules don't know.
            said = rng.choice(MISSED if rng.random() < 0.25 else HARM)
        elif rng.random() < WORLD["review it"]:
            if rng.random() < WORLD["own fault"]:
                said = {"text": "Cut my finger on the lid, my own fault.", "rating": 4}
            else:
                said = rng.choice(MOAN if rng.random() < 0.12 else FINE)
        else:
            continue
        written = day + rng.randrange(3, 31)
        # The number keeps two customers with the same example text apart.
        reviews.append({"asin": "X", "day": date(2026, 1, 1) + timedelta(written),
                        "body": f"{said['text']} {n}", "rating": said["rating"],
                        "lot": f"L{lot:02}" if rng.random() < 0.8 else ""})  # fmt: skip
    reviews.sort(key=lambda r: r["day"])
    return reviews, lots, bad * WORLD["in a lot"] // WORLD["a day"]


def by_average(reviews: list[dict], drop: float) -> list[date]:
    """Days on which the average of the last 30 reviews is this far below all before them."""
    stars, days = [r["rating"] for r in reviews], []
    for n in range(60, len(stars) + 1):
        if sum(stars[: n - 30]) / (n - 30) - sum(stars[n - 30 : n]) / 30 >= drop:
            days.append(reviews[n - 1]["day"])
    return days


def by_case(reviews: list[dict]) -> list[date]:
    opened = watch(reviews)[0].opened
    return [opened.day] if opened else []


WAYS = {
    "a report of harm": lambda r: [x.day for x in watch(r)[0].reports],
    "a case is opened": by_case,
    "average falls by 0.5 stars": lambda r: by_average(r, 0.5),
    "average falls by 1 star": lambda r: by_average(r, 1.0),
}


def main() -> None:
    rng = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
    print("One lot of 1,200 packs is bad. How often is there a warning within 60 days of its going")
    print("on sale, how long did it take, and how many of its packs were sold by then?\n")
    runs, right, wrong, opened = 100, 0, 0, 0
    for share in (0.05, 0.01, 0.003):
        worlds = [year(rng, share) for _ in range(runs)]
        print(f"1 in {round(1 / share)} packs is bad")
        for name, way in WAYS.items():
            took = []
            for reviews, _, start in worlds:
                after = [(day - date(2026, 1, 1)).days - start for day in way(reviews)]
                took += [x for x in after if 0 <= x <= 60][:1]
            sold = min(WORLD["in a lot"], median(took) * WORLD["a day"]) if took else 0
            text = f"{median(took):>5.0f} days {sold:>6,.0f} packs" if took else ""
            print(f"  {name:<28}{len(took) / runs:>5.0%}{text}")
        for reviews, lots, start in worlds:
            product = watch(reviews)[0]
            if product.opened:
                lot, opened = points_at(product, lots)[0], opened + 1
                right += lot == f"L{start // 30:02}"
                wrong += lot not in ("", f"L{start // 30:02}")
        print()
    print(f"At the end of the year there were {opened} cases. They pointed at the bad lot in")
    print(f"{right}, at a wrong lot in {wrong}, and at no lot in {opened - right - wrong}\n")
    print("Nothing is wrong all year. How many of 300 products get a warning anyway?")
    worlds = [year(rng, 0) for _ in range(300)]
    for name, way in WAYS.items():
        print(f"  {name:<28}{sum(bool(way(r)) for r, _, _ in worlds) / 300:>5.0%}")


if __name__ == "__main__":
    main()
