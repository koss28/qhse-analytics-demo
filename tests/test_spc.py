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
    GRR_GOOD,
    GRR_MAX,
    MEANS_RATIO_ALERT,
    RULES,
    RUN_RULE,
    alert_lead_times,
    arl_limits_only,
    capability,
    capability_ci_table,
    capability_indices,
    capability_table,
    capability_verdict,
    capability_verdict_ci,
    control_rules,
    cpk_ci,
    diagnose,
    gap_to_reference,
    gauge_ratio,
    gauge_verdict,
    means_dispersion,
    means_dispersion_table,
    means_zone,
    measurement_decisions,
    misclassified,
    p_chart,
    sigma_of_means,
    simulate_run_length,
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


# --- Règles de lecture, vitesse de détection, carte p --------------------------------------


def test_control_rules_out_of_limits():
    rules = control_rules([0, 4, -4, 3], 0, -3, 3)
    assert list(rules["hors_limites"]) == [False, True, True, False]  # 3 = sur la limite : bon
    assert list(rules.columns) == [*RULES, "alerte"]


def test_control_rules_run_on_one_side():
    assert RUN_RULE == 7
    rules = control_rules([1] * 6 + [1, 1], 0, -3, 3)
    assert list(rules["serie"]) == [False] * 6 + [True, True]  # alerte quand la série est complète
    below = control_rules([-1] * 7, 0, -3, 3)
    assert below["serie"].iloc[-1]
    broken = control_rules([1, 1, 1, 0, 1, 1, 1], 0, -3, 3)  # un point sur le centre casse
    assert not broken["serie"].any()


def test_control_rules_trend():
    up = control_rules([1, 2, 3, 4, 5, 6, 7], 10, -30, 30)
    assert list(up["tendance"]) == [False] * 6 + [True]
    down = control_rules([7, 6, 5, 4, 3, 2, 1], 0, -30, 30)
    assert down["tendance"].iloc[-1]
    flat = control_rules([1, 2, 3, 3, 4, 5, 6], 10, -30, 30)  # palier : pas de tendance
    assert not flat["tendance"].any()
    assert up["alerte"].iloc[-1]


def test_control_rules_short_series():
    assert not control_rules([1, 1, 1], 0, -3, 3)["alerte"].any()


def test_xbar_r_with_rules_detects_small_shift():
    # 7 équipes un peu au-dessus du centre : aucune hors limites, mais une série
    rng = np.random.default_rng(42)
    ref = rng.normal(0, 1, (20, 5))
    small = rng.normal(0, 1, (7, 5)) * 0.2 + 0.6  # moyennes ≈ +0,6, bien dans les limites ± 1,3
    values = pd.Series(np.vstack([ref, small]).ravel())
    groups = pd.Series(np.repeat(np.arange(27), 5))
    plain, _ = xbar_r(values, groups, reference=20)
    with_rules, _ = xbar_r(values, groups, reference=20, rules=True)
    assert not plain["xbar_out"].iloc[20:].any()
    assert with_rules["xbar_out"].iloc[-1]


def test_arl_limits_only():
    assert arl_limits_only(0, 5) == pytest.approx(370.4, abs=0.1)  # 1 / 0,0027
    assert arl_limits_only(1, 5) == pytest.approx(4.5, abs=0.1)
    assert arl_limits_only(0.5, 5) > arl_limits_only(1, 5) > arl_limits_only(2, 5) >= 1


def test_simulate_run_length_matches_theory_and_rules_are_faster():
    plain = simulate_run_length(1.0, 5, rules=False, runs=4000, max_subgroups=200)
    assert plain.mean() == pytest.approx(arl_limits_only(1.0, 5), rel=0.05)
    assert plain.min() >= 1
    small_plain = simulate_run_length(0.5, 5, rules=False, runs=1000, max_subgroups=1000)
    small_rules = simulate_run_length(0.5, 5, rules=True, runs=1000, max_subgroups=1000)
    assert small_rules.mean() < small_plain.mean() / 2  # petit décalage : règles bien plus rapides
    calm = simulate_run_length(0.0, 5, rules=True, runs=1000, max_subgroups=1000)
    assert calm.mean() < arl_limits_only(0, 5) / 2  # … mais plus de fausses alertes


def test_simulate_run_length_reproducible_and_censored():
    a = simulate_run_length(0.0, 5, rules=False, runs=50, max_subgroups=10, seed=1)
    assert np.array_equal(a, simulate_run_length(0.0, 5, rules=False, runs=50,
                                                 max_subgroups=10, seed=1))
    assert a.max() <= 10  # sans alerte : on compte la longueur maximale


def test_p_chart():
    table, p_bar = p_chart([4, 4, 4, 20], [400, 400, 400, 400], reference=3)
    assert p_bar == pytest.approx(0.01)
    half = 3 * math.sqrt(0.01 * 0.99 / 400)
    assert table["ucl"].iloc[0] == pytest.approx(0.01 + half)  # 2,49 %
    assert table["lcl"].iloc[0] == 0.0  # tronquée à 0
    assert list(table["out"]) == [False, False, False, True]


def test_p_chart_variable_sizes_and_zero_production():
    table, p_bar = p_chart([2, 10, 0], [100, 1000, 0])
    assert len(table) == 2  # équipe sans production ignorée
    assert p_bar == pytest.approx(12 / 1100)
    assert table["ucl"].iloc[0] > table["ucl"].iloc[1]  # petite équipe : limites plus larges
    with pytest.raises(ValueError):
        p_chart([0], [0])


# --- Alerte avant un événement ----------------------------------------------------------------


def _days(*days):
    return pd.Series(pd.to_datetime([f"2024-05-{d:02d} 08:00" for d in days])
                     .tz_localize("Europe/Paris"))


def test_alert_lead_times():
    times = _days(1, 2, 3, 6, 7, 8, 20, 21)
    alerts = pd.Series([True, False, False, True, False, True, False, True])
    event = pd.Timestamp("2024-05-10 10:00", tz="Europe/Paris")
    lead, others = alert_lead_times(times, alerts, [event], window_days=7)
    row = lead.iloc[0]
    assert row["first_alert"] == times[3]  # le 1er mai est hors fenêtre (> 7 jours avant)
    assert row["days_before"] == 4
    assert row["subgroups_before"] == 3  # équipes du 6, 7 et 8 mai
    assert row["alerts_in_window"] == 2
    assert others == 2  # le 1er et le 21 mai : alertes sans casse à la suite


def test_alert_lead_times_no_alert_and_no_event():
    times = _days(1, 2, 3)
    lead, others = alert_lead_times(times, pd.Series([False] * 3),
                                    [pd.Timestamp("2024-05-04", tz="Europe/Paris")])
    assert lead.iloc[0]["days_before"] is None and lead.iloc[0]["subgroups_before"] == 0
    assert others == 0
    empty, others = alert_lead_times(times, pd.Series([True] * 3), [])
    assert empty.empty and others == 3


# --- Fourchette du Cpk (chapitre 6) ------------------------------------------------------------


def test_cpk_ci_bissell():
    low, high = cpk_ci(1.33, 25)
    assert (low, high) == pytest.approx((0.932, 1.728), abs=1e-3)
    low125, high125 = cpk_ci(1.33, 125)
    assert high125 - low125 < high - low  # plus de pièces : fourchette plus étroite
    with pytest.raises(ValueError):
        cpk_ci(1.0, 1)


def test_cpk_ci_coverage():
    # machine centrée, Cpk vrai = 4/3 (limites à ± 4σ) ; études de 50 pièces
    rng = np.random.default_rng(42)
    hits = 0
    for _ in range(2000):
        x = rng.normal(0, 1, 50)
        est = min(4 - x.mean(), x.mean() + 4) / (3 * x.std(ddof=1))
        lo, hi = cpk_ci(est, 50)
        hits += lo <= 4 / 3 <= hi
    assert hits / 2000 == pytest.approx(0.95, abs=0.025)


def test_capability_verdict_ci():
    assert capability_verdict_ci(1.40, 1.80) == "capable"
    assert capability_verdict_ci(0.90, 1.20) == "non capable"
    assert capability_verdict_ci(1.10, 1.60) == "indécis"


def test_capability_ci_table_first_pieces():
    rng = np.random.default_rng(42)
    values = pd.Series(rng.normal(0, 0.2, 200))
    df = pd.DataFrame({"x": values, "m": "A", "g": np.repeat(np.arange(40), 5)})
    short = capability_ci_table(df, "x", "m", "g", -1, 1, n_pieces=25).iloc[0]
    full = capability_ci_table(df, "x", "m", "g", -1, 1).iloc[0]
    assert short["n"] == 25 and full["n"] == 200
    assert (short["cpk_high"] - short["cpk_low"]) > (full["cpk_high"] - full["cpk_low"])
    assert full["verdict"] == "capable"  # σ 0,2 : Cpk ≈ 1,67


# --- Erreur de mesure (chapitre 11) -----------------------------------------------------------


def test_measurement_decisions_docstring_example():
    d = measurement_decisions([0, 9, 11], [0, 11, 9], -10, 10)
    assert (d["n"], d["bad"], d["declared_bad"]) == (3, 1, 1)
    assert d["false_reject"] == 1 and d["false_accept"] == 1
    assert d["false_reject_pct"] == pytest.approx(100 / 3)
    assert misclassified([0, 9, 11], [0, 11, 9], -10, 10).tolist() == [False, True, True]


def test_measurement_decisions_limits_included_and_perfect_gauge():
    d = measurement_decisions([-10, 10, 10.5], [-10, 10, 10.5], -10, 10)
    assert d["bad"] == 1 and d["false_reject"] == 0 and d["false_accept"] == 0
    with pytest.raises(ValueError):
        measurement_decisions([1, 2], [1], -10, 10)
    with pytest.raises(ValueError):
        measurement_decisions([], [], -10, 10)


def test_gauge_ratio_and_verdict():
    assert gauge_ratio(1.0, -10, 10) == pytest.approx(30)
    assert gauge_ratio(1.0, -5, 5) == pytest.approx(60)
    assert gauge_ratio(0.0, -10, 10) == 0
    assert gauge_verdict(5) == "bon" and gauge_verdict(GRR_GOOD) == "acceptable"
    assert gauge_verdict(GRR_MAX) == "acceptable" and gauge_verdict(31) == "inacceptable"
    with pytest.raises(ValueError):
        gauge_ratio(-1, -10, 10)
    with pytest.raises(ValueError):
        gauge_ratio(1, 10, -10)


def test_gap_to_reference_docstring_example_and_missing_reference():
    keys = ["post", "date", "shift"]
    measures = pd.DataFrame({"post": ["M01", "M02"], "date": ["d1", "d1"],
                             "shift": ["matin", "matin"], "um": [4.0, 1.0]}, index=[7, 8])
    reference = pd.DataFrame({"post": ["M01", "M01", "M01"], "date": ["d1", "d1", "d1"],
                              "shift": ["matin", "matin", "apres_midi"],
                              "um": [1.0, 0.0, 9.0]})
    gap = gap_to_reference(measures, reference, keys, "um")
    assert gap.loc[7] == pytest.approx(3.5)   # 4 − moyenne(1, 0) ; l'après-midi n'entre pas
    assert np.isnan(gap.loc[8])               # pas de référence pour M02
    assert gap.index.tolist() == [7, 8]
