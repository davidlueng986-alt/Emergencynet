"""Tests for the protocol citation registry."""
from emergencynet.protocol_db import (
    PROTOCOL_REGISTRY, lookup, all_protocol_names,
)


def test_registry_non_empty():
    assert len(PROTOCOL_REGISTRY) >= 8


def test_lookup_resolves_phtls():
    out = lookup("PHTLS 10th Ed; WHO EMT Standards 2021")
    names = [e["name"] for e in out]
    assert any("PHTLS" in n for n in names)
    assert any("WHO" in n for n in names)


def test_lookup_unknown_returns_empty():
    assert lookup("Imaginary Source 9000") == []


def test_all_names_includes_atls():
    names = all_protocol_names()
    assert any("ATLS" in n for n in names)
