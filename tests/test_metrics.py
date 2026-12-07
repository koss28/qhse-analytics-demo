"""Tests des indicateurs de base (qhse.metrics)."""

import math

import numpy as np
import pandas as pd
import pytest

from qhse.metrics import expected_out_of_tolerance_pct, out_of_tolerance_pct, summary_stats


def test_summary_stats():
    s = summary_stats([1, 2, 3])
    assert s == {"n": 3, "mean": 2.0, "std": 1.0, "min": 1.0, "max": 3.0}


def test_summary_stats_sample_std_and_nan():
    s = summary_stats(pd.Series([2.0, 4.0, np.nan, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]))
    assert s["n"] == 8
    assert s["std"] == pytest.approx(np.std([2, 4, 4, 4, 5, 5, 7, 9], ddof=1))


def test_summary_stats_too_few_values():
    assert math.isnan(summary_stats([3.0])["std"])
    assert math.isnan(summary_stats([])["mean"])


def test_out_of_tolerance_pct():
    assert out_of_tolerance_pct([-12, 0, 5, 11], -10, 10) == 50.0
    assert out_of_tolerance_pct([-10, 10], -10, 10) == 0.0  # sur la limite = bonne
    assert out_of_tolerance_pct([-50, 0, 12], None, 10) == pytest.approx(100 / 3)
    assert math.isnan(out_of_tolerance_pct([], -1, 1))


def test_expected_out_of_tolerance_pct_known_values():
    assert expected_out_of_tolerance_pct(0, 5, -10, 10) == pytest.approx(4.550, abs=1e-3)
    assert expected_out_of_tolerance_pct(0, 10 / 3, -10, 10) == pytest.approx(0.270, abs=1e-3)
    assert expected_out_of_tolerance_pct(10, 5, -10, 10) == pytest.approx(50.0, abs=1e-2)
    assert expected_out_of_tolerance_pct(0, 5, None, 10) == pytest.approx(2.275, abs=1e-3)
    with pytest.raises(ValueError):
        expected_out_of_tolerance_pct(0, 0, -1, 1)


def test_observed_converges_to_expected():
    x = np.random.default_rng(42).normal(1.0, 4.0, 200_000)
    assert out_of_tolerance_pct(x, -10, 10) == pytest.approx(
        expected_out_of_tolerance_pct(1.0, 4.0, -10, 10), abs=0.1
    )
