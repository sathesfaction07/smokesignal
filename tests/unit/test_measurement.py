"""The published numbers must be the ones in the saved answers."""

import json
import re
from pathlib import Path

import pytest

from scripts import measure_ai as m

ROOT = Path(__file__).resolve().parents[2]
PAGE = (ROOT / "docs" / "ai-measurement.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "title", "reached"),
    [
        ("test", "## Results", [True, False, True]),
        ("test-2", "## Second round: the results", [True, True, True]),
    ],
)
def test_the_tables_show_the_saved_answers(name, title, reached):
    section = PAGE.split(title + "\n", 1)[1].split("\n## ", 1)[0].replace("**", "")
    counted = m.count(name)
    for version in ("rules", "before", "after"):
        c = counted[version]
        numbers = rf"\| {c['harm sent']} of 60 \| {c['no harm sent']} of 60 \| {c['right']} \|"
        row = {"rules": "Word rules alone", "after": "Repaired AI step"}.get(version, ".*AI step.*")
        assert re.search(rf"^\| {row} {numbers}$", section, re.M), (version, c)
    assert m.passes(counted) == reached


def test_every_report_was_judged_once_by_each_version():
    for name in ("test", "test-2"):
        lines = m.answers_file(name).read_text(encoding="utf-8").splitlines()
        assert len(lines) == len(m.answers(name)) == 3 * len(m.sample(name)) == 360


def test_no_report_was_used_twice():
    reports = [
        r["report"] for n in ("practice", "test", "practice-2", "test-2") for r in m.sample(n)
    ]
    assert len(reports) == len(set(reports)) == 340


def test_the_second_opinion_is_counted_right():
    path = ROOT / "results" / "ai-second-opinion-2.json"
    says = {r["report"]: r["words say harm"] for r in json.loads(path.read_text(encoding="utf-8"))}
    mine = [a for (version, _), a in m.answers("test-2").items() if version == "after"]
    sent = [a["report"] for a in mine if a["sent"]]
    found = sum(says[r] for r in sent)
    assert (sum(says.values()), found, len(sent) - found) == (57, 50, 8)
    assert sum(says[a["report"]] == a["harm"] for a in mine) == 115
    assert "57 of the 120 describe harm. The repaired step passed on 50 of them, and 8\n" in PAGE


def test_the_readme_repeats_them_right():
    c, rules = m.count("test-2")["after"], m.count("test-2")["rules"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"the free AI passed {c['harm sent']} on to a person" in readme
    assert f"The word rules alone passed on {rules['harm sent']}." in readme
    assert f"it raised {c['no harm sent']} false alarms" in readme
