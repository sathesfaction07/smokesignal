# ADR 002: Deterministic fallbacks for AI stages, not user-facing errors

## Status

Accepted

## Context

Stages 2 (pattern analysis) and 3 (risk assessment) call Amazon Bedrock. Several failure modes exist:

1. **Bedrock service unavailable** — HTTP 503, network timeout
2. **Model invocation fails** — throttling (HTTP 429), invalid request, malformed response
3. **Daily budget exceeded** — `check_budget()` raises `BudgetExceededError`
4. **JSON parsing fails** — LLM returns plain text instead of structured JSON

The naive implementation returns an error to the user: "Analysis failed, try again later." This has asymmetric costs:

- If we error on Bedrock failure, the entire pipeline stops. The user gets no result. A transient Bedrock hiccup means zero value delivered, even though Stages 1 and 4 (both deterministic) could still run.
- If we degrade to a fallback, the user gets a result — possibly less accurate than the AI version, but still useful. A conservative fallback that over-flags products is safer than returning nothing.

The question is: **should AI unavailability be a user error or a graceful degradation?**

For a product safety tool, the answer matters. Missing a dangerous product (false negative) is worse than over-flagging a safe one (false positive). A fallback that errs toward caution is acceptable; a hard error that prevents any flagging is not.

## Decision

**Every AI stage has a deterministic fallback. Bedrock failures log errors but do not abort the pipeline.**

**Stage 2 fallback (`_fallback_patterns`):** counts reviews per category and returns, for example,
`"Quality/durability complaints (28 reviews)"`. This is cruder than the model's themes ("battery
overheating"), but usable.

**Stage 3 fallback (`_rule_based_assessment`):** uses the level triage set. One review that describes
an incident means at least HIGH, two mean CRITICAL. Without an incident, the share of reviews that
complain decides.

**The answer says who gave it.** Every result carries `assessed_by` ("ai" or "rules") and
`why_rules`: local mode, daily budget reached, or the AI could not be reached or gave an unusable
answer. The web page shows it. A stand-in result is not kept for the day.

**The same rules check the AI.** They set a floor under every AI answer, so the AI cannot wave
through a review that describes a fire. An answer without one of the four valid levels counts as a
failure and goes to the fallback.

## Consequences

**Good**
- **Budget enforcement prevents runaway costs:** Even though budget exhaustion falls back gracefully, the guard in `check_budget()` still prevents further paid API calls once the daily cap is reached. The first stage to hit the budget uses the fallback; subsequent stages in the same pipeline run (and any future runs until the daily reset) also use fallbacks. No additional AWS charges accrue.
- **High availability:** Bedrock outages do not kill the service. The pipeline degrades but still delivers value.
- **Leans towards caution:** one serious report is enough. People review false alarms; a missed
  dangerous product reaches customers.
- **Visible:** the result says that rules answered, and why. A spent budget is logged as a warning, a
  failed model call as an error.
- **Testable independently:** Fallback logic is pure Python, easily unit-tested without mocking Bedrock.

**Bad**
- **The rules alone find little.** On 120 real reports of harm in cars they found 42, with 5 false alarms in 120
  ([the measurement](../ai-measurement.md)). During an outage most harm told in other words goes unseen.
- **A wrong model ID or missing permission still produces plausible results.** They are marked as the
  rules' answer, but someone has to look.
- **The error alarm needs a log shipper.** The app writes JSON logs to its own output.

**Neutral**
- **Fallbacks are domain logic, not infrastructure:** The keyword grouping and threshold scoring are hardcoded in `review_analyzer.py`. Changing the thresholds requires a code change, not a config tweak. That suits a small service with tests; a larger one would keep them in configuration.

## Alternatives Considered

**Fail fast: return HTTP 500 on any Bedrock error**
Rejected. User gets zero value. A partial result (triage + fallback patterns + rule-based risk) is better than nothing.

**Retry Bedrock calls with exponential backoff**
Considered but not implemented. Retries help with transient 503s but not with throttling (429) or invalid requests. Budget tracking complicates retries (must not double-count tokens on retry). Fallback is simpler and faster.

**Cache AI responses for common review patterns**
Interesting but out of scope. Would require a similarity metric (embeddings?) to detect "this product's reviews are similar to a cached one." Adds complexity without solving the core problem (what to do when Bedrock is unavailable).

**Use a different LLM provider as fallback (example: Vertex AI Gemini)**
Requires multi-cloud credentials, adds latency (cold start on failover), and complicates cost tracking. Deterministic fallback is faster and simpler.

## Verification

`tests/unit/test_fallbacks.py`, `tests/unit/test_safety_floor.py` and `tests/unit/test_app.py` cover a
failed model, a spent budget, an unusable answer and a browser that will not start.

An earlier version of this record quoted a comparison of rules and AI on 20 products. Nothing in the
repository records it, and the rules have changed since, so it has been removed.
