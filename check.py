"""Checks a file of reviews you already have, with no browser and no web page.

  python check.py sample_data/product_reviews_us.json --local
  python check.py reviews.csv --local --out results.json
  python check.py reviews.csv --ollama

--local uses the word rules only: no AWS account, no cost, no email. --ollama adds a free AI that
runs on this computer, without AWS or email either. Without them, the two paid models are called and
alerts are sent, exactly as in the web app.

A JSON file is a list of products, as in sample_data/. A CSV file has one review per row with the
columns asin, product_name, rating, title and body.
"""

import argparse
import contextlib
import csv
import json
import sys
from pathlib import Path

from agents import review_analyzer


def read_products(path: Path) -> list[dict]:
    if path.suffix.lower() == ".json":
        products = json.loads(path.read_text(encoding="utf-8-sig"))
        products = products if isinstance(products, list) else [products]
        if not all(isinstance(p, dict) and isinstance(p.get("reviews"), list) for p in products):
            raise ValueError("each product needs a list called reviews")
        return products
    if path.suffix.lower() != ".csv":
        raise ValueError("the file must end in .json or .csv")
    products: dict[str, dict] = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        missing = {"asin", "body"} - set(rows.fieldnames or [])
        if missing:
            raise ValueError(f"missing columns: {', '.join(sorted(missing))}")
        for line, row in enumerate(rows, 2):
            try:
                rating = float(row.get("rating") or 0)
            except ValueError:
                raise ValueError(f"row {line}: rating is not a number: {row['rating']}") from None
            product = products.setdefault(
                row["asin"],
                {
                    "asin": row["asin"],
                    "product_name": row.get("product_name") or row["asin"],
                    "reviews": [],
                },
            )
            product["reviews"].append(
                {"title": row.get("title") or "", "body": row["body"] or "", "rating": rating}
            )
    return list(products.values())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check a file of product reviews for safety and quality problems."
    )
    parser.add_argument("file", type=Path)
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--local", action="store_true", help="word rules only: free, no AWS")
    which.add_argument("--ollama", action="store_true", help="a free AI on this computer, no AWS")
    parser.add_argument("--out", type=Path, help="also save the full results as JSON")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    try:
        products = read_products(args.file)
    except (OSError, ValueError) as e:
        print(f"Cannot read {args.file}: {e}", file=sys.stderr)
        return 2
    if args.local:
        review_analyzer.use_local_mode()
    if args.ollama:
        review_analyzer.use_ollama()

    results = []
    for product in products:
        if not product["reviews"]:
            print(f"{product.get('asin', 'UNKNOWN')}: no reviews, so nothing to judge\n")
            continue
        with contextlib.redirect_stdout(sys.stderr if not args.local else _Quiet()):
            result = review_analyzer.analyze_reviews_data(product)
        results.append(result)
        assessment = result["assessment"]
        print(f"{result['product']['asin']}  {result['product']['name']}")
        print(f"  {assessment['level']}: {result['decision']}")
        print(f"  {assessment['reasoning']}")
        for note in result["actions_taken"]:
            print(f"  - {note}")
        print()
    if args.out:
        args.out.write_text(
            json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"Full results saved to {args.out}")
    return 0


class _Quiet:
    """Swallows the step-by-step log in local mode."""

    def write(self, text):
        return len(text)

    def flush(self):
        pass


if __name__ == "__main__":
    raise SystemExit(main())
