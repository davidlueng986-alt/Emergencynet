"""Tests for the hidden risk evaluator."""
from emergencynet.risk_engine import (
    HIDDEN_RISK_RULES, evaluate_hidden_risks, risks_force_red,
)
from emergencynet.constants import ANSWER_YES, ANSWER_NO, RISK_RED_NOW


def test_all_rules_have_required_fields():
    required = {"risk", "detail", "timeline", "responder_action", "source",
                "risk_level"}
    for q, info in HIDDEN_RISK_RULES.items():
        assert required <= set(info.keys()), f"{q} missing fields"
        assert info["source"], f"{q} citation must be non-empty"


def test_risk_q7_is_red_now():
    assert HIDDEN_RISK_RULES["q7"]["risk_level"] == RISK_RED_NOW


def test_evaluate_returns_in_q_order():
    answers = {f"q{i}": ANSWER_NO for i in range(1, 13)}
    answers["q9"] = ANSWER_YES
    answers["q5"] = ANSWER_YES
    triggered = evaluate_hidden_risks(answers)
    assert [r["qkey"] for r in triggered] == ["q5", "q9"]


def test_force_red_for_redrisk():
    answers = {f"q{i}": ANSWER_NO for i in range(1, 13)}
    answers["q5"] = ANSWER_YES
    triggered = evaluate_hidden_risks(answers)
    assert risks_force_red(triggered) is True


def test_force_red_false_for_monitoring_only():
    answers = {f"q{i}": ANSWER_NO for i in range(1, 13)}
    answers["q11"] = ANSWER_YES  # MONITORING only
    triggered = evaluate_hidden_risks(answers)
    assert risks_force_red(triggered) is False
