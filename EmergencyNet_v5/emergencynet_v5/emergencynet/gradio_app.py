"""Field-side Gradio UI for the OnePlus Pad.

Implements the operator triage form using ``@gr.render`` so that
conditional sections (pregnancy symptoms, burn details, entrapment
duration) appear/disappear without re-rendering the whole page.

The UI flow is:

    1. Operator fills the form
    2. ``form_to_screening`` runs (pure Python) -> 12 answers
    3. ``triage_and_risk`` runs -> tag + hidden risks + score
    4. (optional) operator clicks "Ask AI" to review free-text notes;
       AI suggestions appear with checkboxes; operator must accept each.
    5. Operator clicks "Send to base" -> bit-pack + LoRa transmit.

All UI labels and AI outputs are pure English per user requirement.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import gradio as gr

from .constants import (
    ANSWER_YES, ANSWER_NO, ANSWER_UNKNOWN,
    BREATHING_NORMAL, BREATHING_RAPID_WEAK, BREATHING_ABSENT,
    PULSE_STRONG, PULSE_WEAK, PULSE_ABSENT,
    MENTAL_ALERT, MENTAL_CONFUSED, MENTAL_UNRESPONSIVE,
    PAIN_YES, PAIN_NO, PAIN_UNKNOWN,
    INJURY_BLEEDING, INJURY_FRACTURE, INJURY_BURN, INJURY_ENTRAPPED,
    INJURY_EXPLOSION, INJURY_ABDOMINAL, INJURY_HEAD_TRAUMA,
    BURN_FACE, BURN_NECK, BURN_OTHER,
    AIRWAY_SOOT, AIRWAY_HOARSE, AIRWAY_NONE,
    SPECIAL_PREGNANT, SPECIAL_CHILD, SPECIAL_ELDERLY,
    PREG_ABDOMINAL, PREG_BLEEDING, PREG_FETAL,
    ZONE_NAME, ZONE_NONE,
    REVIEW_NONE, REVIEW_AI_ACCEPTED,
)
from .screening import (
    form_to_screening, form_to_patient_record,
    review_notes_with_ai, apply_suggestions,
)
from .triage_core import triage_and_risk, rank_patients
from .risk_engine import HIDDEN_RISK_RULES
from .bit_packer import build_patient_record_for_packet, encode_packet
from .geo_fence import GeoFence, manual_zone_override
from .field_ai import FieldAI
from .gps_bridge import GPSBridge
from .multilingual import translate_and_review, SUPPORTED_LANGUAGES


# ---------------------------------------------------------------------------
# Option tables (label shown -> value submitted)
# ---------------------------------------------------------------------------
BREATHING_CHOICES = [
    ("Normal", BREATHING_NORMAL),
    ("Rapid / weak", BREATHING_RAPID_WEAK),
    ("Absent", BREATHING_ABSENT),
]
PULSE_CHOICES = [
    ("Strong", PULSE_STRONG),
    ("Weak", PULSE_WEAK),
    ("Absent", PULSE_ABSENT),
]
MENTAL_CHOICES = [
    ("Alert", MENTAL_ALERT),
    ("Confused / drowsy", MENTAL_CONFUSED),
    ("Unresponsive", MENTAL_UNRESPONSIVE),
]
PAIN_CHOICES = [
    ("Reports pain", PAIN_YES),
    ("Reports no pain", PAIN_NO),
    ("Cannot judge", PAIN_UNKNOWN),
]
INJURY_CHOICES = [
    ("Bleeding", INJURY_BLEEDING),
    ("Fracture", INJURY_FRACTURE),
    ("Burn", INJURY_BURN),
    ("Entrapped / crushed", INJURY_ENTRAPPED),
    ("Near explosion", INJURY_EXPLOSION),
    ("Abdominal pain (blunt trauma)", INJURY_ABDOMINAL),
    ("Head impact / trauma", INJURY_HEAD_TRAUMA),
]
BURN_LOC_CHOICES = [
    ("Face", BURN_FACE), ("Neck", BURN_NECK), ("Other", BURN_OTHER),
]
AIRWAY_CHOICES = [
    ("Soot in mouth/nose", AIRWAY_SOOT),
    ("Hoarse voice", AIRWAY_HOARSE),
    ("None", AIRWAY_NONE),
]
SPECIAL_CHOICES = [
    ("Pregnant", SPECIAL_PREGNANT),
    ("Child (<8 yrs)", SPECIAL_CHILD),
    ("Elderly (>65 yrs)", SPECIAL_ELDERLY),
]
PREG_SYM_CHOICES = [
    ("Abdominal pain", PREG_ABDOMINAL),
    ("Vaginal bleeding", PREG_BLEEDING),
    ("Decreased fetal movement", PREG_FETAL),
]
ZONE_OVERRIDE_CHOICES = [(name, name) for code, name in ZONE_NAME.items()
                        if code != ZONE_NONE]


# ---------------------------------------------------------------------------
# State container
# ---------------------------------------------------------------------------
class FieldState:
    def __init__(self, geofence_path: str | None = None):
        self.geofence: Optional[GeoFence] = None
        if geofence_path and Path(geofence_path).exists():
            try:
                self.geofence = GeoFence.from_geojson(geofence_path)
            except Exception:
                self.geofence = None
        self.gps = GPSBridge(meshtastic_iface=None)
        self.field_ai: Optional[FieldAI] = None
        self.patients: List[Dict[str, Any]] = []   # list of {"form","screening","result"}

    def use_field_ai(self, enabled: bool, endpoint: str | None = None) -> None:
        if enabled:
            self.field_ai = FieldAI(endpoint=endpoint or "http://127.0.0.1:8080/v1/chat/completions")
        else:
            self.field_ai = None


# ---------------------------------------------------------------------------
# Form -> result helpers
# ---------------------------------------------------------------------------
def evaluate_form(form: Dict[str, Any]) -> Dict[str, Any]:
    screening = form_to_screening(form)
    record = form_to_patient_record(form)
    result = triage_and_risk(screening, patient_record=record)
    return {
        "form": form,
        "screening": screening,
        "result": result,
        "patient_record": record,
    }


def _format_result_md(eval_out: Dict[str, Any]) -> str:
    r = eval_out["result"]
    risks = r.get("hidden_risks", [])
    md = [
        f"### Triage tag: **{r['triage_tag']}**",
        f"Priority score: **{r['priority_score']}**  |  "
        f"Confidence: **{r['confidence']}**  |  "
        f"Needs human review: **{r['needs_human_review']}**",
        "",
        "**Rationale:**",
    ]
    for line in r.get("rationale", []):
        md.append(f"- {line}")
    md.append("")
    md.append("**12-Q answers:**")
    for q in [f"q{i}" for i in range(1, 13)]:
        md.append(f"- {q.upper()}: {eval_out['screening'].get(q)}")
    if risks:
        md.append("")
        md.append("**Hidden risks (with citations):**")
        for risk in risks:
            md.append(f"- **{risk['risk']}** ({risk['risk_level']})")
            md.append(f"  - Detail: {risk['detail']}")
            md.append(f"  - Timeline: {risk['timeline']}")
            md.append(f"  - Action: {risk['action']}")
            md.append(f"  - Source: {risk['source']}")
    return "\n".join(md)


# ---------------------------------------------------------------------------
# UI builder
# ---------------------------------------------------------------------------
def build_app(geofence_path: str | None = "data/zones/demo_zones.geojson") -> gr.Blocks:
    state = FieldState(geofence_path=geofence_path)

    with gr.Blocks(title="EmergencyNet Field — v3.0") as demo:
        gr.Markdown(
            "# EmergencyNet — Field Triage (v3.0)\n"
            "Pure-Python deterministic engine. AI is optional and may only "
            "*escalate* answers (No → Yes) — never reverse."
        )

        with gr.Tab("Patient form"):
            patient_id = gr.Textbox(label="Patient ID", value="P001")
            with gr.Row():
                walking = gr.Checkbox(label="Patient can walk (ambulatory)")
                age = gr.Number(label="Estimated age", precision=0, value=30)

            specials = gr.CheckboxGroup(
                choices=SPECIAL_CHOICES, label="Special markers"
            )

            preg_symptoms = gr.CheckboxGroup(
                choices=PREG_SYM_CHOICES,
                label="Pregnancy symptoms (only used if 'Pregnant' is checked)",
                visible=False,
            )

            with gr.Row():
                breathing = gr.Radio(
                    choices=BREATHING_CHOICES,
                    label="Breathing", value=BREATHING_NORMAL,
                )
                resp_rate = gr.Number(
                    label="Resp rate (breaths/min, optional)", precision=0,
                )
            with gr.Row():
                pulse = gr.Radio(
                    choices=PULSE_CHOICES, label="Radial pulse", value=PULSE_STRONG,
                )
                mental = gr.Radio(
                    choices=MENTAL_CHOICES, label="Mental status", value=MENTAL_ALERT,
                )

            pain = gr.Radio(
                choices=PAIN_CHOICES, label="Pain response", value=PAIN_YES,
            )

            injuries = gr.CheckboxGroup(
                choices=INJURY_CHOICES, label="Injury types"
            )

            burn_loc = gr.CheckboxGroup(
                choices=BURN_LOC_CHOICES, label="Burn location",
                visible=False,
            )
            airway = gr.CheckboxGroup(
                choices=AIRWAY_CHOICES, label="Airway signs",
                visible=False,
            )
            entrap_min = gr.Number(
                label="Entrapment minutes", precision=0, visible=False,
            )

            notes = gr.Textbox(label="Free-text notes (optional)", lines=2)

            # GPS controls
            with gr.Accordion("GPS & zone", open=False):
                gps_lat = gr.Number(label="Latitude (manual)", precision=6)
                gps_lon = gr.Number(label="Longitude (manual)", precision=6)
                zone_override = gr.Dropdown(
                    choices=[("Auto from GPS", "AUTO")] + ZONE_OVERRIDE_CHOICES,
                    label="Zone override (used if GPS empty)",
                    value="AUTO",
                )

            evaluate_btn = gr.Button("Evaluate (deterministic)", variant="primary")
            ai_review_btn = gr.Button("Ask field AI to review notes")
            multilingual_btn = gr.Button("Multilingual AI review (zh/vi/id/tl/ms/th)")

            result_md = gr.Markdown()
            ai_suggestion_box = gr.JSON(label="AI suggestions (must accept manually)")
            accept_qs = gr.CheckboxGroup(
                choices=[(q.upper(), q) for q in [f"q{i}" for i in range(1, 13)]],
                label="Accept these AI escalations",
            )
            apply_btn = gr.Button("Apply accepted escalations & re-evaluate")

            send_btn = gr.Button("Save patient → outbox", variant="stop")

            # Conditional renders
            def _toggle_preg(specials_val: List[str]):
                return gr.update(visible=SPECIAL_PREGNANT in (specials_val or []))

            def _toggle_burn(injuries_val: List[str]):
                show = INJURY_BURN in (injuries_val or [])
                return (gr.update(visible=show), gr.update(visible=show))

            def _toggle_entrap(injuries_val: List[str]):
                return gr.update(visible=INJURY_ENTRAPPED in (injuries_val or []))

            specials.change(_toggle_preg, inputs=specials, outputs=preg_symptoms)
            injuries.change(_toggle_burn, inputs=injuries, outputs=[burn_loc, airway])
            injuries.change(_toggle_entrap, inputs=injuries, outputs=entrap_min)

            # Evaluate handler
            def _gather_form(*vals):
                (pid, walking, age, specials, preg_sym, breathing, resp_rate,
                 pulse, mental, pain, injuries, burn_loc, airway,
                 entrap_min, notes, gps_lat, gps_lon, zone_override) = vals

                gps = None
                if gps_lat is not None and gps_lon is not None:
                    try:
                        if float(gps_lat) != 0 or float(gps_lon) != 0:
                            gps = (float(gps_lat), float(gps_lon))
                    except (TypeError, ValueError):
                        gps = None

                form = {
                    "patient_id": pid,
                    "walking": walking,
                    "age": age,
                    "special_markers": specials,
                    "preg_symptoms": preg_sym,
                    "breathing_status": breathing,
                    "resp_rate": resp_rate,
                    "pulse_radial": pulse,
                    "mental_status": mental,
                    "pain_response": pain,
                    "injury_types": injuries,
                    "burn_location": burn_loc,
                    "airway_signs": airway,
                    "entrapment_min": entrap_min,
                    "notes": notes,
                    "gps": gps,
                    "zone_override": zone_override,
                }
                return form

            inputs_all = [
                patient_id, walking, age, specials, preg_symptoms, breathing,
                resp_rate, pulse, mental, pain, injuries, burn_loc, airway,
                entrap_min, notes, gps_lat, gps_lon, zone_override,
            ]

            def _on_evaluate(*vals):
                form = _gather_form(*vals)
                eval_out = evaluate_form(form)
                state.patients_pending = eval_out  # type: ignore[attr-defined]
                return _format_result_md(eval_out), [], []

            evaluate_btn.click(
                _on_evaluate, inputs=inputs_all,
                outputs=[result_md, ai_suggestion_box, accept_qs],
            )

            def _on_ai_review(*vals):
                form = _gather_form(*vals)
                screening = form_to_screening(form)
                if state.field_ai is None:
                    state.use_field_ai(True)
                review = review_notes_with_ai(form, screening,
                                              state.field_ai.as_callable())
                if not review.get("ai_used"):
                    return [{"info": "AI offline or notes empty — no suggestions."}]
                return review.get("suggestions", [])

            ai_review_btn.click(
                _on_ai_review, inputs=inputs_all, outputs=ai_suggestion_box,
            )

            def _on_multilingual_review(*vals):
                form = _gather_form(*vals)
                notes = form.get("notes", "")
                if not notes.strip():
                    return [{"info": "No notes to review."}]
                screening = form_to_screening(form)
                if state.field_ai is None:
                    state.use_field_ai(True)
                result = translate_and_review(
                    notes=notes,
                    current_answers=screening,
                    ai_callable=state.field_ai.as_callable(),
                )
                if not result.get("ok"):
                    return [{"error": result.get("error", "Multilingual call failed")}]
                out = []
                if result.get("detected_lang") and result["detected_lang"] != "en":
                    out.append({
                        "info": f"Detected: {result['detected_lang']}",
                        "translation_en": result.get("translation_en", ""),
                    })
                out.extend(result.get("suggestions", []))
                if not out:
                    out.append({"info": "No escalations from multilingual review."})
                return out

            multilingual_btn.click(
                _on_multilingual_review, inputs=inputs_all, outputs=ai_suggestion_box,
            )

            def _on_apply(*vals_and_accepted):
                *vals, accepted, suggestions = vals_and_accepted
                form = _gather_form(*vals)
                screening = form_to_screening(form)
                if suggestions:
                    suggs_list = suggestions if isinstance(suggestions, list) else []
                    screening = apply_suggestions(screening, accepted or [], suggs_list)
                record = form_to_patient_record(form)
                result = triage_and_risk(screening, patient_record=record)
                eval_out = {
                    "form": form, "screening": screening,
                    "result": result, "patient_record": record,
                }
                state.patients_pending = eval_out  # type: ignore[attr-defined]
                return _format_result_md(eval_out)

            apply_btn.click(
                _on_apply,
                inputs=inputs_all + [accept_qs, ai_suggestion_box],
                outputs=result_md,
            )

            outbox_md = gr.Markdown(label="Outbox")

            def _on_save(*vals):
                form = _gather_form(*vals)
                eval_out = evaluate_form(form)
                state.patients.append(eval_out)
                lines = [f"## Outbox ({len(state.patients)} patients)"]
                for i, p in enumerate(state.patients, 1):
                    r = p["result"]
                    lines.append(
                        f"{i}. {p['form'].get('patient_id')} — "
                        f"**{r['triage_tag']}** (score {r['priority_score']}, "
                        f"conf {r['confidence']})"
                    )
                return "\n".join(lines)

            send_btn.click(_on_save, inputs=inputs_all, outputs=outbox_md)

        with gr.Tab("Outbox & Send"):
            send_status = gr.Markdown("Outbox is empty.")
            refresh_btn = gr.Button("Refresh outbox")
            send_lora_btn = gr.Button("Encode + send via LoRa", variant="primary")
            packet_preview = gr.Textbox(label="Packet hex (preview)", lines=4)

            def _refresh():
                if not state.patients:
                    return "Outbox is empty.", ""
                ranked = rank_patients([p["result"] for p in state.patients])
                lines = [f"## {len(ranked)} patients (ranked)"]
                for r in ranked:
                    lines.append(
                        f"- rank {r.get('evacuation_rank')}: "
                        f"**{r['triage_tag']}** "
                        f"score {r['priority_score']} conf {r['confidence']}"
                    )
                return "\n".join(lines), ""

            refresh_btn.click(_refresh, outputs=[send_status, packet_preview])

            def _encode_only():
                if not state.patients:
                    return "Outbox empty.", ""
                flat = []
                zone_codes: List[int] = []
                for p in state.patients:
                    flat.append(build_patient_record_for_packet(
                        p["result"], p["patient_record"],
                        review_flag=REVIEW_NONE,
                    ))
                    form = p.get("form", {}) or {}
                    gps = form.get("gps")
                    override = (form.get("zone_override") or "AUTO").upper()
                    z_code = 0
                    if state.geofence is not None and gps:
                        try:
                            info = state.geofence.lookup(
                                float(gps[0]), float(gps[1]),
                            )
                            z_code = int(info.get("code") or 0)
                        except (TypeError, ValueError, IndexError):
                            z_code = 0
                    if z_code == 0 and override and override != "AUTO":
                        info = manual_zone_override(override)
                        z_code = int(info.get("code") or 0)
                    zone_codes.append(z_code)

                # Pick the highest-priority zone in this batch (packet header
                # carries a single zone_code byte for all patients).
                from .geo_fence import _ZONE_PRIORITY
                packet_zone = max(
                    zone_codes,
                    key=lambda c: _ZONE_PRIORITY.get(c, 0),
                    default=0,
                )
                pkt = encode_packet(
                    team_id=1, patients=flat[:12], zone_code=packet_zone,
                )
                state.patients.clear()
                from .constants import ZONE_NAME
                zname = ZONE_NAME.get(packet_zone, "NONE")
                return (
                    f"Encoded {len(flat[:12])} patients ({len(pkt)} bytes), "
                    f"packet zone: **{zname}**.",
                    pkt.hex(),
                )

            send_lora_btn.click(_encode_only, outputs=[send_status, packet_preview])

        with gr.Tab("Settings"):
            gr.Markdown("## Field AI status")
            ai_endpoint = gr.Textbox(
                label="llama.cpp endpoint",
                value="http://127.0.0.1:8080/v1/chat/completions",
            )
            check_btn = gr.Button("Check AI availability")
            ai_status = gr.Markdown()

            def _check_ai(ep):
                state.use_field_ai(True, endpoint=ep)
                ok = state.field_ai.available()
                return f"AI reachable: **{ok}** ({ep})"

            check_btn.click(_check_ai, inputs=ai_endpoint, outputs=ai_status)

            gr.Markdown("## Geofence")
            zones_md = gr.Markdown(
                f"Loaded zones: {', '.join(state.geofence.list_zones()) if state.geofence else '(no geofence)'}"
            )

    return demo


def main():
    demo = build_app()
    demo.launch(server_name="0.0.0.0", server_port=7860, show_error=True)


if __name__ == "__main__":
    main()
