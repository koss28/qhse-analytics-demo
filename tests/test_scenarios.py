"""Tests des scénarios (1–4, 10) et de la chaîne complète de génération."""

import copy

import numpy as np
import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.generate.interventions import build_operator_interventions
from qhse.generate.maintenance import build_maintenance_events
from qhse.generate.pipeline import generate_all, write_all
from qhse.generate.quality import build_defect_counts, build_measurements
from qhse.generate.scenarios import (
    EXPOSURE_COLUMNS,
    controller_bias,
    corrective_maintenance_exposure,
    fatigue_exposure,
    learning_factor,
    m07_breakdowns,
    m07_drift,
    m12_mtbf_factor,
    m12_scrap_factors,
    month_end_days,
    month_end_factors,
    new_operator_factors,
    no_lockout_exposure,
    supplier_change_factors,
    tool_wear_factors,
    unmeasured_escape_factor,
)
from qhse.generate.shift_reports import build_shift_reports


@pytest.fixture(scope="module")
def cfg():
    return load_plant_config()


@pytest.fixture(scope="module")
def reports(cfg):
    return build_shift_reports(cfg, seed=42)


# --- Scénario 1 : M07 ---------------------------------------------------------


def test_m07_breakdowns(cfg, reports):
    df = m07_breakdowns(cfg, reports, np.random.default_rng(1))
    sc = cfg["scenarios"]["m07_tool_wear"]
    assert len(df) == len(sc["breakdown_dates"])
    assert (df["workstation_id"] == "M07").all()
    assert (df["symptom"] == "casse").all() and (df["parts_replaced"] == sc["part_replaced"]).all()
    planned = pd.to_datetime(pd.Series(sc["breakdown_dates"]))
    start_day = df["start_at"].dt.tz_localize(None).dt.normalize()
    assert (start_day.to_numpy() >= planned.to_numpy()).all()
    duration = (df["end_at"] - df["start_at"]).dt.total_seconds() / 3600
    assert (duration == sc["breakdown_duration_h"]).all()


def test_m07_drift(cfg, reports):
    sc = cfg["scenarios"]["m07_tool_wear"]
    factors, shifts = m07_drift(cfg, reports)
    assert len(shifts) == sc["drift_days"] * len(sc["breakdown_dates"])
    assert shifts["shift_frac"].max() == pytest.approx(sc["d1_shift_max"])
    assert shifts["shift_frac"].min() == pytest.approx(sc["d1_shift_max"] / sc["drift_days"])
    assert (factors["defect_code"] == "DIAM1").all()
    assert factors["factor"].max() == pytest.approx(sc["diam1_factor_max"])
    m07_ids = set(reports.loc[reports["workstation_id"] == "M07", "report_id"])
    assert set(factors["report_id"]) <= m07_ids
    # La dérive se termine le jour de la casse (ou avant)
    for day in sc["breakdown_dates"]:
        assert (pd.to_datetime(shifts["date"]) <= pd.Timestamp(day)).any()


def test_m07_drift_skips_breakdown_after_period(cfg, reports):
    # Période de 1 an (2024) : la casse du 11/06/2025 n'existe pas -> pas de dérive en décembre
    sc = cfg["scenarios"]["m07_tool_wear"]
    in_2024 = reports[reports["date"].astype(str) < "2025-01-01"]
    _, shifts = m07_drift(cfg, in_2024)
    assert len(shifts) == sc["drift_days"] * 2
    assert pd.to_datetime(shifts["date"]).max() <= pd.Timestamp("2024-11-30")
    assert len(m07_breakdowns(cfg, in_2024, np.random.default_rng(1))) == 2


# --- Scénario 2 : M12 ---------------------------------------------------------


def test_m12_scrap_factors(cfg, reports):
    df = m12_scrap_factors(cfg, reports)
    assert len(df) == (reports["workstation_id"] == "M12").sum()
    assert (df["factor"] == cfg["scenarios"]["m12_old_machine"]["scrap_factor"]).all()


# --- Scénario 10 : usure d'outil ----------------------------------------------


def test_m12_mtbf_factor(cfg):
    sc = cfg["scenarios"]["m12_old_machine"]
    assert m12_mtbf_factor(cfg) == {"M12": sc["mtbf_factor"]}
    assert 0 < sc["mtbf_factor"] < 1          # pannes plus fréquentes, pas moins


def test_tool_wear_factors(cfg, reports):
    interventions = build_operator_interventions(cfg, reports, seed=42)
    df = tool_wear_factors(cfg, reports, interventions)
    assert (df["factor"] >= 1).all()
    changed = set(interventions.loc[interventions["kind"] == "changement_outil", "report_id"])
    assert (df.loc[df["report_id"].isin(changed), "factor"] == 1).all()
    assert df["factor"].max() > 2  # outils usés


# --- Scénario 3 : fatigue -----------------------------------------------------


def test_fatigue_exposure_in_last_hours(cfg, reports):
    df = fatigue_exposure(cfg, reports, np.random.default_rng(1))
    assert list(df.columns) == EXPOSURE_COLUMNS
    assert len(df) > 0  # ~9 attendus sur 2 ans : effet faible (voir test suivant pour le taux)
    sc = cfg["scenarios"]["end_of_shift_fatigue"]
    end = df["shift"].map(lambda s: int(cfg["shifts"]["hours"][s]["end"][:2]))
    hour = df["occurred_at"].dt.hour + df["occurred_at"].dt.minute / 60
    assert ((hour >= end - sc["last_hours"]) & (hour <= end)).all()
    assert all(pool == sc["kinds"] for pool in df["kind_pool"])


def test_fatigue_expected_count(cfg, reports):
    # Taux plus fort pour vérifier la formule : (factor - 1) × base × risque × part × 2/8
    strong = copy.deepcopy(cfg)
    strong["scenarios"]["end_of_shift_fatigue"]["factor"] = 101
    df = fatigue_exposure(strong, reports, np.random.default_rng(1))
    ws_type = pd.DataFrame(cfg["workstations"]).set_index("workstation_id")["ws_type"]
    risk = reports["workstation_id"].map(ws_type).map(cfg["safety"]["risk_by_ws_type"])
    weights = cfg["safety"]["kind_weights"]
    share = sum(weights[k] for k in cfg["scenarios"]["end_of_shift_fatigue"]["kinds"])
    expected = (100 * cfg["safety"]["base_rate_per_shift"] * risk * share * 2 / 8).sum()
    assert len(df) == pytest.approx(expected, rel=0.05)


# --- Scénario 4 : maintenance corrective --------------------------------------


def test_corrective_exposure_in_risk_window(cfg, reports):
    maintenance = build_maintenance_events(cfg, reports, seed=42)
    df = corrective_maintenance_exposure(cfg, reports, maintenance, np.random.default_rng(1))
    assert list(df.columns) == EXPOSURE_COLUMNS
    assert len(df) > 10
    after = pd.Timedelta(hours=cfg["scenarios"]["corrective_maintenance_risk"]["after_hours"])
    pannes = maintenance[maintenance["kind"] == "panne"]
    for _, row in df.iterrows():
        p = pannes[pannes["workstation_id"] == row["workstation_id"]]
        inside = (p["start_at"] <= row["occurred_at"]) & (row["occurred_at"] <= p["end_at"] + after)
        assert inside.any()
    assert all(pool == cfg["safety"]["injury_kinds"] for pool in df["kind_pool"])


# --- Scénario 5 : nouvel opérateur --------------------------------------------


def test_learning_factor_example():
    weeks = np.array([0, 2, 4, 8, 12, 40])
    expected = [3, 3, 3, 2, 1.5, 1 + 2 * 0.5**9]
    assert learning_factor(weeks, 3.0, 4, 4) == pytest.approx(expected)


def test_new_operator_factors(cfg, reports):
    df = new_operator_factors(cfg, reports)
    mine = reports[reports["employee_id"] == "E041"]
    assert len(df) == len(mine) > 100
    assert df["factor"].iloc[0] == pytest.approx(3.0)
    assert df["factor"].is_monotonic_decreasing


# --- Scénario 6 : fin de mois -------------------------------------------------


def test_month_end_days_example():
    dates = pd.Series(pd.bdate_range("2024-03-01", "2024-04-30"))
    last = month_end_days(dates, 3)
    assert {d.day for d in last if d.month == 3} == {27, 28, 29}
    assert {d.day for d in last if d.month == 4} == {26, 29, 30}


def test_month_end_factors(cfg, reports):
    df = month_end_factors(cfg, reports)
    n_months = pd.to_datetime(reports["date"]).dt.to_period("M").nunique()
    days = pd.to_datetime(reports.set_index("report_id").loc[df["report_id"], "date"]).unique()
    assert len(days) == 3 * n_months
    assert (df["factor"] == 1.3).all()


# --- Scénario 7 : fournisseur -------------------------------------------------


def test_supplier_change_factors(cfg, reports):
    df = supplier_change_factors(cfg, reports)
    hit = reports.set_index("report_id").loc[df["report_id"]]
    assert set(hit["workstation_id"]) == {"E01", "E02"}
    dates = pd.to_datetime(hit["date"])
    assert dates.min() >= pd.Timestamp("2025-02-03")
    assert dates.max() < pd.Timestamp("2025-03-31")
    assert (df["defect_code"] == "BAV").all()


# --- Scénario 8 : biais du contrôleur -----------------------------------------


def test_controller_bias_shifts_measurements(cfg, reports):
    first_months = reports[pd.to_datetime(reports["date"]) < "2024-03-01"]
    normal = build_measurements(cfg, first_months, seed=1)
    biased = build_measurements(cfg, first_months, seed=1, measurement_bias=controller_bias(cfg))
    who = biased["report_id"].map(first_months.set_index("report_id")["employee_id"])
    diff = biased["d1"] - normal["d1"]
    assert diff[who == "E031"].to_numpy() == pytest.approx(0.003, abs=1e-4)
    assert (diff[who != "E031"] == 0).all()


# --- Scénario 11 : sans consignation ------------------------------------------


def test_no_lockout_exposure(cfg, reports):
    maintenance = build_maintenance_events(cfg, reports, seed=42)
    df = no_lockout_exposure(cfg, maintenance, np.random.default_rng(1))
    assert list(df.columns) == EXPOSURE_COLUMNS
    no_loto = maintenance[~maintenance["lockout_done"]]
    expected = 3 * cfg["safety"]["technician_rate_per_intervention"] * len(no_loto)
    assert 0 < len(df) < 3 * expected
    roles = {e["employee_id"]: e["role"] for e in cfg["employees"]}
    assert (df["person_id"].map(roles) == "maintenance").all()


# --- Scénario 12 : détection tardive ------------------------------------------


def test_unmeasured_escape_factor(cfg, reports):
    escape = unmeasured_escape_factor(cfg)
    assert escape == {"M09": 3.0, "M10": 3.0}
    first_months = reports[pd.to_datetime(reports["date"]) < "2024-04-01"]

    def late_share(df):
        df = df[df["origin_workstation_id"].isin(["M09", "M10"])]
        late = df["detection_stage"].isin(["controle_final", "client"])
        return df.loc[late, "qty"].sum() / df["qty"].sum()

    normal = build_defect_counts(cfg, first_months, seed=1)
    more = build_defect_counts(cfg, first_months, seed=1, escape_factor=escape)
    assert late_share(more) > 2 * late_share(normal)


# --- Chaîne complète ----------------------------------------------------------


@pytest.fixture(scope="module")
def with_sc(one_year_tables):
    return one_year_tables  # tests/conftest.py : 1 an, graine 42, scénarios compris


@pytest.fixture(scope="module")
def without_sc(cfg_one_year):
    return generate_all(cfg_one_year, seed=42, with_scenarios=False)


TABLES = [
    "zones", "workstations", "employees", "parts", "defect_types", "shift_reports",
    "maintenance_events", "operator_interventions", "defect_counts", "measurements",
    "safety_events", "red_list", "control_checks", "audit_remeasures", "hold_decisions",
    "corrective_actions",
]


def test_pipeline_tables(with_sc, without_sc):
    assert list(with_sc) == TABLES and list(without_sc) == TABLES
    assert len(with_sc["shift_reports"]) == len(without_sc["shift_reports"])


def test_pipeline_m07_breakdowns_added(with_sc, without_sc):
    def broche(t):
        m = t["maintenance_events"]
        return ((m["workstation_id"] == "M07") & (m["parts_replaced"] == "broche")).sum()
    assert broche(with_sc) - broche(without_sc) == 2  # 2 casses dans la 1re année


def test_pipeline_m12_fails_more(with_sc, without_sc):
    def m12_share(t):
        pannes = t["maintenance_events"].query("kind == 'panne'")["workstation_id"]
        return (pannes == "M12").mean()
    assert m12_share(with_sc) > 1.5 * m12_share(without_sc)


def test_pipeline_scrap_higher_with_scenarios(with_sc, without_sc):
    def total(t):
        return t["defect_counts"]["qty"].sum()
    assert total(with_sc) > total(without_sc)


def test_pipeline_injuries_linked_to_pannes(with_sc, without_sc):
    def linked_injuries(t):
        s, m = t["safety_events"], t["maintenance_events"]
        kinds = m.set_index("event_id")["kind"]
        injured = s[s["victim_id"].notna()]
        return (injured["linked_maintenance_id"].dropna().astype(int).map(kinds) == "panne").sum()
    assert linked_injuries(with_sc) > linked_injuries(without_sc)


def test_pipeline_reproducible(cfg_one_year, with_sc):
    again = generate_all(cfg_one_year, seed=42)
    for name in TABLES:
        pd.testing.assert_frame_equal(with_sc[name], again[name])


def test_write_all(tmp_path, with_sc):
    paths = write_all(with_sc, tmp_path)
    assert sorted(p.stem for p in paths) == sorted(TABLES)
    assert all(p.stat().st_size > 0 for p in paths)
    # relecture : mêmes lignes, mêmes colonnes, accents intacts (UTF-8)
    zones = pd.read_csv(tmp_path / "zones.csv", encoding="utf-8")
    assert list(zones.columns) == list(with_sc["zones"].columns)
    assert len(zones) == len(with_sc["zones"])
    assert "Décolletage" in set(zones["name"])
    reports = pd.read_csv(tmp_path / "shift_reports.csv")
    assert len(reports) == len(with_sc["shift_reports"])
