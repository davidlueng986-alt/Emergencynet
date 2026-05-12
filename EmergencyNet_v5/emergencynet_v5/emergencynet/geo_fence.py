"""GeoJSON-based hazard zone resolver.

Loads a GeoJSON FeatureCollection of polygons (each tagged with a
``zone_type`` property in the ``properties``) and tells the field device
which hazard zone the patient's GPS lies inside.

Supports:
    - Multiple overlapping zones (returns the highest priority match)
    - Polygon and MultiPolygon
    - Manual fallback when no GPS fix is available

The zone code is shipped to base in the LoRa packet header (1 byte), so
priority is critical when polygons overlap.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

from .constants import (
    ZONE_NONE, ZONE_CHEM, ZONE_QUAKE, ZONE_FLOOD, ZONE_STRUCT, ZONE_RADIATION,
    ZONE_NAME, ZONE_CODE, ZONE_PPE_ADVICE,
)

# Higher number = higher priority for overlapping polygons.
_ZONE_PRIORITY = {
    ZONE_RADIATION: 5,
    ZONE_CHEM: 4,
    ZONE_STRUCT: 3,
    ZONE_QUAKE: 2,
    ZONE_FLOOD: 1,
    ZONE_NONE: 0,
}


class GeoFence:
    """Holds a list of (zone_code, shapely-polygon) tuples.

    Designed to be created once at startup and queried per patient.
    """

    def __init__(self, features: List[Tuple[int, Any, Dict[str, Any]]]):
        self._features = features

    @classmethod
    def from_geojson(cls, path: str | Path) -> "GeoFence":
        """Load polygons from a GeoJSON file. Each feature must have a
        ``properties.zone_type`` matching one of the canonical names in
        constants.ZONE_CODE (case-insensitive)."""
        try:
            from shapely.geometry import shape  # type: ignore
        except ImportError as e:
            raise ImportError(
                "shapely is required for geo-fencing. "
                "pip install shapely>=2.0"
            ) from e

        path = Path(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        feats = data.get("features", [])

        out: List[Tuple[int, Any, Dict[str, Any]]] = []
        for feat in feats:
            props = feat.get("properties") or {}
            zname_raw = (props.get("zone_type") or props.get("type") or "").upper()
            # Accept both "ZONE_CHEM" and "CHEM"
            if not zname_raw.startswith("ZONE_"):
                zname_raw = f"ZONE_{zname_raw}"
            code = ZONE_CODE.get(zname_raw, ZONE_NONE)
            if code == ZONE_NONE:
                continue
            geom = feat.get("geometry")
            if not geom:
                continue
            out.append((code, shape(geom), props))
        return cls(out)

    def lookup(self, lat: Optional[float], lon: Optional[float]) -> Dict[str, Any]:
        """Return zone info for a (lat, lon) point.

        Returns
        -------
        dict
            ``{"code": int, "name": str, "ppe_advice": str | None,
               "matched": bool, "properties": dict | None}``
        """
        if lat is None or lon is None:
            return _no_zone(matched=False)
        try:
            from shapely.geometry import Point  # type: ignore
        except ImportError:
            return _no_zone(matched=False)

        # GeoJSON convention: coordinates are (lon, lat)
        pt = Point(float(lon), float(lat))

        best_code = ZONE_NONE
        best_priority = -1
        best_props: Optional[Dict[str, Any]] = None
        for code, poly, props in self._features:
            try:
                if poly.contains(pt):
                    pri = _ZONE_PRIORITY.get(code, 0)
                    if pri > best_priority:
                        best_priority = pri
                        best_code = code
                        best_props = props
            except Exception:
                continue

        if best_code == ZONE_NONE:
            return _no_zone(matched=True)

        return {
            "code": best_code,
            "name": ZONE_NAME.get(best_code, "NONE"),
            "ppe_advice": ZONE_PPE_ADVICE.get(best_code),
            "matched": True,
            "properties": best_props,
        }

    def list_zones(self) -> List[str]:
        """Return all zone names loaded (for UI hints)."""
        return sorted({ZONE_NAME[c] for c, _, _ in self._features
                       if c in ZONE_NAME})


def _no_zone(matched: bool) -> Dict[str, Any]:
    return {
        "code": ZONE_NONE,
        "name": ZONE_NAME[ZONE_NONE],
        "ppe_advice": None,
        "matched": matched,
        "properties": None,
    }


def manual_zone_override(name: str) -> Dict[str, Any]:
    """Operator-supplied zone (no GPS) — used as fallback in the UI."""
    name_norm = (name or "").upper()
    if not name_norm.startswith("ZONE_"):
        name_norm = f"ZONE_{name_norm}"
    code = ZONE_CODE.get(name_norm, ZONE_NONE)
    return {
        "code": code,
        "name": ZONE_NAME.get(code, "NONE"),
        "ppe_advice": ZONE_PPE_ADVICE.get(code),
        "matched": code != ZONE_NONE,
        "properties": {"manual": True},
    }
