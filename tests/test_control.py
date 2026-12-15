"""Tests du contrôleur qualité production : facteurs de risque (qhse.control) et journal
(qhse.generate.control_journal)."""

import copy
import datetime as dt

import numpy as np
import pandas as pd
import pytest

from qhse import control
from qhse.config import load_plant_config
from qhse.generate.checks import integrity_errors
from qhse.generate.control_journal import (
    CHECK_COLUMNS,
    _operator_report,
    build_control_journal,
    choose_machines,
    daily_scrap_rate,
)
from qhse.generate.pipeline import generate_all


@pytest.fixture(scope="module")
def cfg():
    c = copy.deepcopy(load_plant_config())
    c["period"]["years"] = 1
    return c


@pytest.fixture(scope="module")
def tables(cfg):
    return generate_all(cfg, seed=42)


@pytest.fixture(scope="module")
def risk(tables, cfg):
    return control.risk_factors(tables, cfg)


# --- Outils ---------------------------------------------------------------------------


def test_to_day_uses_paris_time():
    s = pd.Series(pd.to_datetime(["2024-03-04 23:30:00+00:00"])).dt.tz_convert("Europe/Paris")
    assert control.to_day(s)[0] == pd.Timestamp("2024-03-05")       # 00:30 à Paris
    assert control.to_day(pd.Series([dt.date(2024, 1, 2)]))[0] == pd.Timestamp("2024-01-02")


def _mini_tables():
    """Deux postes, deux jours, une pièce critique ; défauts tardifs sur P2 seulement."""
    reports = pd.DataFrame({
        "report_id": [1, 2, 3, 4, 5],
        "date": [dt.date(2024, 1, 2)] * 3 + [dt.date(2024, 1, 3)] * 2,
        "shift": ["matin", "matin", "journee", "matin", "journee"],
        "workstation_id": ["M01", "M02", "C02", "M01", "C02"],
        "part_ref": ["P1", "P2", "P1", "P1", "P1"],
        "qty_produced": [1000, 1000, 500, 1000, 500],
    })
    defects = pd.DataFrame({
        "report_id": [3, 5, 1],
        "defect_code": ["BAV", "BAV", "RAY"],
        "origin_workstation_id": ["M02", "M02", "M01"],
        "detection_stage": ["controle_final", "client", "au_poste"],
        "qty": [4, 2, 7],
    })
    parts = pd.DataFrame({
        "part_ref": ["P1", "P2", "P3"],
        "d1_tol_low": [-0.005, -0.010, -0.004], "d1_tol_high": [0.005, 0.010, 0.004],
        "unit_cost_eur": [1.0, 3.0, 0.5], "client_critical": [True, True, False],
    })
    return {"shift_reports": reports, "defect_counts": defects, "parts": parts}


def test_late_defects_attached_to_origin_part():
    late = control.late_defects_by_part(_mini_tables())
    # 2 défauts tardifs ; M02 faisait P2 le 2/01 (et le 3/01 : dernier jour connu)
    assert len(late) == 2 and set(late["part_ref"]) == {"P2"}
    assert late["qty"].sum() == 6


def test_often_rejected_by_month_ranks_late_ppm(cfg):
    t = _mini_tables()
    t["shift_reports"] = pd.concat([t["shift_reports"], t["shift_reports"].assign(
        report_id=lambda r: r["report_id"] + 10,
        date=lambda r: [d.replace(month=2) for d in r["date"]])])
    rejected = control.often_rejected_by_month(t, cfg)
    assert rejected["month"].min() == pd.Timestamp("2024-02-01")   # janvier : pas d'historique
    assert list(rejected["part_ref"]) == ["P2"]


def test_red_list_needs_two_criteria(cfg):
    t = _mini_tables()
    red = control.red_list(t, cfg)
    # P1 : tolérance serrée + critique -> liste ; P2 : critique seulement ; P3 : serrée seulement
    assert list(red["part_ref"]) == ["P1"]
    assert red["added_on"].iloc[0] == pd.Timestamp("2024-01-01")
    assert pd.isna(red["removed_on"].iloc[0])
    assert "critique client" in red["reason"].iloc[0]


def test_on_red_list_respects_dates():
    red = pd.DataFrame({"part_ref": ["P1"], "added_on": [pd.Timestamp("2024-02-01")],
                        "removed_on": [pd.Timestamp("2024-03-01")]})
    parts = pd.Series(["P1", "P1", "P1", "P2"])
    days = pd.Series(pd.to_datetime(["2024-01-31", "2024-02-15", "2024-03-01", "2024-02-15"]))
    assert list(control.on_red_list(red, parts, days)) == [False, True, False, False]


# --- Facteurs de risque sur une année générée -------------------------------------------


def test_risk_factors_one_row_per_post_day(risk, cfg, tables):
    assert not risk.duplicated(["date", "workstation_id"]).any()
    ws = tables["workstations"].set_index("workstation_id")["ws_type"]
    assert set(risk["workstation_id"].map(ws)) <= set(cfg["control"]["workstation_types"])
    assert (risk["n_factors"] == risk[control.FACTORS].sum(axis=1)).all()


def test_risk_factors_part_flags_follow_parts(risk, tables):
    parts = tables["parts"].set_index("part_ref")
    critical = risk["part_ref"].map(parts["client_critical"]).astype(bool)
    assert (risk["client_critical"] == critical).all()
    assert risk.loc[risk["part_ref"] == "GO-2010", "tight_tolerance"].all()   # ± 5 µm


def test_after_repair_after_m07_breakdown(risk):
    # Casse de broche de M07 le 2024-05-15 (scénario 1) : le lendemain, « après réparation »
    row = risk[(risk["workstation_id"] == "M07") & (risk["date"] == pd.Timestamp("2024-05-16"))]
    assert row["after_repair"].item() and pd.notna(row["linked_maintenance_id"].item())
    assert (risk["after_repair"] == risk["linked_maintenance_id"].notna()).all()


def test_new_operator_flags_e041_only_in_first_months(risk):
    flagged = risk[risk["new_operator"]]
    assert set(flagged["workstation_id"]) == {"M07"}           # E041 (intérimaire) sur M07
    assert flagged["date"].min() >= pd.Timestamp("2024-09-02")
    assert flagged["date"].max() < pd.Timestamp("2024-12-01")     # intérim : 90 jours


def test_factor_shares_and_daily_counts(risk):
    shares = control.factor_shares(risk)
    assert list(shares.index) == control.FACTORS and shares.between(0, 1).all()
    counts = control.daily_counts(risk, 2)
    assert counts.index.is_unique and (counts <= 14).all()        # 14 machines suivies
    assert control.daily_counts(risk, 3).sum() < counts.sum()


# --- Journal -------------------------------------------------------------------------


def test_choose_machines_most_factors_first():
    day = pd.DataFrame({"workstation_id": list("ABCD"), "n_factors": [1, 3, 3, 0]})
    chosen = choose_machines(day, 2, np.random.default_rng(0))
    assert set(chosen["workstation_id"]) == {"B", "C"}
    assert len(choose_machines(day, 10, np.random.default_rng(0))) == 4


def test_operator_report_by_time_of_day():
    rows = [{"shift": "matin", "employee_id": "E1"}, {"shift": "apres_midi", "employee_id": "E2"}]
    assert _operator_report(rows, 9 * 60, 13 * 60)["employee_id"] == "E1"
    assert _operator_report(rows, 14 * 60, 13 * 60)["employee_id"] == "E2"
    assert _operator_report(rows[:1], 14 * 60, 13 * 60)["employee_id"] == "E1"  # seule équipe
    assert _operator_report(None, 9 * 60, 13 * 60) is None


def test_daily_scrap_rate():
    rate = daily_scrap_rate(_mini_tables())
    assert rate[(pd.Timestamp("2024-01-02"), "M01")] == pytest.approx(7 / 1000)
    assert rate[(pd.Timestamp("2024-01-03"), "M01")] == 0


def test_journal_tables_consistent(tables, cfg):
    checks = tables["control_checks"]
    assert list(checks.columns) == CHECK_COLUMNS
    assert checks["check_id"].is_monotonic_increasing
    assert checks["checked_at"].is_monotonic_increasing
    assert set(checks["controller_id"]) == {cfg["control"]["controller_id"]}
    assert integrity_errors(tables, cfg) == []
    audits = checks["check_type"] == "audit_poste"
    assert checks.loc[~audits, "operator_records"].isna().all()
    assert set(tables["audit_remeasures"]["check_id"]) <= set(checks.loc[audits, "check_id"])
    hours = checks["checked_at"].dt.hour
    assert hours.between(8, 16).all()


def test_journal_scenario_13_effect(tables, cfg):
    def first_piece_nok(journal):
        first = journal["control_checks"].query("check_type == 'premiere_piece'")
        after = first["after_setup"] | first["after_repair"]
        nok = first["nonconforming_qty"] > 0
        return nok[after].mean(), nok[~after].mean()

    with_effect = first_piece_nok(tables)
    without = first_piece_nok(build_control_journal(cfg, tables, np.random.default_rng(1), 1.0))
    assert with_effect[0] > 2 * with_effect[1]          # × 3 dans la configuration
    assert without[0] < 2 * without[1]


def test_journal_same_seed_same_rows(tables, cfg):
    a = build_control_journal(cfg, tables, np.random.default_rng(5), 3.0)
    b = build_control_journal(cfg, tables, np.random.default_rng(5), 3.0)
    for name in a:
        pd.testing.assert_frame_equal(a[name], b[name])


# --- S50 : facteurs des données, poids, machines du jour -------------------------------


def test_data_factors_computed(risk):
    assert set(control.DATA_FACTORS) <= set(risk.columns)
    assert 0.05 < risk["worn_tool"].mean() < 0.5
    by_post = risk.groupby("workstation_id")["recent_scrap"].mean()
    assert by_post.idxmax() == "M12"          # machine ancienne : rebut × 2 (scénario 2)
    # le contrôleur compte les 8 facteurs de son plan, pas ceux des données
    assert (risk["n_factors"] == risk[control.FACTORS].sum(axis=1)).all()


def test_poisson_rate_ratios_recovers_known_effects():
    rng = np.random.default_rng(42)
    n = 20_000
    x = pd.DataFrame({"a": rng.random(n) < 0.3, "b": rng.random(n) < 0.5}).astype(int)
    exposure = pd.Series(rng.integers(500, 1500, n))
    rate = 0.005 * np.exp(np.log(2.0) * x["a"] + 0.0 * x["b"])      # a : × 2 ; b : aucun effet
    found = pd.Series(rng.poisson(exposure * rate))
    fit = control.poisson_rate_ratios(x, found, exposure)
    assert fit.loc["a", "rate_ratio"] == pytest.approx(2.0, rel=0.03)
    assert fit.loc["a", "ci_low"] > 1 and fit.loc["a", "p_value"] < 0.001
    assert fit.loc["b", "ci_low"] < 1 < fit.loc["b", "ci_high"]


def test_factor_effects_weights(risk, tables):
    scrap = control.post_day_scrap(tables)
    eff = control.factor_effects(risk, scrap)
    assert list(eff.index) == control.ALL_FACTORS
    assert (eff.loc[control.SEVERITY_FACTORS, "weight"] == 0).all()     # gravité : pas pesée
    not_proven = eff["ci_low"].fillna(0) <= 1
    assert (eff.loc[not_proven, "weight"] == 0).all()
    assert eff.loc["recent_scrap", "weight"] > 0


def test_risk_score_and_risk_of_the_day():
    day = pd.DataFrame({f: [False] * 3 for f in control.ALL_FACTORS})
    day["workstation_id"] = ["A", "B", "C"]
    day["n_factors"] = [2, 0, 1]
    day.loc[1, "recent_scrap"] = True
    day.loc[2, "worn_tool"] = True
    weights = pd.Series({"recent_scrap": 0.7, "worn_tool": 0.2})
    assert list(control.risk_score(day, weights)) == pytest.approx([0.0, 0.7, 0.2])
    top = control.risk_of_the_day(day, weights, 2)
    assert list(top["workstation_id"]) == ["B", "C"]


def test_compare_rules_on_generated_year(risk, tables):
    scrap = control.post_day_scrap(tables)
    eff = control.factor_effects(risk, scrap, until="2024-07-01")
    result = control.compare_rules(risk, scrap, eff["weight"], since="2024-07-01")
    assert list(result.index) == ["nombre de facteurs", "score pondéré", "au hasard"]
    assert result["captured"].between(0, 1).all()
    # la règle pondérée envoie le contrôleur là où le rebut est plus fréquent
    assert result.loc["score pondéré", "ppm"] > result.loc["au hasard", "ppm"]


# --- S51 : indicateurs --------------------------------------------------------------------


def test_scrap_kpi_monthly(tables, cfg):
    k = control.scrap_kpi_monthly(tables, cfg)
    assert len(k) == 12 and k.index.min() == pd.Timestamp("2024-01-01")
    assert k["eur_3m"].isna().sum() == 2                   # glissant 3 mois
    assert k.loc[k.index[2], "eur_vs_base_pct"] == pytest.approx(0.0)   # mois 3 = la base
    assert (k["ppm"] > 1000).all()
    met = k["eur_vs_base_pct"] <= -20
    assert (k["target_met"] <= met).all()


def test_lot_quality_and_rejected_lots(tables):
    lots = control.lot_quality(tables)
    assert lots.index.is_unique and lots.index.str.startswith("OF-").all()
    assert (lots["qty"] > 0).all() and lots["nc_rate"].between(0, 1).all()
    assert (lots["end"] >= lots["start"]).all()
    monthly = control.rejected_lots_monthly(lots, 0.10)
    assert monthly["lots"].sum() == len(lots)
    strict = control.rejected_lots_monthly(lots, 0.0)
    assert strict["rejected"].sum() == (lots["nc_rate"] > 0).sum()


def test_checks_weekly_counts():
    checks = pd.DataFrame({
        "checked_at": pd.to_datetime(["2024-01-08 09:00", "2024-01-09 13:30",
                                      "2024-01-15 13:30"]).tz_localize("Europe/Paris"),
        "check_type": ["premiere_piece", "audit_poste", "audit_poste"],
        "nonconforming_qty": [2, 0, 0], "quarantined_qty": [150, 0, 0],
        "operator_records": [None, "ecart_remesure", "conformes"],
        "control_plan_status": [None, "ok", "ok"], "instrument_status": [None, "ok", "ok"],
    })
    w = control.checks_weekly(checks)
    first = w.loc[pd.Timestamp("2024-01-08")]
    assert first["checks"] == 2 and first["nok_checks"] == 1 and first["quarantined"] == 150
    assert first["audits"] == 1 and first["audits_gap"] == 1 and first["audits_remeasure_gap"] == 1
    assert w.loc[pd.Timestamp("2024-01-15"), "audits_gap"] == 0


def test_after_intervention_nok_groups():
    checks = pd.DataFrame({
        "check_type": ["premiere_piece"] * 4 + ["recontrole"],
        "after_repair": [True, True, False, False, True],
        "after_setup": [False, True, True, False, False],
        "nonconforming_qty": [1, 0, 1, 0, 5],
    })
    r = control.after_intervention_nok(checks)
    assert r.loc["après réparation", "checks"] == 2 and r.loc["après réparation", "nok"] == 1
    assert r.loc["après réglage (sans réparation)", "rate"] == 1.0
    assert r.loc["ordinaire", "rate"] == 0.0
    assert (r["low"] <= r["rate"]).all() and (r["rate"] <= r["high"]).all()


def test_actions_on_time_counts_only_due_actions():
    actions = pd.DataFrame({
        "due_date": [dt.date(2024, 1, 15), dt.date(2024, 1, 20), dt.date(2024, 2, 10),
                     dt.date(2024, 3, 1)],
        "done_at": [dt.date(2024, 1, 10), dt.date(2024, 1, 25), None, None],
    })
    r = control.actions_on_time(actions, "2024-02-20")
    assert list(r["due"]) == [2, 1]                     # l'action due le 1er mars ne compte pas
    assert r.loc[pd.Timestamp("2024-01-01"), "share"] == 0.5
    assert r.loc[pd.Timestamp("2024-02-01"), "on_time"] == 0
