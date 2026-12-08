"""Tests de la capabilité (qhse.spc)."""

import math

import numpy as np
import pandas as pd
import pytest

from qhse.spc import (
    A2,
    CPK_TARGET,
    D2,
    D3,
    D4,
    MEANS_RATIO_ALERT,
    capability,
    capability_indices,
    capability_table,
    capability_verdict,
    diagnose,
    means_dispersion,
    means_dispersion_table,
    means_zone,
    sigma_of_means,
    subgroup_stats,
    within_subgroup_sigma,
    xbar_r,
    xbar_r_limits,
    xbar_r_signal,
)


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


# --- σ intra-sous-groupe et capabilité sur mesures --------------------------------------------


def test_within_subgroup_sigma_example():
    # Exemple du docstring : étendues 2 et 0, n = 2 -> R̄ / d2 = 1 / 1,128
    values = pd.Series([1, 3, 2, 2])
    groups = pd.Series(["a", "a", "b", "b"])
    assert within_subgroup_sigma(values, groups) == pytest.approx(1 / D2[2])


def test_within_subgroup_sigma_ignores_unusable_groups():
    # un sous-groupe de taille 1 n'a pas d'étendue : ignoré ; aucun utilisable -> NaN
    assert within_subgroup_sigma(pd.Series([1, 3, 9]), pd.Series([1, 1, 2])) == pytest.approx(
        2 / D2[2])
    assert np.isnan(within_subgroup_sigma(pd.Series([1.0]), pd.Series([1])))


def test_within_sigma_estimates_true_sigma():
    # 2 000 sous-groupes de 5 pièces, σ vrai = 2 -> R̄ / d2 retrouve 2 à ±3 %
    rng = np.random.default_rng(42)
    values = pd.Series(rng.normal(0, 2, 10_000))
    groups = pd.Series(np.repeat(np.arange(2_000), 5))
    assert within_subgroup_sigma(values, groups) == pytest.approx(2, rel=0.03)


def _drifting(seed=42, drift=0.0):
    """200 équipes de 5 pièces, σ = 0,2 ; la moyenne de chaque équipe bouge de ± drift."""
    rng = np.random.default_rng(seed)
    shift = np.repeat(rng.normal(0, drift, 200), 5) if drift else 0
    return pd.Series(rng.normal(0, 0.2, 1_000) + shift), pd.Series(np.repeat(np.arange(200), 5))


def test_capability_stable_process_has_pp_close_to_cp():
    values, groups = _drifting()
    cap = capability(values, groups, -1, 1)
    assert cap["n"] == 1_000
    assert cap["cp"] == pytest.approx(1 / 0.6, rel=0.05)
    assert cap["pp"] == pytest.approx(cap["cp"], rel=0.05)


def test_capability_drift_lowers_pp_not_cp():
    values, groups = _drifting(drift=0.2)
    cap = capability(values, groups, -1, 1)
    assert cap["cp"] == pytest.approx(1 / 0.6, rel=0.05)  # la machine sait toujours faire
    assert cap["pp"] < 0.8 * cap["cp"]  # mais sur la période elle a bougé


def test_capability_table_flags_and_sorting():
    stable_v, groups = _drifting()
    drift_v, _ = _drifting(seed=7, drift=0.2)
    df = pd.concat([
        pd.DataFrame({"machine": "A", "x": stable_v + 0.5, "sg": groups}),  # décentrée
        pd.DataFrame({"machine": "B", "x": stable_v, "sg": groups}),
        pd.DataFrame({"machine": "C", "x": drift_v, "sg": groups + 1_000}),
    ])
    table = capability_table(df, "x", ["machine"], "sg", -1, 1).set_index("machine")
    assert list(table.index)[0] == "A"  # Cpk le plus faible en haut
    assert table.loc["A", "action"] == "recentrer"
    assert table.loc["B", "verdict"] == "capable" and table.loc["B", "action"] == "ok"
    assert bool(table.loc["B", "stable"]) and not bool(table.loc["C", "stable"])
    assert {"cp", "cpk", "pp", "ppk", "sigma_within", "sigma_overall"} <= set(table.columns)


def test_capability_table_two_group_columns():
    values, groups = _drifting()
    df = pd.DataFrame({"m": "A", "piece": np.where(groups < 100, "P1", "P2"), "x": values,
                       "sg": groups})
    table = capability_table(df, "x", ["m", "piece"], "sg", -1, 1)
    assert sorted(table["piece"]) == ["P1", "P2"] and set(table["m"]) == {"A"}


# --- Échantillonnage (chapitre 3) ---------------------------------------------------------


def test_sigma_of_means():
    assert sigma_of_means(3.0, 9) == pytest.approx(1.0)
    assert sigma_of_means(3.0, 1) == 3.0  # n = 1 : la moyenne est la pièce
    assert isinstance(sigma_of_means(3.0, 5), float)
    np.testing.assert_allclose(sigma_of_means(1.0, np.array([1, 4, 25])), [1.0, 0.5, 0.2])


def test_sigma_of_means_four_times_more_pieces_halves_sigma():
    assert sigma_of_means(2.0, 20) == pytest.approx(sigma_of_means(2.0, 5) / 2)


def test_sigma_of_means_invalid():
    with pytest.raises(ValueError):
        sigma_of_means(1.0, 0)
    with pytest.raises(ValueError):
        sigma_of_means(-1.0, 5)


def test_subgroup_stats():
    stats = subgroup_stats(pd.Series([1.0, 3.0, 2.0, 2.0, np.nan]),
                           pd.Series(["a", "a", "b", "b", "b"]))
    assert list(stats.index) == ["a", "b"]
    assert list(stats["n"]) == [2, 2]  # NaN ignoré
    assert list(stats["mean"]) == [2.0, 2.0]
    assert list(stats["range"]) == [2.0, 0.0]


def _stable_and_drifting(seed=42, k=2000, n=5, sigma=1.0):
    """k sous-groupes de n pièces : machine stable, et la même avec une moyenne qui bouge."""
    rng = np.random.default_rng(seed)
    pieces = rng.normal(0, sigma, (k, n))
    drift = rng.normal(0, sigma, k)[:, None]  # décalage de la moyenne propre à chaque équipe
    ids = np.repeat(np.arange(k), n)
    return pd.Series(pieces.ravel()), pd.Series((pieces + drift).ravel()), pd.Series(ids)


def test_means_dispersion_stable_machine_follows_sigma_over_sqrt_n():
    stable, _, ids = _stable_and_drifting()
    d = means_dispersion(stable, ids)
    assert d["n_subgroups"] == 2000 and d["n"] == 5
    assert d["sigma_within"] == pytest.approx(1.0, rel=0.05)
    assert d["sigma_means_expected"] == pytest.approx(d["sigma_within"] / math.sqrt(5))
    assert d["ratio"] == pytest.approx(1.0, abs=0.06)


def test_means_dispersion_drifting_machine_has_ratio_above_alert():
    _, drifting, ids = _stable_and_drifting()
    d = means_dispersion(drifting, ids)
    # σ intra inchangé (le décalage est le même pour les 5 pièces d'une équipe) …
    assert d["sigma_within"] == pytest.approx(1.0, rel=0.05)
    # … mais les moyennes bougent : √(1/5 + 1) / √(1/5) = √6 ≈ 2,45
    assert d["ratio"] == pytest.approx(math.sqrt(6), rel=0.06)
    assert d["ratio"] > MEANS_RATIO_ALERT


def test_means_dispersion_table_flags_and_sorts():
    stable, drifting, ids = _stable_and_drifting()
    df = pd.DataFrame({"machine": ["A"] * len(ids) + ["B"] * len(ids),
                       "x": pd.concat([stable, drifting], ignore_index=True),
                       "g": pd.concat([ids, ids + 10_000], ignore_index=True)})
    table = means_dispersion_table(df, "x", "machine", "g")
    assert list(table["machine"]) == ["B", "A"]  # celle qui bouge en haut
    assert list(table["moves"]) == [True, False]


def test_means_zone():
    low, high = means_zone(0.0, 0.2, 5)
    assert high == pytest.approx(3 * 0.2 / math.sqrt(5))
    assert low == pytest.approx(-high)
    assert means_zone(1.0, 0.5, 1, k=2) == (0.0, 2.0)


# --- Cartes X̄ / R (chapitre 4) ------------------------------------------------------------


def test_xbar_r_limits_pillet_example():
    # Pillet, « Appliquer la maîtrise statistique des processus », p. 57 :
    # diamètre 10 mm, n = 5, R̄ = 0,04 mm -> X̄ 9,977 à 10,023 ; R 0 à 0,085
    lim = xbar_r_limits(10.0, 0.04, 5)
    assert lim["xbar_lcl"] == pytest.approx(9.977, abs=5e-4)
    assert lim["xbar_ucl"] == pytest.approx(10.023, abs=5e-4)
    assert lim["r_lcl"] == 0.0
    assert lim["r_ucl"] == pytest.approx(0.085, abs=5e-4)
    assert lim["xbar_center"] == 10.0 and lim["r_center"] == 0.04


def test_constants_consistent_with_d2():
    # A2 = 3 / (d2 · √n) : A2·R̄ = 3 σ/√n avec σ = R̄/d2 (chapitre 3)
    for n in A2:
        assert A2[n] == pytest.approx(3 / (D2[n] * math.sqrt(n)), abs=2e-3)
        assert D3[n] < 1 < D4[n]
    assert (A2[5], D3[5], D4[5]) == (0.577, 0.0, 2.114)  # valeurs de Pillet


def test_xbar_r_limits_invalid():
    with pytest.raises(ValueError):
        xbar_r_limits(0, 1, 11)
    with pytest.raises(ValueError):
        xbar_r_limits(0, -1, 5)


def test_xbar_r_flags_and_reference():
    # 3 sous-groupes de référence calmes, puis un 4e décalé
    values = pd.Series([0, 1, 2, 1, 2, 3, 0, 1, 2, 10, 11, 12], dtype=float)
    groups = pd.Series(["a"] * 3 + ["b"] * 3 + ["c"] * 3 + ["d"] * 3)
    stats, lim = xbar_r(values, groups, reference=3)
    assert list(stats.index) == ["a", "b", "c", "d"]  # ordre d'apparition (temps)
    assert lim["n"] == 3 and lim["r_center"] == 2.0
    assert lim["xbar_center"] == pytest.approx(4 / 3)
    assert list(stats["xbar_out"]) == [False, False, False, True]
    assert not stats["r_out"].any()
    assert xbar_r_signal(stats) == "centrage"
    # sans référence, le point anormal entre dans le calcul et élargit les limites
    _, all_lim = xbar_r(values, groups)
    assert all_lim["xbar_center"] > lim["xbar_center"]


def test_xbar_r_ignores_other_sizes_and_empty_reference():
    values = pd.Series([0, 1, 2, 3, 4, 5, 9], dtype=float)
    groups = pd.Series(["a", "a", "a", "b", "b", "b", "c"])  # c : 1 seule pièce
    stats, _ = xbar_r(values, groups)
    assert list(stats.index) == ["a", "b"]
    with pytest.raises(ValueError):
        xbar_r(values, groups, reference=0)


def test_xbar_r_signal_reads_r_first():
    base = pd.DataFrame({"xbar_out": [False, True], "r_out": [False, False]})
    assert xbar_r_signal(base) == "centrage"
    assert xbar_r_signal(base.assign(r_out=[True, False])) == "dispersion"  # R d'abord
    assert xbar_r_signal(base.assign(xbar_out=False)) == "stable"
