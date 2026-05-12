"""Base-station gateway — bind LoRa receive -> shadow inference -> dashboard.

This module is the orchestrator. It accepts decoded LoRa packets and
ushers each patient through:

    1. shadow_inference.shadow_from_decoded_patient()
    2. comparator.compare_field_vs_shadow()
    3. anomaly_detector.AnomalyDetector.add()
    4. callback to dashboard for live UI update

Designed to be import-clean (no Gradio / no Meshtastic imports) so we
can unit-test it with synthetic packets.
"""
from __future__ import annotations

import time
import threading
from typing import Callable, Dict, Any, List, Optional

from .bit_packer import decode_packet
from .shadow_inference import shadow_from_decoded_patient
from .comparator import compare_field_vs_shadow
from .anomaly_detector import AnomalyDetector


def struct_error():
    """Lazy-resolve struct.error so the except clause stays a tuple."""
    import struct
    return struct.error


class BaseGateway:
    def __init__(self, on_update: Optional[Callable[[Dict[str, Any]], None]] = None):
        self.on_update = on_update
        self.detector = AnomalyDetector()
        self._patients: List[Dict[str, Any]] = []
        self._disagreements: List[Dict[str, Any]] = []
        self._zone_counts: Dict[int, int] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Inbound
    # ------------------------------------------------------------------
    def handle_raw(self, payload: bytes, meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Decode + process a raw LoRa packet.

        Bad packets (corrupted, truncated, bad checksum) MUST NOT crash the
        receiver: this is a real-world LoRa link and the dashboard has to
        keep running. We instead surface a structured ``MALFORMED_PACKET``
        alert and return early.
        """
        try:
            decoded = decode_packet(payload)
        except (ValueError, IndexError, struct_error()) as exc:
            return {
                "ts": time.time(),
                "team_id": None,
                "zone_code": 0,
                "patients_received": 0,
                "alerts": [{
                    "type": "MALFORMED_PACKET",
                    "severity": "warning",
                    "message": f"Dropped {len(payload)}-byte packet: {exc}",
                }],
                "per_patient": [],
                "meta": meta or {},
            }
        return self.handle_decoded(decoded, meta)

    def handle_decoded(self, decoded_packet: Dict[str, Any],
                       meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        zone = decoded_packet.get("zone_code", 0)
        with self._lock:
            self._zone_counts[zone] = self._zone_counts.get(zone, 0) + len(decoded_packet.get("patients", []))

        per_patient: List[Dict[str, Any]] = []
        for pat in decoded_packet.get("patients", []):
            shadow = shadow_from_decoded_patient(pat)
            diff = compare_field_vs_shadow(pat, shadow)
            diff["patient_id"] = pat.get("patient_id")

            with self._lock:
                self._patients.append(pat)
                if diff.get("has_disagreement"):
                    self._disagreements.append(diff)

            self.detector.add(pat)
            per_patient.append({
                "field": pat,
                "shadow": shadow,
                "diff": diff,
            })

        alerts = self.detector.evaluate()
        update = {
            "ts": time.time(),
            "team_id": decoded_packet.get("team_id"),
            "zone_code": zone,
            "patients_received": len(decoded_packet.get("patients", [])),
            "alerts": alerts,
            "per_patient": per_patient,
            "meta": meta or {},
        }
        if self.on_update:
            try:
                self.on_update(update)
            except Exception:
                pass
        return update

    # ------------------------------------------------------------------
    # State accessors (for dashboard)
    # ------------------------------------------------------------------
    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "patients": list(self._patients),
                "disagreements": list(self._disagreements),
                "zone_counts": dict(self._zone_counts),
            }

    def reset(self) -> None:
        with self._lock:
            self._patients.clear()
            self._disagreements.clear()
            self._zone_counts.clear()
        self.detector = AnomalyDetector()
