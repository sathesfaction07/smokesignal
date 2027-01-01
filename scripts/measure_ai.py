"""How good is the AI's judgement? Plan, pass marks and results: docs/ai-measurement.md

    python scripts/get_nhtsa.py                   # the reports, once
    ollama pull qwen3:8b
    python scripts/measure_ai.py run test rules   # the word rules alone, takes a second
    python scripts/measure_ai.py run test after   # asks the model; can be resumed
    python scripts/measure_ai.py score test       # needs neither reports nor model

"practice" and "test" are the first round, "practice-2" and "test-2" the second.

The last word of "run" is only a name for this version of Smokesignal. To ask an earlier version,
put its folder in SMOKESIGNAL_CODE. What the model wrote about a report stays in .data/, because it
repeats other people's words. Only verdicts go into results/.
"""

import contextlib
import io
import json
import os
import random
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("SMOKESIGNAL_CODE", str(ROOT)))

SAMPLE = ROOT / "results" / "ai-sample.json"
SAMPLE_2 = ROOT / "results" / "ai-sample-2.json"
PRIVATE = ROOT / ".data" / "nhtsa"
SEED = 20270101
PASS_MARKS = {"harm sent": 51, "no harm sent": 9}


def harm(report: dict) -> bool:
    boxes = ("crash", "fire", "numberOfInjuries", "numberOfDeaths")
    return any(report[box] for box in boxes)


def read_reports() -> dict[str, list[dict]]:
    """Each car's reports, without repeated or nearly empty texts."""
    cars = {}
    listing = json.loads((ROOT / "results" / "nhtsa-download.json").read_text(encoding="utf-8"))
    for car in listing["cars"].values():
        path = PRIVATE / "complaints" / f"{car['used'].lower().replace(' ', '-')}.json"
        seen, kept = set(), []
        for report in json.loads(path.read_text(encoding="utf-8")):
            words = " ".join(report["summary"].split())
            if len(words) >= 20 and words not in seen:
                seen.add(words)
                kept.append(report)
        cars[car["used"]] = kept
    return cars


def used_for() -> dict[str, str]:
    """Each car's name, and whether it is for practice or for the test."""
    listing = json.loads((ROOT / "results" / "nhtsa-download.json").read_text(encoding="utf-8"))
    return {car["used"]: car["for"] for car in listing["cars"].values()}


def as_row(r: dict, car: str, name: str) -> dict:
    boxes = [k for k in ("crash", "fire") if r[k]]
    boxes += ["hurt"] * bool(r["numberOfInjuries"] or r["numberOfDeaths"])
    return {"report": r["odiNumber"], "car": car, "for": name, "harm": harm(r), "boxes": boxes}


def pick() -> list[dict]:
    """Two reports with harm and two without, from each car, by chance."""
    use = used_for()
    chance, rows = random.Random(SEED), []
    for car, reports in sorted(read_reports().items()):
        for wanted in (True, False):
            group = sorted((r for r in reports if harm(r) == wanted), key=lambda r: r["odiNumber"])
            rows += [as_row(r, car, use[car]) for r in chance.sample(group, 2)]
    return rows


def pick_again() -> list[dict]:
    """The second round, from reports that the first did not use. Practice cars give two with harm
    and four without, test cars two and two. What a car lacks comes from others, by chance."""
    used = {r["report"] for r in json.loads(SAMPLE.read_text(encoding="utf-8"))}
    use, cars, chance, rows = (
        used_for(),
        sorted(read_reports().items()),
        random.Random(SEED + 1),
        [],
    )
    for name, without in (("practice", 4), ("test", 2)):
        for wanted, each in ((True, 2), (False, without)):
            left, chosen = [], []
            for car, reports in cars:
                if use[car] != name:
                    continue
                group = [r for r in reports if harm(r) == wanted and r["odiNumber"] not in used]
                group.sort(key=lambda r: r["odiNumber"])
                chance.shuffle(group)
                chosen += [as_row(r, car, f"{name}-2") for r in group[:each]]
                left += [as_row(r, car, f"{name}-2") for r in group[each:]]
            lacking = each * sum(use[car] == name for car, _ in cars) - len(chosen)
            rows += chosen + chance.sample(left, lacking)
    return rows


def sample(name: str) -> list[dict]:
    path = SAMPLE_2 if name.endswith("-2") else SAMPLE
    return [r for r in json.loads(path.read_text(encoding="utf-8")) if r["for"] == name]


def texts() -> dict[int, str]:
    return {r["odiNumber"]: r["summary"] for reports in read_reports().values() for r in reports}


def answers_file(name: str) -> Path:
    return ROOT / "results" / f"ai-{name}.jsonl"


def answers(name: str) -> dict[tuple[str, int], dict]:
    path = answers_file(name)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    return {(a["version"], a["report"]): a for a in map(json.loads, lines)}


def judge(text: str) -> tuple[str, str, dict]:
    """The level, who decided it, and everything else the program said about one report."""
    from agents import review_analyzer as program

    reviews = [{"title": "", "body": text, "rating": None}]
    if program._local_mode or not hasattr(program, "_read_with_ai"):
        result = program.analyze_reviews_data({"reviews": reviews})
        return result["assessment"]["level"], result["assessment"]["assessed_by"], result
    # The repaired version. For one report, the two later stages cannot change whether a person is
    # alerted (tests/unit/test_reader.py), so they are left out to save an hour.
    said = program._read_with_ai(reviews)
    scan = program._keyword_scan(reviews, said)
    level = program._rule_based_assessment({**scan, "total_reviews": 1})["level"]
    found_by_rules = program.read_review(reviews[0])["incident"]
    return level, "ai" if said else "word rules" if found_by_rules else "rules", said.get(0, {})


def model_is_there() -> bool:
    from agents import ollama

    try:
        return urllib.request.urlopen(f"{ollama.OLLAMA_URL}/api/version", timeout=20).status == 200
    except OSError:
        return False


def run(name: str, version: str) -> None:
    from agents import review_analyzer

    if version == "rules":
        review_analyzer.use_local_mode()
    else:
        review_analyzer.use_ollama()
    words, done = texts(), answers(name)
    private = PRIVATE / f"said-{name}.jsonl"
    with (
        answers_file(name).open("a", encoding="utf-8", newline="\n") as out,
        private.open("a", encoding="utf-8", newline="\n") as said,
    ):
        for row in sample(name):
            if (version, row["report"]) in done:
                continue
            began = time.time()
            with contextlib.redirect_stdout(io.StringIO()):
                level, judged_by, result = judge(words[row["report"]])
            if version != "rules" and not model_is_there():
                sys.exit("The model has gone. Nothing was noted for this report; run it again.")
            answer = {
                "version": version,
                "report": row["report"],
                "harm": row["harm"],
                "level": level,
                "sent": level in ("HIGH", "CRITICAL"),
                "judged_by": judged_by,
                "seconds": round(time.time() - began, 1),
            }
            out.write(json.dumps(answer) + "\n")
            out.flush()
            said.write(json.dumps({**answer, "result": result}, ensure_ascii=False) + "\n")
            said.flush()
            if version != "rules":
                print(row["report"], answer["level"], answer["seconds"], "s", flush=True)


def count(name: str) -> dict[str, dict[str, int]]:
    """For each version: how many reports with and without harm reach a person."""
    result: dict[str, dict[str, int]] = {}
    for (version, _), a in answers(name).items():
        c = result.setdefault(version, dict.fromkeys(("harm", "harm sent", "no harm"), 0))
        group = "harm" if a["harm"] else "no harm"
        c[group] += 1
        c[f"{group} sent"] = c.get(f"{group} sent", 0) + a["sent"]
        c["judged by rules"] = c.get("judged by rules", 0) + (a["judged_by"] == "rules")
    for c in result.values():
        c["right"] = c["harm sent"] + c["no harm"] - c.get("no harm sent", 0)
    return result


def passes(counted: dict[str, dict[str, int]], version: str = "after") -> list[bool]:
    mine = counted[version]
    return [
        mine["harm sent"] >= PASS_MARKS["harm sent"],
        mine["no harm sent"] <= PASS_MARKS["no harm sent"],
        all(mine["right"] > c["right"] for v, c in counted.items() if v != version),
    ]


if __name__ == "__main__":
    command, *rest = sys.argv[1:]
    if command in ("pick", "pick-again"):
        path = SAMPLE if command == "pick" else SAMPLE_2
        rows = ",\n".join(json.dumps(r) for r in (pick() if path == SAMPLE else pick_again()))
        path.write_text(f"[\n{rows}\n]\n", encoding="utf-8", newline="\n")
    elif command == "run":
        run(*rest)
    else:
        counted = count(rest[0])
        for version, numbers in counted.items():
            print(version, numbers)
        if rest[0][:4] == "test" and len(answers(rest[0])) == 3 * len(sample(rest[0])):
            print("pass marks 1, 2, 3:", passes(counted))
