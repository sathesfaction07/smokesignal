"""
monitoring/token_tracker.py — Active token usage tracking + budget guard.

Tracks every model invocation, calculates costs in real-time,
and enforces a daily budget limit to prevent cost overruns.

CloudWatch metrics published:
  - TokensUsedTotal (daily cumulative)
  - CostUSD (daily cumulative)
  - BudgetUtilizationPct (0-100)

The budget is checked before each call, on what earlier calls really cost. So the last call before
the cap can pass it by that one call, a fraction of a cent.
"""

import logging
import os
import threading
from datetime import date
from pathlib import Path

from config import CLOUDWATCH_NAMESPACE, PRICING
from monitoring import daily_cache
from monitoring.aws import LazyClient

logger = logging.getLogger("smokesignal.finops")

# Daily budget in USD — prevents runaway costs
DAILY_BUDGET_USD = float(os.environ.get("DAILY_BUDGET_USD", "1.00"))


class BudgetExceededError(Exception):
    """Raised when daily token budget is exceeded."""
    pass


class TokenTracker:
    """Tracks token usage, costs, and enforces budget limits.

    With remember=True the day's spend is kept on disk, so restarting the server does not hand
    out a fresh budget.
    """

    def __init__(self, remember: bool = False):
        self.usage = []
        self._today = date.today()
        self._remember = remember
        self._lock = threading.RLock()
        self._cw = LazyClient("cloudwatch")
        if remember:
            self.usage = daily_cache.read_json(self._spend_file()).get("usage", [])

    @staticmethod
    def _spend_file() -> Path:
        return daily_cache.CACHE_DIR / f"spend_{date.today().isoformat()}.json"

    def _reset_if_new_day(self):
        """Auto-reset on calendar day change."""
        if date.today() != self._today:
            logger.info(f"New day detected, resetting tracker (previous: ${self.total_cost:.4f})")
            self.usage.clear()
            self._today = date.today()

    def record(self, model_id: str, input_tokens: int, output_tokens: int) -> float:
        """Record a model invocation and return its cost."""
        with self._lock:
            return self._record(model_id, input_tokens, output_tokens)

    def _record(self, model_id: str, input_tokens: int, output_tokens: int) -> float:
        self._reset_if_new_day()

        pricing = PRICING.get(model_id, {"input": 0.001, "output": 0.005})
        cost = (input_tokens / 1000) * pricing["input"] + (output_tokens / 1000) * pricing["output"]

        self.usage.append({
            "model": model_id,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": cost,
        })
        if self._remember:
            daily_cache.write_json(self._spend_file(), {"usage": self.usage})

        logger.info(f"Token usage: {model_id.split('.')[-1]} | "
                    f"in={input_tokens} out={output_tokens} | "
                    f"cost=${cost:.5f} | daily_total=${self.total_cost:.4f}")

        return cost

    @property
    def total_cost(self) -> float:
        return sum(u["cost_usd"] for u in self.usage)

    @property
    def total_tokens(self) -> int:
        return sum(u["input_tokens"] + u["output_tokens"] for u in self.usage)

    @property
    def budget_remaining(self) -> float:
        return max(0.0, DAILY_BUDGET_USD - self.total_cost)

    @property
    def budget_utilization_pct(self) -> float:
        if DAILY_BUDGET_USD <= 0:
            return 100.0
        return min(100.0, (self.total_cost / DAILY_BUDGET_USD) * 100)

    def check_budget(self):
        """Raise BudgetExceededError if daily budget is exhausted."""
        self._reset_if_new_day()
        if self.total_cost >= DAILY_BUDGET_USD:
            raise BudgetExceededError(
                f"Daily budget of ${DAILY_BUDGET_USD:.2f} exceeded "
                f"(spent: ${self.total_cost:.4f}). "
                f"Processing halted to prevent cost overrun."
            )

    def publish_metrics(self):
        """Publish token and cost metrics to CloudWatch."""
        try:
            self._cw.put_metric_data(
                Namespace=CLOUDWATCH_NAMESPACE,
                MetricData=[
                    {"MetricName": "TokensUsedTotal", "Value": self.total_tokens, "Unit": "Count"},
                    {"MetricName": "CostUSD", "Value": self.total_cost, "Unit": "None"},
                    {
                        "MetricName": "BudgetUtilizationPct",
                        "Value": self.budget_utilization_pct,
                        "Unit": "Percent",
                    },
                ],
            )
            logger.info(
                f"CloudWatch metrics published: tokens={self.total_tokens}, "
                f"cost=${self.total_cost:.4f}"
            )
        except Exception as e:
            logger.warning(f"CloudWatch publish failed (non-fatal): {e}")

    def summary(self) -> str:
        return (f"Tokens: {self.total_tokens:,} | Cost: ${self.total_cost:.4f} | "
                f"Budget: {self.budget_utilization_pct:.0f}% used")


# Singleton instance — shared across the application
tracker = TokenTracker(remember=True)
