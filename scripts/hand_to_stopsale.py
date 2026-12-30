"""
Gives an approved notice to Stopsale's own code and prints what it would block in a shop.

    git clone https://github.com/sathesfaction07/stopsale ../stopsale     # and set it up
    ../stopsale/.venv/bin/python scripts/hand_to_stopsale.py ../stopsale cases/SAUCE-500-notice.json

On Windows the first part is ..\\stopsale\\.venv\\Scripts\\python. The stock is made up from
sample_data/early/lots.csv, with shortened names as tills use them. Nothing in Stopsale is changed,
and no AI is used.
"""

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = {"SAUCE-500": "HOLLIN FARM TOMATO BASIL SAUCE 500G",
         "SOUP-400": "HOLLIN FARM LENTIL SOUP 400G",
         "OATS-1K": "MRRW VN RLLD OATS 1KG"}  # fmt: skip


def main() -> None:
    sys.path.insert(0, str(Path(sys.argv[1]) / "src"))
    from stopsale.finder import Found
    from stopsale.intake import to_case
    from stopsale.matchers import rules_only
    from stopsale.notices import Notice
    from stopsale.shop import Line

    r = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    notice = Notice(r["recall_number"], r["recalling_firm"], r["classification"],
                    r["product_description"], f"{r['code_info']} {r['more_code_info']}".strip(),
                    r["reason_for_recall"])  # fmt: skip
    with (ROOT / "sample_data" / "early" / "lots.csv").open(encoding="utf-8", newline="") as f:
        stock = [Line(str(n), "", NAMES[x["asin"]], x["lot"], x["best_by"])
                 for n, x in enumerate(csv.DictReader(f))]  # fmt: skip
    answers = rules_only(notice, stock)
    for line in stock:
        answer, why = answers[line.id]
        print(f"{answer:<7}{line.description:<38}{line.lot:<10}{why}")
    case = to_case(notice, Found(answers), stock)
    print(f"\nStopsale opens a {case['serious']} recall of {case['product']}, lots {case['lots']}")


if __name__ == "__main__":
    main()
