"""Tests des scénarios (1–4, 10) et de la chaîne complète de génération."""

import copy

import numpy as np
import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.generate.interventions import build_operator_interventions
from qhse.generate.maintenance import build_maintenance_events
from qhse.generate.pipeline import generate_all, write_all
from qhse.generate.scenarios import (
    EXPOSURE_COLUMNS,
    corrective_maintenance_exposure,
    fatigue_exposure,
    m07_breakdowns,
    m07_drift,
    m12_scrap_factors,
    shifts_since_tool_change,
    tool_wear_factors,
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


# --- Scénario 2 : M12 ---------------------------------------------------------


def test_m12_scrap_factors(cfg, reports):
    df = m12_scrap_factors(cfg, reports)
    assert len(df) == (reports["workstation_id"] == "M12").sum()
    assert (df["factor"] == cfg["scenarios"]["m12_old_machine"]["scrap_factor"]).all()


# --- Scénario 10 : usure d'outil ----------------------------------------------


def test_shifts_since_tool_change_example():
    reports = pd.DataFrame({"report_id": [1, 2, 3, 4, 5], "workstation_id": "M01"})
    interventions = pd.DataFrame({"report_id": [3], "kind": ["changement_outil"]})
    since = shifts_since_tool_change(reports, interventions, ["M01"])
    assert since.tolist() == [0, 1, 0, 1, 2]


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
    share = weights["soins"] + weights["accident_sans_arret"]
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


# --- Chaîne complète ----------------------------------------------------------


@pytest.fixture(scope="module")
def cfg_one_year(cfg):
    short = copy.deepcopy(cfg)
    short["period"]["years"] = 1
    return short


@pytest.fixture(scope="module")
def with_sc(cfg_one_year):
    return generate_all(cfg_one_year, seed=42)


@pytest.fixture(scope="module")
def without_sc(cfg_one_year):
    return generate_all(cfg_one_year, seed=42, with_scenarios=False)


TABLES = [
    "zones", "workstations", "employees", "parts", "defect_types", "shift_reports",
    "maintenance_events", "operator_interventions", "defect_counts", "measurements",
    "safety_events",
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
