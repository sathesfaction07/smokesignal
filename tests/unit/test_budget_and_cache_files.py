import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from config import MODEL_ID_AGENT
from monitoring import daily_cache
from monitoring.token_tracker import BudgetExceededError, TokenTracker


def test_a_restart_does_not_hand_out_a_fresh_budget():
    TokenTracker(remember=True).record(MODEL_ID_AGENT, 1_000_000, 0)
    with pytest.raises(BudgetExceededError):
        TokenTracker(remember=True).check_budget()


def test_results_saved_at_the_same_time_are_all_kept():
    with ThreadPoolExecutor(16) as pool:
        list(pool.map(lambda i: daily_cache.save_result(f"A{i}", "US", {"n": i}), range(60)))
    assert all(daily_cache.get_cached_result(f"A{i}", "US") == {"n": i} for i in range(60))


def test_a_damaged_cache_file_is_ignored():
    daily_cache.save_result("A1", "US", {"n": 1})
    daily_cache._cache_file().write_text('{"A1_US": {"n"', encoding="utf-8")
    assert daily_cache.get_cached_result("A1", "US") is None
    daily_cache.save_result("A2", "US", {"n": 2})
    assert json.loads(daily_cache._cache_file().read_text(encoding="utf-8")) == {"A2_US": {"n": 2}}
