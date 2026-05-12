"""Tests for the aggregate anomaly detector."""
from emergencynet.anomaly_detector import AnomalyDetector
from emergencynet.constants import (
    BREATHING_RAPID_WEAK, BREATHING_NORMAL,
    INJURY_BURN, INJURY_ENTRAPPED,
    TAG_RED, TAG_GREEN,
)


def _patient(**over):
    base = {
        "triage_tag": TAG_GREEN,
        "breathing_status": BREATHING_NORMAL,
        "injury_types": [],
    }
    base.update(over)
    return base


def test_no_alerts_when_empty():
    det = AnomalyDetector()
    assert det.evaluate() == []


def test_resp_cluster_triggers():
    det = AnomalyDetector()
    for _ in range(5):
        det.add(_patient(breathing_status=BREATHING_RAPID_WEAK))
    types = {a["type"] for a in det.evaluate()}
    assert "RESP_CLUSTER" in types


def test_burn_cluster_triggers_at_3():
    det = AnomalyDetector()
    for _ in range(3):
        det.add(_patient(injury_types=[INJURY_BURN]))
    types = {a["type"] for a in det.evaluate()}
    assert "BURN_CLUSTER" in types


def test_crush_cluster_triggers_at_3():
    det = AnomalyDetector()
    for _ in range(3):
        det.add(_patient(injury_types=[INJURY_ENTRAPPED]))
    types = {a["type"] for a in det.evaluate()}
    assert "CRUSH_CLUSTER" in types


def test_red_surge_triggers():
    det = AnomalyDetector()
    for _ in range(5):
        det.add(_patient(triage_tag=TAG_RED))
    types = {a["type"] for a in det.evaluate()}
    assert "RED_SURGE" in types
