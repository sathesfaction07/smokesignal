"""The AI that reads each review, with its answers given."""

import json

import pytest

from agents import reader, review_analyzer
from agents.review_analyzer import analyze_reviews_data, run_triage

FENCE = {"title": "", "body": "The pedal stuck and my car went through the fence.", "rating": 4.0}
FIRE = {"title": "", "body": "It caught fire while charging.", "rating": 1.0}
GOOD = {"title": "Good", "body": "It works well and I am happy with it.", "rating": 5.0}


def said(harm="none", came_about="happened", could_hurt=False):
    answer = {"what_happened": "It hit a fence", "came_about": came_about}
    return json.dumps({**answer, "harm": harm, "could_hurt": could_hurt})


HIT = "it hit a wall, a fence, a pole, a curb or another object"
HURT = "a person was hurt, got ill or died"
STALLED = "it stopped, stalled or lost power"
BROKE = "a part cracked, broke, leaked, came loose, fell off or went off by itself"


def picked(*events):
    return json.dumps({"took_place": events})


@pytest.fixture
def ai(monkeypatch):
    """Call it with the reader's first answers, in order. The second look agrees unless told
    otherwise with `second`. The other two stages get `judge`'s answer."""

    def start(*answers, second=picked(HIT), judge='{"level": "LOW", "patterns": []}'):
        asked, waiting = [], list(answers)

        def answer(instructions, message, shape):
            if shape is not reader.SHAPE:
                return second
            asked.append(message)
            reply = waiting.pop(0) if len(waiting) > 1 else waiting[0]
            if isinstance(reply, Exception):
                raise reply
            return reply

        monkeypatch.setattr(review_analyzer, "_ask_reader", answer)
        monkeypatch.setattr(review_analyzer, "_converse", lambda *a, **k: judge)
        return asked

    return start


def test_harm_in_words_the_rules_do_not_know_reaches_a_person(ai):
    assert run_triage([FENCE])["safety_floor"] == "LOW"  # no AI can be reached here
    ai(said("crash"))
    result = analyze_reviews_data({"reviews": [FENCE]})
    assert result["decision"] == "FLAG_FOR_REVIEW"
    assert result["safety_quotes"] == [FENCE["body"]]


def test_it_reads_only_what_the_rules_have_not_settled_and_takes_nothing_back(ai):
    asked = ai(said("none"))
    triage = run_triage([FIRE, GOOD])
    assert len(asked) == 1 and "caught fire" not in asked[0]
    assert (triage["safety_incidents"], triage["read_by_ai"]) == (1, 1)


@pytest.mark.parametrize("came_about", ["nearly", "feared", "denied"])
def test_a_near_miss_or_a_fear_is_not_harm(ai, came_about):
    ai(said("crash", came_about, could_hurt=True))
    triage = run_triage([FENCE])
    assert (triage["safety_incidents"], triage["safety_floor"]) == (0, "MEDIUM")


def test_a_dangerous_fault_is_watched_but_does_not_count_as_many_complaints(ai):
    ai(said(could_hurt=True))
    assert run_triage([GOOD] * 10)["severity"] == "WARNING"


@pytest.mark.parametrize("level", review_analyzer.LEVELS)
@pytest.mark.parametrize(("harm", "sent"), [("crash", True), ("none", False)])
def test_for_one_report_only_the_reading_decides_who_is_alerted(ai, level, harm, sent):
    """scripts/measure_ai.py relies on this: it leaves out the two later stages."""
    ai(said(harm, could_hurt=True), judge=json.dumps({"level": level, "patterns": ["x"]}))
    result = analyze_reviews_data({"reviews": [FENCE]})
    assert (result["assessment"]["level"] in ("HIGH", "CRITICAL")) is sent


def test_one_useless_answer_does_not_stop_the_reading(ai):
    ai("no idea", said("crash"))
    triage = run_triage([GOOD, FENCE])
    assert (triage["safety_incidents"], triage["read_by_ai"]) == (1, 1)


def test_an_ai_that_is_down_is_asked_once(ai):
    asked = ai(RuntimeError("down"))
    assert run_triage([GOOD] * 20)["read_by_ai"] == 0
    assert len(asked) == 1


def test_another_language_is_no_longer_unread(ai):
    german = {"title": "", "body": "Die Lampe ist wirklich sehr schön verarbeitet", "rating": 5.0}
    ai(said())
    assert run_triage([german])["unread_reviews"] == 0


def test_complaints_are_read_first_when_there_are_too_many(ai, monkeypatch):
    monkeypatch.setattr(review_analyzer, "MAX_READS", 1)
    asked = ai(said())
    run_triage([GOOD, {"title": "", "body": "It stopped working.", "rating": 2.0}])
    assert len(asked) == 1 and "stopped working" in asked[0]


@pytest.mark.parametrize("reply", ["no", '{"harm": "alien"}', '{"harm": "none"}'])
def test_an_answer_outside_the_form_is_refused(reply):
    with pytest.raises(ValueError):
        reader.read(GOOD, lambda *_: reply)


def read(*replies):
    """What the reader makes of these answers, and how many questions it asked."""
    waiting = list(replies)
    answer = reader.read(FENCE, lambda *_: waiting.pop(0))
    assert not waiting, "every answer was asked for"
    return answer


def test_harm_needs_a_second_look():
    assert read(said("crash"), picked(HIT))["harm"] == "crash"


def test_a_breakdown_that_was_taken_for_a_crash_is_a_dangerous_fault():
    answer = read(said("crash"), picked(STALLED, BROKE))
    assert (answer["harm"], answer["could_hurt"]) == ("none", True)


def test_harm_counts_even_if_something_harmless_is_picked_first():
    assert read(said("crash"), picked(STALLED, HURT))["harm"] == "injury"


@pytest.mark.parametrize("second", ["no idea", "{}", picked(), picked("aliens"), picked({})])
def test_without_a_usable_second_look_a_person_still_gets_to_see_it(second):
    assert read(said("crash"), second)["harm"] == "crash"


def test_no_second_look_when_the_first_finds_no_harm():
    assert read(said("crash", "nearly"))["harm"] == "none"


def test_an_engine_that_died_alerts_nobody(ai):
    ai(said("crash"), second=picked(STALLED))
    triage = run_triage([FENCE])
    assert (triage["safety_incidents"], triage["safety_floor"]) == (0, "MEDIUM")


def test_the_answers_used_in_these_tests_are_on_the_list():
    assert {HIT, HURT} <= set(reader.EVENTS) and {STALLED, BROKE} <= set(reader.HARMLESS)
    assert set(reader.EVENTS.values()) == set(reader.HARM)
