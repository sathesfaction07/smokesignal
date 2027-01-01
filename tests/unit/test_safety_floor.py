import io
import json
import sys
from unittest.mock import patch

import pytest

from agents import review_analyzer
from agents.review_analyzer import _keyword_scan, _reviews_for_prompt, analyze_reviews_data

GOOD = {"title": "Good", "body": "It works well and I am happy with it.", "rating": 5.0}
FIRE = {"title": "Good, but", "body": "It caught fire while charging.", "rating": 4.0}


def reviews(*bodies, rating=4.0):
    return [{"title": "", "body": b, "rating": rating} for b in bodies]


def judge(items, ai=None):
    """The whole pipeline, with the AI's reply given or the AI out of reach."""
    reply = {"side_effect": RuntimeError("down")} if ai is None else {"return_value": ai}
    with (
        patch.object(review_analyzer, "_call_nova_micro", side_effect=RuntimeError("down")),
        patch.object(review_analyzer, "_call_haiku", **reply) as haiku,
        patch.object(review_analyzer, "_sns"),
        patch.object(review_analyzer, "_cw"),
    ):
        return analyze_reviews_data({"asin": "X", "reviews": items}), haiku


class TestOneSeriousReport:
    def test_one_fire_among_many_good_reviews_reaches_a_person(self):
        result, _ = judge([FIRE] + [GOOD] * 40)
        assert result["decision"] == "FLAG_FOR_REVIEW"
        assert result["primary_concern"] == "safety"
        assert result["assessment"]["is_life_safety_risk"] is True

    def test_the_ai_cannot_wave_a_fire_through(self):
        low = json.dumps({"level": "LOW", "primary_concern": "none", "reasoning": "Mostly good."})
        result, _ = judge([FIRE] + [GOOD] * 40, ai=low)
        assert result["assessment"]["level"] == "HIGH"
        assert result["assessment"]["reasoning"].startswith("Raised from LOW to HIGH")

    def test_an_opinion_alone_alerts_nobody(self):
        critical = json.dumps({"level": "CRITICAL", "primary_concern": "safety"})
        result, _ = judge([GOOD] * 5, ai=critical)
        assert result["decision"] == "MONITOR"
        assert result["assessment"]["reasoning"].startswith("Held at MEDIUM, the AI said CRITICAL")

    def test_the_ai_is_shown_the_words_themselves(self):
        _, haiku = judge([FIRE] + [GOOD] * 5, ai='{"level": "HIGH"}')
        assert "It caught fire while charging." in haiku.call_args[0][1]

    def test_two_separate_incidents_are_critical(self):
        items = [FIRE, *reviews("The plug gave me an electric shock."), *[GOOD] * 40]
        assert judge(items)[0]["decision"] == "FLAG_FOR_REMOVAL"

    def test_a_worry_is_watched(self):
        assert judge(reviews("This looks dangerous.") + [GOOD] * 40)[0]["decision"] == "MONITOR"


class TestUnusableAIReply:
    @pytest.mark.parametrize("reply", ['{"wrong_structure": true}', '{"level": "FINE"}', "no"])
    def test_a_reply_without_a_valid_level_never_approves(self, reply):
        result, _ = judge([FIRE] * 3, ai=reply)
        assert result["assessment"]["level"] == "CRITICAL"
        assert result["assessment"]["assessed_by"] == "rules"


class TestShareOfComplaints:
    def test_two_mild_complaints_in_four_are_not_critical(self):
        items = reviews("The box was dented.", "It is overpriced.") + [GOOD] * 2
        assert _keyword_scan(items)["severity"] == "WARNING"

    def test_mild_complaints_alone_stop_at_high(self):
        assert _keyword_scan(reviews(*["The box was dented."] * 9) + [GOOD])["severity"] == "HIGH"

    def test_a_pattern_of_faults_is_critical(self):
        items = reviews(*["It stopped working."] * 4) + [GOOD] * 6
        assert _keyword_scan(items)["severity"] == "CRITICAL"


class TestReviewsNobodyRead:
    def test_an_unreadable_review_is_not_approved_by_the_rules(self):
        items = reviews("Die Lampe ist wirklich sehr schön und gut verarbeitet", rating=5.0)
        result, _ = judge(items)
        assert result["decision"] == "MONITOR"
        assert "cannot read" in result["assessment"]["reasoning"]

    def test_no_reviews_is_not_approval(self):
        with pytest.raises(ValueError, match="no reviews"):
            analyze_reviews_data({"asin": "X", "reviews": []})

    def test_a_missing_rating_does_not_count_as_zero_stars(self):
        items = [GOOD, {"title": "", "body": "Good value for the price", "rating": None}]
        assert judge(items)[0]["review_stats"]["avg_rating"] == 5.0


class TestWhatTheModelSees:
    def test_a_late_fire_report_is_put_first(self):
        long = {"title": "Fine", "body": "It is good. " * 60, "rating": 5.0}
        text = _reviews_for_prompt([long] * 200 + [FIRE])
        assert text.index("It caught fire") < 200
        assert "more reviews left out for length" in text

    def test_every_review_is_sent_when_they_fit(self):
        text = _reviews_for_prompt([GOOD] * 20 + [FIRE])
        assert text.count("Rating:") == 21
        assert "left out" not in text


class TestLocalMode:
    def test_nothing_reaches_aws(self, monkeypatch):
        monkeypatch.setattr(review_analyzer, "_local_mode", True)
        result = analyze_reviews_data({"asin": "X", "reviews": [FIRE, GOOD]})
        assert result["decision"] == "FLAG_FOR_REVIEW"
        assert result["assessment"]["why_rules"] == "local mode"
        assert "No email sent (local mode)" in result["actions_taken"][0]

    def test_a_missing_topic_is_reported_not_guessed(self, monkeypatch):
        monkeypatch.setattr(review_analyzer, "SNS_TOPIC_ARN", "")
        assert "SNS_TOPIC_ARN is not set" in judge([FIRE])[0]["actions_taken"][0]


def test_an_old_windows_console_does_not_stop_the_analysis(monkeypatch):
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))
    assert judge([FIRE])[0]["decision"] == "FLAG_FOR_REVIEW"
