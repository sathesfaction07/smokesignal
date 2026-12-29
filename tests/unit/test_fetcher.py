import pytest

from agents.review_fetcher import _open_tabs, _stars, _whole_number


@pytest.mark.parametrize(
    "text, stars",
    [
        ("4.5 out of 5 stars", 4.5),
        ("4,5 von 5 Sternen", 4.5),
        ("5つ星のうち4.0", 4.0),
        ("no rating", None),
        ("", None),
    ],
)
def test_ratings_in_other_languages(text, stars):
    assert _stars(text) == stars


@pytest.mark.parametrize(
    "text, count", [("1,234 ratings", 1234), ("1.234 Bewertungen", 1234), ("7 ratings", 7), ("", 0)]
)
def test_review_counts_in_other_languages(text, count):
    assert _whole_number(text) == count


def test_each_tab_is_noted_as_it_opens():
    class Driver:
        opened = 0
        loaded = {}

        @property
        def switch_to(self):
            return self

        def new_window(self, kind):
            self.opened += 1

        @property
        def current_window_handle(self):
            return f"tab{self.opened}"

        def execute_script(self, script, url):
            self.loaded[self.current_window_handle] = url

    driver = Driver()
    tabs = _open_tabs(driver, "www.amazon.de", ["A1", "A2"])
    assert tabs == {"A1": "tab1", "A2": "tab2"}
    assert driver.loaded["tab2"] == "https://www.amazon.de/dp/A2"
