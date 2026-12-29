import json

import pytest

import app as web
from agents import review_analyzer
from monitoring import daily_cache

FIRE = {"title": "", "body": "It caught fire while charging.", "rating": 4.0}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(review_analyzer, "_local_mode", True)
    return web.app.test_client()


def events(response):
    chunks = response.get_data(as_text=True).strip().split("\n\n")
    pairs = [chunk.split("\n", 1) for chunk in chunks]
    return [(a.removeprefix("event: "), json.loads(b.removeprefix("data: "))) for a, b in pairs]


def page(asin, marketplace="US", reviews=(FIRE,)):
    data = {"product_name": "Thing", "marketplace": "amazon.com", "reviews": list(reviews)}
    return {"asin": asin, "success": True, "data": data}


class TestMarketplace:
    @pytest.mark.parametrize("sent", ["DE", "amazon.de", "www.amazon.de"])
    def test_the_chosen_marketplace_is_the_one_fetched(self, client, monkeypatch, sent):
        asked = []

        def fetch(asins, marketplace):
            asked.append(marketplace)
            yield page(asins[0])

        monkeypatch.setattr(web, "fetch_reviews_streaming", fetch)
        client.post("/analyze", json={"asins": "B08RWPHMZF", "marketplace": sent}).get_data()
        assert asked == ["DE"]

    def test_every_marketplace_on_the_page_is_known(self):
        html = open("static/index.html", encoding="utf-8").read()
        offered = [part.split('"')[0] for part in html.split('<option value="')[1:]]
        assert len(offered) == 25
        assert all(web.marketplace_code(domain) for domain in offered)

    def test_an_unknown_marketplace_is_refused(self, client):
        reply = client.post("/analyze", json={"asins": "B08RWPHMZF", "marketplace": "XX"})
        assert reply.status_code == 400


class TestBadRequests:
    @pytest.mark.parametrize("body", ["not json", "[]", "null", '{"asins": null}'])
    def test_a_bad_request_gets_400(self, client, body):
        reply = client.post("/analyze", data=body, content_type="application/json")
        assert reply.status_code == 400

    def test_ordinary_words_are_not_product_codes(self):
        assert web._parse_asin_input("headphones B08RWPHMZF battery-set") == ["B08RWPHMZF"]

    def test_links_and_old_book_codes_work(self):
        text = "https://www.amazon.com/dp/b0gxyh3b95#reviews, 030640615X"
        assert web._parse_asin_input(text) == ["B0GXYH3B95", "030640615X"]


class TestWhenThingsBreak:
    def test_a_browser_that_will_not_start_is_reported_for_every_product(self, client, monkeypatch):
        def fetch(asins, marketplace):
            raise RuntimeError("Chrome not found")
            yield

        monkeypatch.setattr(web, "fetch_reviews_streaming", fetch)
        got = events(client.post("/analyze", json={"asins": "B08RWPHMZF B09V3KXJPB"}))
        assert [name for name, _ in got] == ["start", "error", "error", "done"]
        assert "Chrome not found" in got[1][1]["error"]
        assert got[-1][1]["failed"] == 2

    def test_one_failure_does_not_stop_the_rest(self, client, monkeypatch):
        def fetch(asins, marketplace):
            yield page(asins[0], reviews=())
            yield page(asins[1])

        monkeypatch.setattr(web, "fetch_reviews_streaming", fetch)
        got = events(client.post("/analyze", json={"asins": "B08RWPHMZF B09V3KXJPB"}))
        names = [name for name, _ in got if name != "progress"]
        assert names == ["start", "error", "result", "done"]


class TestCaching:
    def run(self, client, monkeypatch):
        monkeypatch.setattr(web, "fetch_reviews_streaming", lambda a, m: iter([page(a[0])]))
        client.post("/analyze", json={"asins": "B08RWPHMZF"}).get_data()
        return daily_cache.get_cached_result("B08RWPHMZF", "US")

    def test_a_result_is_kept_for_the_day(self, client, monkeypatch):
        assert self.run(client, monkeypatch)["decision"] == "FLAG_FOR_REVIEW"

    def test_a_stand_in_result_from_an_outage_is_not_kept(self, client, monkeypatch):
        monkeypatch.setattr(review_analyzer, "_local_mode", False)  # AWS is unreachable in tests
        assert self.run(client, monkeypatch) is None
