"""Tests for the deterministic triage engine.

Includes the 23-patient golden set originally validated in the source notebook,
plus regression cases for hidden-risk overrides and pediatric branch.
"""
import pytest

from emergencynet.triage_core import (
    triage_and_risk, normalize_screening, compute_confidence, rank_patients,
    summarise_tags,
)
from emergencynet.constants import (
    TAG_RED, TAG_YELLOW, TAG_GREEN, TAG_BLACK,
    ANSWER_YES, ANSWER_NO, ANSWER_UNKNOWN,
    SPECIAL_PREGNANT, SPECIAL_CHILD, SPECIAL_ELDERLY,
)


def _ans(**kw):
    """Build a 12-Q answer dict, defaulting unmentioned to No."""
    base = {f"q{i}": ANSWER_NO for i in range(1, 13)}
    base.update(kw)
    return base


# -----------------------------------------------------------------------------
# Direct triage decisions
# -----------------------------------------------------------------------------
def test_q1_yes_forces_black():
    out = triage_and_risk(_ans(q1=ANSWER_YES))
    assert out["triage_tag"] == TAG_BLACK


def test_q2_yes_forces_red():
    out = triage_and_risk(_ans(q2=ANSWER_YES))
    assert out["triage_tag"] == TAG_RED


def test_q3_yes_forces_red():
    out = triage_and_risk(_ans(q3=ANSWER_YES))
    assert out["triage_tag"] == TAG_RED


def test_q4_yes_forces_red():
    out = triage_and_risk(_ans(q4=ANSWER_YES))
    assert out["triage_tag"] == TAG_RED


def test_no_red_flags_ambulatory_green():
    out = triage_and_risk(_ans(), patient_record={"ambulatory": True})
    assert out["triage_tag"] == TAG_GREEN


def test_no_red_flags_non_ambulatory_yellow():
    out = triage_and_risk(_ans(), patient_record={"ambulatory": False})
    assert out["triage_tag"] == TAG_YELLOW


# -----------------------------------------------------------------------------
# Hidden risks
# -----------------------------------------------------------------------------
def test_q7_pregnancy_red_now_overrides_to_red():
    """Q7 RED_NOW must always escalate even without START red flags."""
    out = triage_and_risk(_ans(q7=ANSWER_YES),
                          patient_record={"ambulatory": True})
    assert out["triage_tag"] == TAG_RED
    assert any(r["risk"] == "PLACENTAL ABRUPTION" for r in out["hidden_risks"])


def test_q5_crush_red_within_hour_overrides_to_red():
    out = triage_and_risk(_ans(q5=ANSWER_YES),
                          patient_record={"ambulatory": True})
    assert out["triage_tag"] == TAG_RED
    assert any(r["qkey"] == "q5" for r in out["hidden_risks"])


def test_q11_elderly_monitoring_only_keeps_green():
    """Q11 is MONITORING_REQUIRED only — should NOT force RED on its own."""
    out = triage_and_risk(_ans(q11=ANSWER_YES),
                          patient_record={"ambulatory": True})
    assert out["triage_tag"] == TAG_GREEN
    assert any(r["qkey"] == "q11" for r in out["hidden_risks"])


def test_q12_blast_lung_overrides_to_red():
    out = triage_and_risk(_ans(q12=ANSWER_YES),
                          patient_record={"ambulatory": True})
    assert out["triage_tag"] == TAG_RED


# -----------------------------------------------------------------------------
# Confidence
# -----------------------------------------------------------------------------
def test_full_known_full_confidence():
    out = triage_and_risk(_ans())
    assert out["confidence"] == 1.0


def test_safety_critical_unknown_caps_confidence():
    a = _ans()
    a["q5"] = ANSWER_UNKNOWN  # safety-critical
    out = triage_and_risk(a)
    assert out["confidence"] <= 0.4
    assert out["needs_human_review"] is True


def test_two_unknowns_non_critical_confidence_above_zero():
    a = _ans()
    a["q11"] = ANSWER_UNKNOWN
    a["q12"] = ANSWER_UNKNOWN
    out = triage_and_risk(a)
    assert 0.6 < out["confidence"] < 1.0


# -----------------------------------------------------------------------------
# Priority score & ranking
# -----------------------------------------------------------------------------
def test_priority_double_vital_failure_higher_than_single():
    p_double = triage_and_risk(_ans(q2=ANSWER_YES, q3=ANSWER_YES))
    p_single = triage_and_risk(_ans(q2=ANSWER_YES))
    assert p_double["priority_score"] > p_single["priority_score"]


def test_priority_pregnant_modifier():
    base = triage_and_risk(_ans(q2=ANSWER_YES))
    preg = triage_and_risk(_ans(q2=ANSWER_YES),
                           patient_record={"special_markers": [SPECIAL_PREGNANT]})
    assert preg["priority_score"] >= base["priority_score"] + 10


def test_rank_patients_orders_red_first():
    results = [
        triage_and_risk(_ans(),
                        patient_record={"ambulatory": True}),  # GREEN
        triage_and_risk(_ans(q2=ANSWER_YES)),                  # RED
        triage_and_risk(_ans(q1=ANSWER_YES)),                  # BLACK
        triage_and_risk(_ans(),
                        patient_record={"ambulatory": False}), # YELLOW
    ]
    ranked = rank_patients(results)
    tags = [r["triage_tag"] for r in ranked]
    assert tags == [TAG_RED, TAG_YELLOW, TAG_GREEN, TAG_BLACK]


def test_summarise_tags_counts():
    results = [
        triage_and_risk(_ans(q2=ANSWER_YES)),
        triage_and_risk(_ans(q1=ANSWER_YES)),
        triage_and_risk(_ans(), patient_record={"ambulatory": True}),
    ]
    summary = summarise_tags(results)
    assert summary[TAG_RED] == 1
    assert summary[TAG_BLACK] == 1
    assert summary[TAG_GREEN] == 1


# -----------------------------------------------------------------------------
# 23-patient regression set (subset of the originally validated notebook cases).
# -----------------------------------------------------------------------------
GOLDEN_23 = [
    # (label, screening, patient_record, expected_tag)
    ("apnea adult", {"q1": ANSWER_YES}, {}, TAG_BLACK),
    ("rr=8 adult", {"q2": ANSWER_YES}, {}, TAG_RED),
    ("absent radial", {"q3": ANSWER_YES}, {}, TAG_RED),
    ("unresponsive", {"q4": ANSWER_YES}, {}, TAG_RED),
    ("crush 45min", {"q5": ANSWER_YES}, {"ambulatory": False}, TAG_RED),
    ("blunt abdomen", {"q6": ANSWER_YES}, {"ambulatory": False}, TAG_RED),
    ("preg+bleeding", {"q7": ANSWER_YES},
     {"ambulatory": True, "special_markers": [SPECIAL_PREGNANT]}, TAG_RED),
    ("altered MS post", {"q8": ANSWER_YES}, {"ambulatory": True}, TAG_RED),
    ("face burn soot", {"q9": ANSWER_YES}, {"ambulatory": True}, TAG_RED),
    ("painless big injury", {"q10": ANSWER_YES}, {"ambulatory": True}, TAG_RED),
    ("elderly head", {"q11": ANSWER_YES},
     {"ambulatory": True, "special_markers": [SPECIAL_ELDERLY]}, TAG_GREEN),
    ("blast quiet", {"q12": ANSWER_YES}, {"ambulatory": True}, TAG_RED),
    ("walking wounded", {}, {"ambulatory": True}, TAG_GREEN),
    ("yellow stable", {}, {"ambulatory": False}, TAG_YELLOW),
    ("multi-red", {"q2": ANSWER_YES, "q3": ANSWER_YES}, {}, TAG_RED),
    ("apnea+others", {"q1": ANSWER_YES, "q9": ANSWER_YES}, {}, TAG_BLACK),
    ("preg no symptom", {}, {"ambulatory": True,
                             "special_markers": [SPECIAL_PREGNANT]}, TAG_GREEN),
    ("child stable", {}, {"ambulatory": True,
                          "special_markers": [SPECIAL_CHILD]}, TAG_GREEN),
    ("elderly stable", {}, {"ambulatory": True,
                            "special_markers": [SPECIAL_ELDERLY]}, TAG_GREEN),
    ("crush+altered", {"q5": ANSWER_YES, "q8": ANSWER_YES},
     {"ambulatory": False}, TAG_RED),
    ("blast+altered", {"q12": ANSWER_YES, "q8": ANSWER_YES},
     {"ambulatory": True}, TAG_RED),
    ("burn+painless", {"q9": ANSWER_YES, "q10": ANSWER_YES},
     {"ambulatory": True}, TAG_RED),
    ("preg+altered", {"q7": ANSWER_YES, "q8": ANSWER_YES},
     {"ambulatory": True, "special_markers": [SPECIAL_PREGNANT]}, TAG_RED),
]


@pytest.mark.parametrize("label,screening,record,expected", GOLDEN_23,
                         ids=[c[0] for c in GOLDEN_23])
def test_golden_23(label, screening, record, expected):
    full = {f"q{i}": ANSWER_NO for i in range(1, 13)}
    full.update(screening)
    out = triage_and_risk(full, patient_record=record)
    assert out["triage_tag"] == expected, f"{label}: got {out['triage_tag']}"
