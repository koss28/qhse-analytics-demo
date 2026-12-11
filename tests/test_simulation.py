"""Tests des simulations des blocs Intuition (qhse.simulation)."""

import numpy as np
import pytest

from qhse.metrics import (
    correlation,
    linear_regression,
    linear_residuals,
    mean_by_band,
    partial_correlation,
    skewness,
)
from qhse.simulation import (
    OUTLIER_CORNERS,
    SHAPES,
    TREND_SHAPES,
    add_outliers,
    simulate_confounded,
    simulate_correlated,
    simulate_defect_stages,
    simulate_defectives,
    simulate_detection_rate,
    simulate_event_counts,
    simulate_gauge,
    simulate_guide_runs,
    simulate_normal,
    simulate_null_p_values,
    simulate_process_change,
    simulate_proportion_detection_rate,
    simulate_regression,
    simulate_shape,
    simulate_subgroups,
    simulate_two_groups,
    simulate_two_proportions,
    true_trend,
)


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


# --- Chapitre 3 : formes et sous-groupes ----------------------------------------------------


@pytest.mark.parametrize("shape", list(SHAPES))
def test_simulate_shape_same_mean_and_sigma_for_every_shape(shape):
    x = simulate_shape(200_000, shape, 5.0, 3.0)
    assert x.mean() == pytest.approx(5.0, abs=0.03)
    assert x.std(ddof=1) == pytest.approx(3.0, abs=0.03)


def test_simulate_shape_forms():
    normal = simulate_shape(100_000, "normale")
    skewed = simulate_shape(100_000, "asymetrique")
    flat = simulate_shape(100_000, "uniforme")
    assert skewness(normal) == pytest.approx(0.0, abs=0.05)
    assert skewness(skewed) == pytest.approx(np.sqrt(2), abs=0.1)  # gamma k = 2
    assert skewed.min() >= -np.sqrt(2)  # jamais sous −1,41σ (« jamais sous 0 »)
    assert np.all(np.abs(flat) <= np.sqrt(3))  # uniforme bornée


def test_simulate_shape_invalid_and_reproducible():
    with pytest.raises(ValueError, match="forme inconnue"):
        simulate_shape(10, "carree")
    with pytest.raises(ValueError):
        simulate_shape(10, "normale", 0.0, -1.0)
    assert np.array_equal(simulate_shape(10, "uniforme", seed=7),
                          simulate_shape(10, "uniforme", seed=7))


def test_simulate_subgroups_shape_and_sigma_of_means():
    groups = simulate_subgroups(20_000, 5, "asymetrique", 0.0, 3.0)
    assert groups.shape == (20_000, 5)
    means = groups.mean(axis=1)
    assert means.std(ddof=1) == pytest.approx(3.0 / np.sqrt(5), rel=0.03)  # σ/√n
    # Théorème central limite : les moyennes sont moins asymétriques que les pièces (÷ √n)
    assert skewness(means) == pytest.approx(np.sqrt(2) / np.sqrt(5), abs=0.1)


def test_simulate_subgroups_invalid():
    with pytest.raises(ValueError):
        simulate_subgroups(0, 5)
    with pytest.raises(ValueError):
        simulate_subgroups(10, 0)


# --- Chapitre 4 : changement dans le procédé ------------------------------------------------


def test_simulate_process_change_shift_and_dispersion():
    g = simulate_process_change(4000, 5, 2000, shift=1.5, sigma_factor=2.0, mean=10.0,
                                sigma=3.0)
    before, after = g[:2000], g[2000:]
    assert before.mean() == pytest.approx(10.0, abs=0.1)
    assert before.std(ddof=1) == pytest.approx(3.0, rel=0.03)
    assert after.mean() == pytest.approx(10.0 + 1.5 * 3.0, abs=0.2)  # décalage en σ
    assert after.std(ddof=1) == pytest.approx(6.0, rel=0.03)


def test_simulate_process_change_no_change_and_invalid():
    same = simulate_process_change(10, 5, 5, seed=3)
    assert np.array_equal(same, simulate_shape((10, 5), "normale", 0.0, 1.0, 3))
    with pytest.raises(ValueError):
        simulate_process_change(10, 5, 11)
    with pytest.raises(ValueError):
        simulate_process_change(10, 5, 5, sigma_factor=0)



def test_simulate_defectives():
    d = simulate_defectives(4000, 400, 0.01, 2000, 0.025)
    assert d.dtype.kind == "i"
    assert d[:2000].mean() == pytest.approx(4.0, rel=0.05)  # 400 × 1 %
    assert d[2000:].mean() == pytest.approx(10.0, rel=0.05)  # 400 × 2,5 %
    assert np.array_equal(simulate_defectives(5, 10, 0.5, 2, 0.5, seed=3),
                          simulate_defectives(5, 10, 0.5, 2, 0.5, seed=3))
    with pytest.raises(ValueError):
        simulate_defectives(5, 10, 1.5, 2, 0.1)
    with pytest.raises(ValueError):
        simulate_defectives(5, 10, 0.1, 6, 0.1)



# --- Chapitre 5 : corrélation -----------------------------------------------------------------


@pytest.mark.parametrize("r", [-0.8, 0.0, 0.6, 1.0])
def test_simulate_correlated(r):
    x, y = simulate_correlated(50_000, r)
    assert correlation(x, y) == pytest.approx(r, abs=0.02)
    assert y.std() == pytest.approx(1.0, abs=0.02)


def test_simulate_correlated_invalid_and_reproducible():
    with pytest.raises(ValueError):
        simulate_correlated(1, 0.5)
    with pytest.raises(ValueError):
        simulate_correlated(10, 1.5)
    a = simulate_correlated(10, 0.5, seed=7)
    b = simulate_correlated(10, 0.5, seed=7)
    assert all(np.array_equal(u, v) for u, v in zip(a, b))


def test_add_outliers():
    x, y = np.zeros(5), np.zeros(5)
    x2, y2 = add_outliers(x, y, 2, "bas")
    assert len(x2) == len(y2) == 7
    assert np.all(x2[-2:] > 2) and np.all(y2[-2:] < -2)  # en bas à droite
    _, y3 = add_outliers(x, y, 1, "haut")
    assert y3[-1] > 2
    assert set(OUTLIER_CORNERS) == {"haut", "bas"}
    assert len(add_outliers(x, y, 0)[0]) == 5
    with pytest.raises(ValueError):
        add_outliers(x, y, 1, "gauche")
    with pytest.raises(ValueError):
        add_outliers(x, y, -1)


def test_simulate_confounded():
    d = simulate_confounded(50_000, 0.8)
    assert correlation(d["scrap"], d["injuries"]) == pytest.approx(0.64, abs=0.02)  # 0,8²
    assert partial_correlation(d["scrap"], d["injuries"], d["cadence"]) == pytest.approx(
        0.0, abs=0.02)
    none = simulate_confounded(50_000, 0.0)
    assert correlation(none["scrap"], none["injuries"]) == pytest.approx(0.0, abs=0.02)
    with pytest.raises(ValueError):
        simulate_confounded(10, 1.2)
    with pytest.raises(ValueError):
        simulate_confounded(1, 0.5)



# --- Chapitre 7 : tests -------------------------------------------------------------------------


def test_simulate_two_groups():
    a, b = simulate_two_groups(50_000, 1.5, 3.0)
    assert b.mean() - a.mean() == pytest.approx(1.5, abs=0.06)
    assert a.std() == pytest.approx(3.0, rel=0.02)
    with pytest.raises(ValueError):
        simulate_two_groups(1, 0.0)


def test_simulate_detection_rate_false_alarms_and_power():
    assert simulate_detection_rate(10, 0.0, 3.0, 0.05) == pytest.approx(5, abs=1.5)  # ≈ α
    assert simulate_detection_rate(10, 0.0, 3.0, 0.01) < 2.5
    weak = simulate_detection_rate(10, 1.5, 3.0)
    strong = simulate_detection_rate(100, 1.5, 3.0)
    assert weak < 30 < 90 < strong  # plus de pièces, plus de puissance


def test_simulate_null_p_values_shape_and_seed():
    p = simulate_null_p_values(20, 10, runs=3)
    assert p.shape == (3, 20) and ((p > 0) & (p < 1)).all()
    assert np.array_equal(p, simulate_null_p_values(20, 10, runs=3))
    with pytest.raises(ValueError):
        simulate_null_p_values(0, 10)


def test_simulate_null_p_values_uniform_under_noise():
    # sans effet, la p-value est uniforme : ≈ 5 % des tests sous 0,05
    p = simulate_null_p_values(50, 20, runs=200)
    assert (p < 0.05).mean() == pytest.approx(0.05, abs=0.01)
    assert (p < 0.05).any(axis=1).mean() > 0.8  # 1 − 0,95^50 ≈ 92 %


def test_simulate_two_proportions():
    a, b = simulate_two_proportions(10_000, 0.01, 0.03)
    assert isinstance(a, int) and a == pytest.approx(100, abs=35)
    assert b == pytest.approx(300, abs=60)
    assert (a, b) == simulate_two_proportions(10_000, 0.01, 0.03)
    with pytest.raises(ValueError):
        simulate_two_proportions(100, 1.5, 0.1)


def test_simulate_proportion_detection_rate():
    from qhse.metrics import pieces_needed_two_proportions

    # sans écart : fausses alertes ≈ α ; à n « nécessaire » : puissance ≈ 80 %
    assert simulate_proportion_detection_rate(1000, 0.05, 0.05) == pytest.approx(5, abs=1.5)
    n = pieces_needed_two_proportions(0.01, 0.02)
    assert simulate_proportion_detection_rate(n, 0.01, 0.02) == pytest.approx(80, abs=4)
    assert simulate_proportion_detection_rate(10, 0.0, 0.0) == 0.0  # aucune pièce mauvaise


def test_simulate_event_counts():
    counts = simulate_event_counts(20_000, 1.5)
    assert counts.mean() == pytest.approx(1.5, abs=0.05)
    assert counts.var() == pytest.approx(1.5, abs=0.1)  # Poisson : variance = moyenne
    changed = simulate_event_counts(20_000, 1.0, change_at=10_000, lam_after=3.0)
    assert changed[:10_000].mean() == pytest.approx(1.0, abs=0.05)
    assert changed[10_000:].mean() == pytest.approx(3.0, abs=0.1)
    assert np.array_equal(simulate_event_counts(24, 1.5), simulate_event_counts(24, 1.5))
    with pytest.raises(ValueError):
        simulate_event_counts(24, 1.0, change_at=30, lam_after=2.0)


def test_true_trend_shapes_share_both_ends():
    for shape in TREND_SHAPES:
        assert true_trend([0, 12], 0.07, 0.6, 12, shape) == pytest.approx([0.6, 1.44])
    middle = true_trend(6, 0.07, 0.6, 12, "courbe")
    assert middle > true_trend(6, 0.07, 0.6, 12, "droite")  # la courbe monte vite puis plafonne
    with pytest.raises(ValueError):
        true_trend(1, 0.1, 0, 12, "escalier")
    with pytest.raises(ValueError):
        true_trend(1, 0.1, 0, 0)


def test_simulate_regression_finds_the_true_slope():
    x, y = simulate_regression(5000, 0.07, 0.3)
    assert set(np.unique(x)) == set(range(13)) and (y >= 0).all()
    fit = linear_regression(x, y)
    assert fit["slope_low"] < 0.07 < fit["slope_high"]
    assert fit["intercept"] == pytest.approx(0.6, abs=0.03)
    x2, y2 = simulate_regression(50, 0.07, 0.3)
    assert np.array_equal(y2, simulate_regression(50, 0.07, 0.3)[1])  # même graine
    with pytest.raises(ValueError):
        simulate_regression(2, 0.07, 0.3)
    with pytest.raises(ValueError):
        simulate_regression(50, 0.07, -1)


def test_simulate_regression_curve_leaves_an_arc_in_residuals():
    x, y = simulate_regression(2000, 0.07, 0.1, shape="courbe")
    start, middle, end = mean_by_band(x, linear_residuals(y, x), 3)["mean"]
    assert start < 0 < middle and end < 0


def test_simulate_gauge_bias_and_repeatability():
    true_values, measured = simulate_gauge(20_000, 3.0, 1.0, bias=2.0)
    error = measured - true_values
    assert error.mean() == pytest.approx(2.0, abs=0.03)   # biais : décalage moyen
    assert error.std() == pytest.approx(1.0, abs=0.03)    # répétabilité
    assert true_values.std() == pytest.approx(3.0, abs=0.05)
    # les variances s'additionnent : σ observé² = σ machine² + σ mesure²
    assert measured.std() == pytest.approx(np.sqrt(3.0**2 + 1.0**2), abs=0.05)
    perfect_true, perfect = simulate_gauge(100, 3.0, 0.0)
    assert np.array_equal(perfect_true, perfect)
    assert np.array_equal(simulate_gauge(50, 3.0, 1.0)[1], simulate_gauge(50, 3.0, 1.0)[1])
    with pytest.raises(ValueError):
        simulate_gauge(10, 0.0, 1.0)
    with pytest.raises(ValueError):
        simulate_gauge(10, 3.0, -1.0)


def test_simulate_defect_stages():
    counts = simulate_defect_stages(100_000, 0.10, 0.05)
    assert sum(counts.values()) == 100_000
    assert counts["au_poste"] == pytest.approx(90_000, rel=0.01)
    assert counts["client"] == pytest.approx(500, rel=0.1)
    assert simulate_defect_stages(1000, 0.0, 0.5) == {"au_poste": 1000, "controle_final": 0,
                                                      "client": 0}
    assert simulate_defect_stages(50, 0.2, 0.1) == simulate_defect_stages(50, 0.2, 0.1)
    with pytest.raises(ValueError):
        simulate_defect_stages(10, 1.5, 0.1)


def test_simulate_guide_runs():
    runs = simulate_guide_runs(11, 0.8, 1, 0.05, runs=50_000)
    assert runs["found"].mean() == pytest.approx(8.8, abs=0.05)
    assert (runs["found"] == 11).mean() == pytest.approx(0.8**11, abs=0.01)
    assert (runs["false_alarms"] > 0).mean() == pytest.approx(0.05, abs=0.005)
    perfect = simulate_guide_runs(11, 1.0, 3, 0.0, runs=10)
    assert (perfect["found"] == 11).all() and (perfect["false_alarms"] == 0).all()
    with pytest.raises(ValueError):
        simulate_guide_runs(11, 1.2, 1, 0.05)
