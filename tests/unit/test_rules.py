import pytest

from agents.rules import read_review
from evaluate import score


def read(text, rating=3.0):
    return read_review({"title": "", "body": text, "rating": rating})


class TestWholeWords:
    @pytest.mark.parametrize(
        "text",
        [
            "Arrived before the deadline.",
            "Helps me avoid back pain.",
            "I will be returning to this shop.",
            "The crackers were tasty.",
        ],
    )
    def test_a_keyword_inside_another_word_or_meaning_is_not_a_complaint(self, text):
        assert read(text)["categories"] == []


class TestNegation:
    @pytest.mark.parametrize(
        "text",
        [
            "It never overheated.",
            "Not dangerous at all.",
            "There are no sharp edges.",
            "It hasn't ever caught fire.",
            "Not a waste of money.",
        ],
    )
    def test_a_denied_problem_is_not_a_complaint(self, text):
        assert read(text)["categories"] == []

    @pytest.mark.parametrize(
        "text",
        [
            "I can't believe it caught fire.",
            "Not cheap, and it overheated.",
            "It never overheated until it caught fire.",
            "No idea why, but the battery exploded.",
        ],
    )
    def test_a_negative_word_elsewhere_does_not_hide_a_real_problem(self, text):
        assert read(text)["incident"]


class TestIncidentOrConcern:
    @pytest.mark.parametrize(
        "text",
        [
            "The battery exploded and my son got a shock.",
            "It burned my hand.",
            "Smoke detector did not sound during a fire.",
            "Der Akku ist explodiert.",
            "Le chargeur a pris feu.",
            "El cargador se incendió.",
            "La batteria è esplosa.",
        ],
    )
    def test_something_happened(self, text):
        assert read(text)["incident"]

    @pytest.mark.parametrize("text", ["This looks dangerous.", "The edges are sharp."])
    def test_something_might_happen(self, text):
        seen = read(text)
        assert seen["concern"] and not seen["incident"]

    def test_a_speaker_that_does_not_sound_good_is_not_a_silent_alarm(self):
        assert not read("This speaker doesn't sound great.")["incident"]


class TestReviewsTheRulesCannotRead:
    def test_another_language_is_reported_as_unread(self):
        assert read("Die Lampe ist wirklich sehr schön und gut verarbeitet")["unread_language"]
        assert read("これはとても良い製品です")["unread_language"]

    def test_plain_english_is_read(self):
        assert not read("It works well and I am happy with it")["unread_language"]

    def test_one_star_without_a_known_word_still_counts_as_unhappy(self):
        assert read("Meh.", rating=1.0)["categories"] == ["disappointment"]


def test_labelled_reviews_are_read_as_labelled():
    assert score("practice")["wrong"] == []
    assert score("held_back")["wrong"] == []
