"""
agents/ollama.py — Asks a free model that runs on this computer, so no review ever leaves it.

Needs Ollama (https://ollama.com) and the model: ollama pull qwen3:8b
"""

import json
import urllib.error
import urllib.request

from config import OLLAMA_MODEL, OLLAMA_TIMEOUT, OLLAMA_URL

CONTEXT = 4096  # tokens for the instructions, the reviews and the answer
MAX_PROMPT_CHARS = 9_000  # review text that fits in them

# This computer only: a proxy set for the internet must not get the reviews.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ask(user_message: str, max_tokens: int, system_prompt: str = "", shape="json") -> str:
    """The model's answer, as JSON. `shape` can be a JSON schema it has to follow."""
    messages = [{"role": "user", "content": user_message}]
    if system_prompt:
        messages.insert(0, {"role": "system", "content": system_prompt})
    body = {
        "model": OLLAMA_MODEL,
        "stream": False,
        "think": False,
        "truncate": False,  # say so when the reviews don't fit; never cut them quietly
        "format": shape,
        "options": {"temperature": 0, "num_ctx": CONTEXT, "num_predict": max_tokens},
        "messages": messages,
    }
    request = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with _opener.open(request, timeout=OLLAMA_TIMEOUT) as response:
            return json.load(response)["message"]["content"].strip()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise RuntimeError(f"get the model first: ollama pull {OLLAMA_MODEL}") from e
        raise RuntimeError(f"Ollama said {e.code}: {e.read(300).decode(errors='replace')}") from e
    except TimeoutError as e:
        raise RuntimeError(f"the model took over {OLLAMA_TIMEOUT:.0f} seconds") from e
    except urllib.error.URLError as e:
        raise RuntimeError("Ollama is not running. Start it with: ollama serve") from e
