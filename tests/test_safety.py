"""Tests du générateur santé-sécurité (safety_events)."""

import copy
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.generate.maintenance import build_maintenance_events
from qhse.generate.safety import (
    SAFETY_COLUMNS,
    build_safety_events,
    describe_incidents,
    link_maintenance,
    operator_exposure_events,
    technician_exposure_events,
)
from qhse.generate.shift_reports import build_shift_reports

TZ = "Europe/Paris"
SRC = Path(__file__).resolve().parents[1] / "src"


@pytest.fixture(scope="module")
def cfg():
    return load_plant_config()


@pytest.fixture(scope="module")
def reports(cfg):
    return build_shift_reports(cfg, seed=42)


@pytest.fixture(scope="module")
def maintenance(cfg, reports):
    return build_maintenance_events(cfg, reports, seed=42)


@pytest.fixture(scope="module")
def events(cfg, reports, maintenance):
    return build_safety_events(cfg, reports, maintenance, seed=42)


def cfg_with_safety(cfg, **safety):
    new = copy.deepcopy(cfg)
    new["safety"].update(safety)
    return new


# --- link_maintenance ---------------------------------------------------------


def make_maintenance(rows):
    df = pd.DataFrame(rows, columns=["event_id", "workstation_id", "start_at", "end_at"])
    for col in ("start_at", "end_at"):
        df[col] = pd.to_datetime(df[col]).dt.tz_localize(TZ)
    return df


def test_link_maintenance_window():
    m = make_maintenance([
        (1, "M07", "2024-03-04 10:00", "2024-03-04 11:30"),
        (2, "M01", "2024-03-04 10:00", "2024-03-04 11:30"),
    ])
    incidents = pd.DataFrame({
        "workstation_id": ["M07", "M07", "M07", "M02"],
        "occurred_at": pd.to_datetime([
            "2024-03-05 09:00",   # 21 h 30 après la fin -> lié
            "2024-03-03 09:00",   # 25 h avant le début -> non lié
            "2024-03-04 10:30",   # pendant l'intervention -> lié
            "2024-03-04 10:30",   # autre poste sans intervention
        ]).tz_localize(TZ),
    })
    linked = link_maintenance(incidents, m, window_hours=24)
    assert linked.tolist() == [1, pd.NA, 1, pd.NA]


def test_link_maintenance_closest_start():
    m = make_maintenance([
        (1, "M07", "2024-03-04 06:00", "2024-03-04 07:00"),
        (2, "M07", "2024-03-04 14:00", "2024-03-04 15:00"),
    ])
    incidents = pd.DataFrame({
        "workstation_id": ["M07"],
        "occurred_at": pd.to_datetime(["2024-03-04 13:00"]).tz_localize(TZ),
    })
    assert link_maintenance(incidents, m, 24).tolist() == [2]


# --- describe_incidents -------------------------------------------------------


@pytest.fixture(scope="module")
def described(cfg):
    n = 5000
    exposure = pd.DataFrame({
        "occurred_at": pd.Timestamp("2024-01-02 06:00", tz=TZ),
        "shift": "matin", "workstation_id": "M01", "person_id": "E008",
    }, index=range(n))
    return describe_incidents(cfg, exposure, np.random.default_rng(1))


def test_kind_weights(cfg, described):
    shares = described["kind"].value_counts(normalize=True)
    for kind, weight in cfg["safety"]["kind_weights"].items():
        assert shares[kind] == pytest.approx(weight, abs=0.02)


def test_injury_fields_only_for_injuries(cfg, described):
    injured = described["kind"].isin(cfg["safety"]["injury_kinds"])
    assert described.loc[injured, ["victim_id", "body_part", "injury_nature"]].notna().all().all()
    assert described.loc[~injured, ["victim_id", "body_part", "injury_nature"]].isna().all().all()
    eye = described["body_part"] == "oeil"
    assert (described.loc[eye, "injury_nature"] == "corps_etranger").all()


def test_reported_by_rules(described):
    self_reported = described["kind"] == "situation_dangereuse"
    assert (described.loc[self_reported, "reported_by"] == "E008").all()
    assert (described.loc[~self_reported, "reported_by"] == "E007").all()  # service HSE


def test_severity_and_days_lost(described):
    assert described["severity"].between(1, 4).all()
    arret = described["kind"] == "accident_arret"
    assert (described.loc[arret, "days_lost"] >= 1).all()
    assert (described.loc[arret, "severity"] >= 3).all()
    assert (described.loc[described["kind"].isin(["soins", "accident_sans_arret"]),
                          "days_lost"] == 0).all()
    no_injury = described["kind"].isin(["situation_dangereuse", "presqu_accident"])
    assert described.loc[no_injury, "days_lost"].isna().all()


# --- build_safety_events ------------------------------------------------------


def test_columns_and_ids(events):
    assert list(events.columns) == SAFETY_COLUMNS
    assert events["event_id"].tolist() == list(range(1, len(events) + 1))
    assert events["occurred_at"].is_monotonic_increasing
    assert str(events["occurred_at"].dt.tz) == TZ


def test_volume(events):
    assert 100 <= len(events) <= 200  # ~150 sur 2 ans


def test_people_and_workstations(cfg, events):
    roles = {e["employee_id"]: e["role"] for e in cfg["employees"]}
    victims = events["victim_id"].dropna().map(roles)
    assert set(victims) <= {"operateur", "controleur", "maintenance"}
    assert set(events["workstation_id"]) <= {w["workstation_id"] for w in cfg["workstations"]}
    assert set(events["shift"]) <= set(cfg["shifts"]["active"])


def test_linked_maintenance_exists_on_same_workstation(events, maintenance):
    linked = events.dropna(subset=["linked_maintenance_id"])
    assert len(linked) > 0
    m = maintenance.set_index("event_id")
    assert (m.loc[linked["linked_maintenance_id"].astype(int), "workstation_id"].to_numpy()
            == linked["workstation_id"].to_numpy()).all()


def test_technician_events_during_maintenance(cfg, reports, maintenance):
    # Uniquement l'exposition des techniciens : chaque événement est lié à une intervention
    only_tech = cfg_with_safety(cfg, base_rate_per_shift=0.0, technician_rate_per_intervention=0.5)
    df = build_safety_events(only_tech, reports, maintenance, seed=1)
    assert len(df) > 400
    assert df["linked_maintenance_id"].notna().all()
    roles = {e["employee_id"]: e["role"] for e in cfg["employees"]}
    assert (df["victim_id"].dropna().map(roles) == "maintenance").all()


def test_no_exposure_no_event(cfg, reports, maintenance):
    none = cfg_with_safety(cfg, base_rate_per_shift=0.0, technician_rate_per_intervention=0.0)
    assert build_safety_events(none, reports, maintenance, seed=1).empty


def test_reproducible(cfg, reports, maintenance, events):
    pd.testing.assert_frame_equal(events, build_safety_events(cfg, reports, maintenance, 42))


def test_kind_pools_reproducible_across_python_runs():
    # Le même tirage doit sortir à chaque lancement de Python, quel que soit PYTHONHASHSEED
    # (bug corrigé en S11 : l'ordre d'un set de textes changeait d'un lancement à l'autre).
    script = textwrap.dedent("""
        import numpy as np, pandas as pd
        from qhse.config import load_plant_config
        from qhse.generate.safety import describe_incidents
        cfg = load_plant_config()
        pools = [["soins", "presqu_accident"], ["accident_arret", "soins"], None] * 20
        exposure = pd.DataFrame({
            "occurred_at": pd.Timestamp("2024-01-02 06:00", tz="Europe/Paris"),
            "shift": "matin", "workstation_id": "M01", "person_id": "E008",
            "kind_pool": pools,
        })
        print(",".join(describe_incidents(cfg, exposure, np.random.default_rng(1))["kind"]))
    """)
    outputs = set()
    for hash_seed in ["0", "1", "2", "3", "4"]:
        env = {**os.environ, "PYTHONHASHSEED": hash_seed, "PYTHONPATH": str(SRC)}
        run = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True,
                             text=True, check=True)
        outputs.add(run.stdout)
    assert len(outputs) == 1


# --- Expositions, une fonction à la fois -------------------------------------------------------


def test_operator_exposure_events_inside_the_reporter_shift(cfg, reports):
    df = operator_exposure_events(cfg, reports, np.random.default_rng(42))
    assert set(df["source"]) == {"poste"}
    assert len(df) > 0
    worked = set(zip(reports["employee_id"], reports["workstation_id"], reports["shift"]))
    assert all(k in worked for k in zip(df["person_id"], df["workstation_id"], df["shift"]))


def test_operator_exposure_events_zero_rate_gives_nothing(cfg, reports):
    quiet = cfg_with_safety(cfg, base_rate_per_shift=0.0)
    assert operator_exposure_events(quiet, reports, np.random.default_rng(42)).empty


def test_technician_exposure_events_during_the_intervention(cfg, maintenance):
    always = cfg_with_safety(cfg, technician_rate_per_intervention=1.0)
    df = technician_exposure_events(always, maintenance, np.random.default_rng(42))
    done = maintenance[maintenance["status"] == "termine"]
    assert len(df) == len(done)                     # probabilité 1 : une par intervention
    assert set(df["source"]) == {"maintenance"}
    assert (df["occurred_at"].to_numpy() >= done["start_at"].dt.floor("min").to_numpy()).all()
    assert (df["occurred_at"].to_numpy() <= done["end_at"].to_numpy()).all()
