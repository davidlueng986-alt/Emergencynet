"""Base-station Gradio dashboard.

Shows live SITREP, patient list, anomaly alerts, comparator
disagreements and an Advisor panel that calls ``StrategyAI`` on demand.

Designed to be driven by ``BaseGateway`` — the gateway pushes updates
into a shared state via the ``handle_decoded`` callback registered in
``gateway.set_on_update``.

v5 additions: Live map (field-team GPS dots + civilian distress
markers + patient zones), civilian app intake (HTTP intake of
distress reports from internet-connected civilian phones running the
on-device first-aid AI).
"""
from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional

import gradio as gr

from .gateway import BaseGateway
from .sitrep_generator import build_sitrep
from .strategy_ai import StrategyAI
from .base_ai import BaseAI
from .action_engine import ActionEngine
from .meshtastic_broadcaster import MeshAlertBroadcaster
from .mesh_positions import MeshPositionTracker, attach_to_bridge
from .civilian_intake import CivilianIntake
from .map_widget import render_map_html


class DashboardState:
    def __init__(self):
        self.gateway = BaseGateway(on_update=self._on_update)
        self.last_update: Dict[str, Any] = {}
        self.advice: Optional[Dict[str, Any]] = None
        self.strategy: Optional[StrategyAI] = None
        self.base_ai: Optional[BaseAI] = None
        self.action_engine: Optional[ActionEngine] = None
        self.broadcaster: Optional[MeshAlertBroadcaster] = None
        self.broadcast_log: List[Dict[str, Any]] = []
        # v5: GPS + civilian intake
        self.position_tracker = MeshPositionTracker()
        self.civilian_intake = CivilianIntake(
            on_new_report=self._on_civilian_report,
        )

    def _on_update(self, update: Dict[str, Any]) -> None:
        self.last_update = update
        # Auto-broadcast on critical alerts if action engine wired
        alerts = update.get("alerts") or []
        if alerts and self.action_engine is not None:
            try:
                actions = self.action_engine.process_alerts(
                    alerts, sitrep_context=str(update.get("zone_code", ""))
                )
                self.broadcast_log.extend(actions)
            except Exception as exc:
                self.broadcast_log.append({"outcome": "error", "error": str(exc)})

    def _on_civilian_report(self, rec: Dict[str, Any]) -> None:
        """Fire when a civilian distress report arrives. Pushed into
        broadcast log so commanders see a single feed."""
        self.broadcast_log.append({
            "outcome": "civilian_distress",
            "incident_id": rec["incident_id"],
            "severity": rec["severity_hint"],
            "summary": rec["summary_en"][:120],
            "delayed": rec.get("queued_offline", False),
            "ts": rec.get("ts"),
        })

    def attach_mesh(self, bridge) -> None:
        """Call once after the LoRa bridge is created so the position
        tracker subscribes to POSITION_APP packets."""
        attach_to_bridge(bridge, self.position_tracker)

    def ensure_strategy(self) -> StrategyAI:
        if self.strategy is None:
            self.strategy = StrategyAI()
        return self.strategy

    def ensure_action_engine(self) -> ActionEngine:
        """Wire up base_ai + broadcaster + action engine for auto-broadcast."""
        if self.action_engine is not None:
            return self.action_engine
        import os
        endpoint = os.getenv(
            "BASE_AI_URL", "http://127.0.0.1:11434/v1/chat/completions"
        )
        model = os.getenv("BASE_AI_MODEL", "gemma4:26b-a4b-it-q4_K_M")
        self.base_ai = BaseAI(endpoint=endpoint, model=model)

        # No-op transport by default; user wires real Meshtastic transport
        # in production. Stub records sends in self.broadcast_log.
        def _no_op(text: str) -> bool:
            return True

        self.broadcaster = MeshAlertBroadcaster(transport_send_text=_no_op)
        self.action_engine = ActionEngine(
            base_ai_call=self.base_ai.chat_with_tools,
            broadcaster=self.broadcaster,
            rag=None,
        )
        return self.action_engine


def _render_patient_table(snap: Dict[str, Any]) -> List[List[str]]:
    rows = []
    for p in snap.get("patients", []):
        rows.append([
            str(p.get("patient_id", "?")),
            str(p.get("triage_tag", "?")),
            f"{p.get('confidence', 0):.2f}",
            ",".join(p.get("hidden_risk_qs") or []) or "-",
            ",".join(p.get("injury_types") or []) or "-",
            str(p.get("age", "?")),
        ])
    return rows


def _render_disagreement_table(snap: Dict[str, Any]) -> List[List[str]]:
    rows = []
    for d in snap.get("disagreements", []):
        rows.append([
            str(d.get("patient_id", "?")),
            str(d.get("severity", "?")),
            str(d.get("field_tag", "?")),
            str(d.get("shadow_tag", "?")),
            f"answer-diffs={len(d.get('answer_diffs') or [])}",
        ])
    return rows


def build_dashboard() -> gr.Blocks:
    state = DashboardState()

    with gr.Blocks(title="EmergencyNet Base Station") as demo:
        gr.Markdown(
            "# EmergencyNet Base Station\n"
            "Live SITREP, shadow inference + advisor over a dual-collection "
            "ChromaDB RAG."
        )

        with gr.Tab("SITREP"):
            sitrep_md = gr.Markdown("(no packets yet)")
            refresh_btn = gr.Button("Refresh SITREP", variant="primary")

            def _refresh():
                snap = state.gateway.snapshot()
                alerts = state.last_update.get("alerts", [])
                sitrep = build_sitrep(
                    snap.get("patients", []),
                    alerts,
                    snap.get("disagreements", []),
                    zone_breakdown=snap.get("zone_counts"),
                    advice=state.advice,
                )
                return sitrep["markdown"]

            refresh_btn.click(_refresh, outputs=sitrep_md)

        with gr.Tab("Patients"):
            patient_table = gr.Dataframe(
                headers=["ID", "Tag", "Conf", "Risks", "Injuries", "Age"],
                wrap=True,
            )
            refresh_p = gr.Button("Refresh patients")
            refresh_p.click(
                lambda: _render_patient_table(state.gateway.snapshot()),
                outputs=patient_table,
            )

        with gr.Tab("Disagreements"):
            disagree_table = gr.Dataframe(
                headers=["ID", "Severity", "Field", "Shadow", "Detail"],
                wrap=True,
            )
            refresh_d = gr.Button("Refresh disagreements")
            refresh_d.click(
                lambda: _render_disagreement_table(state.gateway.snapshot()),
                outputs=disagree_table,
            )

        with gr.Tab("Advisor"):
            sitrep_input = gr.Textbox(
                label="SITREP / question for advisor", lines=4,
                placeholder="e.g. We have 6 burn casualties from a tanker fire. PPE?"
            )
            ask_btn = gr.Button("Ask advisor", variant="primary")
            advisor_md = gr.Markdown()

            def _on_ask(text):
                strat = state.ensure_strategy()
                advice = strat.advise(text)
                state.advice = advice
                lines = [
                    f"### Summary\n{advice.get('summary','-')}",
                    f"\n### HazMat\n{advice.get('hazmat','-')}",
                    f"\n### Command\n{advice.get('command','-')}",
                ]
                cits = advice.get("citations") or []
                if cits:
                    lines.append("\n### Citations\n" +
                                 "\n".join(f"- {c.get('source','?')} · {c.get('section','')}" for c in cits))
                return "\n".join(lines)

            ask_btn.click(_on_ask, inputs=sitrep_input, outputs=advisor_md)

        with gr.Tab("Inject test packet"):
            gr.Markdown(
                "Paste a hex-encoded LoRa packet to test the gateway end-to-end."
            )
            hex_in = gr.Textbox(label="Hex packet")
            inject_btn = gr.Button("Inject")
            inject_status = gr.Markdown()

            def _inject(hexstr: str):
                try:
                    payload = bytes.fromhex((hexstr or "").strip())
                except ValueError:
                    return "Invalid hex."
                try:
                    result = state.gateway.handle_raw(payload)
                except Exception as exc:
                    return f"Decode error: {exc}"
                return (
                    f"Decoded {result.get('patients_received')} patients. "
                    f"Alerts={len(result.get('alerts') or [])}."
                )

            inject_btn.click(_inject, inputs=hex_in, outputs=inject_status)

        with gr.Tab("Map"):
            gr.Markdown(
                "Live operations map. **🔵 Blue** = field-team radios "
                "(GPS via Meshtastic mesh). **🆘 Coloured pins** = civilian "
                "distress reports (severity-coded). **🔴🟡🟢** = patient "
                "triage zones. Auto-refreshes every 5 seconds."
            )
            map_html = gr.HTML(label="Live Operations Map")
            map_refresh = gr.Button("Refresh map", size="sm")

            def _render_map() -> str:
                # Build patient_zones from the latest patient list (with GPS)
                patient_zones = []
                snap = state.gateway.snapshot()
                for p in snap.get("patients", []) or []:
                    gps = p.get("gps") or p.get("location")
                    if gps and len(gps) == 2:
                        patient_zones.append({
                            "patient_id": p.get("patient_id", "?"),
                            "lat": gps[0], "lon": gps[1],
                            "tag": p.get("triage_tag", "UNKNOWN"),
                            "priority_score": p.get("priority_score"),
                            "zone": p.get("zone_code"),
                        })
                return render_map_html(
                    field_nodes=state.position_tracker.snapshot(),
                    civilian_reports=state.civilian_intake.snapshot(),
                    patient_zones=patient_zones,
                )

            map_refresh.click(_render_map, outputs=[map_html])
            # Auto-refresh — Gradio Timer (graceful: not all versions have it)
            try:
                _timer = gr.Timer(5)
                _timer.tick(_render_map, outputs=[map_html])
            except Exception:
                pass  # older Gradio: user must press Refresh

        with gr.Tab("Civilian intake"):
            gr.Markdown(
                "Civilian distress reports from the **separate civilian "
                "first-aid app** (the one running Gemma 4 E2B / E4B locally "
                "on phones). The app gives offline first-aid guidance always; "
                "the **Send to responders** button is internet-dependent — "
                "messages sent while offline are queued in the phone's outbox "
                "and flushed when connectivity returns. From this base's "
                "view a delayed message looks normal but is flagged "
                "`delayed=True` in the snapshot."
            )

            civ_table = gr.Dataframe(
                headers=["incident_id", "severity", "lang", "summary",
                         "delayed", "age_s", "acked"],
                wrap=True,
            )
            refresh_civ = gr.Button("Refresh civilian distress feed")

            def _render_civ() -> List[List[str]]:
                rows = []
                for r in state.civilian_intake.snapshot(
                    active_only=False, max_age_s=86400
                ):
                    rows.append([
                        r["incident_id"][:8],
                        r.get("severity_hint", "?"),
                        r.get("language", "?"),
                        r.get("summary_en", "")[:80],
                        "yes" if r.get("delayed") else "no",
                        str(r.get("age_s", "?")),
                        "yes" if r.get("acknowledged") else "no",
                    ])
                return rows

            refresh_civ.click(_render_civ, outputs=[civ_table])

            # Hidden API endpoint so the civilian app can POST distress JSON
            # via Gradio's API surface (avoids running a separate Flask app).
            api_input = gr.JSON(label="Incoming distress JSON", visible=False)
            api_output = gr.JSON(visible=False)
            api_btn = gr.Button("submit", visible=False)

            def _api_submit(report):
                return state.civilian_intake.submit(report or {})

            api_btn.click(
                _api_submit, inputs=[api_input], outputs=[api_output],
                api_name="civilian_distress",
            )

            # Manual test injection — visible to operators for debugging
            gr.Markdown("---\n### Manual test injection (for demo / debug)")
            test_json = gr.Textbox(
                label="Distress JSON payload",
                lines=6,
                value=(
                    '{\n'
                    '  "lat": 22.3193, "lon": 114.1694,\n'
                    '  "summary_en": "person collapsed, not breathing",\n'
                    '  "raw_text": "<original language text here>",\n'
                    '  "language": "yue", "severity_hint": "critical",\n'
                    '  "queued_offline": false\n'
                    '}'
                ),
            )
            test_status = gr.Markdown()
            test_btn = gr.Button("Inject test distress report")

            def _inject_test(text: str) -> str:
                try:
                    payload = json.loads(text or "{}")
                except json.JSONDecodeError as exc:
                    return f"❌ Invalid JSON: {exc}"
                result = state.civilian_intake.submit(payload)
                if not result.get("ok"):
                    return f"❌ Rejected: {result.get('error')}"
                return (
                    f"✅ Accepted. incident_id=`{result['incident_id']}` "
                    f"duplicate={result.get('duplicate', False)}"
                )

            test_btn.click(_inject_test, inputs=[test_json],
                           outputs=[test_status])

        with gr.Tab("Broadcasts"):
            gr.Markdown(
                "Auto-broadcasts composed by the function-calling LLM in "
                "response to gateway alerts. Wire BASE_AI_URL env var to "
                "Colab L4 / local Ollama to enable real generation."
            )
            arm_btn = gr.Button("Arm action engine (wire base AI + broadcaster)")
            arm_status = gr.Markdown()
            broadcast_md = gr.Markdown()
            refresh_b = gr.Button("Refresh broadcast log")

            def _arm():
                try:
                    state.ensure_action_engine()
                    return (
                        f"✅ Action engine armed. "
                        f"Base AI endpoint: `{state.base_ai.endpoint}`, "
                        f"model: `{state.base_ai.model}`. "
                        f"Available={state.base_ai.available()}"
                    )
                except Exception as exc:
                    return f"❌ Failed to arm: {exc}"

            arm_btn.click(_arm, outputs=arm_status)

            def _render_log():
                if not state.broadcast_log:
                    return "*No broadcasts yet.*"
                lines = [f"**{len(state.broadcast_log)} broadcast(s):**\n"]
                for i, a in enumerate(state.broadcast_log[-10:], 1):
                    out = a.get("outcome", "?")
                    if out == "broadcast" and a.get("composed"):
                        c = a["composed"]
                        lines.append(
                            f"{i}. **[{c.get('severity','?').upper()}] "
                            f"{c.get('anomaly_type','?')}**: "
                            f"{c.get('message_body','')} "
                            f"_(cite: {c.get('cite_protocol','-')})_"
                        )
                    elif out == "error":
                        lines.append(f"{i}. ❌ error: {a.get('error','?')}")
                    else:
                        lines.append(f"{i}. {out}")
                return "\n\n".join(lines)

            refresh_b.click(_render_log, outputs=broadcast_md)

    return demo


def main():
    demo = build_dashboard()
    demo.launch(server_name="0.0.0.0", server_port=7861, show_error=True)


if __name__ == "__main__":
    main()
