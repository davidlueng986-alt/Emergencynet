"""Tests for the v3 hackathon additions.

Covers:
  - multilingual.translate_and_review safety (No -> Yes only)
  - multimodal.MultimodalReviewer image encoding + safety
  - meshtastic_broadcaster rate limiting + UTF-8 truncation
  - action_engine policy gating + tool-call parsing + offline fallback
  - end-to-end: anomaly_detector -> ActionEngine -> broadcaster
"""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path

import pytest

from emergencynet.multilingual import (
    SUPPORTED_LANGUAGES, translate_and_review,
    _filter_safe_suggestions, _parse_strict_json,
)
from emergencynet.multimodal import (
    MultimodalReviewer, _encode_image_b64, _format_form_summary,
)
from emergencynet.meshtastic_broadcaster import (
    MeshAlertBroadcaster, _truncate_utf8,
    PRIORITY_CRITICAL, PRIORITY_HIGH, PRIORITY_INFO, MAX_ALERT_BYTES,
)
from emergencynet.action_engine import (
    ActionEngine, BROADCAST_POLICY, COMPOSE_ALERT_TOOL,
    _extract_tool_call_args, _normalize_args,
)
from emergencynet.constants import ANSWER_YES, ANSWER_NO, ANSWER_UNKNOWN


# =====================================================================
# Multilingual
# =====================================================================
class TestMultilingualSafety:

    def test_supported_languages_contains_asia_core(self):
        codes = {c for c, _ in SUPPORTED_LANGUAGES}
        # core Asia coverage required by README narrative
        for needed in ("zh", "zh-tw", "ja", "vi", "id", "tl"):
            assert needed in codes

    def test_filter_drops_yes_to_no(self):
        # AI tries to downgrade — must be silently dropped
        suggestions = [
            {"q": "q9", "from": "Yes", "to": "No", "rationale": "fake"},
        ]
        out = _filter_safe_suggestions(suggestions, {"q9": ANSWER_YES})
        assert out == []

    def test_filter_drops_unknown_override(self):
        # AI tries to overwrite Unknown — must be dropped
        suggestions = [
            {"q": "q9", "from": "Unknown", "to": "Yes", "rationale": "fake"},
        ]
        out = _filter_safe_suggestions(suggestions, {"q9": ANSWER_UNKNOWN})
        assert out == []

    def test_filter_drops_invalid_q(self):
        suggestions = [
            {"q": "q99", "from": "No", "to": "Yes", "rationale": "fake"},
        ]
        out = _filter_safe_suggestions(suggestions, {})
        assert out == []

    def test_filter_accepts_legitimate_no_to_yes(self):
        suggestions = [
            {"q": "q9", "from": "No", "to": "Yes",
             "rationale": "soot in oropharynx noted"},
        ]
        out = _filter_safe_suggestions(suggestions, {"q9": ANSWER_NO})
        assert len(out) == 1
        assert out[0]["q"] == "q9"
        assert out[0]["from"] == ANSWER_NO
        assert out[0]["to"] == ANSWER_YES

    def test_filter_drops_when_current_already_yes(self):
        # Even with valid No -> Yes shape, if current value is already
        # Yes the suggestion is moot and dropped (defense in depth).
        suggestions = [
            {"q": "q9", "from": "No", "to": "Yes", "rationale": "..."},
        ]
        out = _filter_safe_suggestions(suggestions, {"q9": ANSWER_YES})
        assert out == []

    def test_parse_extracts_json_from_fenced_block(self):
        raw = '```json\n{"detected_lang": "vi", "translation_en": "test", "suggestions": []}\n```'
        parsed = _parse_strict_json(raw)
        assert parsed is not None
        assert parsed["detected_lang"] == "vi"

    def test_parse_extracts_from_prosey_response(self):
        raw = ("Here is the JSON:\n"
               '{"detected_lang": "ja", "translation_en": "...", "suggestions": []}\n'
               "Hope that helps.")
        parsed = _parse_strict_json(raw)
        assert parsed is not None
        assert parsed["detected_lang"] == "ja"

    def test_parse_returns_none_for_garbage(self):
        assert _parse_strict_json("not json at all, no braces here") is None

    def test_translate_handles_offline_callable(self):
        # When the AI callable returns empty, we get a clean ok=False
        result = translate_and_review(
            notes="腹痛劇烈",
            current_answers={"q9": ANSWER_NO},
            ai_callable=lambda _p: "",
        )
        assert result["ok"] is False
        assert result["suggestions"] == []
        assert result["error"]

    def test_translate_handles_callable_exception(self):
        def boom(_):
            raise RuntimeError("network down")
        result = translate_and_review(
            notes="hello",
            current_answers={},
            ai_callable=boom,
        )
        assert result["ok"] is False
        assert "network down" in result["error"]

    def test_translate_empty_notes_short_circuits(self):
        # Calling AI for empty notes wastes tokens; the function returns
        # a clean ok=True with empty translation.
        result = translate_and_review(
            notes="",
            current_answers={"q1": ANSWER_NO},
            ai_callable=lambda _p: pytest.fail("should not be called"),
        )
        assert result["ok"] is True
        assert result["translation_en"] == ""
        assert result["suggestions"] == []

    def test_translate_full_happy_path(self):
        def fake_ai(_):
            return json.dumps({
                "detected_lang": "vi",
                "translation_en": "Patient has soot in oropharynx, hoarse voice",
                "suggestions": [
                    {"q": "q9", "from": "No", "to": "Yes",
                     "rationale": "soot + hoarse = airway burn risk"},
                ],
            })
        result = translate_and_review(
            notes="Bệnh nhân có muội than và khàn giọng",
            current_answers={f"q{i}": ANSWER_NO for i in range(1, 13)},
            ai_callable=fake_ai,
        )
        assert result["ok"] is True
        assert result["detected_lang"] == "vi"
        assert "soot" in result["translation_en"].lower()
        assert len(result["suggestions"]) == 1
        assert result["suggestions"][0]["q"] == "q9"


# =====================================================================
# Multimodal
# =====================================================================
class TestMultimodal:

    def test_encode_b64_from_bytes(self):
        b = b"\xff\xd8\xff\xe0fake jpeg"
        out = _encode_image_b64(b)
        assert base64.b64decode(out) == b

    def test_encode_b64_from_path(self, tmp_path):
        p = tmp_path / "test.jpg"
        p.write_bytes(b"hello world")
        out = _encode_image_b64(p)
        assert base64.b64decode(out) == b"hello world"

    def test_encode_b64_too_large_rejected(self):
        big = b"\x00" * (9 * 1024 * 1024)
        with pytest.raises(ValueError, match="too large"):
            _encode_image_b64(big)

    def test_encode_b64_missing_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            _encode_image_b64(tmp_path / "nope.jpg")

    def test_format_form_summary_skips_empty(self):
        out = _format_form_summary({
            "age": 45, "sex": "M",
            "burn_location": [], "preg_symptoms": None,
            "injury_types": ["burn", "explosion"],
        })
        assert "age: 45" in out
        assert "sex: M" in out
        assert "burn_location" not in out
        assert "preg_symptoms" not in out
        assert "burn, explosion" in out

    def test_reviewer_unavailable_does_not_crash(self):
        r = MultimodalReviewer(endpoint="http://127.0.0.1:1/v1/chat/completions")
        # No process there — should return False, not throw
        assert r.available() is False

    def test_reviewer_handles_malformed_image(self):
        r = MultimodalReviewer()
        out = r.review_photo(
            image_path=b"\x00" * (9 * 1024 * 1024),  # too large
            form_summary={"age": 30},
            current_answers={"q9": ANSWER_NO},
        )
        assert out["ok"] is False
        assert out["error"]


# =====================================================================
# Mesh Alert Broadcaster
# =====================================================================
class TestBroadcaster:

    def _make(self, send_text=None):
        sent = []
        if send_text is None:
            def _st(t):
                sent.append(t)
                return True
            send_text = _st
        b = MeshAlertBroadcaster(transport_send_text=send_text)
        return b, sent

    def test_constructor_requires_a_transport(self):
        with pytest.raises(ValueError):
            MeshAlertBroadcaster()  # type: ignore[call-arg]

    def test_critical_message_sends_with_prefix(self):
        b, sent = self._make()
        result = b.broadcast("critical", "RED_SURGE", "5 RED in 6 min, suspect MCI")
        assert result["sent"] is True
        assert PRIORITY_CRITICAL in sent[0]
        assert "RED_SURGE" in sent[0]

    def test_high_message_uses_high_prefix(self):
        b, sent = self._make()
        b.broadcast("high", "BURN_CLUSTER", "thermal event")
        assert PRIORITY_HIGH in sent[0]

    def test_unknown_severity_falls_to_info(self):
        b, sent = self._make()
        b.broadcast("weird", "X", "y")
        assert PRIORITY_INFO in sent[0]

    def test_rate_limit_suppresses_repeat_high(self):
        clock = [1000.0]
        b = MeshAlertBroadcaster(
            transport_send_text=lambda t: True,
            clock=lambda: clock[0],
        )
        first = b.broadcast("high", "RESP_CLUSTER", "msg1")
        clock[0] += 5  # 5s later, still inside the rate window
        second = b.broadcast("high", "RESP_CLUSTER", "msg2")
        assert first["sent"] is True
        assert second["sent"] is False
        assert "rate-limited" in second["reason"]

    def test_rate_limit_does_not_suppress_critical(self):
        # Critical alerts must always go through, even back-to-back.
        clock = [1000.0]
        b = MeshAlertBroadcaster(
            transport_send_text=lambda t: True,
            clock=lambda: clock[0],
        )
        b.broadcast("critical", "RED_SURGE", "first")
        clock[0] += 1
        second = b.broadcast("critical", "CRUSH_CLUSTER", "second")
        assert second["sent"] is True

    def test_send_log_records_each_send(self):
        b, _ = self._make()
        b.broadcast("critical", "RED_SURGE", "x")
        b.broadcast("critical", "CRUSH_CLUSTER", "y")
        log = b.sent_log()
        assert len(log) == 2
        assert log[0]["anomaly_type"] == "RED_SURGE"
        assert log[1]["anomaly_type"] == "CRUSH_CLUSTER"

    def test_transport_failure_returns_unsent(self):
        b = MeshAlertBroadcaster(transport_send_text=lambda t: False)
        out = b.broadcast("critical", "X", "y")
        assert out["sent"] is False
        assert out["reason"] == "transport-failure"

    def test_transport_exception_returns_unsent(self):
        def boom(_):
            raise RuntimeError("radio offline")
        b = MeshAlertBroadcaster(transport_send_text=boom)
        out = b.broadcast("critical", "X", "y")
        assert out["sent"] is False

    def test_packet_fallback_path(self):
        sent = []
        b = MeshAlertBroadcaster(transport_send_packet=lambda p: sent.append(p) or True)
        out = b.broadcast("critical", "X", "y")
        assert out["sent"] is True
        assert sent[0].startswith(PRIORITY_CRITICAL.encode())


class TestUtf8Truncation:

    def test_short_passes_through(self):
        assert _truncate_utf8("hi", 10) == "hi"

    def test_ascii_truncates_with_ellipsis(self):
        out = _truncate_utf8("a" * 100, 20)
        assert len(out.encode("utf-8")) <= 20
        assert out.endswith("…")

    def test_cjk_does_not_break_codepoint(self):
        # 「狀況危急」is 12 bytes UTF-8 (3 bytes each), 4 codepoints.
        # If we set max_bytes=10, naive truncation would split the
        # 4th character; we must drop it cleanly.
        text = "狀況危急" * 5
        out = _truncate_utf8(text, 11)
        # Decoded must be valid (no replacement chars)
        assert "\ufffd" not in out
        assert len(out.encode("utf-8")) <= 11

    def test_alert_text_under_mtu(self):
        b, sent = TestBroadcaster()._make()
        long_msg = "結構崩塌,5 RED tags 在 6 分鐘內出現,需立即派 USAR 隊伍 + 4 BLS 救護車," * 5
        b.broadcast("critical", "CRUSH_CLUSTER", long_msg)
        assert len(sent[0].encode("utf-8")) <= MAX_ALERT_BYTES


# =====================================================================
# Action Engine
# =====================================================================
class TestActionEngine:

    def _make(self, ai_response: str):
        sent = []
        def fake_ai(prompt, tools):
            assert tools and tools[0]["function"]["name"] == "compose_mesh_alert"
            return ai_response
        bcast = MeshAlertBroadcaster(transport_send_text=lambda t: sent.append(t) or True)
        engine = ActionEngine(base_ai_call=fake_ai, broadcaster=bcast)
        return engine, sent, bcast

    def test_policy_skips_unknown_anomaly(self):
        engine, sent, _ = self._make("{}")
        results = engine.process_alerts([
            {"type": "DOES_NOT_EXIST", "severity": "critical",
             "message": "x", "matches": 1, "n": 1},
        ])
        assert results[0]["outcome"] == "policy-skip"
        assert sent == []

    def test_policy_requires_matching_severity(self):
        # RED_SURGE is in policy but only authorised at 'critical'
        # severity. A 'high' RED_SURGE should be skipped.
        engine, sent, _ = self._make("{}")
        results = engine.process_alerts([
            {"type": "RED_SURGE", "severity": "high",
             "message": "x", "matches": 5, "n": 10},
        ])
        assert results[0]["outcome"] == "policy-skip"
        assert sent == []

    def test_critical_red_surge_triggers_broadcast(self):
        ai_response = json.dumps({
            "tool_calls": [{
                "id": "call_1",
                "function": {
                    "name": "compose_mesh_alert",
                    "arguments": json.dumps({
                        "severity": "critical",
                        "anomaly_type": "RED_SURGE",
                        "message_body": "5 RED in 8 min — activate L3 MCM",
                        "cite_protocol": "WHO MCM Section 22",
                    }),
                },
            }],
        })
        engine, sent, _ = self._make(ai_response)
        results = engine.process_alerts([
            {"type": "RED_SURGE", "severity": "critical",
             "message": "5 RED tags in 8 min", "matches": 5, "n": 10},
        ])
        assert results[0]["outcome"] == "broadcast"
        assert results[0]["send_result"]["sent"] is True
        assert "RED_SURGE" in sent[0]
        assert "5 RED in 8 min" in sent[0]
        assert "WHO MCM" in sent[0]

    def test_llm_offline_falls_back_to_rules(self):
        # Simulate base AI returning empty — engine must still broadcast
        # using the deterministic anomaly_detector message.
        engine, sent, _ = self._make("")
        results = engine.process_alerts([
            {"type": "RED_SURGE", "severity": "critical",
             "message": "rule-based fallback message", "matches": 5, "n": 10},
        ])
        assert results[0]["outcome"] == "broadcast"
        assert "rule-based fallback message" in sent[0]

    def test_extract_tool_call_args_openai_shape(self):
        raw = json.dumps({
            "tool_calls": [{
                "function": {
                    "name": "compose_mesh_alert",
                    "arguments": json.dumps({
                        "severity": "critical",
                        "anomaly_type": "X",
                        "message_body": "hi",
                    }),
                },
            }],
        })
        out = _extract_tool_call_args(raw)
        assert out is not None
        assert out["severity"] == "critical"
        assert out["message_body"] == "hi"

    def test_extract_tool_call_args_direct_shape(self):
        raw = json.dumps({
            "severity": "high", "anomaly_type": "Y",
            "message_body": "ok", "cite_protocol": "ERG 2024",
        })
        out = _extract_tool_call_args(raw)
        assert out["cite_protocol"] == "ERG 2024"

    def test_extract_tool_call_args_garbage_returns_none(self):
        assert _extract_tool_call_args("not json") is None
        assert _extract_tool_call_args("") is None

    def test_normalize_truncates_long_body(self):
        out = _normalize_args({"message_body": "A" * 500})
        assert len(out["message_body"]) == 180

    def test_compose_tool_schema_well_formed(self):
        # Sanity: tools must satisfy the OpenAI shape we send to Ollama.
        assert COMPOSE_ALERT_TOOL["type"] == "function"
        f = COMPOSE_ALERT_TOOL["function"]
        assert f["name"] == "compose_mesh_alert"
        for r in ("severity", "anomaly_type", "message_body"):
            assert r in f["parameters"]["required"]


class TestEndToEnd:

    def test_anomaly_detector_to_mesh_full_flow(self):
        # Wire the real anomaly_detector to a real ActionEngine to a real
        # broadcaster (with stubbed transport). This is the demo path.
        from emergencynet.anomaly_detector import AnomalyDetector
        from emergencynet.constants import (
            BREATHING_RAPID_WEAK, BREATHING_NORMAL,
            INJURY_BURN, INJURY_ENTRAPPED,
            TAG_RED, TAG_YELLOW,
        )

        det = AnomalyDetector(window_size=30)
        # 6 RED tags within the same minute => RED_SURGE critical.
        for i in range(6):
            det.add({
                "patient_id": f"P{i}",
                "triage_tag": TAG_RED,
                "breathing_status": BREATHING_NORMAL,
                "injury_types": [],
            })
        alerts = det.evaluate()
        assert any(a["type"] == "RED_SURGE" for a in alerts)

        ai_response = json.dumps({
            "tool_calls": [{
                "function": {
                    "name": "compose_mesh_alert",
                    "arguments": json.dumps({
                        "severity": "critical",
                        "anomaly_type": "RED_SURGE",
                        "message_body": "MCI escalation — request L3 mobilization",
                        "cite_protocol": "WHO MCM Sec. 22",
                    }),
                },
            }],
        })
        sent = []
        bcast = MeshAlertBroadcaster(transport_send_text=lambda t: sent.append(t) or True)
        engine = ActionEngine(
            base_ai_call=lambda p, tools: ai_response,
            broadcaster=bcast,
        )
        engine.process_alerts(alerts)
        assert len(sent) >= 1
        # The broadcast must carry the priority prefix and the type
        assert "[CRIT]" in sent[0]
        assert "RED_SURGE" in sent[0]
