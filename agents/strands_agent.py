"""
agents/strands_agent.py — The assessment stage again, as an agent that picks its own tools.

A separate example, not part of the pipeline. It uses the Strands Agents SDK with a model on
Amazon Bedrock: a system prompt, two tools, and a loop in which the model decides which tool to
call. It does not use the Bedrock AgentCore service.

Run it from the project folder: python -m agents.strands_agent   (needs AWS; costs a fraction of
a cent). Without AWS it says so and shows the word rules' answer instead.
"""

import json
import logging
import re
import sys
from pathlib import Path

from strands import Agent, tool
from strands.models.bedrock import BedrockModel

from agents.review_analyzer import (
    CRITICAL_THRESHOLD,
    HIGH_THRESHOLD,
    LEVELS,
    WARNING_THRESHOLD,
    _apply_safety_floor,
    _rule_based_assessment,
    run_triage,
)
from config import AWS_REGION, MODEL_ID_AGENT

logger = logging.getLogger("smokesignal.agent")

# ─── System Prompt ────────────────────────────────────────────────────────────
_ASSESSMENT_SYSTEM_PROMPT = """You are a product quality assessment agent for Amazon marketplace.

Your job: Evaluate customer review data and determine overall product risk.

You have access to the following tools:
- classify_risk_level: Determines risk level from negative review percentage
- check_safety_keywords: Checks if safety-critical keywords are present

Process:
1. Use classify_risk_level with the negative percentage
2. Use check_safety_keywords with the top concern category
3. Synthesize both results into a final assessment

Always provide your final answer as JSON:
{
  "level": "CRITICAL" | "HIGH" | "MEDIUM" | "LOW",
  "primary_concern": "safety" | "quality" | "packaging" | "misleading" | "disappointment" | "none",
  "reasoning": "2-3 sentence explanation",
  "is_life_safety_risk": true | false
}"""


# ─── Tool Definitions ─────────────────────────────────────────────────────────
# Tools give the agent structured capabilities beyond free-form text generation.
# The model decides when to call which tool based on the system prompt.

@tool
def classify_risk_level(negative_pct: float, total_reviews: int) -> dict:
    """Classify product risk level based on negative review percentage.

    Args:
        negative_pct: Percentage of reviews with negative signals (0.0 to 1.0)
        total_reviews: Total number of reviews analyzed

    Returns:
        Risk classification with confidence score
    """
    if negative_pct >= CRITICAL_THRESHOLD:
        level = "CRITICAL"
        confidence = min(0.95, 0.7 + (negative_pct - 0.40))
    elif negative_pct >= HIGH_THRESHOLD:
        level = "HIGH"
        confidence = min(0.90, 0.6 + (negative_pct - 0.25) * 2)
    elif negative_pct >= WARNING_THRESHOLD:
        level = "MEDIUM"
        confidence = min(0.80, 0.5 + (negative_pct - 0.15) * 2)
    else:
        level = "LOW"
        confidence = min(0.95, 0.8 + (0.15 - negative_pct))

    # Lower confidence if too few reviews
    if total_reviews < 5:
        confidence *= 0.7

    return {
        "level": level,
        "confidence": round(confidence, 2),
        "sample_size": "sufficient" if total_reviews >= 10 else "limited",
    }


@tool
def check_safety_keywords(top_concern: str, category_counts: dict) -> dict:
    """Check if the product has life-safety implications.

    Args:
        top_concern: The highest-frequency concern category
        category_counts: Dict of category -> count (e.g. {'safety': 3, 'quality': 5})

    Returns:
        Safety assessment result
    """
    safety_count = category_counts.get("safety", 0)
    total_negative = sum(category_counts.values())
    safety_pct = safety_count / total_negative if total_negative > 0 else 0.0

    return {
        "is_life_safety_risk": top_concern == "safety" or safety_pct > 0.3,
        "safety_mention_count": safety_count,
        "safety_percentage": round(safety_pct * 100, 1),
        "recommendation": (
            "URGENT: Safety-critical product requires immediate review"
            if safety_pct > 0.3
            else "No immediate safety concern identified"
        ),
    }


# ─── The agent ────────────────────────────────────────────────────────────────
def build_agent(model=None) -> Agent:
    """Model, system prompt and tools in one unit. Strands runs the tool-calling loop."""
    return Agent(
        model=model
        or BedrockModel(
            model_id=MODEL_ID_AGENT, region_name=AWS_REGION, max_tokens=512, temperature=0.1
        ),
        system_prompt=_ASSESSMENT_SYSTEM_PROMPT,
        tools=[classify_risk_level, check_safety_keywords],
        callback_handler=None,
    )


def run_agent_assessment(triage: dict, patterns: list, agent: Agent | None = None) -> dict:
    """
    The agent's version of run_safety_agent() in review_analyzer.py.

    Args:
        triage: Output from Stage 1 (keyword scan results)
        patterns: Output from Stage 2 (recurring themes)
        agent: An agent from build_agent(); one on Bedrock is built if left out

    Returns:
        Assessment dict with level, primary_concern, reasoning, is_life_safety_risk, assessed_by
    """
    user_message = (
        f"Assess this product's risk level.\n\n"
        f"Triage data:\n"
        f"- Total reviews: {triage.get('total_reviews', 0)}\n"
        f"- Average rating: {triage.get('avg_rating', 0)}★\n"
        f"- Negative reviews: {triage.get('negative_review_count', 0)} "
        f"({triage.get('negative_review_pct', 0) * 100:.0f}%)\n"
        f"- Top concern: {triage.get('top_concern', 'none')}\n"
        f"- Category breakdown: {json.dumps(triage.get('category_breakdown', {}))}\n\n"
        f"Recurring complaint patterns:\n"
        + "\n".join(f"- {p}" for p in patterns)
        + "\n\nUse classify_risk_level and check_safety_keywords tools, "
        "then provide your final JSON assessment."
    )

    try:
        answer = str((agent or build_agent())(user_message))
        match = re.search(r"\{.*\}", answer, re.DOTALL)
        parsed = json.loads(match.group()) if match else {}
        if parsed.get("level") not in LEVELS:
            raise ValueError("no valid risk level in the agent's answer")
        assessment = {
            "level": parsed["level"],
            "primary_concern": parsed.get("primary_concern") or "none",
            "reasoning": parsed.get("reasoning", ""),
            "is_life_safety_risk": parsed.get("is_life_safety_risk") is True,
            "assessed_by": "ai",
        }
        return _apply_safety_floor(assessment, triage)
    except Exception as e:
        logger.warning(f"Agent assessment failed: {e}, using the word rules")
        return {**_rule_based_assessment(triage), "assessed_by": "rules", "why_rules": str(e)}


def main():
    sample = Path(__file__).resolve().parent.parent / "sample_data" / "product_reviews_us.json"
    product = json.loads(sample.read_text(encoding="utf-8"))[0]
    triage = run_triage(product["reviews"])
    result = run_agent_assessment(triage, ["Silent during a leak", "Broke within months"])
    if result["assessed_by"] == "rules":
        print(f"\nThe agent could not run ({result['why_rules']}).\nThe word rules say:")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
