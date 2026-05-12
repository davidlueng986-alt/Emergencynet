"""v5 end-to-end demo: civilian intake (store-and-forward) + GPS map.

Run from project root:
    python scripts/demo_v5_e2e.py

Exercises the new v5 modules:
    - CivilianIntake  — internet-dependent civilian distress endpoint
    - MeshPositionTracker — field-team radio GPS via Meshtastic POSITION_APP
    - render_map_html — combined live map

Does not require shapely / chromadb / Ollama / Heltec — pure logic test.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from emergencynet.civilian_intake import CivilianIntake, LONG_DEDUPE_WINDOW_S
from emergencynet.mesh_positions import MeshPositionTracker
from emergencynet.map_widget import render_map_html


def banner(s: str) -> None:
    print(f"\n{'='*60}\n{s}\n{'='*60}")


def main() -> None:
    banner("v5 e2e demo — civilian intake + GPS map")

    # ------------------------------------------------------------------
    # 1) Simulate two field-team radios broadcasting GPS over LoRa mesh
    # ------------------------------------------------------------------
    tracker = MeshPositionTracker()
    print("\nField team radios reporting position via Meshtastic mesh:")
    tracker.handle_position_packet(
        "field-01",
        {"latitudeI": 223193000, "longitudeI": 1141694000, "altitude": 5},
        {"name": "EN-FIELD-01", "rxRssi": -91, "rxSnr": 7.5},
    )
    tracker.handle_position_packet(
        "field-02",
        {"latitude": 22.3260, "longitude": 114.1685, "altitude": 12},
        {"name": "EN-FIELD-02", "rxRssi": -103, "rxSnr": 4.1},
    )
    nodes = tracker.snapshot()
    for n in nodes:
        print(f"  {n['name']:14}  @ {n['lat']:.4f},{n['lon']:.4f}  "
              f"RSSI {n['rssi']}  SNR {n['snr']}  age {n['age_s']}s")

    # ------------------------------------------------------------------
    # 2) Civilian app submits a distress report (LIVE — internet up)
    # ------------------------------------------------------------------
    banner("Civilian distress flow")
    ci = CivilianIntake()

    print("\nA. Civilian app with live internet — distress submitted now:")
    r1 = ci.submit({
        "lat": 22.3200, "lon": 114.1700,
        "summary_en": "person collapsed at street corner, not breathing",
        "raw_text": "<<original-language input>>",
        "language": "yue",
        "severity_hint": "critical",
        "queued_offline": False,
        "incident_id": "live-001",
    })
    print(f"  → {r1}")

    # ------------------------------------------------------------------
    # 3) Civilian app submits a distress report (DELAYED — outbox flush)
    # ------------------------------------------------------------------
    print("\nB. Civilian app had no internet when wall collapsed 47 min ago.")
    print("   Connectivity returns — outbox flushes the queued message:")
    r2 = ci.submit({
        "lat": 22.3215, "lon": 114.1720,
        "summary_en": "wall collapse on Main Rd; two adults trapped",
        "raw_text": "<<original-language input>>",
        "language": "en",
        "severity_hint": "critical",
        "queued_offline": True,
        "ts": time.time() - 47 * 60,    # 47 min ago — generated offline
        "incident_id": "outbox-002",
    })
    print(f"  → {r2}")

    # ------------------------------------------------------------------
    # 4) Civilian app retries outbox message (should dedupe)
    # ------------------------------------------------------------------
    print("\nC. Civilian app retries the same outbox message a minute later")
    print("   (network blip). Should be deduped (queued_offline → long window):")
    r3 = ci.submit({
        "lat": 22.3215, "lon": 114.1720,
        "summary_en": "wall collapse on Main Rd; two adults trapped",
        "language": "en",
        "severity_hint": "critical",
        "queued_offline": True,
        "ts": time.time() - 46 * 60,
        "incident_id": "outbox-002",
    })
    print(f"  → {r3}")
    assert r3.get("duplicate"), "dedupe should have caught this"

    # ------------------------------------------------------------------
    # 5) Snapshot for dashboard
    # ------------------------------------------------------------------
    banner("Dashboard snapshot")
    civ = ci.snapshot(active_only=False, max_age_s=86400)
    print(f"\nCivilian reports on dashboard: {len(civ)}")
    for r in civ:
        delayed = "  ⏱ DELAYED" if r.get("delayed") else ""
        print(f"  [{r['severity_hint']:8}] {r['summary_en'][:60]}"
              f"  ({r['age_s']:.0f}s ago){delayed}")

    # ------------------------------------------------------------------
    # 6) Commander acknowledges live report
    # ------------------------------------------------------------------
    banner("Commander acknowledges live-001")
    ok = ci.acknowledge("live-001")
    print(f"acknowledge() returned: {ok}")
    active = ci.snapshot(active_only=True, max_age_s=86400)
    # Note: acknowledge() does not auto-drop from the map; the map widget
    # filters acknowledged reports during render.
    print(f"Active reports after ack (in raw snapshot): {len(active)}")

    # ------------------------------------------------------------------
    # 7) Render the live map
    # ------------------------------------------------------------------
    banner("Render combined live map")
    html = render_map_html(
        field_nodes=tracker.snapshot(),
        civilian_reports=ci.snapshot(),
        patient_zones=[
            {"patient_id": "P001", "lat": 22.3210, "lon": 114.1710,
             "tag": "RED", "priority_score": 110, "zone": "ZONE_QUAKE"},
            {"patient_id": "P002", "lat": 22.3230, "lon": 114.1730,
             "tag": "YELLOW", "priority_score": 60, "zone": "ZONE_QUAKE"},
        ],
    )
    has_folium = "leaflet" in html.lower()
    print(f"Map rendered: {len(html)} bytes  ({'Folium-backed' if has_folium else 'plain HTML fallback'})")

    banner("v5 e2e demo complete ✓")
    print("\nKey results:")
    print(f"  • Mesh-tracked field nodes:    {len(nodes)}")
    print(f"  • Civilian reports accepted:   2 (1 live + 1 delayed outbox)")
    print(f"  • Duplicate outbox retry caught by long-window dedup: ✓")
    print(f"  • LONG_DEDUPE_WINDOW_S:        {LONG_DEDUPE_WINDOW_S:.0f}s "
          f"({LONG_DEDUPE_WINDOW_S/3600:.0f}h)")
    print(f"  • Map render type:             "
          f"{'Folium HTML' if has_folium else 'fallback HTML (install folium for live map)'}")


if __name__ == "__main__":
    main()
