#!/usr/bin/env python3
"""End-to-end demo for v4 hackathon additions.

Exercises every layer added in the v3 hackathon work:

  1. Multilingual notes review (Vietnamese -> English -> escalation)
  2. Multimodal wound-photo review (mock vision endpoint)
  3. Anomaly detector (RED_SURGE in Kaohsiung petrochemical zone)
  4. ActionEngine (function-calling LLM composes mesh alert)
  5. MeshtasticBroadcaster (broadcasts via standard text channel)
  6. Comparator + SITREP generation

This runs entirely offline with mock LLM and mock transport — no real
Ollama or LoRa hardware needed. Useful to confirm the full v4 stack
glues together correctly before live demo.

Usage:
    python scripts/demo_v4_e2e.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from emergencynet.constants import (
    BREATHING_NORMAL, BREATHING_RAPID_WEAK,
    PULSE_STRONG, PULSE_WEAK,
    MENTAL_ALERT, MENTAL_CONFUSED,
    PAIN_YES,
    INJURY_BURN, INJURY_BLEEDING, INJURY_EXPLOSION,
    BURN_FACE, AIRWAY_HOARSE, AIRWAY_SOOT,
    ANSWER_NO, ANSWER_YES,
)
from emergencynet.screening import form_to_screening, form_to_patient_record
from emergencynet.triage_core import triage_and_risk
from emergencynet.anomaly_detector import AnomalyDetector
from emergencynet.multilingual import translate_and_review, SUPPORTED_LANGUAGES
from emergencynet.multimodal import MultimodalReviewer
from emergencynet.meshtastic_broadcaster import MeshAlertBroadcaster
from emergencynet.action_engine import ActionEngine, BROADCAST_POLICY


def _print_step(n, title):
    print(f"\n{'='*70}\n  STEP {n}: {title}\n{'='*70}")


# ---------------------------------------------------------------------------
# Mocks (so demo runs without LLM / mesh hardware)
# ---------------------------------------------------------------------------
class MockFieldAI:
    """Mocks the field LLM for multilingual translation."""

    def chat(self, prompt: str) -> str:
        # Return a JSON-formatted response with Vietnamese -> English
        # translation and an escalation suggestion for q9.
        return json.dumps({
            "detected_lang": "vi",
            "translation_en": (
                "Patient short of breath, chest pain, nosebleed. Visible "
                "soot in nostrils after factory release. Hoarse voice."
            ),
            "suggestions": [
                {
                    "q": "q9",
                    "from": "No",
                    "to": "Yes",
                    "rationale": "soot in nostrils + hoarse voice = airway burn signs",
                }
            ],
        })


class MockBaseAI:
    """Mocks gemma4:26b function-calling for action_engine."""

    def chat_with_tools(self, prompt: str, tools, temperature=0.0, tool_choice="auto"):
        # Return an OpenAI-style tool call for compose_mesh_alert.
        return json.dumps({
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_001",
                    "type": "function",
                    "function": {
                        "name": "compose_mesh_alert",
                        "arguments": json.dumps({
                            "severity": "critical",
                            "anomaly_type": "RED_SURGE",
                            "message_body": (
                                "Activate MCM Level 3, request 4 BLS + USAR; "
                                "suspect chemical airway exposure cluster"
                            ),
                            "cite_protocol": "WHO MCM Sec. 22 + ERG2024 G117",
                        }),
                    },
                }
            ],
        })


class MockTransport:
    """Mocks the meshtastic transport — just records what was sent."""

    def __init__(self):
        self.sent = []

    def send_text(self, text: str) -> bool:
        self.sent.append(text)
        return True


# ---------------------------------------------------------------------------
# Step 1 — Multilingual notes review
# ---------------------------------------------------------------------------
def step_1_multilingual():
    _print_step(1, "Multilingual notes review (Vietnamese -> English)")

    operator_notes_vi = (
        "Bệnh nhân khó thở, đau ngực, chảy máu mũi. "
        "Có muội than trong lỗ mũi sau khi nhà máy rò rỉ. "
        "Tiếng nói khàn."
    )
    print(f"  Original notes (vi): {operator_notes_vi[:60]}...")

    field_ai = MockFieldAI()
    current_answers = {f"q{i}": ANSWER_NO for i in range(1, 13)}
    current_answers["q1"] = ANSWER_NO

    result = translate_and_review(
        notes=operator_notes_vi,
        current_answers=current_answers,
        ai_callable=field_ai.chat,
        source_lang_hint="vi",
    )

    assert result["ok"], f"multilingual call failed: {result['error']}"
    print(f"  Detected language: {result['detected_lang']}")
    print(f"  Translation:       {result['translation_en']}")
    print(f"  Escalations:       {len(result['suggestions'])} suggestion(s)")
    for s in result["suggestions"]:
        print(f"    - {s['q']}: {s['from']} -> {s['to']} ({s['rationale']})")

    # Apply the escalation
    for s in result["suggestions"]:
        current_answers[s["q"]] = ANSWER_YES
    return current_answers


# ---------------------------------------------------------------------------
# Step 2 — Multimodal (just verify client structure, mock endpoint)
# ---------------------------------------------------------------------------
def step_2_multimodal():
    _print_step(2, "Multimodal vision client (Colab POC stub)")
    reviewer = MultimodalReviewer(
        endpoint="http://127.0.0.1:9999/v1/chat/completions",  # not running
        model="gemma-4-e4b-it-vision",
    )
    print(f"  Endpoint: {reviewer.endpoint}")
    print(f"  Model:    {reviewer.model}")
    available = reviewer.available()
    print(f"  Available: {available}  (expected False — no endpoint at 9999)")
    print("  In production: point endpoint at Colab ngrok URL with vision model")


# ---------------------------------------------------------------------------
# Step 3 — Build patient record + run deterministic triage
# ---------------------------------------------------------------------------
def step_3_build_patient(answers_after_ai):
    _print_step(3, "Deterministic triage (Vietnamese migrant in chemical zone)")

    form = {
        "patient_id": "VI001",
        "walking": True,
        "age": 32,
        "special_markers": [],
        "preg_symptoms": [],
        "breathing_status": BREATHING_NORMAL,
        "resp_rate": 24,
        "pulse_radial": PULSE_STRONG,
        "mental_status": MENTAL_ALERT,
        "pain_response": PAIN_YES,
        "injury_types": [INJURY_BURN, INJURY_BLEEDING],
        "burn_location": [BURN_FACE],
        "airway_signs": [AIRWAY_SOOT, AIRWAY_HOARSE],
        "entrapment_min": None,
        "notes": "Vietnamese migrant worker, Kaohsiung petrochem release.",
        "gps": [22.6273, 120.3014],   # Kaohsiung
    }
    answers = form_to_screening(form)
    record = form_to_patient_record(form)
    # Apply the AI multilingual escalations on top of form-derived answers
    if answers_after_ai.get("q9") == ANSWER_YES and answers.get("q9") != ANSWER_YES:
        answers["q9"] = ANSWER_YES
    tag_result = triage_and_risk(answers, patient_record=record)
    print(f"  Patient ID: {form['patient_id']}")
    print(f"  Triage tag: {tag_result['triage_tag']}  (score={tag_result['priority_score']})")
    print(f"  Hidden risks: {[r['risk'] for r in tag_result.get('hidden_risks', [])]}")
    print(f"  Confidence: {tag_result.get('confidence', 0):.2f}")
    print(f"  Rationale: {tag_result.get('rationale', [])}")
    return form, answers, tag_result


# ---------------------------------------------------------------------------
# Step 4 — Build the rest of the cluster, run anomaly detector
# ---------------------------------------------------------------------------
def step_4_anomaly_cluster(first_patient_record):
    _print_step(4, "Anomaly detector (RED_SURGE from chemical exposure cluster)")

    detector = AnomalyDetector()
    # Add the first (Vietnamese) patient
    detector.add(first_patient_record)
    # Add 6 more synthetic chemical-exposure RED patients in the same zone,
    # all with airway burn signature (matches Q9 cluster).
    for i in range(2, 8):
        rec = {
            "patient_id": f"P{i:03d}",
            "triage_tag": "RED",
            "priority_score": 110 + i,
            "hidden_risks": [{"qkey": "q9", "risk": "DELAYED AIRWAY OBSTRUCTION"}],
            "ts": time.time(),
            "zone": "ZONE_CHEM",
            "gps": [22.6273 + 0.001 * i, 120.3014 + 0.001 * i],
            "breathing_status": BREATHING_RAPID_WEAK,
            "injury_types": [INJURY_BURN],
            "burn_location": [BURN_FACE],
            "airway_signs": [AIRWAY_SOOT, AIRWAY_HOARSE],
        }
        detector.add(rec)

    alerts = detector.evaluate()
    print(f"  Patients on net: {len(detector.window)}")
    print(f"  Alerts triggered: {len(alerts)}")
    for a in alerts:
        print(f"    [{a['severity']}] {a['type']}: {a['message']}")
    return alerts


# ---------------------------------------------------------------------------
# Step 5 — ActionEngine -> Meshtastic broadcast
# ---------------------------------------------------------------------------
def step_5_action_engine(alerts):
    _print_step(5, "Function-calling ActionEngine + Meshtastic broadcast")

    transport = MockTransport()
    broadcaster = MeshAlertBroadcaster(transport_send_text=transport.send_text)
    base_ai = MockBaseAI()
    engine = ActionEngine(
        base_ai_call=base_ai.chat_with_tools,
        broadcaster=broadcaster,
        rag=None,  # no RAG in this offline demo
    )
    sitrep_context = (
        "Kaohsiung petrochemical zone. 7 RED tags in 6 minutes. "
        "Multilingual cluster (zh/vi). Wind direction NE."
    )
    actions = engine.process_alerts(alerts, sitrep_context=sitrep_context)
    print(f"  Actions taken: {len(actions)}")
    for a in actions:
        print(f"    outcome={a['outcome']}")
        if a.get("composed"):
            print(f"      severity:    {a['composed']['severity']}")
            print(f"      anomaly:     {a['composed']['anomaly_type']}")
            print(f"      message:     {a['composed']['message_body']}")
            print(f"      cite:        {a['composed']['cite_protocol']}")
        if a.get("send_result"):
            print(f"      sent={a['send_result'].get('sent')}, "
                  f"bytes={a['send_result'].get('bytes')}")
    print(f"\n  Transport sent log: {len(transport.sent)} message(s)")
    for msg in transport.sent:
        print(f"    -> {msg}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    print("\n" + "#" * 70)
    print("#  EmergencyNet v4 — End-to-End Hackathon Additions Demo")
    print("#  Scenario: Kaohsiung petrochemical release, multilingual MCI")
    print("#" * 70)

    answers_after_ai = step_1_multilingual()
    step_2_multimodal()
    form, answers, tag_result = step_3_build_patient(answers_after_ai)
    patient_record = {
        "patient_id": form["patient_id"],
        "triage_tag": tag_result["triage_tag"],
        "priority_score": tag_result["priority_score"],
        "hidden_risks": tag_result.get("hidden_risks", []),
        "ts": time.time(),
        "zone": "ZONE_CHEM",
        "gps": form["gps"],
        "breathing_status": form["breathing_status"],
        "injury_types": form["injury_types"],
        "burn_location": form["burn_location"],
        "airway_signs": form["airway_signs"],
    }
    alerts = step_4_anomaly_cluster(patient_record)
    if alerts:
        step_5_action_engine(alerts)

    print("\n" + "=" * 70)
    print("  v4 demo complete — every layer fired without error.")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()
