#!/usr/bin/env python3
"""End-to-end demo: load sample_patients.json -> run full field+base pipeline.

Exercises every code path the actual UI would touch:

    1. form_to_screening + form_to_patient_record  (per patient)
    2. triage_and_risk
    3. rank_patients (priority queue)
    4. build_patient_record_for_packet
    5. encode_packet (LoRa wire)
    6. BaseGateway.handle_raw (decode + shadow + compare + anomaly)
    7. build_sitrep
    8. GeoFence.lookup (per patient GPS -> zone)
    9. AnomalyDetector aggregate signals
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from emergencynet.screening import form_to_screening, form_to_patient_record
from emergencynet.triage_core import triage_and_risk, rank_patients, summarise_tags
from emergencynet.bit_packer import build_patient_record_for_packet, encode_packet
from emergencynet.gateway import BaseGateway
from emergencynet.geo_fence import GeoFence, _ZONE_PRIORITY
from emergencynet.sitrep_generator import build_sitrep
from emergencynet.constants import TAG_RED, TAG_YELLOW, TAG_GREEN, TAG_BLACK


ROOT = Path(__file__).resolve().parent.parent


def load_patients():
    path = ROOT / "data" / "demo" / "sample_patients.json"
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    patients = load_patients()
    print(f"=== Demo: loaded {len(patients)} patients ===\n")

    # ------------------------------------------------------------------
    # 1) Field-side pipeline
    # ------------------------------------------------------------------
    fence = GeoFence.from_geojson(ROOT / "data" / "zones" / "demo_zones.geojson")
    print(f"Geofence loaded zones: {fence.list_zones()}\n")

    field_results = []
    flat_records = []
    for p in patients:
        screening = form_to_screening(p)
        record = form_to_patient_record(p)
        result = triage_and_risk(screening, patient_record=record)

        # GPS -> zone
        gps = p.get("gps")
        zinfo = fence.lookup(gps[0], gps[1]) if gps else {"name": "NONE"}

        print(f"  {p['patient_id']:>5} | tag={result['triage_tag']:<6} "
              f"score={result['priority_score']:>4} "
              f"conf={result['confidence']:>4} "
              f"risks={[r['qkey'] for r in result['hidden_risks']]} "
              f"zone={zinfo['name']}")

        field_results.append({"form": p, "screening": screening,
                              "result": result, "patient_record": record,
                              "zone": zinfo})
        flat_records.append(build_patient_record_for_packet(result, record))

    # ------------------------------------------------------------------
    # 2) Tag summary + ranking
    # ------------------------------------------------------------------
    tag_summary = summarise_tags([f["result"] for f in field_results])
    print(f"\nTag summary: RED={tag_summary[TAG_RED]} "
          f"YELLOW={tag_summary[TAG_YELLOW]} "
          f"GREEN={tag_summary[TAG_GREEN]} "
          f"BLACK={tag_summary[TAG_BLACK]}")

    ranked = rank_patients([f["result"] for f in field_results])
    print("\nEvacuation order (top 5):")
    for r in ranked[:5]:
        print(f"  rank {r['evacuation_rank']:>2}: {r['triage_tag']:<6} "
              f"score={r['priority_score']:>4} pid={r.get('patient_record',{}).get('patient_id','?')}")

    # ------------------------------------------------------------------
    # 3) LoRa encode + base decode (12-patient packet)
    # ------------------------------------------------------------------
    print("\n=== LoRa wire ===")
    # Pick the highest-priority zone in the batch for the packet header
    batch_zones = [f["zone"].get("code", 0) or 0 for f in field_results[:12]]
    packet_zone = max(
        batch_zones,
        key=lambda c: _ZONE_PRIORITY.get(c, 0),
        default=0,
    )
    pkt = encode_packet(
        team_id=1, patients=flat_records[:12], zone_code=packet_zone,
    )
    print(f"Encoded packet: {len(pkt)} bytes ({len(flat_records[:12])} patients)")
    print(f"First 32 bytes hex: {pkt[:32].hex()}")

    gw = BaseGateway()
    update = gw.handle_raw(pkt)

    print(f"\nBase decoded: {update['patients_received']} patients")
    print(f"Anomaly alerts triggered: {len(update['alerts'])}")
    for a in update["alerts"]:
        print(f"  [{a['severity']}] {a['type']}: {a['message']}")

    print("\nField-vs-shadow disagreements:")
    diffs = [pp["diff"] for pp in update["per_patient"]]
    any_disagreement = False
    for d in diffs:
        if d.get("has_disagreement"):
            any_disagreement = True
            print(f"  P{d['patient_id']:03d} severity={d['severity']:<8} "
                  f"field={d['field_tag']:<6} shadow={d['shadow_tag']:<6} "
                  f"answer-diffs={len(d['answer_diffs'])} "
                  f"risk-mismatches={len(d['risks_field_only'])+len(d['risks_shadow_only'])}")
    if not any_disagreement:
        print("  (none — full convergence between field and base)")

    # ------------------------------------------------------------------
    # 4) SITREP
    # ------------------------------------------------------------------
    snap = gw.snapshot()
    sitrep = build_sitrep(
        snap.get("patients", []),
        update["alerts"],
        snap.get("disagreements", []),
        zone_breakdown=snap.get("zone_counts"),
    )
    print("\n=== SITREP markdown ===")
    print(sitrep["markdown"][:1500])

    print("\n=== Done ===")


if __name__ == "__main__":
    main()
