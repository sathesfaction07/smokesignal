"""The free AI on this computer, against a small server that answers like Ollama."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import check
from agents import ollama, review_analyzer
from agents.review_analyzer import analyze_reviews_data

REVIEWS = {"asin": "X", "reviews": [{"title": "", "body": "It is fine.", "rating": 5.0}]}


@pytest.fixture
def server(monkeypatch):
    """Call it with the replies to give: (status, text) each. It returns what was asked."""
    started = []

    def start(*replies):
        asked, waiting = [], list(replies)

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802 -- the name http.server looks for
                asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                status, text = waiting.pop(0) if len(waiting) > 1 else waiting[0]
                body = {"message": {"content": text}} if status == 200 else {"error": text}
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def log_message(self, *args):
                pass

        http = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        started.append(http)
        monkeypatch.setattr(ollama, "OLLAMA_URL", f"http://127.0.0.1:{http.server_port}")
        review_analyzer.use_ollama()
        return asked

    yield start
    for http in started:
        http.shutdown()
        http.server_close()


def test_it_never_cuts_the_reviews_quietly(server):
    asked = server((200, "{}"))
    ollama.ask("Judge this", 50, "You judge.")
    assert asked[0]["truncate"] is False
    assert [m["role"] for m in asked[0]["messages"]] == ["system", "user"]
    assert asked[0]["options"]["num_predict"] == 50


def test_ollama_not_running_leaves_it_to_the_rules():
    review_analyzer.use_ollama()
    with pytest.raises(RuntimeError, match="ollama serve"):
        ollama.ask("Judge this", 50)
    assert analyze_reviews_data(REVIEWS)["assessment"]["assessed_by"] == "rules"


def test_a_missing_model_is_named(server):
    server((404, "model not found"))
    with pytest.raises(RuntimeError, match="ollama pull qwen3:8b"):
        ollama.ask("Judge this", 50)


def test_too_much_text_is_an_error_not_a_guess(server):
    server((400, "the input exceeds the context length"))
    with pytest.raises(RuntimeError, match="exceeds the context length"):
        ollama.ask("Judge this", 50)


def test_no_email_and_no_aws(server):
    reading = {"what_happened": "Fire", "did_it_happen": "yes", "harm": "fire", "could_hurt": True}
    server((200, json.dumps({**reading, "level": "HIGH", "patterns": []})))
    result = analyze_reviews_data(REVIEWS)  # a call to AWS would raise, see conftest.py
    assert result["decision"] == "FLAG_FOR_REVIEW"
    assert result["assessment"]["assessed_by"] == "ai"
    assert "No email sent (the free AI runs without AWS)" in result["actions_taken"][0]


def test_check_can_use_it(server, tmp_path, capsys):
    asked = server((200, '{"level": "LOW", "patterns": []}'))
    file = tmp_path / "products.json"
    file.write_text(json.dumps([REVIEWS]), encoding="utf-8")
    assert check.main([str(file), "--ollama"]) == 0
    assert asked and "LOW: APPROVE" in capsys.readouterr().out
