"""Tests des simulations des blocs Intuition (qhse.simulation)."""

import numpy as np
import pytest

from qhse.simulation import simulate_normal


def test_simulate_normal_reproducible():
    a = simulate_normal(100, 0.0, 2.5, seed=42)
    assert np.array_equal(a, simulate_normal(100, 0.0, 2.5, seed=42))
    assert not np.array_equal(a, simulate_normal(100, 0.0, 2.5, seed=43))


def test_simulate_normal_parameters():
    x = simulate_normal(100_000, 3.0, 2.0)
    assert x.mean() == pytest.approx(3.0, abs=0.05)
    assert x.std(ddof=1) == pytest.approx(2.0, abs=0.05)
    assert np.all(simulate_normal(5, 1.5, 0.0) == 1.5)


def test_simulate_normal_invalid():
    with pytest.raises(ValueError):
        simulate_normal(0, 0, 1)
    with pytest.raises(ValueError):
        simulate_normal(10, 0, -1)
