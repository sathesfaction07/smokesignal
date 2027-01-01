"""
app.py — Flask web server for Smokesignal.

Endpoints:
  GET  /           — Serves the frontend (static/index.html)
  POST /analyze    — SSE streaming endpoint for real-time analysis
"""

import json
import logging
import os
import re as _re

from flask import Flask, Response, request, send_from_directory

from agents.review_analyzer import (
    ai_names,
    build_result,
    run_action_decision,
    run_pattern_analysis,
    run_safety_assessment,
    run_triage,
)
from agents.review_fetcher import fetch_reviews_streaming
from config import marketplace_code
from monitoring.daily_cache import get_cached_result, save_result
from monitoring.logger import setup_logging

# Initialize structured logging
setup_logging("INFO")
logger = logging.getLogger("smokesignal.server")


# An ASIN is 10 characters: B and nine letters or digits, or for older books an ISBN-10.
# Requiring a digit keeps ordinary ten-letter words out.
_ASIN_PATTERN = _re.compile(r"\b(B(?=[A-Z0-9]*\d)[A-Z0-9]{9}|\d{9}[\dX])\b")
_URL_ASIN_PATTERN = _re.compile(
    r"/(?:dp|product-reviews|gp/product|gp/aw/d)/([A-Z0-9]{10})\b", _re.IGNORECASE
)
MAX_ASINS = 50


def _parse_asin_input(raw: str) -> list[str]:
    """
    Flexible ASIN parser. Accepts:
      - Single ASIN: B0GXYH3B95
      - Comma-separated: B0GXYH3B95, B07XJ8C8F7
      - Newline/space-separated: B0GXYH3B95\nB07XJ8C8F7
      - Full URLs: https://www.amazon.com/dp/B0GXYH3B95#customer-reviews
      - Mixed: B0GXYH3B95, https://amazon.com/dp/B07XJ8C8F7
    Returns deduplicated list of valid 10-char ASINs.
    """
    asins = []
    # Split on commas, newlines, spaces, tabs
    tokens = _re.split(r'[,\s]+', raw.strip())
    for token in tokens:
        if not token:
            continue
        # Try extracting ASIN from URL first
        url_match = _URL_ASIN_PATTERN.search(token)
        if url_match:
            asins.append(url_match.group(1).upper())
            continue
        # Try matching bare ASIN (10 alphanumeric chars)
        asin_match = _ASIN_PATTERN.search(token.upper())
        if asin_match:
            asins.append(asin_match.group(1))
    # Deduplicate while preserving order
    seen = set()
    result = []
    for a in asins:
        if a not in seen:
            seen.add(a)
            result.append(a)
    return result


app = Flask(__name__, static_folder="static")


def _format_result(raw: dict) -> dict:
    """Format analyzer output for the frontend."""
    stats = raw.get("review_stats", {})
    safety = raw.get("assessment", raw.get("safety_assessment", {}))
    product = raw.get("product", {})

    return {
        "asin":               product.get("asin", "UNKNOWN"),
        "product_name":       product.get("name", "Unknown Product"),
        "marketplace_domain": product.get("marketplace", "amazon.com"),
        "total_reviews":      stats.get("total", 0),
        "avg_rating":         stats.get("avg_rating", 0.0),
        "negative_count":     stats.get("negative_count", 0),
        "category_breakdown": stats.get("category_breakdown", {}),
        "patterns":           raw.get("patterns", []),
        "risk_level":         safety.get("level", "LOW"),
        "primary_concern":    safety.get("primary_concern", "none"),
        "positive_observations": safety.get("positive_observations", ""),
        "negative_observations": safety.get("negative_observations", ""),
        "reasoning":          safety.get("reasoning", ""),
        "is_life_safety_risk": safety.get("is_life_safety_risk", False),
        "assessed_by":        safety.get("assessed_by", "ai"),
        "why_rules":          safety.get("why_rules", ""),
        "safety_quotes":      raw.get("safety_quotes", []),
        "unread_reviews":     stats.get("unread_reviews", 0),
        "decision":           raw.get("decision", "APPROVE"),
        "actions_taken":      raw.get("actions_taken", []),
    }


def _event(name: str, **data) -> str:
    """One server-sent event."""
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/analyze", methods=["POST"])
def analyze():
    """SSE streaming endpoint. Processes ASINs one by one with progress events."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return Response("Send JSON with asins and marketplace", status=400)
    asins = _parse_asin_input(str(data.get("asins") or ""))
    marketplace = marketplace_code(data.get("marketplace", "US"))

    if not asins:
        return Response("No ASINs provided", status=400)
    if len(asins) > MAX_ASINS:
        return Response(f"At most {MAX_ASINS} ASINs at once", status=400)
    if marketplace is None:
        return Response(f"Unknown marketplace: {data.get('marketplace')}", status=400)

    def generate():
        total = len(asins)
        yield _event("start", total=total)

        # Results from earlier today come first: no fetch, no cost
        waiting = []
        for asin in asins:
            cached = get_cached_result(asin, marketplace)
            if cached:
                yield _progress(asin, "cached")
                yield _event("result", **cached)
            else:
                waiting.append(asin)

        failed = 0
        answered = set()
        try:
            for fetched in fetch_reviews_streaming(waiting, marketplace) if waiting else ():
                asin = fetched["asin"]
                answered.add(asin)
                yield _progress(asin, "fetching")
                try:
                    yield from _analyze_one(fetched, marketplace)
                except Exception as e:
                    failed += 1
                    logger.error(f"{asin}: {e}")
                    yield _event("error", asin=asin, error=str(e))
        except Exception as e:  # the browser itself would not start, or died
            logger.error(f"Fetching stopped: {e}")
            reason = f"Could not fetch reviews: {str(e).splitlines()[0] if str(e) else 'no reason'}"
            for asin in waiting:
                if asin not in answered:
                    failed += 1
                    yield _event("error", asin=asin, error=reason)

        yield _event("done", total=total, failed=failed)

    def _progress(asin: str, status: str, agent: str | None = None) -> str:
        return _event(
            "progress",
            current=asins.index(asin) + 1,
            total=len(asins),
            asin=asin,
            status=status,
            agent=agent,
        )

    def _analyze_one(fetched: dict, marketplace: str):
        asin = fetched["asin"]
        if not fetched["success"]:
            raise RuntimeError(fetched["error"])
        review_data = fetched["data"]
        reviews = review_data.get("reviews", [])
        if not reviews:
            raise RuntimeError("No reviews found on product page")
        product_info = {
            "asin": asin,
            "name": review_data.get("product_name", "Unknown"),
            "marketplace": review_data.get("marketplace", "amazon.com"),
        }

        finder, judge = ai_names()
        yield _progress(asin, "triage", f"\U0001f4cb Triage ({finder}): Reading each review...")
        triage = run_triage(reviews)
        yield _progress(asin, "patterns", f"\U0001f52c Patterns ({finder}): Finding themes...")
        patterns = run_pattern_analysis(reviews, triage)
        yield _progress(
            asin, "safety", f"\U0001f6e1\ufe0f Assessment ({judge}): Judging the risk..."
        )
        safety = run_safety_assessment(reviews, patterns, triage)
        yield _progress(asin, "action", "\u26a1 Action: Deciding next steps...")
        actions = run_action_decision(product_info, triage, patterns, safety)

        result = _format_result(build_result(product_info, triage, patterns, safety, actions))
        # An answer the word rules gave because the AI was down is not kept: the next try
        # may get the real thing.
        if result["assessed_by"] == "ai" or result["why_rules"] == "local mode":
            save_result(asin, marketplace, result)
        yield _event("result", **result)

    return Response(generate(), mimetype="text/event-stream")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    # There is no login, and each request can spend money, so only this computer may connect
    # unless HOST says otherwise.
    host = os.environ.get("HOST", "127.0.0.1")
    print("\n--- Smokesignal ---")
    print(f"    http://localhost:{port}")
    print("    Press Ctrl+C to stop\n")
    app.run(host=host, port=port, debug=False)
