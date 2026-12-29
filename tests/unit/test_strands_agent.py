from agents.review_analyzer import run_triage
from agents.strands_agent import build_agent, run_agent_assessment

FIRE = [{"title": "", "body": "It caught fire.", "rating": 1.0}] + [
    {"title": "", "body": "It works well and I am happy", "rating": 5.0}
] * 9


def test_the_agent_really_has_its_two_tools():
    agent = build_agent()  # creating it calls nothing
    assert set(agent.tool_names) == {"classify_risk_level", "check_safety_keywords"}


def test_the_agent_cannot_go_below_the_safety_floor():
    result = run_agent_assessment(run_triage(FIRE), [], agent=lambda _: 'So: {"level": "LOW"}')
    assert result["level"] == "HIGH"
    assert result["assessed_by"] == "ai"


def test_an_unusable_answer_falls_back_to_the_rules():
    result = run_agent_assessment(run_triage(FIRE), [], agent=lambda _: "I am not sure.")
    assert result["level"] == "HIGH"
    assert result["assessed_by"] == "rules"
