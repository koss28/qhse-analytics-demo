"""Tests du générateur de maintenance (maintenance_events) et des arrêts reportés."""

import numpy as np
import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.generate.maintenance import (
    MAINTENANCE_COLUMNS,
    add_maintenance_events,
    apply_maintenance_downtime,
    build_maintenance_events,
    failure_positions,
    preventive_positions,
    workstation_slots,
)
from qhse.generate.shift_reports import build_shift_reports


@pytest.fixture(scope="module")
def cfg():
    return load_plant_config()


@pytest.fixture(scope="module")
def reports(cfg):
    return build_shift_reports(cfg, seed=42)


@pytest.fixture(scope="module")
def events(cfg, reports):
    return build_maintenance_events(cfg, reports, seed=42)


# --- failure_positions --------------------------------------------------------


def test_failure_positions_inside_slots():
    hours = np.full(1000, 8.0)
    positions = failure_positions(hours, shape=1.5, scale_h=100, rng=np.random.default_rng(1))
    assert len(positions) > 0
    assert all(0 <= i < 1000 and 0 <= h < 8 for i, h in positions)
    assert [i for i, _ in positions] == sorted(i for i, _ in positions)


def test_failure_positions_mean_time_between_failures():
    # Moyenne de Weibull = scale × Γ(1 + 1/shape) ; shape = 1 -> exponentielle, moyenne = scale
    hours = np.full(50_000, 8.0)
    positions = failure_positions(hours, shape=1.0, scale_h=100, rng=np.random.default_rng(1))
    assert 400_000 / len(positions) == pytest.approx(100, rel=0.05)


def test_failure_positions_empty():
    assert failure_positions(np.array([]), 1.5, 100, np.random.default_rng(1)) == []


# --- preventive_positions -----------------------------------------------------


def test_preventive_every_four_weeks():
    dates = pd.Series(pd.bdate_range("2024-01-01", "2024-12-31"))
    positions = preventive_positions(dates, every_weeks=4, rng=np.random.default_rng(1))
    assert 12 <= len(positions) <= 14
    gaps = dates.iloc[positions].diff().dt.days.dropna()
    assert gaps.between(20, 36).all()  # 4 semaines ± aléas du planning


def test_preventive_staggered_between_workstations():
    dates = pd.Series(pd.bdate_range("2024-01-01", "2024-06-30"))
    rng = np.random.default_rng(1)
    first_days = {dates.iloc[preventive_positions(dates, 4, rng)[0]] for _ in range(10)}
    assert len(first_days) > 3


# --- build_maintenance_events -------------------------------------------------


def test_columns_and_ids(events):
    assert list(events.columns) == MAINTENANCE_COLUMNS
    assert events["event_id"].tolist() == list(range(1, len(events) + 1))
    assert events["start_at"].is_monotonic_increasing


def test_enums(events):
    assert set(events["kind"]) == {"panne", "preventif", "amelioration"}
    assert set(events["status"]) <= {"signale", "en_cours", "termine"}
    pannes = events[events["kind"] == "panne"]
    assert set(pannes["symptom"]) <= {"bruit", "fuite", "casse", "electrique", "precision", "autre"}
    assert (events.loc[events["kind"] != "panne", "symptom"] == "").all()
    assert set(events["actions"]) <= {
        "remplacement_piece", "reglage", "graissage", "nettoyage", "autre"
    }


def test_only_workstations_with_failure_parameters(cfg, events):
    ws_type = pd.DataFrame(cfg["workstations"]).set_index("workstation_id")["ws_type"]
    assert set(events["workstation_id"].map(ws_type)) <= set(cfg["maintenance"]["failure_weibull"])
    assert not events["workstation_id"].isin(["C01", "C02"]).any()


def test_times_consistent(events):
    done = events[events["status"] == "termine"]
    assert (done["end_at"] > done["start_at"]).all()
    assert str(events["start_at"].dt.tz) == "Europe/Paris"


def test_people(cfg, events, reports):
    roles = {e["employee_id"]: e["role"] for e in cfg["employees"]}
    assert (events["technician_id"].map(roles) == "maintenance").all()
    pannes = events[events["kind"] == "panne"]
    assert (pannes["reported_by"] == pannes["operator_id"]).all()
    assert events.loc[events["kind"] != "panne", "reported_by"].isna().all()
    # L'opérateur était bien sur ce poste ce jour-là
    worked = set(zip(reports["employee_id"], reports["workstation_id"], reports["date"]))
    day = events["start_at"].dt.date
    ok = [(o, w, d) in worked or (o, w, d - pd.Timedelta(days=1)) in worked
          for o, w, d in zip(events["operator_id"], events["workstation_id"], day)]
    assert np.mean(ok) > 0.99  # une panne de fin d'équipe peut être prise en charge le lendemain


def test_parts_and_first_piece_rules(cfg, events):
    replaced = events["actions"] == "remplacement_piece"
    assert (events.loc[replaced, "parts_replaced"] != "").all()
    assert (events.loc[~replaced, "parts_replaced"] == "").all()
    rule = events["actions"].isin(cfg["maintenance"]["first_piece_check_actions"])
    rule |= events["symptom"] == "precision"
    assert (events["first_piece_check_required"] == rule).all()


def test_volumes(events):
    counts = events["kind"].value_counts()
    assert 500 < counts["panne"] < 1000
    assert 300 < counts["preventif"] < 600
    assert 0.75 < events.loc[events["kind"] == "panne", "lockout_done"].mean() < 0.95


def test_reproducible(cfg, reports, events):
    pd.testing.assert_frame_equal(events, build_maintenance_events(cfg, reports, seed=42))


# --- apply_maintenance_downtime -----------------------------------------------


def test_downtime_added_and_qty_reduced(cfg, reports, events):
    out = apply_maintenance_downtime(cfg, reports, events)
    assert list(out.columns) == list(reports.columns)
    assert (out["downtime_min"] >= reports["downtime_min"]).all()
    assert (out["qty_produced"] <= reports["qty_produced"]).all()
    assert (out["downtime_min"] <= cfg["production"]["net_hours_per_shift"] * 60).all()
    assert out["downtime_min"].sum() > reports["downtime_min"].sum()


def test_downtime_single_event(cfg, reports):
    # Un arrêt de 2 h en plein milieu d'une équipe de M07 -> +120 min sur ce seul rapport
    slots = workstation_slots(cfg, reports)
    slot = slots[slots["workstation_id"] == "M07"].iloc[10]
    start = slot["slot_start"] + pd.Timedelta(hours=2)
    event = pd.DataFrame({
        "workstation_id": ["M07"], "start_at": [start], "end_at": [start + pd.Timedelta(hours=2)],
        "machine_stopped": [True],
    })
    out = apply_maintenance_downtime(cfg, reports, event)
    diff = out["downtime_min"] - reports["downtime_min"]
    changed = out.loc[diff != 0, "report_id"].tolist()
    assert changed == [slot["report_id"]]
    assert diff[diff != 0].iloc[0] == min(120, 420 - reports.set_index("report_id").loc[
        slot["report_id"], "downtime_min"])


def test_no_stop_no_change(cfg, reports, events):
    out = apply_maintenance_downtime(cfg, reports, events.assign(machine_stopped=False))
    pd.testing.assert_frame_equal(out, reports)


def test_add_maintenance_events_renumbers_in_time_order(events):
    extra = events.head(1).drop(columns="event_id").copy()
    extra["start_at"] = events["start_at"].min() - pd.Timedelta(days=1)
    extra["end_at"] = extra["start_at"] + pd.Timedelta(hours=2)
    out = add_maintenance_events(events, extra)
    assert list(out.columns) == MAINTENANCE_COLUMNS
    assert len(out) == len(events) + 1
    assert out["event_id"].tolist() == list(range(1, len(out) + 1))
    assert out.loc[0, "start_at"] == extra["start_at"].iloc[0]   # la plus ancienne en n° 1
