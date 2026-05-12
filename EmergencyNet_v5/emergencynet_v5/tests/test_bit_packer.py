"""Round-trip tests for the 18-byte/patient LoRa packet codec."""
import pytest

from emergencynet.bit_packer import (
    encode_patient, decode_patient,
    encode_packet, decode_packet,
    build_patient_record_for_packet,
)
from emergencynet.constants import (
    PATIENT_BYTES, HEADER_BYTES,
    TAG_RED, TAG_YELLOW, TAG_GREEN,
    ANSWER_YES, ANSWER_NO, ANSWER_UNKNOWN,
    BREATHING_NORMAL, BREATHING_RAPID_WEAK,
    PULSE_STRONG, PULSE_ABSENT,
    MENTAL_ALERT, MENTAL_CONFUSED, MENTAL_UNRESPONSIVE,
    PAIN_NO,
    INJURY_BLEEDING, INJURY_BURN, INJURY_HEAD_TRAUMA,
    SPECIAL_PREGNANT, SPECIAL_ELDERLY,
)


def _full_record(**over):
    base = {
        "patient_id": 7,
        "gps": (34.7466, 113.6253),    # Zhengzhou, CN
        "triage_tag": TAG_RED,
        "confidence": 0.83,
        "screening": {f"q{i}": ANSWER_NO for i in range(1, 13)},
        "hidden_risk_qs": ["q5"],
        "ambulatory": False,
        "age": 42,
        "injury_types": [INJURY_BLEEDING, INJURY_BURN],
        "special_markers": [SPECIAL_PREGNANT],
        "breathing_status": BREATHING_RAPID_WEAK,
        "pulse_radial": PULSE_STRONG,
        "mental_status": MENTAL_CONFUSED,
        "pain_response": PAIN_NO,
        "entrapment_min": 45,
        "review_flag": 2,
    }
    base.update(over)
    return base


def test_patient_size_is_18_bytes():
    buf = encode_patient(_full_record())
    assert len(buf) == PATIENT_BYTES


def test_patient_round_trip_basic_fields():
    rec = _full_record()
    rec["screening"]["q5"] = ANSWER_YES
    rec["screening"]["q9"] = ANSWER_UNKNOWN
    rec["hidden_risk_qs"] = ["q5", "q9"]
    out = decode_patient(encode_patient(rec))

    assert out["patient_id"] == 7
    assert out["triage_tag"] == TAG_RED
    assert abs(out["confidence"] - 0.83) <= 0.02
    assert out["screening"]["q5"] == ANSWER_YES
    assert out["screening"]["q9"] == ANSWER_UNKNOWN
    assert "q5" in out["hidden_risk_qs"]
    assert out["age"] == 42
    assert INJURY_BLEEDING in out["injury_types"]
    assert INJURY_BURN in out["injury_types"]
    assert SPECIAL_PREGNANT in out["special_markers"]
    assert out["breathing_status"] == BREATHING_RAPID_WEAK
    assert out["pulse_radial"] == PULSE_STRONG
    assert out["mental_status"] == MENTAL_CONFUSED
    assert out["pain_response"] == PAIN_NO
    assert out["entrapment_min"] == 45
    assert out["review_flag"] == 2


def test_patient_gps_round_trip_within_tolerance():
    rec = _full_record(gps=(34.7466, 113.6253))
    out = decode_patient(encode_patient(rec))
    lat, lon = out["gps"]
    assert abs(lat - 34.7466) < 1e-3
    assert abs(lon - 113.6253) < 1e-3


def test_patient_gps_none_round_trips_as_none():
    rec = _full_record(gps=None)
    out = decode_patient(encode_patient(rec))
    assert out["gps"] is None


def test_patient_unknown_age():
    rec = _full_record(age=None)
    out = decode_patient(encode_patient(rec))
    assert out["age"] is None


def test_patient_mental_status_unresponsive_high_bit():
    """Mental code 2 = high bit set, low bit clear — exercise the split."""
    rec = _full_record(mental_status=MENTAL_UNRESPONSIVE)
    out = decode_patient(encode_patient(rec))
    assert out["mental_status"] == MENTAL_UNRESPONSIVE


def test_patient_checksum_failure_raises():
    buf = bytearray(encode_patient(_full_record()))
    buf[5] ^= 0x55  # corrupt one byte
    with pytest.raises(ValueError):
        decode_patient(bytes(buf))


def test_packet_round_trip_three_patients():
    records = [
        _full_record(patient_id=1, triage_tag=TAG_RED),
        _full_record(patient_id=2, triage_tag=TAG_YELLOW, ambulatory=False),
        _full_record(patient_id=3, triage_tag=TAG_GREEN, ambulatory=True,
                     mental_status=MENTAL_ALERT,
                     special_markers=[SPECIAL_ELDERLY]),
    ]
    pkt = encode_packet(team_id=42, patients=records, zone_code=1, timestamp=1700000000)
    decoded = decode_packet(pkt)

    assert decoded["team_id"] == 42
    assert decoded["timestamp"] == 1700000000
    assert decoded["zone_code"] == 1
    assert len(decoded["patients"]) == 3
    assert [p["triage_tag"] for p in decoded["patients"]] == [TAG_RED, TAG_YELLOW, TAG_GREEN]


def test_packet_size_within_lora_mtu():
    records = [_full_record(patient_id=i) for i in range(12)]
    pkt = encode_packet(team_id=1, patients=records)
    # LoRa Meshtastic MTU is 237 bytes; 10 + 12*18 = 226
    assert len(pkt) == HEADER_BYTES + 12 * PATIENT_BYTES == 226


def test_packet_too_many_patients_raises():
    records = [_full_record(patient_id=i) for i in range(13)]
    with pytest.raises(ValueError):
        encode_packet(team_id=1, patients=records)


def test_header_checksum_failure_raises():
    records = [_full_record(patient_id=1)]
    pkt = bytearray(encode_packet(team_id=1, patients=records))
    pkt[2] ^= 0xFF
    with pytest.raises(ValueError):
        decode_packet(bytes(pkt))


def test_build_patient_record_for_packet_from_pipeline():
    pipeline = {
        "triage_tag": TAG_RED,
        "confidence": 0.9,
        "screening_answers": {f"q{i}": ANSWER_NO for i in range(1, 13)},
        "hidden_risks": [{"qkey": "q5", "risk": "X", "detail": "", "timeline": "",
                          "action": "", "source": "", "risk_level": "RED_WITHIN_HOUR"}],
    }
    record = {
        "patient_id": "P09",
        "ambulatory": True, "age_estimate": 33,
        "injury_types": [INJURY_BLEEDING],
        "breathing": BREATHING_NORMAL,
        "pulse_radial": PULSE_STRONG,
        "mental_status": MENTAL_ALERT,
        "pain_response": PAIN_NO,
        "entrapment_duration_min": 50,
        "gps": (34.7, 113.6),
    }
    flat = build_patient_record_for_packet(pipeline, record)
    assert flat["patient_id"] == 9
    assert flat["age"] == 33
    assert flat["hidden_risk_qs"] == ["q5"]
