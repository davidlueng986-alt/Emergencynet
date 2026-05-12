"""Tests for the field-vs-shadow comparator."""
from emergencynet.comparator import compare_field_vs_shadow
from emergencynet.constants import (
    TAG_RED, TAG_YELLOW, TAG_GREEN, TAG_BLACK,
    ANSWER_YES, ANSWER_NO,
)


def _make_decoded(tag=TAG_GREEN, q5=ANSWER_NO, risks=None):
    return {
        "patient_id": 1,
        "triage_tag": tag,
        "screening": {f"q{i}": ANSWER_NO for i in range(1, 13)} | {"q5": q5},
        "hidden_risk_qs": risks or [],
    }


def _make_shadow(tag=TAG_GREEN, q5=ANSWER_NO, risk_qs=None):
    return {
        "shadow_screening": {f"q{i}": ANSWER_NO for i in range(1, 13)} | {"q5": q5},
        "shadow_result": {
            "triage_tag": tag,
            "hidden_risks": [{"qkey": qk} for qk in (risk_qs or [])],
            "confidence": 1.0,
        },
    }


def test_no_disagreement_when_identical():
    out = compare_field_vs_shadow(_make_decoded(), _make_shadow())
    assert out["has_disagreement"] is False
    assert out["severity"] == "none"


def test_tag_disagreement_red_vs_green_critical():
    out = compare_field_vs_shadow(
        _make_decoded(tag=TAG_GREEN),
        _make_shadow(tag=TAG_RED),
    )
    assert out["has_disagreement"] is True
    assert out["severity"] == "critical"


def test_tag_disagreement_yellow_vs_green_major():
    out = compare_field_vs_shadow(
        _make_decoded(tag=TAG_GREEN),
        _make_shadow(tag=TAG_YELLOW),
    )
    assert out["has_disagreement"] is True
    assert out["severity"] in ("major", "minor")


def test_answer_diff_only_minor():
    out = compare_field_vs_shadow(
        _make_decoded(q5=ANSWER_NO),
        _make_shadow(q5=ANSWER_YES),
    )
    assert out["has_disagreement"] is True
    assert out["severity"] == "minor"
    assert any(d["qkey"] == "q5" for d in out["answer_diffs"])


def test_risk_disagreement():
    out = compare_field_vs_shadow(
        _make_decoded(risks=["q5"]),
        _make_shadow(risk_qs=["q9"]),
    )
    assert out["risks_field_only"] == ["q5"]
    assert out["risks_shadow_only"] == ["q9"]
    assert out["has_disagreement"] is True
