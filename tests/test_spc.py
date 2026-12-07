"""Tests de la capabilité (qhse.spc)."""

import math

import pytest

from qhse.spc import CPK_TARGET, capability_indices, capability_verdict, diagnose


def test_capability_indices_off_center():
    idx = capability_indices(3, 2.5, -10, 10)
    assert idx["cp"] == pytest.approx(20 / 15)
    assert idx["cpu"] == pytest.approx(7 / 7.5)
    assert idx["cpl"] == pytest.approx(13 / 7.5)
    assert idx["cpk"] == idx["cpu"]


def test_centered_process_has_cpk_equal_cp():
    idx = capability_indices(0, 2, -8, 8)
    assert idx["cpk"] == pytest.approx(idx["cp"]) == pytest.approx(4 / 3)


def test_cpk_never_above_cp():
    for mean in (-6, -1, 0, 2.5, 9):
        idx = capability_indices(mean, 2, -8, 8)
        assert idx["cpk"] <= idx["cp"] + 1e-12


def test_mean_outside_tolerance_gives_negative_cpk():
    assert capability_indices(12, 2, -10, 10)["cpk"] < 0


def test_one_sided_tolerance():
    idx = capability_indices(2, 1, None, 5)
    assert math.isnan(idx["cp"]) and math.isnan(idx["cpl"])
    assert idx["cpk"] == pytest.approx(1.0)


def test_invalid_inputs():
    with pytest.raises(ValueError):
        capability_indices(0, 0, -1, 1)
    with pytest.raises(ValueError):
        capability_indices(0, 1, None, None)


def test_verdict_thresholds():
    assert capability_verdict(CPK_TARGET) == "capable"
    assert capability_verdict(1.1) == "limite"
    assert capability_verdict(1.0) == "limite"
    assert capability_verdict(0.99) == "non capable"


def test_diagnose():
    assert diagnose(1.8, 1.5) == "ok"
    assert diagnose(1.6, 0.9) == "recentrer"
    assert diagnose(1.0, 0.8) == "reduire_sigma"
    assert diagnose(math.nan, 0.8) == "reduire_sigma"  # tolérance unilatérale
