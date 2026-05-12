#!/usr/bin/env python3
"""Generate the demo patient JSON used by the field/base demo flow.

Outputs ``data/demo/sample_patients.json`` containing 12 patients that
exercise every triage path: BLACK, RED via vital, RED via hidden risk,
YELLOW, GREEN, pediatric, geriatric, pregnant, blast quiet, etc.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from emergencynet.constants import (  # noqa: E402
    BREATHING_NORMAL, BREATHING_RAPID_WEAK, BREATHING_ABSENT,
    PULSE_STRONG, PULSE_WEAK, PULSE_ABSENT,
    MENTAL_ALERT, MENTAL_CONFUSED, MENTAL_UNRESPONSIVE,
    PAIN_YES, PAIN_NO, PAIN_UNKNOWN,
    INJURY_BLEEDING, INJURY_FRACTURE, INJURY_BURN, INJURY_ENTRAPPED,
    INJURY_EXPLOSION, INJURY_ABDOMINAL, INJURY_HEAD_TRAUMA,
    BURN_FACE, AIRWAY_HOARSE, AIRWAY_SOOT,
    SPECIAL_PREGNANT, SPECIAL_CHILD, SPECIAL_ELDERLY,
    PREG_BLEEDING, PREG_FETAL,
)


# Demo location: Yokohama waterfront (matches demo_zones.geojson)
BASE_LAT, BASE_LON = 35.4425, 139.6330


def _form(pid, **over):
    base = {
        "patient_id": pid,
        "walking": True,
        "age": 35,
        "special_markers": [],
        "preg_symptoms": [],
        "breathing_status": BREATHING_NORMAL,
        "resp_rate": None,
        "pulse_radial": PULSE_STRONG,
        "mental_status": MENTAL_ALERT,
        "pain_response": PAIN_YES,
        "injury_types": [],
        "burn_location": [],
        "airway_signs": [],
        "entrapment_min": None,
        "notes": "",
        "gps": [BASE_LAT, BASE_LON],
    }
    base.update(over)
    return base


PATIENTS = [
    # 1. BLACK: apnea
    _form("P001", breathing_status=BREATHING_ABSENT, age=40,
          notes="Apneic after airway repositioning."),
    # 2. RED: rapid weak breathing + bleeding
    _form("P002", walking=False, breathing_status=BREATHING_RAPID_WEAK,
          injury_types=[INJURY_BLEEDING], pain_response=PAIN_YES,
          notes="Severe leg laceration, RR 36."),
    # 3. RED: pulse absent
    _form("P003", walking=False, pulse_radial=PULSE_ABSENT,
          mental_status=MENTAL_CONFUSED,
          injury_types=[INJURY_FRACTURE], age=55,
          notes="Crush to pelvis, no radial pulse."),
    # 4. RED: unresponsive
    _form("P004", walking=False, mental_status=MENTAL_UNRESPONSIVE, age=22,
          injury_types=[INJURY_HEAD_TRAUMA],
          notes="Found unconscious near wall collapse."),
    # 5. RED: hidden Q5 — crush 45 min
    _form("P005", walking=False,
          injury_types=[INJURY_ENTRAPPED], entrapment_min=45,
          notes="Trapped under beam ~45 min, dark urine."),
    # 6. RED: hidden Q7 — pregnant + bleeding
    _form("P006", walking=True, age=29,
          special_markers=[SPECIAL_PREGNANT],
          preg_symptoms=[PREG_BLEEDING, PREG_FETAL],
          notes="Pregnant 28w, vaginal bleeding after fall."),
    # 7. RED: hidden Q9 — face burn + soot
    _form("P007", walking=True,
          injury_types=[INJURY_BURN], burn_location=[BURN_FACE],
          airway_signs=[AIRWAY_SOOT, AIRWAY_HOARSE], age=42,
          notes="Tanker fire, hoarse voice, soot in nostrils."),
    # 8. RED: hidden Q12 — blast quiet
    _form("P008", walking=True,
          injury_types=[INJURY_EXPLOSION],
          breathing_status=BREATHING_NORMAL,
          mental_status=MENTAL_ALERT, pulse_radial=PULSE_STRONG,
          age=33,
          notes="Standing 8m from blast, currently asymptomatic."),
    # 9. YELLOW: stable but non-ambulatory
    _form("P009", walking=False, injury_types=[INJURY_FRACTURE], age=45,
          pain_response=PAIN_YES, notes="Closed femur fracture, alert, stable."),
    # 10. GREEN: walking wounded
    _form("P010", walking=True, injury_types=[INJURY_BLEEDING], age=27,
          notes="Lacerated forearm, walking, alert."),
    # 11. GREEN with hidden Q11 — elderly + head impact + confused
    _form("P011", walking=True, age=72,
          special_markers=[SPECIAL_ELDERLY],
          injury_types=[INJURY_HEAD_TRAUMA],
          mental_status=MENTAL_CONFUSED,
          notes="Hit head on falling shelf; on warfarin; mildly confused."),
    # 12. Pediatric YELLOW
    _form("P012", walking=False, age=6,
          special_markers=[SPECIAL_CHILD],
          breathing_status=BREATHING_NORMAL, resp_rate=28,
          injury_types=[INJURY_FRACTURE], pain_response=PAIN_YES,
          notes="6yo, closed tib/fib fracture."),
]


def main():
    out = Path(__file__).resolve().parent.parent / "data" / "demo" / "sample_patients.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(PATIENTS, indent=2), encoding="utf-8")
    print(f"Wrote {len(PATIENTS)} patients -> {out}")


if __name__ == "__main__":
    main()
