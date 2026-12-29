"""What the demo in the README shows: three products through the real pipeline, AI switched off.

With the paid AI out of reach, the pipeline uses its own rules, and no alert is emailed.
From the repository: python docs/demo/run.py > docs/demo/run.json
"""

import contextlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agents import review_analyzer  # noqa: E402


def switched_off(*_args, **_kwargs):
    raise RuntimeError("the paid AI is switched off for this demo")


review_analyzer._call_nova_micro = switched_off
review_analyzer._call_haiku = switched_off
review_analyzer._send_sns_alert = lambda subject, message: f"would email: {subject}"
review_analyzer._publish_cw_metric = lambda name, value: "not sent"


def product(name, stars_and_words):
    return {
        "asin": "INVENTED",
        "product_name": name,
        "reviews": [{"rating": s, "title": t, "body": b} for s, t, b in stars_and_words],
    }


HAPPY = ["It fits well and the sound is clear.", "Good for long calls, and they look great."]
HEADPHONES = product("Headphones", [
    (5, "Great sound", "Clear and comfortable. Very happy."),
    (4, "Good, with one worry", "Lovely sound, but one caught fire while charging."),
    (5, "Perfect", "Exactly what I wanted."),
    (4, "Nice", "Good fit for long calls."),
    *[(5 if i % 3 else 4, "Happy", HAPPY[i % 2]) for i in range(16)],
])
LAMP = product("Desk lamp", [
    (5, "Bright", "Lights the whole desk."),
    (4, "Good", "Easy to put together."),
    (3, "Slow post", "Came a week late, but the lamp is fine."),
    (5, "Lovely", "Looks great in my room."),
])

if __name__ == "__main__":
    sample = json.loads((ROOT / "sample_data/product_reviews_us.json").read_text(encoding="utf-8"))
    out = {}
    for item in (sample[0], HEADPHONES, LAMP):
        with contextlib.redirect_stdout(sys.stderr):
            out[item["product_name"]] = {
                "reviews": item["reviews"], **review_analyzer.analyze_reviews_data(item)
            }
    print(json.dumps(out, indent=1, ensure_ascii=False))
