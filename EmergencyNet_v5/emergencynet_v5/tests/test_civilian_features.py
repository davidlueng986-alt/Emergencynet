"""Tests for civilian / GPS / map features: mesh_positions, civilian_intake, map_widget."""
from __future__ import annotations

import time
import pytest

from emergencynet.mesh_positions import (
    MeshPositionTracker, attach_to_bridge, STALE_AFTER_S,
)
from emergencynet.civilian_intake import (
    CivilianIntake, SEVERITY_COLOR, DEDUPE_WINDOW_S, LONG_DEDUPE_WINDOW_S,
)
from emergencynet.map_widget import (
    render_map_html, _centre_of_markers, DEFAULT_CENTRE,
    _triage_tag_color, _folium_color_from_severity,
)


# =====================================================================
# Mesh positions
# =====================================================================
class TestMeshPositionTracker:

    def test_handle_position_packet_normalises_int_coords(self):
        t = MeshPositionTracker()
        # Meshtastic int*1e7 format
        t.handle_position_packet(
            "node-1",
            {"latitudeI": 223193000, "longitudeI": 1141694000},
            {"name": "EN-FIELD-01"},
        )
        snap = t.snapshot()
        assert len(snap) == 1
        assert abs(snap[0]["lat"] - 22.3193) < 0.001
        assert abs(snap[0]["lon"] - 114.1694) < 0.001
        assert snap[0]["name"] == "EN-FIELD-01"

    def test_handle_position_packet_accepts_float_coords(self):
        t = MeshPositionTracker()
        t.handle_position_packet(
            "node-2",
            {"latitude": 22.5, "longitude": 114.0},
            {"rxRssi": -85, "rxSnr": 7.5},
        )
        snap = t.snapshot()
        assert snap[0]["rssi"] == -85
        assert snap[0]["snr"] == 7.5

    def test_missing_coords_are_dropped(self):
        t = MeshPositionTracker()
        t.handle_position_packet("node-x", {"latitude": None, "longitude": None})
        assert t.snapshot() == []

    def test_stale_nodes_filtered(self):
        t = MeshPositionTracker(stale_after_s=10.0)
        t.handle_position_packet(
            "fresh-node",
            {"latitude": 22.3, "longitude": 114.1},
            {"ts": time.time()},
        )
        t.handle_position_packet(
            "old-node",
            {"latitude": 22.4, "longitude": 114.2},
            {"ts": time.time() - 60},  # stale
        )
        active = t.snapshot()
        assert len(active) == 1
        assert active[0]["node_id"] == "fresh-node"

        # include_stale=True returns both
        all_nodes = t.snapshot(include_stale=True)
        assert len(all_nodes) == 2

    def test_remove_and_clear(self):
        t = MeshPositionTracker()
        t.handle_position_packet("a", {"latitude": 1, "longitude": 1})
        t.handle_position_packet("b", {"latitude": 2, "longitude": 2})
        t.remove_node("a")
        assert len(t.snapshot()) == 1
        t.clear()
        assert t.snapshot() == []

    def test_handle_raw_packet_only_processes_position_portnum(self):
        t = MeshPositionTracker()
        # portnum=3 → POSITION_APP, should be processed
        t.handle_raw_packet(
            b"raw-bytes",
            {
                "from": "node-z",
                "portnum": 3,
                "decoded_position": {"latitude": 22.3, "longitude": 114.1},
            },
        )
        # portnum=256 → our APP_PORT, should be ignored
        t.handle_raw_packet(
            b"binary-patient",
            {"from": "node-y", "portnum": 256},
        )
        snap = t.snapshot()
        assert len(snap) == 1
        assert snap[0]["node_id"] == "node-z"

    def test_attach_to_bridge_with_set_on_position(self):
        captured = []

        class MockBridge:
            def set_on_position(self, cb):
                captured.append(cb)

        b = MockBridge()
        t = attach_to_bridge(b)
        # The bridge now has the tracker's handler registered
        assert len(captured) == 1
        # Calling that callback feeds the tracker
        captured[0]("node-1", {"latitude": 22.3, "longitude": 114.1}, {})
        assert len(t.snapshot()) == 1

    def test_attach_to_bridge_preserves_existing_packet_handler(self):
        existing_calls = []

        class MockBridge:
            def __init__(self):
                self._on_packet = lambda p, m: existing_calls.append((p, m))
            def set_on_packet(self, cb):
                self._on_packet = cb

        b = MockBridge()
        existing = b._on_packet
        b._on_packet = existing  # explicit
        t = attach_to_bridge(b)
        # Now feed a position packet — both tracker AND existing handler fire
        b._on_packet(
            b"x",
            {"from": "n1", "portnum": 3,
             "decoded_position": {"latitude": 22.3, "longitude": 114.1}},
        )
        assert len(t.snapshot()) == 1
        assert len(existing_calls) == 1


# =====================================================================
# Civilian intake
# =====================================================================
class TestCivilianIntake:

    def test_valid_report_accepted(self):
        ci = CivilianIntake()
        result = ci.submit({
            "lat": 22.3193,
            "lon": 114.1694,
            "summary_en": "person not breathing",
            "severity_hint": "critical",
            "language": "yue",
        })
        assert result["ok"] is True
        assert result["incident_id"]
        assert len(ci.snapshot()) == 1

    def test_missing_coords_rejected(self):
        ci = CivilianIntake()
        result = ci.submit({"summary_en": "help"})
        assert result["ok"] is False
        assert "lat/lon" in result["error"]

    def test_out_of_range_coords_rejected(self):
        ci = CivilianIntake()
        result = ci.submit({"lat": 99, "lon": 999, "summary_en": "x"})
        assert result["ok"] is False
        assert "out of range" in result["error"]

    def test_invalid_severity_falls_back_to_moderate(self):
        ci = CivilianIntake()
        result = ci.submit({
            "lat": 22.3, "lon": 114.1,
            "severity_hint": "extreme-doom-bringer",
        })
        assert result["ok"]
        rec = ci.snapshot()[0]
        assert rec["severity_hint"] == "moderate"
        assert rec["color"] == SEVERITY_COLOR["moderate"]

    def test_dedup_by_incident_id(self):
        ci = CivilianIntake()
        r1 = ci.submit({
            "incident_id": "abc-123",
            "lat": 22.3, "lon": 114.1,
        })
        r2 = ci.submit({
            "incident_id": "abc-123",
            "lat": 22.3, "lon": 114.1,
        })
        assert r1["ok"]
        assert r2["ok"]
        assert r2.get("duplicate") is True
        assert len(ci.snapshot()) == 1

    def test_acknowledge_marks_report(self):
        ci = CivilianIntake()
        r = ci.submit({"lat": 22.3, "lon": 114.1})
        assert ci.acknowledge(r["incident_id"]) is True
        # Acknowledged reports are still in the store but flagged
        records = ci.snapshot(active_only=False)
        assert records[0]["acknowledged"] is True

    def test_active_only_filters_old_reports(self):
        ci = CivilianIntake()
        ci.submit({"lat": 22.3, "lon": 114.1, "ts": time.time() - 9999})
        ci.submit({"lat": 22.4, "lon": 114.2, "ts": time.time()})
        active = ci.snapshot(active_only=True, max_age_s=1800)
        assert len(active) == 1

    def test_callback_fires_on_new_report(self):
        called = []
        ci = CivilianIntake(on_new_report=called.append)
        ci.submit({"lat": 22.3, "lon": 114.1})
        assert len(called) == 1
        assert called[0]["lat"] == 22.3

    def test_callback_exception_does_not_break_submit(self):
        def boom(_):
            raise RuntimeError("dashboard offline")
        ci = CivilianIntake(on_new_report=boom)
        result = ci.submit({"lat": 22.3, "lon": 114.1})
        assert result["ok"]
        assert len(ci.snapshot()) == 1

    def test_max_reports_cap(self):
        ci = CivilianIntake(max_reports=3)
        for i in range(10):
            ci.submit({
                "lat": 22.3 + i*0.001,
                "lon": 114.1,
                "incident_id": f"id-{i}",
            })
        recs = ci.snapshot()
        assert len(recs) == 3

    def test_long_text_truncated(self):
        ci = CivilianIntake()
        big = "X" * 5000
        ci.submit({"lat": 22, "lon": 114, "summary_en": big, "raw_text": big})
        rec = ci.snapshot()[0]
        assert len(rec["summary_en"]) == 500
        assert len(rec["raw_text"]) == 1000

    def test_queued_offline_flag_preserved(self):
        """Civilian app outbox: report generated offline, submitted later."""
        ci = CivilianIntake()
        # Simulate a 47-minute-old report that the phone outbox flushed
        # when connectivity returned.
        old_ts = time.time() - 47 * 60
        ci.submit({
            "lat": 22.3, "lon": 114.1,
            "summary_en": "wall collapse, two trapped",
            "severity_hint": "critical",
            "ts": old_ts,
            "queued_offline": True,
            "incident_id": "queued-001",
        })
        snap = ci.snapshot(active_only=True, max_age_s=3600)
        assert len(snap) == 1
        assert snap[0]["queued_offline"] is True
        assert snap[0]["delayed"] is True  # exposed on snapshot for UI
        # received_ts is when the base got it, ts is when it happened
        assert snap[0]["received_ts"] > snap[0]["ts"]

    def test_long_dedup_window_for_offline_retries(self):
        """Same incident from outbox retry within 6h should dedupe."""
        ci = CivilianIntake()
        r1 = ci.submit({
            "lat": 22.3, "lon": 114.1,
            "incident_id": "outbox-7",
            "queued_offline": True,
            "ts": time.time() - 3600,  # 1h ago
        })
        # Same incident_id re-sent 5 min later (also from outbox, network
        # blip kicked it back). Default dedupe is 60s; queued-offline
        # extends to 6h.
        r2 = ci.submit({
            "lat": 22.3, "lon": 114.1,
            "incident_id": "outbox-7",
            "queued_offline": True,
            "ts": time.time() - 3300,
        })
        assert r1["ok"] and not r1.get("duplicate")
        assert r2["ok"] and r2.get("duplicate") is True
        assert len(ci.snapshot(active_only=False)) == 1

    def test_long_dedupe_window_constant_is_reasonable(self):
        """Sanity check the LONG_DEDUPE_WINDOW_S is in expected range."""
        assert LONG_DEDUPE_WINDOW_S >= 3600  # at least 1 hour
        assert LONG_DEDUPE_WINDOW_S <= 86400  # at most 24 hours


# =====================================================================
# Map widget
# =====================================================================
class TestMapWidget:

    def test_centre_falls_back_to_hk_when_no_markers(self):
        c = _centre_of_markers([], [], [])
        assert c == DEFAULT_CENTRE

    def test_centre_is_centroid_of_markers(self):
        nodes = [
            {"lat": 22.0, "lon": 114.0},
            {"lat": 23.0, "lon": 115.0},
        ]
        c = _centre_of_markers(nodes, [], [])
        assert abs(c[0] - 22.5) < 0.001
        assert abs(c[1] - 114.5) < 0.001

    def test_acknowledged_civilian_reports_excluded_from_centre(self):
        c = _centre_of_markers(
            [],
            [{"lat": 50, "lon": 100, "acknowledged": True}],
            [],
        )
        # Only had one civilian, but it's acknowledged → fallback
        assert c == DEFAULT_CENTRE

    def test_render_returns_html_string(self):
        # Even with no markers, should produce some HTML
        html = render_map_html(field_nodes=[], civilian_reports=[], patient_zones=[])
        assert isinstance(html, str)
        assert len(html) > 100

    def test_render_with_markers_includes_data(self):
        html = render_map_html(
            field_nodes=[
                {"node_id": "n1", "name": "EN-FIELD-01",
                 "lat": 22.32, "lon": 114.17,
                 "rssi": -90, "snr": 6.0,
                 "last_seen_ts": time.time(), "age_s": 1.0,
                 "short_name": "F01"},
            ],
            civilian_reports=[
                {"incident_id": "abc", "lat": 22.31, "lon": 114.16,
                 "summary_en": "person not breathing",
                 "severity_hint": "critical", "language": "yue",
                 "ts": time.time(), "age_s": 5.0,
                 "color": "#d9000a", "acknowledged": False},
            ],
            patient_zones=[
                {"patient_id": "P001", "lat": 22.33, "lon": 114.18,
                 "tag": "RED", "priority_score": 110, "zone": "ZONE_CHEM"},
            ],
        )
        assert "EN-FIELD-01" in html or "F01" in html
        # Folium HTML always contains the leaflet bootstrap
        assert "leaflet" in html.lower() or "person not breathing" in html

    def test_severity_colour_maps_known_values(self):
        assert _folium_color_from_severity("critical") == "red"
        assert _folium_color_from_severity("CRITICAL") == "red"
        assert _folium_color_from_severity("info") == "blue"
        assert _folium_color_from_severity("nonsense") == "gray"

    def test_triage_tag_colour_maps_known_values(self):
        assert _triage_tag_color("RED") == "#dc2626"
        assert _triage_tag_color("YELLOW") == "#eab308"
        assert _triage_tag_color("BLACK") == "#000000"
        assert _triage_tag_color("UNKNOWN") == "#6b7280"
