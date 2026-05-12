"""End-to-end test: encode a packet at field, decode + shadow + compare at base."""
from emergencynet.bit_packer import encode_packet, build_patient_record_for_packet
from emergencynet.gateway import BaseGateway
from emergencynet.screening import form_to_screening, form_to_patient_record
from emergencynet.triage_core import triage_and_risk
from emergencynet.constants import (
    TAG_RED, TAG_GREEN,
    BREATHING_NORMAL, BREATHING_RAPID_WEAK,
    PULSE_STRONG, MENTAL_ALERT, PAIN_YES,
    INJURY_BLEEDING, INJURY_ENTRAPPED,
    SPECIAL_PREGNANT,
)


def _make_form(**over):
    base = {
        "patient_id": "P001",
        "walking": True,
        "age": 30,
        "special_markers": [],
        "preg_symptoms": [],
        "breathing_status": BREATHING_NORMAL,
        "pulse_radial": PULSE_STRONG,
        "mental_status": MENTAL_ALERT,
        "pain_response": PAIN_YES,
        "injury_types": [],
        "burn_location": [],
        "airway_signs": [],
        "entrapment_min": None,
        "gps": (35.4425, 139.6330),
    }
    base.update(over)
    return base


def _full_pipeline(form):
    screening = form_to_screening(form)
    record = form_to_patient_record(form)
    result = triage_and_risk(screening, patient_record=record)
    flat = build_patient_record_for_packet(result, record)
    return result, flat


def test_e2e_green_patient_no_disagreement():
    form = _make_form()
    _, flat = _full_pipeline(form)
    pkt = encode_packet(team_id=1, patients=[flat])

    gw = BaseGateway()
    update = gw.handle_raw(pkt)
    assert update["patients_received"] == 1
    diff = update["per_patient"][0]["diff"]
    assert diff["field_tag"] == TAG_GREEN
    assert diff["shadow_tag"] == TAG_GREEN
    assert diff["has_disagreement"] is False


def test_e2e_red_patient_round_trip():
    form = _make_form(breathing_status=BREATHING_RAPID_WEAK,
                      injury_types=[INJURY_BLEEDING])
    result, flat = _full_pipeline(form)
    pkt = encode_packet(team_id=1, patients=[flat])
    gw = BaseGateway()
    update = gw.handle_raw(pkt)
    assert update["patients_received"] == 1
    p = update["per_patient"][0]
    assert p["diff"]["field_tag"] == TAG_RED
    assert p["diff"]["shadow_tag"] == TAG_RED


def test_e2e_anomaly_burn_cluster_triggers():
    """Send several burn patients in a single packet — anomaly fires."""
    from emergencynet.constants import INJURY_BURN, BURN_FACE
    forms = [
        _make_form(patient_id=f"P{i:03d}", injury_types=[INJURY_BURN],
                   burn_location=[BURN_FACE])
        for i in range(1, 4)
    ]
    flats = [_full_pipeline(f)[1] for f in forms]
    pkt = encode_packet(team_id=1, patients=flats)
    gw = BaseGateway()
    update = gw.handle_raw(pkt)
    types = {a["type"] for a in update["alerts"]}
    assert "BURN_CLUSTER" in types


def test_e2e_pregnant_q7_redirects_to_red():
    form = _make_form(
        special_markers=[SPECIAL_PREGNANT],
        preg_symptoms=["vaginal_bleeding"],
    )
    result, flat = _full_pipeline(form)
    assert result["triage_tag"] == TAG_RED
    pkt = encode_packet(team_id=1, patients=[flat])
    gw = BaseGateway()
    update = gw.handle_raw(pkt)
    assert update["per_patient"][0]["diff"]["field_tag"] == TAG_RED
