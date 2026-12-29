"""
monitoring/daily_cache.py — Same-day result caching.

Caches processed ASIN results for the current calendar date.
On a new day, all previous files are deleted. Writes are atomic and locked within one process;
two servers sharing one folder could still overwrite each other's last result.
"""

import json
import os
import threading
from datetime import date
from pathlib import Path

CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"
_lock = threading.RLock()


def read_json(path: Path) -> dict:
    """The file's contents, or nothing if it is missing or unreadable."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path: Path, data: dict):
    """Write to a temporary file, then swap it in, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def _cache_file() -> Path:
    """Get today's cache file path."""
    return CACHE_DIR / f"results_{date.today().isoformat()}.json"


def _purge_old_caches():
    """Delete all cache files except today's."""
    today = date.today().isoformat()
    if CACHE_DIR.exists():
        for pattern in ("results_*.json", "spend_*.json"):
            for f in CACHE_DIR.glob(pattern):
                if today not in f.name:
                    f.unlink(missing_ok=True)
                    print(f"[Cache] Purged old cache: {f.name}")


def get_cached_result(asin: str, marketplace: str) -> dict | None:
    """Get a cached result for an ASIN if it was processed today."""
    with _lock:
        _purge_old_caches()
        return read_json(_cache_file()).get(f"{asin}_{marketplace}")


def save_result(asin: str, marketplace: str, result: dict):
    """Save a processed result to today's cache."""
    with _lock:
        cache = read_json(_cache_file())
        cache[f"{asin}_{marketplace}"] = result
        write_json(_cache_file(), cache)
