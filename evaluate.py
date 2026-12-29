"""Scores the free word rules on labelled reviews: python evaluate.py [practice|held_back]

The reviews in sample_data/labelled_reviews.json are invented, half for tuning the rules and half
kept back. Run "held_back" only after the rules are settled.
"""

import json
import sys
from collections import Counter
from pathlib import Path

from agents.rules import read_review

REVIEWS = Path(__file__).parent / "sample_data" / "labelled_reviews.json"


def verdict(text: str, rating: float) -> str:
    seen = read_review({"title": "", "body": text, "rating": rating})
    if seen["incident"]:
        return "incident"
    if seen["concern"]:
        return "concern"
    return "complaint" if seen["categories"] else "fine"


def score(split: str) -> dict:
    rows = [r for r in json.loads(REVIEWS.read_text(encoding="utf-8")) if r["split"] == split]
    results = [(r["label"], verdict(r["text"], r["rating"]), r["text"]) for r in rows]
    right = Counter(label for label, got, _ in results if label == got)
    of = Counter(label for label, _, _ in results)
    return {
        "right": {label: (right[label], of[label]) for label in of},
        "wrong": [r for r in results if r[0] != r[1]],
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    split = sys.argv[1] if len(sys.argv) > 1 else "practice"
    result = score(split)
    for label, (right, of) in result["right"].items():
        print(f"{label:<10} {right} of {of}")
    for label, got, text in result["wrong"]:
        print(f"  labelled {label}, read as {got}: {text}")
