"""Writes the invented shop in sample_data/early/: three foods, one of them with a bad lot."""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).parent / "early"
GOOD = [
    "Tasty and quick.", "My kids ask for it every week.", "Good value for the size.",
    "Nice flavour, not too salty.", "Same as in the shop, but cheaper.", "We buy it every month.",
    "Smooth and not too sweet.", "Fine for a weekday dinner.", "Arrived well packed.",
]  # fmt: skip
POOR = ["A bit bland for me.", "Smaller than I expected.", "The lid was dented.", "Overpriced.",
        "Came a week late."]  # fmt: skip
GLASS = [
    (4, "Lovely sauce as always, but there was a sliver of glass in the last jar."),
    (1, "Found a piece of glass in my pasta. I nearly swallowed it."),
    (2, "Something crunched. It turned out to be glass."),
    (1, "Broken glass inside a sealed jar, and I had already fed my son."),
    (1, "My wife cracked a tooth on a bit of glass in this."),
    (3, "Good taste. Shame about the piece of glass at the bottom."),
]
PRODUCTS = [
    ("SAUCE-500", "Hollin Farm Tomato & Basil Sauce 500 g", "Hollin Farm Foods", "HF", 260),
    ("SOUP-400", "Hollin Farm Lentil Soup 400 g", "Hollin Farm Foods", "HS", 170),
    ("OATS-1K", "Marrow & Vane Rolled Oats 1 kg", "Marrow & Vane", "MV", 120),
]


def main() -> None:
    rng = random.Random(11)
    HERE.mkdir(exist_ok=True)
    reviews, lots = [], []
    for code, name, firm, mark, count in PRODUCTS:
        for k in range(7):
            made = date(2025, 9, 1) + timedelta(61 * k)
            lots.append([code, f"{mark}{made:%y%j}", rng.randrange(28, 36) * 100,
                         made + timedelta(540), firm])  # fmt: skip
        for _ in range(count):
            k = rng.randrange(7)
            good = rng.random() < 0.88
            day = date(2025, 9, 1) + timedelta(61 * k + rng.randrange(20, 75))
            reviews.append([code, name, day,
                            rng.choice([4, 5, 5, 5]) if good else rng.choice([2, 3, 3]),
                            rng.choice(GOOD if good else POOR), f"{mark}{_day(k)}"])  # fmt: skip
    for n, (stars, words) in enumerate(GLASS):
        reviews.append(["SAUCE-500", PRODUCTS[0][1], date(2026, 6, 3) + timedelta([0, 6, 11, 15, 24,
                        31][n]), stars, words, "" if n == 2 else f"HF{_day(4)}"])  # fmt: skip
    reviews.append(["SOUP-400", PRODUCTS[1][1], date(2026, 3, 9), 2,
                    "I burned my hand on the pan, my own fault.", f"HS{_day(2)}"])  # fmt: skip
    reviews.sort(key=lambda r: (r[2], r[0], r[4]))
    for file, head, rows in (
        ("reviews.csv", ["asin", "product_name", "date", "rating", "body", "lot"], reviews),
        ("lots.csv", ["asin", "lot", "units", "best_by", "firm"], lots),
    ):
        with (HERE / file).open("w", encoding="utf-8", newline="") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow(head)
            out.writerows(rows)


def _day(k: int) -> str:
    return f"{date(2025, 9, 1) + timedelta(61 * k):%y%j}"


if __name__ == "__main__":
    main()
