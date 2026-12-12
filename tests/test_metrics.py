"""Tests des indicateurs de base (qhse.metrics)."""

import math

import numpy as np
import pandas as pd
import pytest

from qhse.metrics import (
    WEEKDAYS,
    anova_oneway,
    before_events,
    bonferroni_alpha,
    chi2_test,
    correlation,
    coverage_pct,
    critical_value,
    daily_scrap,
    dispersion_index,
    event_study,
    events_per_intervention,
    expected_out_of_tolerance_pct,
    family_false_alarm_pct,
    group_dispersion,
    hourly_counts,
    hours_into_shift,
    late_detection_share,
    linear_regression,
    linear_residuals,
    mean_by_band,
    mean_ci,
    mean_ci_table,
    out_of_tolerance_pct,
    partial_correlation,
    permutation_differences,
    permutation_p_value,
    pieces_needed_two_proportions,
    poisson_alert_threshold,
    poisson_ci,
    poisson_probabilities,
    poisson_rate_test,
    proportion_ci,
    scrap_by_group,
    scrap_ci_by_post,
    scrap_rate_pct,
    seniority_period,
    share_vs_chance,
    shifts_since_tool_change,
    skewness,
    summary_stats,
    t_vs_normal_density,
    two_proportion_test,
    two_sample_test,
    week_start,
    weekday_profile,
    weeks_since,
    x_at,
)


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


# --- Par groupe et sur les données ------------------------------------------------------


def test_group_dispersion():
    df = pd.DataFrame({"g": ["a"] * 4 + ["b"] * 3, "x": [-2, 0, 0, 2, 0.5, 0.5, 3.0]})
    out = group_dispersion(df, "x", "g", -1, 1)
    assert list(out.index) == ["a", "b"]
    assert out.loc["a", "n"] == 4 and out.loc["a", "mean"] == 0
    assert out.loc["a", "out_pct"] == 50.0
    assert out.loc["b", "out_pct"] == pytest.approx(100 / 3)
    assert out.loc["a", "expected_pct"] == pytest.approx(
        expected_out_of_tolerance_pct(0, out.loc["a", "std"], -1, 1))


def test_group_dispersion_constant_group():
    out = group_dispersion(pd.DataFrame({"g": ["a", "a"], "x": [0.0, 0.0]}), "x", "g", -1, 1)
    assert math.isnan(out.loc["a", "expected_pct"])


def test_scrap_rate_pct_matches_sql_query(one_year_db, one_year_tables):
    from qhse.queries import run_query

    rate = scrap_rate_pct(one_year_tables["shift_reports"], one_year_tables["defect_counts"])
    sql = run_query("01", one_year_db[0]).set_index("workstation_id")["scrap_pct"]
    assert not rate.index.str.startswith("C").any()
    for ws, value in sql.items():
        assert rate[ws] == pytest.approx(value, abs=1e-3)


# --- Asymétrie (chapitre 3) ---------------------------------------------------------------


def test_skewness_symmetric_and_right_tail():
    assert skewness([1, 2, 3]) == pytest.approx(0.0)
    assert skewness([0, 0, 0, 10]) == pytest.approx(2 / math.sqrt(3))  # 1,15
    assert skewness([0, 0, 0, -10]) == pytest.approx(-2 / math.sqrt(3))  # queue à gauche


def test_skewness_large_samples():
    rng = np.random.default_rng(42)
    assert skewness(rng.normal(0, 1, 100_000)) == pytest.approx(0.0, abs=0.03)
    assert skewness(rng.gamma(2.0, 1.0, 100_000)) == pytest.approx(math.sqrt(2), abs=0.05)


def test_skewness_undefined():
    assert math.isnan(skewness([1, 2]))
    assert math.isnan(skewness([5, 5, 5]))
    assert skewness([1, 2, 3, np.nan]) == pytest.approx(0.0)  # NaN ignorés


# --- Corrélation (chapitre 5) ---------------------------------------------------------------


def test_correlation_pearson_and_spearman():
    assert correlation([1, 2, 3, 4], [2, 4, 6, 8]) == pytest.approx(1.0)
    assert correlation([1, 2, 3, 4], [8, 6, 4, 2]) == pytest.approx(-1.0)
    # monte toujours, mais pas en ligne droite : Spearman = 1, Pearson < 1
    x, y = [1, 2, 3, 4, 5], [1, 2, 3, 4, 100]
    assert correlation(x, y, "spearman") == pytest.approx(1.0)
    assert correlation(x, y) < 0.8


def test_correlation_outlier_moves_pearson_more_than_spearman():
    rng = np.random.default_rng(42)
    x = rng.standard_normal(50)
    y = 0.6 * x + 0.8 * rng.standard_normal(50)
    x2, y2 = np.append(x, 4.0), np.append(y, -4.0)  # un point aberrant contre la tendance
    pearson_drop = correlation(x, y) - correlation(x2, y2)
    spearman_drop = correlation(x, y, "spearman") - correlation(x2, y2, "spearman")
    assert pearson_drop > 2 * spearman_drop > 0


def test_correlation_undefined_and_invalid():
    assert math.isnan(correlation([1, 2], [3, 4]))  # moins de 3 paires
    assert math.isnan(correlation([1, 1, 1], [1, 2, 3]))  # série constante
    assert correlation([1, 2, 3, np.nan], [1, 2, 3, 10]) == pytest.approx(1.0)  # NaN ignoré
    with pytest.raises(ValueError):
        correlation([1, 2, 3], [1, 2])
    with pytest.raises(ValueError):
        correlation([1, 2, 3], [1, 2, 3], "kendall")


def test_linear_residuals():
    np.testing.assert_allclose(linear_residuals([2, 4, 6], [1, 2, 3]), [0, 0, 0], atol=1e-12)
    res = linear_residuals([1, 3, 2, 5], [1, 2, 3, 4])
    assert res.mean() == pytest.approx(0.0, abs=1e-12)
    assert correlation(res, [1, 2, 3, 4]) == pytest.approx(0.0, abs=1e-12)  # plus de lien


def test_partial_correlation_removes_common_factor():
    rng = np.random.default_rng(42)
    z = rng.standard_normal(5000)
    x = 0.8 * z + 0.6 * rng.standard_normal(5000)
    y = 0.8 * z + 0.6 * rng.standard_normal(5000)
    assert correlation(x, y) == pytest.approx(0.64, abs=0.03)  # lien dû à z seulement
    assert partial_correlation(x, y, z) == pytest.approx(0.0, abs=0.03)
    direct = x + 0.5 * rng.standard_normal(5000)  # y lié directement à x
    assert partial_correlation(x, direct, z) > 0.5  # un vrai lien reste


def test_partial_correlation_edge_cases():
    assert math.isnan(partial_correlation([1, 2, 3], [1, 2, 3], [1, 2, 3]))  # < 4 paires
    assert math.isnan(partial_correlation([1, 2, 3, 4], [4, 3, 2, 1], [5, 5, 5, 5]))
    with pytest.raises(ValueError):
        partial_correlation([1, 2, 3, 4], [1, 2, 3, 4], [1, 2, 3])


# --- Rebut par jour, étude d'événement, jour de la semaine ----------------------------------


def _reports_and_defects():
    days = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"])
    reports = pd.DataFrame({
        "report_id": [1, 2, 3, 4, 5],
        "date": [*days, days[1]],
        "workstation_id": ["M01", "M01", "M01", "M01", "C01"],
        "qty_produced": [100, 100, 100, 100, 50],
    })
    # rebut de M01 : 1, 1, 4, 2 ; le défaut du jour 2 est trouvé par le contrôle (C01)
    defects = pd.DataFrame({"report_id": [1, 5, 3, 4], "origin_workstation_id": ["M01"] * 4,
                            "qty": [1, 1, 4, 2]})
    return reports, defects


def test_daily_scrap():
    reports, defects = _reports_and_defects()
    daily = daily_scrap(reports, defects)
    assert list(daily.index.get_level_values(0).unique()) == ["M01"]  # C01 exclu
    assert list(daily["produced"]) == [100] * 4
    assert list(daily["scrap"]) == [1, 1, 4, 2]  # défaut du contrôle compté à M01, jour 2


def test_event_study_ratio_to_usual():
    reports, defects = _reports_and_defects()
    daily = daily_scrap(reports, defects)
    events = pd.DataFrame({"workstation_id": ["M01"], "date": [pd.Timestamp("2024-01-04")]})
    study = event_study(daily, events, before=1, after=0).set_index("k")
    usual = 8 / 400  # rebut habituel de M01
    assert study.loc[-1, "ratio"] == pytest.approx((4 / 100) / usual)  # 2 fois l'habituel
    assert study.loc[0, "ratio"] == pytest.approx((2 / 100) / usual)
    assert list(study["events"]) == [1, 1]
    unknown = pd.DataFrame({"workstation_id": ["X99"], "date": [pd.Timestamp("2024-01-04")]})
    assert event_study(daily, unknown).empty  # poste inconnu ignoré


def test_weekday_profile_divides_by_worked_days():
    # 2 semaines, le lundi de la 2e est férié : 1 lundi travaillé, 2 de chaque autre jour
    days = pd.bdate_range("2024-01-01", "2024-01-12").drop(pd.Timestamp("2024-01-08"))
    events = pd.Series(pd.to_datetime(["2024-01-01 10:00", "2024-01-05 09:00",
                                       "2024-01-12 15:00"]).tz_localize("Europe/Paris"))
    table, r = weekday_profile(events, pd.Series(days))
    assert list(table["day"]) == WEEKDAYS
    assert list(table["days"]) == [1, 2, 2, 2, 2]
    assert list(table["events"]) == [1, 0, 0, 0, 2]
    assert table.loc[0, "per_day"] == 1.0 and table.loc[4, "per_day"] == 1.0
    assert -1 <= r <= 1


# --- Intervalle de confiance (chapitre 6) ------------------------------------------------------


def test_critical_value():
    assert critical_value(0.95, 5) == pytest.approx(2.776, abs=1e-3)  # table de Student, 4 ddl
    assert critical_value(0.95, 5, "z") == pytest.approx(1.960, abs=1e-3)
    assert critical_value(0.99, 1000) == pytest.approx(critical_value(0.99, 2, "z"), abs=0.01)
    assert critical_value(0.95, 3) > critical_value(0.95, 10) > critical_value(0.95, 10, "z")
    with pytest.raises(ValueError):
        critical_value(95, 5)
    with pytest.raises(ValueError):
        critical_value(0.95, 1)
    with pytest.raises(ValueError):
        critical_value(0.95, 5, "w")


def test_mean_ci():
    ci = mean_ci([10, 12, 11, 13, 9])
    assert ci["mean"] == 11.0 and ci["n"] == 5
    half = 2.776445 * math.sqrt(2.5) / math.sqrt(5)  # s = √2,5
    assert ci["half_width"] == pytest.approx(half, rel=1e-5)
    assert (ci["low"], ci["high"]) == pytest.approx((11 - half, 11 + half), rel=1e-6)
    assert mean_ci([10, 12, 11, 13, 9], method="z")["half_width"] < half  # z : trop étroit
    assert math.isnan(mean_ci([5.0])["low"])


def test_mean_ci_table_and_coverage():
    rng = np.random.default_rng(42)
    samples = rng.normal(0, 3, (20_000, 3))
    t_cov = coverage_pct(mean_ci_table(samples, 0.95, "t"), 0.0)
    z_cov = coverage_pct(mean_ci_table(samples, 0.95, "z"), 0.0)
    assert t_cov == pytest.approx(95, abs=0.6)  # la promesse est tenue
    assert z_cov == pytest.approx(80, abs=1.5)  # n = 3 : z promet 95 %, tient ~80 %
    one = mean_ci_table(samples[:1], 0.95)
    assert one.loc[0, "low"] == pytest.approx(mean_ci(samples[0])["low"])


def test_t_vs_normal_density():
    d = t_vs_normal_density([0.0, 3.0], 3)
    assert d.loc[0, "student"] < d.loc[0, "normal"]  # plus basse au centre
    assert d.loc[1, "student"] > d.loc[1, "normal"]  # bords plus épais
    with pytest.raises(ValueError):
        t_vs_normal_density([0.0], 1)



def test_proportion_ci_wilson():
    ci = proportion_ci(17, 1000)
    assert ci["p"] == 0.017
    assert (ci["low"], ci["high"]) == pytest.approx((0.01064, 0.02706), abs=1e-4)
    zero = proportion_ci(0, 50)
    assert zero["low"] == pytest.approx(0.0, abs=1e-12)
    assert zero["high"] > 0.05  # 0 sur 50 : jusqu'à ~7 % possible
    assert math.isnan(proportion_ci(0, 0)["p"])
    with pytest.raises(ValueError):
        proportion_ci(5, 4)


def test_proportion_ci_coverage():
    rng = np.random.default_rng(42)
    counts = rng.binomial(400, 0.01, 20_000)  # rebut 1 %, 400 pièces
    hits = [proportion_ci(k, 400)["low"] <= 0.01 <= proportion_ci(k, 400)["high"]
            for k in counts]
    assert np.mean(hits) == pytest.approx(0.95, abs=0.02)


def test_scrap_ci_by_post():
    index = pd.MultiIndex.from_tuples([("M01", "d1"), ("M01", "d2"), ("M12", "d1")],
                                      names=["workstation_id", "date"])
    daily = pd.DataFrame({"produced": [500, 500, 1000], "scrap": [5, 5, 20]}, index=index)
    table = scrap_ci_by_post(daily)
    assert list(table.index) == ["M01", "M12"]
    assert table.loc["M01", "pct"] == pytest.approx(1.0)
    assert table.loc["M12", "low_pct"] < 2.0 < table.loc["M12", "high_pct"]


# --- Tests et p-value (chapitre 7) -------------------------------------------------------------


def test_two_sample_test_welch_and_mann_whitney():
    from scipy.stats import ttest_ind

    a, b = [1, 2, 3, 4], [3, 4, 5, 6]
    res = two_sample_test(a, b)
    assert res["diff"] == 2.0 and res["n_a"] == 4
    assert res["p_value"] == pytest.approx(ttest_ind(a, b, equal_var=False).pvalue)
    mw = two_sample_test(a, b, "mann_whitney")
    assert 0 < mw["p_value"] < 1
    assert math.isnan(two_sample_test([1.0], [2.0, 3.0])["p_value"])
    with pytest.raises(ValueError):
        two_sample_test(a, b, "chi2")


def test_mann_whitney_resists_an_outlier():
    a = [10, 11, 12, 13, 14, 15, 16, 17]
    b = [x + 4 for x in a]
    b_outlier = [*b[:-1], 400.0]  # un point aberrant gonfle la dispersion de B
    assert two_sample_test(a, b_outlier, "mann_whitney")["p_value"] < 0.05
    assert two_sample_test(a, b_outlier)["p_value"] > 0.05  # Welch ne voit plus l'écart


def test_permutation_p_value_matches_welch():
    rng = np.random.default_rng(42)
    a, b = rng.normal(0, 3, 30), rng.normal(2, 3, 30)
    null = permutation_differences(a, b, 5000)
    assert abs(null.mean()) < 0.1  # sous H0, les écarts sont centrés sur 0
    p_perm = permutation_p_value(b.mean() - a.mean(), null)
    assert p_perm == pytest.approx(two_sample_test(a, b)["p_value"], abs=0.02)
    assert permutation_p_value(0.0, null) == 1.0


# --- Santé-sécurité : heure dans l'équipe, événements pendant une intervention -------------------

SHIFT_HOURS = {"matin": {"start": "05:00"}, "apres_midi": {"start": "13:00"}}


def _paris(*stamps):
    return pd.Series(pd.to_datetime(list(stamps)).tz_localize("Europe/Paris"))


def test_hours_into_shift_and_hourly_counts():
    times = _paris("2024-03-04 11:30", "2024-03-04 13:10", "2024-03-04 20:59",
                   "2024-03-04 21:30")
    hours = hours_into_shift(times, pd.Series(["matin", "apres_midi", "apres_midi",
                                               "apres_midi"]), SHIFT_HOURS)
    assert list(hours.round(2)) == [6.5, 0.17, 7.98, 8.5]
    counts = hourly_counts(hours)
    assert list(counts.index) == list(range(1, 9))
    assert counts[7] == 1 and counts[1] == 1 and counts[8] == 1
    assert counts.sum() == 3  # 21:30 : après la fin de l'équipe, ignoré


def test_share_vs_chance():
    res = share_vs_chance(54, 144, 0.25)
    assert res["share"] == pytest.approx(0.375) and res["expected"] == 0.25
    assert res["p_value"] < 0.01
    assert share_vs_chance(36, 144, 0.25)["p_value"] > 0.9  # pile l'attendu
    with pytest.raises(ValueError):
        share_vs_chance(0, 0, 0.25)


def test_events_per_intervention_window():
    interventions = pd.DataFrame({
        "workstation_id": ["M01", "M01", "M02"],
        "start_at": _paris("2024-03-04 08:00", "2024-03-10 08:00", "2024-03-04 08:00"),
        "end_at": _paris("2024-03-04 10:00", "2024-03-10 09:00", "2024-03-04 10:00"),
    })
    events = pd.DataFrame({
        "workstation_id": ["M01", "M01", "M01", "M03"],
        "occurred_at": _paris("2024-03-04 09:00", "2024-03-05 09:00", "2024-03-06 12:00",
                              "2024-03-04 09:00"),
    })
    assert list(events_per_intervention(interventions, events)) == [1, 0, 0]
    # + 24 h : l'événement du lendemain 09:00 compte, celui du 6 non
    assert list(events_per_intervention(interventions, events, 24)) == [2, 0, 0]


def test_bonferroni_alpha():
    assert bonferroni_alpha(0.05, 20) == pytest.approx(0.0025)
    assert bonferroni_alpha(0.05, 1) == 0.05
    with pytest.raises(ValueError):
        bonferroni_alpha(0.05, 0)


def test_family_false_alarm_pct():
    assert family_false_alarm_pct(0.05, 1) == pytest.approx(5.0)
    assert family_false_alarm_pct(0.05, 20) == pytest.approx(64.15, abs=0.01)
    # avec Bonferroni, le risque de la famille reste sous α
    assert family_false_alarm_pct(bonferroni_alpha(0.05, 20), 20) < 5.0


def test_chi2_test_matches_scipy():
    from scipy.stats import chi2_contingency

    table = [[10, 490], [20, 480], [15, 485]]
    result = chi2_test(table)
    ref = chi2_contingency(table, correction=False)
    assert result["chi2"] == pytest.approx(ref.statistic)
    assert result["p_value"] == pytest.approx(ref.pvalue)
    assert result["dof"] == 2 and result["min_expected"] == pytest.approx(15.0)


def test_chi2_test_rejects_empty_column():
    with pytest.raises(ValueError):
        chi2_test([[0, 10], [0, 20]])
    with pytest.raises(ValueError):
        chi2_test([[1, 2, 3]])


def test_two_proportion_test_chi2_is_z_squared():
    r = two_proportion_test(10, 500, 20, 500)
    assert (r["p_a"], r["p_b"], r["ratio"]) == (0.02, 0.04, 2.0)
    pooled = 30 / 1000
    z = (0.04 - 0.02) / math.sqrt(pooled * (1 - pooled) * 2 / 500)
    assert r["chi2"] == pytest.approx(z**2)
    assert r["p_value"] == pytest.approx(0.0638, abs=1e-3)
    assert r["fisher_p"] > r["p_value"]  # Fisher, exact, plus prudent ici


def test_two_proportion_test_no_defects_and_errors():
    r = two_proportion_test(0, 100, 0, 200)
    assert r["p_value"] == 1.0 and r["ratio"] == float("inf")
    assert two_proportion_test(0, 100, 3, 100)["ratio"] == float("inf")
    with pytest.raises(ValueError):
        two_proportion_test(5, 4, 1, 10)


def test_pieces_needed_two_proportions():
    assert pieces_needed_two_proportions(0.01, 0.02) == 2316
    # écart deux fois plus petit : environ quatre fois plus de pièces
    assert pieces_needed_two_proportions(0.10, 0.11) > 3.5 * pieces_needed_two_proportions(
        0.10, 0.12)
    with pytest.raises(ValueError):
        pieces_needed_two_proportions(0.01, 0.01)


def _group_fixture():
    reports = pd.DataFrame({"report_id": [1, 2, 3, 4], "qty_produced": [100, 200, 300, 0]})
    defects = pd.DataFrame({
        "report_id": [1, 1, 2, 3],
        "defect_code": ["BAV", "RAY", "BAV", "BAV"],
        "origin_workstation_id": ["M01", "M01", "M09", "M10"],
        "detection_stage": ["au_poste", "client", "controle_final", "au_poste"],
        "qty": [2, 1, 4, 3],
    })
    return reports, defects


def test_scrap_by_group():
    reports, defects = _group_fixture()
    groups = pd.Series(["avant", "avant", "après"], index=[1, 2, 3])
    table = scrap_by_group(reports, defects, groups)
    assert table.loc["avant", "produced"] == 300 and table.loc["avant", "defects"] == 7
    assert table.loc["après", "pct"] == pytest.approx(1.0)
    bav = scrap_by_group(reports, defects, groups, defect_code="BAV")
    assert bav.loc["avant", "defects"] == 6  # la rayure ne compte plus
    empty = scrap_by_group(reports, defects, pd.Series(["vide"], index=[4]))
    assert np.isnan(empty.loc["vide", "pct"])  # aucune pièce produite : pas de taux


def test_week_start():
    days = pd.Series(pd.to_datetime(["2025-02-03", "2025-02-05", "2025-02-09"]))
    assert list(week_start(days).dt.strftime("%Y-%m-%d")) == ["2025-02-03"] * 3


def test_late_detection_share():
    _, defects = _group_fixture()
    groups = pd.Series({"M01": "avec", "M09": "sans", "M10": "sans"})
    table = late_detection_share(defects, groups)
    assert table.loc["avec", "late"] == 1 and table.loc["avec", "defects"] == 3
    assert table.loc["sans", "pct"] == pytest.approx(100 * 4 / 7)


def test_seniority_period():
    dates = pd.Series(pd.to_datetime(["2024-08-30", "2024-09-02", "2024-09-29", "2024-09-30",
                                      "2025-06-01"]))
    labels = seniority_period(dates, "2024-09-02")
    assert pd.isna(labels[0])  # avant l'embauche
    assert list(labels[1:]) == ["semaines 1–4", "semaines 1–4", "semaines 5–8",
                                "après 26 semaines"]


def test_poisson_probabilities():
    table = poisson_probabilities(1.5, 6)
    assert list(table["k"]) == list(range(7))
    assert table.loc[3, "p"] == pytest.approx(0.1255, abs=1e-4)
    assert table.loc[3, "p_at_least"] == pytest.approx(0.1912, abs=1e-4)
    assert table.loc[0, "p_at_least"] == pytest.approx(1.0)
    with pytest.raises(ValueError):
        poisson_probabilities(0, 5)


def test_poisson_alert_threshold():
    from scipy.stats import poisson

    for lam in (0.5, 1.0, 1.5, 3.0, 5.0):
        k = poisson_alert_threshold(lam, 0.01)
        assert poisson.sf(k - 1, lam) < 0.01 <= poisson.sf(k - 2, lam)  # le plus petit k
    assert poisson_alert_threshold(1.5) == 6


def test_poisson_ci():
    one = poisson_ci(3)
    assert (one["low"], one["high"]) == (pytest.approx(0.619, abs=1e-3),
                                         pytest.approx(8.767, abs=1e-3))
    year = poisson_ci(36, 12)
    assert year["rate"] == 3.0 and year["high"] - year["low"] < one["high"] - one["low"]
    zero = poisson_ci(0)
    assert zero["low"] == 0.0 and zero["high"] == pytest.approx(3.689, abs=1e-3)


def test_poisson_ci_coverage():
    # sur beaucoup de tirages, la fourchette à 95 % contient le vrai λ au moins 95 fois sur 100
    counts = np.random.default_rng(42).poisson(2.0, 2000)
    hits = [poisson_ci(int(k))["low"] <= 2.0 <= poisson_ci(int(k))["high"] for k in counts]
    assert np.mean(hits) >= 0.95


def test_poisson_rate_test():
    r = poisson_rate_test(18, 12, 36, 12)
    assert (r["rate_a"], r["rate_b"], r["ratio"]) == (1.5, 3.0, 2.0)
    assert r["p_value"] == pytest.approx(0.0198, abs=1e-3)
    assert poisson_rate_test(10, 12, 10, 12)["p_value"] == pytest.approx(1.0)
    assert poisson_rate_test(0, 1, 0, 1)["p_value"] == 1.0
    # expositions différentes : 10 en 1 an contre 10 en 2 ans, c'est deux fois moins souvent
    assert poisson_rate_test(10, 1, 10, 2)["ratio"] == 0.5


def test_dispersion_index():
    assert dispersion_index([1, 2, 1, 1, 0, 1, 2]) == pytest.approx(0.4167, abs=1e-4)
    counts = np.random.default_rng(42).poisson(1.5, 5000)
    assert dispersion_index(counts) == pytest.approx(1.0, abs=0.06)  # Poisson : ≈ 1
    with pytest.raises(ValueError):
        dispersion_index([0, 0, 0])


# --- Régression (chapitre 10) ---------------------------------------------------------------


def test_linear_regression_exact_line():
    fit = linear_regression([0, 1, 2, 3], [0.6, 0.7, 0.8, 0.9])
    assert fit["slope"] == pytest.approx(0.1) and fit["intercept"] == pytest.approx(0.6)
    assert fit["r2"] == pytest.approx(1.0) and fit["residual_sigma"] == pytest.approx(0, abs=1e-12)
    assert fit["slope_low"] == pytest.approx(0.1) == fit["slope_high"]  # aucun bruit
    assert fit["n"] == 4


def test_linear_regression_docstring_example_and_r2_is_r_squared():
    x, y = [0, 1, 2, 3], [1.0, 1.1, 1.3, 1.4]
    fit = linear_regression(x, y)
    assert fit["slope"] == pytest.approx(0.14) and fit["r2"] == pytest.approx(0.98)
    assert fit["r2"] == pytest.approx(correlation(x, y) ** 2)
    assert fit["slope_low"] < fit["slope"] < fit["slope_high"]


def test_linear_regression_against_textbook_formulas():
    rng = np.random.default_rng(42)
    x = rng.integers(0, 13, 60).astype(float)
    y = 0.6 + 0.07 * x + rng.normal(0, 0.3, 60)
    fit = linear_regression(x, y, level=0.90)
    sxx = np.sum((x - x.mean()) ** 2)
    b = np.sum((x - x.mean()) * (y - y.mean())) / sxx
    a = y.mean() - b * x.mean()
    s = np.sqrt(np.sum((y - a - b * x) ** 2) / (len(x) - 2))
    t = critical_value(0.90, len(x) - 1)  # critical_value : n − 1 ddl, ici n − 2 = 59 -> n = 60
    assert fit["slope"] == pytest.approx(b) and fit["intercept"] == pytest.approx(a)
    assert fit["residual_sigma"] == pytest.approx(s)
    assert fit["slope_high"] - fit["slope"] == pytest.approx(t * s / np.sqrt(sxx))
    assert fit["p_value"] < 0.001


def test_linear_regression_ignores_nan_and_rejects_bad_input():
    fit = linear_regression([0, 1, 2, np.nan, 3], [0, 1, 2, 5, 3.1])
    assert fit["n"] == 4
    with pytest.raises(ValueError):
        linear_regression([1, 2], [1, 2])
    with pytest.raises(ValueError):
        linear_regression([1, 1, 1], [1, 2, 3])
    with pytest.raises(ValueError):
        linear_regression([1, 2, 3], [1, 2])


def test_mean_by_band_shows_an_arc():
    bands = mean_by_band([0, 1, 2, 3, 4, 5], [-1, -1, 2, 2, -1, -1], 3)
    assert bands["mean"].tolist() == [-1, 2, -1]
    assert bands["n"].tolist() == [2, 2, 2]
    assert bands["x_low"].iloc[0] == 0 and bands["x_high"].iloc[-1] == 5


def test_mean_by_band_empty_band_and_edge_cases():
    bands = mean_by_band([0, 0, 10, 10], [1, 3, 5, 7], 3)
    assert bands["n"].tolist() == [2, 0, 2]
    assert bands["mean"].iloc[0] == 2 and np.isnan(bands["mean"].iloc[1])
    single = mean_by_band([4, 4], [1, 2], 3)
    assert len(single) == 1 and single["mean"].iloc[0] == 1.5
    with pytest.raises(ValueError):
        mean_by_band([1, 2], [1, 2], 0)


def test_weeks_since():
    dates = pd.Series(pd.to_datetime(["2024-09-01", "2024-09-02", "2024-09-08", "2024-09-09",
                                      "2024-09-30"]), index=[10, 11, 12, 13, 14])
    weeks = weeks_since(dates, "2024-09-02")
    assert weeks.tolist() == [0, 1, 1, 2, 5]  # la veille : 0 (avant le départ)
    assert weeks.index.tolist() == [10, 11, 12, 13, 14]


def test_before_events():
    dates = pd.Series(pd.to_datetime(["2024-11-05", "2024-11-06", "2024-11-20", "2024-11-21",
                                      "2025-06-01"]))
    mask = before_events(dates, [pd.Timestamp("2024-11-20"), pd.Timestamp("2025-06-11")], 14)
    assert mask.tolist() == [False, True, True, False, True]
    assert not before_events(dates, [], 14).any()


def test_x_at_and_flat_line():
    fit = {"slope": -0.075, "intercept": 2.5}
    assert x_at(fit, 0) == pytest.approx(33.33, abs=0.01)
    assert x_at(linear_regression([0, 1, 2], [1, 2, 3]), 5) == pytest.approx(4)
    assert x_at({"slope": 0.0, "intercept": 1.0}, 2) == math.inf


def test_anova_oneway_docstring_example_and_scipy():
    from scipy.stats import f_oneway

    res = anova_oneway({"A": [1, 2, 3], "B": [4, 5, 6]})
    assert res["f"] == pytest.approx(13.5) and res["p_value"] == pytest.approx(0.0213, abs=1e-4)
    assert (res["dof_between"], res["dof_within"]) == (1, 4)
    assert res["eta2"] == pytest.approx(13.5 / 17.5)
    rng = np.random.default_rng(42)
    groups = {g: rng.normal(m, 1.0, 30) for g, m in zip("ABC", (0.0, 0.2, 1.0))}
    ref = f_oneway(*groups.values())
    res = anova_oneway(groups)
    assert res["f"] == pytest.approx(ref.statistic) and res["p_value"] == pytest.approx(ref.pvalue)


def test_anova_two_groups_is_t_test_and_bad_input():
    from scipy.stats import ttest_ind

    a, b = [1.0, 2.0, 3.0, 4.0], [2.0, 3.5, 4.0, 6.0, np.nan]
    res = anova_oneway({"a": a, "b": b})            # NaN ignoré
    t = ttest_ind(a, b[:4])                          # test t classique (même dispersion)
    assert res["f"] == pytest.approx(t.statistic**2)  # F = t²
    assert res["p_value"] == pytest.approx(t.pvalue)
    with pytest.raises(ValueError):
        anova_oneway({"seul": [1, 2, 3]})
    with pytest.raises(ValueError):
        anova_oneway({"a": [1], "b": [1, 2]})


# --- Usure d'outil : équipes depuis le changement (chapitres 8, 10) ---


def test_shifts_since_tool_change_example():
    reports = pd.DataFrame({"report_id": [1, 2, 3, 4, 5], "workstation_id": "M01"})
    interventions = pd.DataFrame({"report_id": [3], "kind": ["changement_outil"]})
    since = shifts_since_tool_change(reports, interventions, ["M01"])
    assert since.tolist() == [0, 1, 0, 1, 2]


def test_shifts_since_tool_change_posts_independent():
    reports = pd.DataFrame({"report_id": [1, 2, 3, 4],
                            "workstation_id": ["M01", "M02", "M01", "M02"]})
    interventions = pd.DataFrame({"report_id": [4], "kind": ["changement_outil"]})
    since = shifts_since_tool_change(reports, interventions, ["M01", "M02"])
    assert since.to_dict() == {1: 0, 3: 1, 2: 0, 4: 0}
