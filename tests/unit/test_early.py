"""The early warning: when a case opens, what it points at, and that only a person decides."""

import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

from agents.rules import read_review
from early import CaseError, approve, main, points_at, read_lots, read_reviews, to_case, watch

ROOT = Path(__file__).resolve().parents[2]
EARLY = ROOT / "sample_data" / "early"
FOOD = json.loads((ROOT / "sample_data" / "food_reviews.json").read_text(encoding="utf-8"))
GLASS = "There was a piece of glass in it"


def said(day: int, body: str, stars: float = 5, lot: str = "", asin: str = "A") -> dict:
    return {
        "asin": asin,
        "day": date(2026, 1, 1) + timedelta(day),
        "body": body,
        "rating": stars,
        "lot": lot,
    }


@pytest.mark.parametrize("row", FOOD, ids=lambda r: r["text"][:30])
def test_food_reviews_are_read_as_labelled(row):
    kind = read_review({"body": row["text"], "rating": row["rating"]})["kind"]
    names = {"foreign object": "something in it that doesn't belong", "none": None}
    assert kind == names.get(row["label"], row["label"])


def test_one_report_asks_for_a_look_and_two_open_a_case():
    one = watch([said(0, GLASS + ".", 5), said(1, "Lovely.")])[0]
    assert len(one.reports) == 1 and one.opened is None
    two = watch([said(0, GLASS + ".", 5), said(20, GLASS + " too.", 4)])[0]
    assert two.opened.day == date(2026, 1, 21)


def test_different_harm_or_long_ago_does_not_open_a_case():
    assert not watch([said(0, GLASS), said(1, "It made me sick.")])[0].opened
    assert not watch([said(0, GLASS), said(91, GLASS + " again.")])[0].opened
    assert watch([said(0, GLASS), said(90, GLASS + " again.")])[0].opened
    assert not watch([said(0, GLASS), said(1, GLASS + " here.", asin="B")])[0].opened


def test_the_same_words_twice_are_one_report():
    p = watch([said(0, GLASS + "."), said(1, GLASS.upper() + "!!")])[0]
    assert not p.opened and p.repeated == 1


LOTS = {"L1": {"units": 100}, "L2": {"units": 900}}


def test_points_at_a_lot_only_if_sales_do_not_explain_it():
    small = watch([said(n, f"{GLASS} {n}", lot="L1") for n in range(3)])[0]
    # Chance: 0.1 ** 3, and twice that because there are two lots.
    assert points_at(small, LOTS) == ("L1", pytest.approx(0.002))
    big = watch([said(n, f"{GLASS} {n}", lot="L2") for n in range(5)])[0]
    assert points_at(big, LOTS)[0] == ""
    assert points_at(small, {"L1": {"units": 100}})[0] == ""


def test_a_lot_named_in_the_words_is_used():
    p = watch([said(0, GLASS + ", lot L1."), said(1, GLASS + " l1 or L2?")], {"A": LOTS})[0]
    assert [r.lot for r in p.reports] == ["L1", ""]


def case() -> dict:
    rows = [said(n, f"{GLASS} {n}", lot="L1") for n in range(3)] + [said(4, GLASS, lot="L2")]
    return to_case(watch(rows)[0], LOTS)


def test_only_a_person_makes_a_notice():
    c = case()
    assert c["status"] == "waiting for a person"
    with pytest.raises(CaseError, match="name of the person"):
        approve(c, " ", "I", ["L1", "L2"], False, "")
    with pytest.raises(CaseError, match="say which lots"):
        approve(c, "R. Vale", "I", [], False, "")
    with pytest.raises(CaseError, match="no lot L9"):
        approve(c, "R. Vale", "I", ["L9"], False, "")
    assert approve(c, "R. Vale", "I", [], True, "")["code_info"] == "All lots"


def test_a_lot_with_reports_is_not_left_out_in_silence():
    with pytest.raises(CaseError, match="also reports about lot L2"):
        approve(case(), "R. Vale", "I", ["L1"], False, "")
    notice = approve(case(), "R. Vale", "I", ["L1"], False, "the jar was opened in a kitchen")
    assert notice["left_out"] == {"lots": ["L2"], "why": "the jar was opened in a kitchen"}


def test_the_example_from_reviews_to_notice(tmp_path, capsys):
    assert main(["watch", str(EARLY / "reviews.csv"), "--lots", str(EARLY / "lots.csv"),
                 "--out", str(tmp_path)]) == 0  # fmt: skip
    out = capsys.readouterr().out
    assert "CASE OPENED on 2026-06-09" in out and "Points at lot HF26123" in out
    assert [p.name for p in tmp_path.iterdir()] == ["SAUCE-500.json"]
    assert main(["approve", str(tmp_path / "SAUCE-500.json"), "--by", "R. Vale", "--class", "II",
                 "--lots", "HF26123"]) == 0  # fmt: skip
    notice = json.loads((tmp_path / "SAUCE-500-notice.json").read_text(encoding="utf-8"))
    assert notice["code_info"] == "Lot HF26123, Best By 2027-10-25"
    # Stopsale builds its notice from exactly these fields.
    assert {"recall_number", "recalling_firm", "classification", "product_description",
            "code_info", "more_code_info", "reason_for_recall"} <= notice.keys()  # fmt: skip


@pytest.mark.parametrize(
    ("text", "says"),
    [
        ("asin,body\nA,x\n", "no column date"),
        ("asin,date,body\nA,3 May,x\n", "not a date"),
        ("asin,date,body,rating\nA,2026-05-03,x,five\n", "rating is not a number"),
        ("asin,date,body\n", "has no reviews"),
    ],
)
def test_bad_files_are_one_sentence(tmp_path, capsys, text, says):
    (tmp_path / "r.csv").write_text(text)
    assert main(["watch", str(tmp_path / "r.csv")]) == 2
    assert says in capsys.readouterr().err


def test_bad_lots_and_a_file_that_is_no_case(tmp_path, capsys):
    (tmp_path / "l.csv").write_text("asin,lot,units\nA,L1,many\n")
    with pytest.raises(CaseError, match="whole number of units"):
        read_lots(tmp_path / "l.csv")
    (tmp_path / "c.json").write_text("{}")
    assert main(["approve", str(tmp_path / "c.json"), "--by", "x", "--class", "I",
                 "--all-lots"]) == 2  # fmt: skip
    assert "not a case file" in capsys.readouterr().err


def test_the_sample_files_are_what_the_script_writes():
    before = {p.name: p.read_bytes() for p in EARLY.iterdir()}
    subprocess.run([sys.executable, str(ROOT / "sample_data" / "make_early.py")], check=True)
    assert before == {p.name: p.read_bytes() for p in EARLY.iterdir()}
    assert len(read_reviews(EARLY / "reviews.csv")) == 557
