"""Tests for the GeoJSON hazard zone resolver."""
import os
import pytest

from emergencynet.geo_fence import GeoFence, manual_zone_override
from emergencynet.constants import (
    ZONE_NONE, ZONE_CHEM, ZONE_QUAKE, ZONE_STRUCT, ZONE_FLOOD,
)

DEMO_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "zones", "demo_zones.geojson"
)


def _load():
    return GeoFence.from_geojson(DEMO_PATH)


def test_loads_all_demo_zones():
    fence = _load()
    names = fence.list_zones()
    # demo file has CHEM, QUAKE, STRUCT, FLOOD
    assert "ZONE_CHEM" in names
    assert "ZONE_QUAKE" in names
    assert "ZONE_STRUCT" in names
    assert "ZONE_FLOOD" in names


def test_inside_chem_zone():
    fence = _load()
    out = fence.lookup(35.4425, 139.6330)
    assert out["code"] == ZONE_CHEM
    assert out["matched"] is True


def test_inside_quake_zone():
    fence = _load()
    out = fence.lookup(35.4435, 139.6420)
    assert out["code"] == ZONE_QUAKE


def test_outside_any_zone_returns_none():
    fence = _load()
    out = fence.lookup(0.0, 0.0)
    assert out["code"] == ZONE_NONE
    assert out["matched"] is True


def test_no_gps_returns_unmatched_none():
    fence = _load()
    out = fence.lookup(None, None)
    assert out["code"] == ZONE_NONE
    assert out["matched"] is False


def test_manual_override_with_short_name():
    out = manual_zone_override("CHEM")
    assert out["code"] == ZONE_CHEM


def test_manual_override_with_full_name():
    out = manual_zone_override("ZONE_FLOOD")
    assert out["code"] == ZONE_FLOOD


def test_manual_override_unknown_returns_none():
    out = manual_zone_override("MYSTERY")
    assert out["code"] == ZONE_NONE
    assert out["matched"] is False


def test_overlap_priority_radiation_over_chem():
    """Synthetic test: build a GeoFence with two overlapping polygons and
    check the higher-priority zone wins."""
    from shapely.geometry import Polygon
    poly = Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])
    from emergencynet.constants import ZONE_RADIATION, ZONE_CHEM
    fence = GeoFence([
        (ZONE_CHEM, poly, {"zone_type": "ZONE_CHEM"}),
        (ZONE_RADIATION, poly, {"zone_type": "ZONE_RADIATION"}),
    ])
    out = fence.lookup(0.5, 0.5)
    assert out["code"] == ZONE_RADIATION
