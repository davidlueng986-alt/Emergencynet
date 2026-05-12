"""Function-calling action engine.

Glue layer between ``anomaly_detector`` (deterministic) and the base AI
(LLM, function-calling). Architectural rule:

    The DECISION TO SEND is deterministic. anomaly_detector outputs the
    list of alerts; this module decides which severities trigger a
    broadcast based on a static policy.

    The ACTION CONTENT (alert message text) is LLM-generated via
    Gemma 4's native function-calling. The LLM receives the anomaly
    context and any retrieved RAG chunks, and returns a structured
    JSON action with the message body it wants broadcast.

This separation means:
  - A misbehaving LLM cannot trigger a false broadcast (gating is
    deterministic).
  - A clear LLM helps craft a precise, citation-grounded alert that
    a rules-only system could not write.
  - Everything is fully audited: anomaly trigger, LLM rationale, final
    sent text, mesh delivery status.

Function schema we expose to the LLM (per Gemma 4 native function
calling — see https://ai.google.dev/gemma/docs/capabilities/function-calling):

    compose_mesh_alert(
        severity:        "critical" | "high" | "info",
        anomaly_type:    str,
        message_body:    str (<=180 chars, UTF-8),
        cite_protocol:   str   # e.g. "ERG 2024 Guide 124"
    ) -> {sent: bool, ts: float, ...}
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Callable, Dict, List, Optional


# ---------------------------------------------------------------------------
# Static broadcast policy — deterministic
# ---------------------------------------------------------------------------
# Anomaly types and severities that authorise an outbound broadcast.
# Anything not in this set is logged but not broadcast.
BROADCAST_POLICY: Dict[str, str] = {
    "RED_SURGE":     "critical",
    "CRUSH_CLUSTER": "critical",
    "RESP_CLUSTER":  "high",
    "BURN_CLUSTER":  "high",
}


# ---------------------------------------------------------------------------
# Function schema given to the LLM. Both Ollama and llama-server accept
# the OpenAI tools-array schema; Gemma 4 follows it natively.
# ---------------------------------------------------------------------------
COMPOSE_ALERT_TOOL = {
    "type": "function",
    "function": {
        "name": "compose_mesh_alert",
        "description": (
            "Compose a single LoRa-mesh broadcast alert for incident "
            "command. The system will deliver this text over Meshtastic to "
            "every commander tablet in range. Keep message_body under 180 "
            "characters. Cite the protocol you draw from."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "severity": {
                    "type": "string",
                    "enum": ["critical", "high", "info"],
                    "description": "Match the anomaly severity provided.",
                },
                "anomaly_type": {
                    "type": "string",
                    "description": "Echo the anomaly type, e.g. RED_SURGE.",
                },
                "message_body": {
                    "type": "string",
                    "maxLength": 180,
                    "description": (
                        "Concrete actionable line. Examples: 'Activate "
                        "MCM L3, request USAR & 4 BLS units, suspect "
                        "structural collapse', or 'Suspect chemical "
                        "exposure, Level B PPE for entry, halt downwind "
                        "treatment within 200 m'."
                    ),
                },
                "cite_protocol": {
                    "type": "string",
                    "description": (
                        "Source protocol citation, e.g. 'ERG 2024 Guide "
                        "124' or 'WHO MCM 2022 Section 22'."
                    ),
                },
            },
            "required": ["severity", "anomaly_type", "message_body"],
        },
    },
}


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------
class ActionEngine:
    """Bridges anomaly_detector outputs to the mesh broadcaster.

    Inject:
      - base_ai_call: function(prompt: str, tools: list) -> str
                      raw model response that may contain a tool_calls
                      block. This is what BaseAI.chat() will look like
                      after the small extension in base_ai.py.
      - rag:          optional RAGStore for grounding context
      - broadcaster:  MeshAlertBroadcaster instance
    """

    def __init__(
        self,
        base_ai_call: Callable[[str, List[Dict[str, Any]]], str],
        broadcaster,
        rag=None,
    ):
        self._base_call = base_ai_call
        self._broadcaster = broadcaster
        self._rag = rag
        self._action_log: List[Dict[str, Any]] = []

    # ------------------------------------------------------------------
    # Main entry — feed in anomaly_detector.evaluate() output
    # ------------------------------------------------------------------
    def process_alerts(
        self,
        alerts: List[Dict[str, Any]],
        sitrep_context: str = "",
    ) -> List[Dict[str, Any]]:
        """For each alert that passes the static broadcast policy,
        ask the LLM to compose a message and send it.

        Returns a list of action records (one per processed alert).
        """
        results: List[Dict[str, Any]] = []
        for alert in alerts:
            atype = str(alert.get("type", ""))
            sev = str(alert.get("severity", "")).lower()
            allowed_sev = BROADCAST_POLICY.get(atype)
            if allowed_sev is None or sev != allowed_sev:
                # Not in policy — log and skip
                results.append(self._record(alert, "policy-skip", None))
                continue

            composed = self._compose_alert(alert, sitrep_context)
            if composed is None:
                # LLM unavailable or returned nothing usable.
                # Fall back to the rule-based message that anomaly_detector
                # already provided — preserves "system continues working
                # offline-from-LLM" property.
                composed = {
                    "severity": sev,
                    "anomaly_type": atype,
                    "message_body": alert.get("message", "")[:180],
                    "cite_protocol": "anomaly_detector-fallback",
                }

            send_result = self._broadcaster.broadcast(
                severity=composed["severity"],
                anomaly_type=composed["anomaly_type"],
                message_body=self._stitch_body(composed),
            )
            results.append(self._record(alert, "broadcast", composed, send_result))
        return results

    # ------------------------------------------------------------------
    # LLM composition
    # ------------------------------------------------------------------
    def _compose_alert(
        self,
        alert: Dict[str, Any],
        sitrep_context: str,
    ) -> Optional[Dict[str, Any]]:
        prompt = self._build_compose_prompt(alert, sitrep_context)
        try:
            raw = self._base_call(prompt, [COMPOSE_ALERT_TOOL])
        except Exception:
            return None
        if not raw:
            return None
        return _extract_tool_call_args(raw)

    def _build_compose_prompt(
        self,
        alert: Dict[str, Any],
        sitrep_context: str,
    ) -> str:
        rag_block = ""
        if self._rag is not None:
            try:
                cm_chunks = self._rag.query(
                    "command", alert.get("message", ""), k=3,
                )
                hz_chunks = self._rag.query(
                    "hazmat", alert.get("message", ""), k=2,
                )
                rag_block = _format_rag(cm_chunks + hz_chunks)
            except Exception:
                rag_block = ""

        return (
            "You are an Incident Command communications assistant. "
            "Compose a single LoRa-mesh broadcast alert by calling the "
            "compose_mesh_alert function. The alert will reach every "
            "commander tablet within radio range. The mesh has a 200-byte "
            "limit, so keep message_body under 180 characters. Be "
            "concrete and actionable; do not editorialize.\n\n"
            f"Anomaly trigger:\n  type: {alert.get('type')}\n"
            f"  severity: {alert.get('severity')}\n"
            f"  detail: {alert.get('message')}\n"
            f"  matches: {alert.get('matches')}/{alert.get('n')}\n\n"
            f"Sitrep context:\n{sitrep_context or '(none)'}\n\n"
            f"Reference protocols:\n{rag_block or '(no RAG hits)'}\n\n"
            "Now call compose_mesh_alert exactly once."
        )

    @staticmethod
    def _stitch_body(composed: Dict[str, Any]) -> str:
        body = composed.get("message_body", "") or ""
        cite = composed.get("cite_protocol", "")
        if cite and cite != "anomaly_detector-fallback":
            return f"{body} [{cite}]"
        return body

    # ------------------------------------------------------------------
    # Audit
    # ------------------------------------------------------------------
    def _record(
        self,
        alert: Dict[str, Any],
        outcome: str,
        composed: Optional[Dict[str, Any]],
        send_result: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        rec = {
            "ts": time.time(),
            "alert": alert,
            "outcome": outcome,
            "composed": composed,
            "send_result": send_result,
        }
        self._action_log.append(rec)
        return rec

    def action_log(self) -> List[Dict[str, Any]]:
        return list(self._action_log)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
_TOOL_CALL_BLOCK = re.compile(r"\{[^{}]*\"name\"\s*:\s*\"compose_mesh_alert\".*?\}",
                              re.DOTALL)


def _extract_tool_call_args(raw: str) -> Optional[Dict[str, Any]]:
    """Pull function-call arguments out of the model response.

    The OpenAI-compatible API returns tool calls in
        choices[0].message.tool_calls[0].function.arguments
    But our base_ai_call returns the raw text body. We accept either:
        - a JSON object containing a tool_calls array (OpenAI shape)
        - a fenced or unfenced JSON object with the tool name + args
        - a plain JSON object matching the args schema directly
    """
    if not raw:
        return None
    raw_strip = raw.strip()
    raw_strip = re.sub(r"^```(?:json)?\s*", "", raw_strip)
    raw_strip = re.sub(r"\s*```$", "", raw_strip)

    # Try OpenAI tool_calls shape first
    try:
        parsed = json.loads(raw_strip)
        if isinstance(parsed, dict):
            tcs = (parsed.get("tool_calls")
                   or parsed.get("message", {}).get("tool_calls"))
            if isinstance(tcs, list) and tcs:
                fn = tcs[0].get("function", {})
                args_raw = fn.get("arguments", "{}")
                if isinstance(args_raw, str):
                    args = json.loads(args_raw)
                else:
                    args = args_raw
                return _normalize_args(args)

            # Direct args shape?
            if "message_body" in parsed:
                return _normalize_args(parsed)
    except json.JSONDecodeError:
        pass

    # Last-ditch — find any object with message_body in the raw text
    m = re.search(r"\{[^{}]*message_body[^{}]*\}", raw_strip, re.DOTALL)
    if m:
        try:
            obj = json.loads(m.group(0))
            return _normalize_args(obj)
        except json.JSONDecodeError:
            return None
    return None


def _normalize_args(args: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "severity": str(args.get("severity", "info")).lower(),
        "anomaly_type": str(args.get("anomaly_type", "UNKNOWN")),
        "message_body": str(args.get("message_body", ""))[:180],
        "cite_protocol": str(args.get("cite_protocol", ""))[:60],
    }


def _format_rag(chunks: List[Dict[str, Any]]) -> str:
    if not chunks:
        return ""
    out = []
    for c in chunks[:5]:
        meta = c.get("metadata", {}) or {}
        src = meta.get("source", "?")
        sec = meta.get("section", "?")
        snippet = (c.get("text", "") or "")[:240]
        out.append(f"  - [{src} / {sec}] {snippet}")
    return "\n".join(out)
