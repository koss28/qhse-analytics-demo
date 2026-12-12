"""Tests du générateur qualité (defect_counts, measurements)."""

import copy

import numpy as np
import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.generate.quality import (
    DEFECT_COUNT_COLUMNS,
    MEASUREMENT_COLUMNS,
    PLAN_COLUMNS,
    _with_workstation_info,
    build_defect_counts,
    build_measurements,
    client_returns,
    controller_defects,
    controller_measurement_plan,
    defect_rates,
    expected_defects,
    measure,
    operator_defects,
    operator_measurement_plan,
    process_params,
)
from qhse.generate.shift_reports import build_shift_reports

DETECTION_STAGES = {"au_poste", "ebavurage", "controle_final", "client"}


@pytest.fixture(scope="module")
def cfg():
    return load_plant_config()


@pytest.fixture(scope="module")
def reports(cfg):
    """Rapports des 3 premiers mois (suffisant et rapide)."""
    df = build_shift_reports(cfg, seed=42)
    return df[pd.to_datetime(df["date"]) < "2024-04-01"].reset_index(drop=True)


@pytest.fixture(scope="module")
def defects(cfg, reports):
    return build_defect_counts(cfg, reports, seed=42)


@pytest.fixture(scope="module")
def measures(cfg, reports):
    return build_measurements(cfg, reports, seed=42)


def cfg_with_quality(cfg, **quality):
    """Copie de la configuration avec des paramètres qualité modifiés."""
    new = copy.deepcopy(cfg)
    new["quality"].update(quality)
    return new


# --- Configuration ------------------------------------------------------------


def test_config_defect_codes_exist(cfg):
    codes = {d["code"] for d in cfg["defect_types"]}
    for mix in cfg["quality"]["defect_mix"].values():
        assert set(mix) <= codes
        assert sum(mix.values()) == pytest.approx(1.0)


def test_config_every_production_type_has_parameters(cfg):
    q = cfg["quality"]
    types = {w["ws_type"] for w in cfg["workstations"]} - {"controle"}
    assert types <= set(q["scrap_rate"]) and types <= set(q["defect_mix"])
    assert set(q["detection_stage_by_ws_type"].values()) <= DETECTION_STAGES


def test_config_capability_targets_in_range(cfg):
    ws_ids = {w["workstation_id"] for w in cfg["workstations"]}
    for ws_id, c in cfg["quality"]["capability"].items():
        assert ws_id in ws_ids
        assert 1.0 <= c["cp"] * (1 - abs(c["k"])) <= 1.8  # Cpk visé : 1,0 à 1,8


# --- process_params -----------------------------------------------------------


def test_process_params_centered():
    mu, sigma = process_params(4.0, -0.010, 0.010, cp=1.0, k=0.0)
    assert mu == pytest.approx(4.0)
    assert sigma == pytest.approx(0.020 / 6)


def test_process_params_asymmetric_tolerance():
    # BA-7040 : 4,000 +0,012 / 0 -> centre de tolérance 4,006
    mu, _ = process_params(4.0, 0.0, 0.012, cp=1.33, k=0.0)
    assert mu == pytest.approx(4.006)


def test_process_params_gives_requested_cpk():
    nominal, low, high, cp, k = 2.5, -0.006, 0.006, 1.5, -0.2
    mu, sigma = process_params(nominal, low, high, cp, k)
    cpk = min(nominal + high - mu, mu - (nominal + low)) / (3 * sigma)
    assert cpk == pytest.approx(cp * (1 - abs(k)))


def test_process_params_vectorized():
    mu, sigma = process_params(np.array([4.0, 2.0]), -0.01, 0.01, np.array([1.0, 2.0]), 0.0)
    assert sigma[0] == pytest.approx(2 * sigma[1])


# --- defect_rates -------------------------------------------------------------


@pytest.fixture(scope="module")
def production(cfg, reports):
    df = _with_workstation_info(reports, cfg)
    return df[df["ws_type"] != "controle"]


def test_defect_rates_base(cfg, production):
    rates = defect_rates(production, cfg["quality"])
    expected = production["ws_type"].map(cfg["quality"]["scrap_rate"])
    assert np.allclose(rates.sum(axis=1), expected)
    machine = production["ws_type"] == "machine"
    assert (rates.loc[machine, "OXY"] == 0).all()  # pas d'oxydation au tournage


def test_defect_rates_factors(cfg, production):
    first, second = production["report_id"].iloc[:2]
    factors = pd.DataFrame({
        "report_id": [first, first, second],
        "defect_code": ["*", "DIAM1", "*"],
        "factor": [2.0, 3.0, 0.0],
    })
    base = defect_rates(production, cfg["quality"])
    rates = defect_rates(production, cfg["quality"], factors)
    i, j = production.index[:2]
    assert rates.loc[i, "DIAM1"] == pytest.approx(base.loc[i, "DIAM1"] * 6)
    assert rates.loc[i, "LONG"] == pytest.approx(base.loc[i, "LONG"] * 2)
    assert rates.loc[j].sum() == 0
    pd.testing.assert_frame_equal(rates.iloc[2:], base.iloc[2:])


# --- defect_counts ------------------------------------------------------------


def test_defects_columns_and_values(cfg, defects, reports):
    assert list(defects.columns) == DEFECT_COUNT_COLUMNS
    assert (defects["qty"] > 0).all()
    assert set(defects["detection_stage"]) <= DETECTION_STAGES
    assert set(defects["report_id"]) <= set(reports["report_id"])
    assert set(defects["defect_code"]) <= {d["code"] for d in cfg["defect_types"]}


def test_defects_no_duplicate_counters(defects):
    key = ["report_id", "defect_code", "origin_workstation_id", "detection_stage"]
    assert not defects.duplicated(key).any()


def test_operator_defects_origin_is_own_workstation(defects, reports):
    df = defects.merge(reports[["report_id", "workstation_id"]], on="report_id")
    own = df[df["detection_stage"].isin(["au_poste", "ebavurage"])]
    assert (own["origin_workstation_id"] == own["workstation_id"]).all()


def test_controller_defects_come_from_controlled_zones(cfg, defects, reports):
    ws = pd.DataFrame(cfg["workstations"]).set_index("workstation_id")
    df = defects.merge(reports[["report_id", "workstation_id"]], on="report_id")
    ctrl = df[df["detection_stage"] == "controle_final"]
    assert len(ctrl) > 0
    assert set(ctrl["workstation_id"]) <= set(cfg["quality"]["controlled_zones"])
    for ctrl_ws, zones in cfg["quality"]["controlled_zones"].items():
        origins = ctrl.loc[ctrl["workstation_id"] == ctrl_ws, "origin_workstation_id"]
        assert set(origins.map(ws["zone_id"])) <= set(zones)
        assert not (origins.map(ws["ws_type"]) == "controle").any()


def test_client_returns_entered_by_final_control(defects, reports):
    df = defects.merge(reports[["report_id", "workstation_id"]], on="report_id")
    client = df[df["detection_stage"] == "client"]
    assert (client["workstation_id"] == "C02").all()


def test_client_returns_probability_one(cfg, reports):
    # Chaque rapport C02 (sauf tout début de période, sans production antérieure) -> un retour
    df = build_defect_counts(cfg_with_quality(cfg, client_return_prob=1.0), reports, seed=1)
    client = df[df["detection_stage"] == "client"]
    n_c02 = (reports["workstation_id"] == "C02").sum()
    assert n_c02 - 5 <= len(client) <= n_c02
    assert (client["qty"] >= 1).all()


def test_zero_scrap_gives_no_operator_defects(cfg, reports):
    rates = {t: 0.0 for t in cfg["quality"]["scrap_rate"]}
    df = build_defect_counts(cfg_with_quality(cfg, scrap_rate=rates), reports, seed=1)
    assert df.empty  # plus de rebut -> plus de défaut échappé ni de retour client


def test_operator_scrap_rate_close_to_config(cfg, defects, reports):
    ws_type = pd.DataFrame(cfg["workstations"]).set_index("workstation_id")["ws_type"]
    found = defects[defects["detection_stage"].isin(["au_poste", "ebavurage"])]
    per_report = found.groupby("report_id")["qty"].sum()
    machines = reports[reports["workstation_id"].map(ws_type) == "machine"]
    found_on_machines = per_report.reindex(machines["report_id"]).fillna(0).sum()
    rate = found_on_machines / machines["qty_produced"].sum()
    assert rate == pytest.approx(cfg["quality"]["scrap_rate"]["machine"], rel=0.05)


def test_defects_reproducible(cfg, reports, defects):
    again = build_defect_counts(cfg, reports, seed=42)
    pd.testing.assert_frame_equal(defects, again)
    other = build_defect_counts(cfg, reports, seed=7)
    assert not defects.equals(other)


# --- measurements -------------------------------------------------------------


def test_measurements_columns_and_count(cfg, measures, reports):
    q = cfg["quality"]
    assert list(measures.columns) == MEASUREMENT_COLUMNS
    n_own = reports["workstation_id"].isin(q["capability"]).sum() * q["measurements_per_shift"]
    n_ctrl = sum(
        (reports["workstation_id"] == ws).sum() * n
        for ws, n in q["controller_measurements"].items()
    )
    assert len(measures) == n_own + n_ctrl  # chaque équipe 2x8 a des postes équipés
    assert str(measures["measured_at"].dt.tz) == "Europe/Paris"


def test_measurements_only_on_equipped_workstations(cfg, measures, reports):
    df = measures.merge(reports[["report_id", "workstation_id"]], on="report_id")
    allowed = set(cfg["quality"]["capability"]) | set(cfg["quality"]["controller_measurements"])
    assert set(df["workstation_id"]) <= allowed
    assert set(df["origin_workstation_id"]) <= set(cfg["quality"]["capability"])
    assert {"M09", "M10"}.isdisjoint(df["origin_workstation_id"])


def test_operator_measures_own_workstation(cfg, measures, reports):
    df = measures.merge(reports[["report_id", "workstation_id"]], on="report_id")
    own = df[df["workstation_id"].isin(cfg["quality"]["capability"])]
    assert (own["origin_workstation_id"] == own["workstation_id"]).all()


def test_controller_samples_same_day_and_shift(cfg, measures, reports):
    df = measures.merge(reports[["report_id", "workstation_id", "date", "shift"]], on="report_id")
    ctrl = df[df["workstation_id"] == "C01"]
    assert len(ctrl) > 0
    assert ctrl["origin_workstation_id"].nunique() > 5  # prélèvements sur plusieurs machines
    worked = set(zip(reports["date"], reports["shift"], reports["workstation_id"]))
    sampled = zip(ctrl["date"], ctrl["shift"], ctrl["origin_workstation_id"])
    assert all(key in worked for key in sampled)


def test_measurements_within_shift_hours(cfg, measures, reports):
    df = measures.merge(reports[["report_id", "shift"]], on="report_id")
    hours = cfg["shifts"]["hours"]
    hhmm = df["measured_at"].dt.strftime("%H:%M")
    start = df["shift"].map(lambda s: hours[s]["start"])
    end = df["shift"].map(lambda s: hours[s]["end"])
    assert ((hhmm >= start) & (hhmm <= end)).all()


def test_measurements_resolution(cfg, measures):
    decimals = cfg["quality"]["measurement_decimals"]
    assert np.allclose(measures["d1"], measures["d1"].round(decimals))


def test_measurements_capability_close_to_target(cfg, measures, reports):
    # Cpk réel sur Ø1, par poste et par pièce, proche de la cible cp × (1 - |k|)
    parts = pd.DataFrame(cfg["parts"]).set_index("part_ref")
    own = measures[measures["origin_workstation_id"].isin(cfg["quality"]["capability"])]
    df = own.merge(reports[["report_id", "workstation_id", "part_ref"]], on="report_id")
    df = df[df["workstation_id"] == df["origin_workstation_id"]]  # autocontrôle : pièce connue
    for (ws_id, part), g in df.groupby(["workstation_id", "part_ref"]):
        if len(g) < 500:
            continue
        p = parts.loc[part]
        lsl, usl = p.d1_nominal + p.d1_tol_low, p.d1_nominal + p.d1_tol_high
        mu, sigma = g["d1"].mean(), g["d1"].std()
        cpk = min(usl - mu, mu - lsl) / (3 * sigma)
        c = cfg["quality"]["capability"][ws_id]
        assert cpk == pytest.approx(c["cp"] * (1 - abs(c["k"])), rel=0.10), (ws_id, part)


def test_measurements_reproducible(cfg, reports, measures):
    pd.testing.assert_frame_equal(measures, build_measurements(cfg, reports, seed=42))


# --- Fonctions élémentaires, une par une -------------------------------------------------------


@pytest.fixture(scope="module")
def enriched(cfg, reports):
    """Rapports avec ws_type / zone_id, et taux de défaut des rapports de production."""
    all_reports = _with_workstation_info(reports, cfg)
    production = all_reports[all_reports["ws_type"] != "controle"]
    return all_reports, production, defect_rates(production, cfg["quality"])


def test_operator_defects_only_positive_counts_on_own_post(cfg, enriched):
    _, production, rates = enriched
    df = operator_defects(production, rates, cfg["quality"], np.random.default_rng(42))
    assert list(df.columns) == DEFECT_COUNT_COLUMNS
    assert (df["qty"] > 0).all()
    ws = production.set_index("report_id")["workstation_id"]
    assert (df["origin_workstation_id"] == df["report_id"].map(ws)).all()
    assert set(df["detection_stage"]) <= {"au_poste", "ebavurage"}


def test_expected_defects_weight_is_qty_times_rate(enriched):
    _, production, rates = enriched
    df = expected_defects(production, rates)
    assert (df["weight"] > 0).all()
    assert df["weight"].sum() == pytest.approx(rates.mul(production["qty_produced"], axis=0)
                                               .to_numpy().sum())


def test_expected_defects_escape_factor_multiplies_one_post(enriched):
    _, production, rates = enriched
    base = expected_defects(production, rates).groupby("workstation_id")["weight"].sum()
    boosted = expected_defects(production, rates, {"M09": 3.0})
    boosted = boosted.groupby("workstation_id")["weight"].sum()
    assert boosted["M09"] == pytest.approx(3 * base["M09"])
    assert boosted["M01"] == pytest.approx(base["M01"])


def test_controller_defects_stage_and_reporter(cfg, enriched):
    all_reports, production, rates = enriched
    expected = expected_defects(production, rates)
    df = controller_defects(all_reports, expected, cfg["quality"], np.random.default_rng(42))
    assert list(df.columns) == DEFECT_COUNT_COLUMNS
    assert set(df["detection_stage"]) == {"controle_final"}
    reporter = all_reports.set_index("report_id")["workstation_id"]
    assert set(df["report_id"].map(reporter)) <= set(cfg["quality"]["controlled_zones"])


def test_client_returns_one_origin_per_return(cfg, enriched):
    all_reports, production, rates = enriched
    expected = expected_defects(production, rates)
    quality = {**cfg["quality"], "client_return_prob": 1.0}
    df = client_returns(all_reports, expected, quality, np.random.default_rng(42))
    assert set(df["detection_stage"]) == {"client"}
    assert (df["qty"] >= 1).all()
    assert not df["report_id"].duplicated().any()   # un retour = un lot, un poste, un code


def test_operator_measurement_plan_n_per_equipped_report(cfg, reports):
    q = cfg["quality"]
    plan = operator_measurement_plan(reports, q)
    assert list(plan.columns) == PLAN_COLUMNS
    equipped = reports["workstation_id"].isin(list(q["capability"])).sum()
    assert len(plan) == equipped * q["measurements_per_shift"]
    assert plan.groupby("report_id").size().eq(q["measurements_per_shift"]).all()


def test_controller_measurement_plan_same_day_and_shift(cfg, reports):
    q = cfg["quality"]
    plan = controller_measurement_plan(reports, q, np.random.default_rng(42))
    assert set(plan["origin_workstation_id"]) <= set(q["capability"])
    worked = set(zip(reports["workstation_id"], reports["date"], reports["shift"]))
    assert all(k in worked for k in zip(plan["origin_workstation_id"], plan["date"],
                                        plan["shift"]))


def test_measure_bias_moves_the_reading_not_the_piece(cfg, reports):
    plan = operator_measurement_plan(reports.head(20), cfg["quality"])
    plain = measure(plan, cfg, np.random.default_rng(1))
    biased = measure(plan, cfg, np.random.default_rng(1), bias_mm=np.full(len(plan), 0.003))
    assert list(plain.columns) == MEASUREMENT_COLUMNS
    assert (biased["d1"] - plain["d1"]).round(4).eq(0.003).all()
    assert (biased["measured_at"] == plain["measured_at"]).all()
