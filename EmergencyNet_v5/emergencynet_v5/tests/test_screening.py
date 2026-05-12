"""Tests for the form-to-screening converter (pure Python, deterministic)."""
import pytest

from emergencynet.screening import (
    form_to_screening, form_to_patient_record,
    review_notes_with_ai, apply_suggestions,
)
from emergencynet.constants import (
    ANSWER_YES, ANSWER_NO, ANSWER_UNKNOWN,
    BREATHING_NORMAL, BREATHING_RAPID_WEAK, BREATHING_ABSENT,
    PULSE_STRONG, PULSE_WEAK, PULSE_ABSENT,
    MENTAL_ALERT, MENTAL_CONFUSED, MENTAL_UNRESPONSIVE,
    PAIN_YES, PAIN_NO, PAIN_UNKNOWN,
    INJURY_BLEEDING, INJURY_BURN, INJURY_ENTRAPPED, INJURY_EXPLOSION,
    INJURY_ABDOMINAL, INJURY_HEAD_TRAUMA,
    BURN_FACE, AIRWAY_HOARSE,
    SPECIAL_PREGNANT, SPECIAL_CHILD, SPECIAL_ELDERLY,
    PREG_BLEEDING, PREG_FETAL,
)


# -----------------------------------------------------------------------------
# Q1 — breathing absent (with pediatric override)
# -----------------------------------------------------------------------------
def test_q1_adult_absent_breathing_yes():
    f = {"breathing_status": BREATHING_ABSENT, "age": 35}
    assert form_to_screening(f)["q1"] == ANSWER_YES


def test_q1_pediatric_absent_breathing_unknown_for_rescue():
    f = {"breathing_status": BREATHING_ABSENT, "age": 5}
    assert form_to_screening(f)["q1"] == ANSWER_UNKNOWN


def test_q1_normal_breathing_no():
    f = {"breathing_status": BREATHING_NORMAL}
    assert form_to_screening(f)["q1"] == ANSWER_NO


# -----------------------------------------------------------------------------
# Q2 — RR thresholds (adult vs pediatric)
# -----------------------------------------------------------------------------
def test_q2_rapid_weak_yes():
    f = {"breathing_status": BREATHING_RAPID_WEAK}
    assert form_to_screening(f)["q2"] == ANSWER_YES


def test_q2_adult_rr_normal():
    f = {"breathing_status": BREATHING_NORMAL, "resp_rate": 18}
    assert form_to_screening(f)["q2"] == ANSWER_NO


def test_q2_adult_rr_high():
    f = {"breathing_status": BREATHING_NORMAL, "resp_rate": 35}
    assert form_to_screening(f)["q2"] == ANSWER_YES


def test_q2_pediatric_rr_50_high():
    f = {"breathing_status": BREATHING_NORMAL, "resp_rate": 50, "age": 4}
    assert form_to_screening(f)["q2"] == ANSWER_YES


def test_q2_pediatric_rr_30_normal():
    f = {"breathing_status": BREATHING_NORMAL, "resp_rate": 30, "age": 4}
    assert form_to_screening(f)["q2"] == ANSWER_NO


# -----------------------------------------------------------------------------
# Q3 — pulse
# -----------------------------------------------------------------------------
def test_q3_pulse_absent_yes():
    assert form_to_screening({"pulse_radial": PULSE_ABSENT})["q3"] == ANSWER_YES


def test_q3_pulse_strong_no():
    assert form_to_screening({"pulse_radial": PULSE_STRONG})["q3"] == ANSWER_NO


def test_q3_pulse_weak_unknown():
    assert form_to_screening({"pulse_radial": PULSE_WEAK})["q3"] == ANSWER_UNKNOWN


# -----------------------------------------------------------------------------
# Q5 — crush threshold
# -----------------------------------------------------------------------------
def test_q5_entrapped_45min_yes():
    f = {"injury_types": [INJURY_ENTRAPPED], "entrapment_min": 45}
    assert form_to_screening(f)["q5"] == ANSWER_YES


def test_q5_entrapped_15min_no():
    f = {"injury_types": [INJURY_ENTRAPPED], "entrapment_min": 15}
    assert form_to_screening(f)["q5"] == ANSWER_NO


def test_q5_no_injury_no():
    assert form_to_screening({"injury_types": []})["q5"] == ANSWER_NO


def test_q5_entrapped_no_duration_unknown():
    f = {"injury_types": [INJURY_ENTRAPPED]}
    assert form_to_screening(f)["q5"] == ANSWER_UNKNOWN


# -----------------------------------------------------------------------------
# Q7 — pregnancy gating
# -----------------------------------------------------------------------------
def test_q7_pregnant_with_bleeding_yes():
    f = {"special_markers": [SPECIAL_PREGNANT],
         "preg_symptoms": [PREG_BLEEDING]}
    assert form_to_screening(f)["q7"] == ANSWER_YES


def test_q7_pregnant_with_fetal_yes():
    f = {"special_markers": [SPECIAL_PREGNANT],
         "preg_symptoms": [PREG_FETAL]}
    assert form_to_screening(f)["q7"] == ANSWER_YES


def test_q7_pregnant_no_symptoms_no():
    f = {"special_markers": [SPECIAL_PREGNANT]}
    assert form_to_screening(f)["q7"] == ANSWER_NO


def test_q7_not_pregnant_no():
    f = {"preg_symptoms": [PREG_BLEEDING]}
    assert form_to_screening(f)["q7"] == ANSWER_NO


# -----------------------------------------------------------------------------
# Q9 — airway burn
# -----------------------------------------------------------------------------
def test_q9_burn_face_yes():
    f = {"injury_types": [INJURY_BURN], "burn_location": [BURN_FACE]}
    assert form_to_screening(f)["q9"] == ANSWER_YES


def test_q9_burn_hoarse_yes():
    f = {"injury_types": [INJURY_BURN], "airway_signs": [AIRWAY_HOARSE]}
    assert form_to_screening(f)["q9"] == ANSWER_YES


def test_q9_no_burn_no():
    assert form_to_screening({"injury_types": []})["q9"] == ANSWER_NO


# -----------------------------------------------------------------------------
# Q10 — painless significant injury
# -----------------------------------------------------------------------------
def test_q10_painless_with_bleeding_yes():
    f = {"pain_response": PAIN_NO, "injury_types": [INJURY_BLEEDING]}
    assert form_to_screening(f)["q10"] == ANSWER_YES


def test_q10_painful_no():
    f = {"pain_response": PAIN_YES, "injury_types": [INJURY_BLEEDING]}
    assert form_to_screening(f)["q10"] == ANSWER_NO


def test_q10_painless_no_substantive_injury_no():
    f = {"pain_response": PAIN_NO, "injury_types": [INJURY_ABDOMINAL]}
    assert form_to_screening(f)["q10"] == ANSWER_NO


# -----------------------------------------------------------------------------
# Q11 — elderly head trauma
# -----------------------------------------------------------------------------
def test_q11_elderly_head_confused_yes():
    f = {"special_markers": [SPECIAL_ELDERLY],
         "injury_types": [INJURY_HEAD_TRAUMA],
         "mental_status": MENTAL_CONFUSED}
    assert form_to_screening(f)["q11"] == ANSWER_YES


def test_q11_elderly_no_head_trauma_no():
    f = {"special_markers": [SPECIAL_ELDERLY],
         "mental_status": MENTAL_CONFUSED}
    assert form_to_screening(f)["q11"] == ANSWER_NO


def test_q11_young_head_alert_no():
    f = {"age": 30, "injury_types": [INJURY_HEAD_TRAUMA],
         "mental_status": MENTAL_ALERT}
    assert form_to_screening(f)["q11"] == ANSWER_NO


# -----------------------------------------------------------------------------
# Q12 — blast quiet
# -----------------------------------------------------------------------------
def test_q12_blast_with_normal_vitals_yes():
    f = {"injury_types": [INJURY_EXPLOSION],
         "breathing_status": BREATHING_NORMAL,
         "pulse_radial": PULSE_STRONG,
         "mental_status": MENTAL_ALERT}
    assert form_to_screening(f)["q12"] == ANSWER_YES


def test_q12_blast_with_abnormal_vitals_no():
    f = {"injury_types": [INJURY_EXPLOSION],
         "breathing_status": BREATHING_RAPID_WEAK,
         "pulse_radial": PULSE_STRONG,
         "mental_status": MENTAL_ALERT}
    assert form_to_screening(f)["q12"] == ANSWER_NO


# -----------------------------------------------------------------------------
# AI review escalation contract (No -> Yes only)
# -----------------------------------------------------------------------------
def test_review_notes_offline_returns_empty():
    out = review_notes_with_ai({"notes": "trapped 45 min"},
                               {f"q{i}": ANSWER_NO for i in range(1, 13)},
                               ai_callable=None)
    assert out["suggestions"] == []
    assert out["ai_used"] is False


def test_review_notes_no_text_returns_empty():
    fake_ai = lambda p: '{"changes":[]}'
    out = review_notes_with_ai({"notes": ""},
                               {f"q{i}": ANSWER_NO for i in range(1, 13)},
                               ai_callable=fake_ai)
    assert out["suggestions"] == []


def test_review_notes_escalation_only():
    """AI tries to set Yes -> No; suggestion must be filtered out."""
    fake_ai = lambda p: '{"changes":[{"qkey":"q5","reason":"crush"},{"qkey":"q1","reason":"breathing"}]}'
    answers = {f"q{i}": ANSWER_NO for i in range(1, 13)}
    answers["q1"] = ANSWER_YES  # already Yes, should not be touched
    out = review_notes_with_ai({"notes": "crush 45 min"}, answers,
                               ai_callable=fake_ai)
    assert any(s["qkey"] == "q5" for s in out["suggestions"])
    assert not any(s["qkey"] == "q1" for s in out["suggestions"])


def test_apply_suggestions_only_accepted():
    answers = {f"q{i}": ANSWER_NO for i in range(1, 13)}
    suggs = [
        {"qkey": "q5", "from": ANSWER_NO, "to": ANSWER_YES, "reason": "x"},
        {"qkey": "q9", "from": ANSWER_NO, "to": ANSWER_YES, "reason": "y"},
    ]
    new = apply_suggestions(answers, ["q5"], suggs)
    assert new["q5"] == ANSWER_YES
    assert new["q9"] == ANSWER_NO


# -----------------------------------------------------------------------------
# Patient record adapter
# -----------------------------------------------------------------------------
def test_form_to_patient_record_lists():
    f = {"patient_id": "P03", "age": 70,
         "special_markers": SPECIAL_ELDERLY,
         "injury_types": [INJURY_BLEEDING]}
    rec = form_to_patient_record(f)
    assert rec["patient_id"] == "P03"
    assert rec["special_markers"] == [SPECIAL_ELDERLY]
    assert rec["injury_types"] == [INJURY_BLEEDING]
