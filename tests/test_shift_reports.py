"""Tests du générateur de rapports « Fin de poste » (shift_reports)."""

import copy
import datetime as dt

import numpy as np
import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.generate.calendar import working_days
from qhse.generate.shift_reports import (
    SHIFT_REPORT_COLUMNS,
    build_shift_reports,
    order_refs,
    part_sequence,
    simulate_output,
    staffing,
)

PARTS = ["AX-1042", "GO-2010", "DO-3030"]


@pytest.fixture(scope="module")
def cfg():
    return load_plant_config()


def cfg_with(cfg, **production):
    """Copie de la configuration avec des paramètres de production modifiés."""
    new = copy.deepcopy(cfg)
    new["production"].update(production)
    return new


@pytest.fixture(scope="module")
def days():
    return working_days("2024-01-01", 2)


# --- staffing -----------------------------------------------------------------


def test_staffing_columns(cfg, days):
    df = staffing(cfg, days[:5], np.random.default_rng(42))
    assert list(df.columns) == ["date", "shift", "employee_id", "workstation_id"]
    assert isinstance(df["date"].iloc[0], dt.date)


def test_staffing_no_absence_38_per_day(cfg, days):
    df = staffing(cfg_with(cfg, absence_rate=0.0), days, np.random.default_rng(42))
    per_day = df.groupby("date").size()
    assert len(per_day) == len(days)
    assert (per_day == 38).all()


def test_staffing_everyone_absent(cfg, days):
    df = staffing(cfg_with(cfg, absence_rate=1.0), days[:10], np.random.default_rng(42))
    assert len(df) == 0


def test_staffing_one_person_per_post_and_shift(cfg, days):
    # Plusieurs personnes sur un même poste et une même équipe : seulement si le
    # poste a plusieurs titulaires dans plant.yaml (ex. C02 : E006 et E040).
    titulars = pd.DataFrame(cfg["employees"]).dropna(subset=["default_workstation_id"])
    n_titulars = titulars.groupby(["team", "default_workstation_id"]).size()
    shared = {ws for (_, ws), n in n_titulars.items() if n > 1}

    df = staffing(cfg, days, np.random.default_rng(42))
    dup = df[df.duplicated(["date", "shift", "workstation_id"], keep=False)]
    assert set(dup["workstation_id"]) <= shared
    assert not df.duplicated(["date", "employee_id", "workstation_id"]).any()


def test_staffing_shift_is_team(cfg, days):
    df = staffing(cfg, days, np.random.default_rng(42))
    team = {e["employee_id"]: e["team"] for e in cfg["employees"]}
    assert (df["shift"] == df["employee_id"].map(team)).all()


def test_staffing_hire_date_and_backup(cfg, days):
    # E041 embauché le 2024-09-02 : avant, M07 l'après-midi est tenu par E024
    df = staffing(cfg_with(cfg, absence_rate=0.0), days, np.random.default_rng(42))
    hire = dt.date(2024, 9, 2)
    m07_pm = df[(df["workstation_id"] == "M07") & (df["shift"] == "apres_midi")]
    assert (m07_pm.loc[m07_pm["date"] < hire, "employee_id"] == "E024").all()
    assert (m07_pm.loc[m07_pm["date"] >= hire, "employee_id"] == "E041").all()
    assert not ((df["employee_id"] == "E041") & (df["date"] < hire)).any()


def test_staffing_backup_replaces_absent_titular(cfg, days):
    # Avec des absences, le titulaire de M07 l'après-midi (E041) manque parfois :
    # E024 doit alors le remplacer, jamais en même temps que lui.
    df = staffing(cfg, days, np.random.default_rng(42))
    late = df[(df["date"] >= dt.date(2024, 9, 2)) & (df["workstation_id"] == "M07")
              & (df["shift"] == "apres_midi")]
    assert set(late["employee_id"]) == {"E041", "E024"}


def test_staffing_absence_rate_plausible(cfg, days):
    df = staffing(cfg, days, np.random.default_rng(42))
    ratio = len(df) / (38 * len(days))
    assert 0.92 < ratio < 0.98


def test_staffing_reproducible(cfg, days):
    a = staffing(cfg, days, np.random.default_rng(7))
    b = staffing(cfg, days, np.random.default_rng(7))
    pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True))


# --- part_sequence ------------------------------------------------------------


def test_part_sequence_length_and_values():
    seq = part_sequence(100, PARTS, 0.3, np.random.default_rng(42))
    assert len(seq) == 100
    assert set(seq) <= set(PARTS)


def test_part_sequence_empty():
    assert part_sequence(0, PARTS, 0.3, np.random.default_rng(42)) == []


def test_part_sequence_never_changes():
    seq = part_sequence(50, PARTS, 0.0, np.random.default_rng(42))
    assert len(set(seq)) == 1


def test_part_sequence_always_changes():
    seq = part_sequence(50, PARTS, 1.0, np.random.default_rng(42))
    assert all(a != b for a, b in zip(seq, seq[1:]))


def test_part_sequence_single_part():
    assert part_sequence(5, ["AX-1042"], 1.0, np.random.default_rng(42)) == ["AX-1042"] * 5


def test_part_sequence_change_frequency():
    seq = part_sequence(20_000, PARTS, 0.05, np.random.default_rng(42))
    changes = sum(a != b for a, b in zip(seq, seq[1:]))
    assert 0.04 < changes / (len(seq) - 1) < 0.06


# --- simulate_output ----------------------------------------------------------


def test_simulate_output_shapes_and_types(cfg):
    ws_types = pd.Series(["machine", "controle", "assemblage"] * 100)
    qty, down = simulate_output(ws_types, cfg["production"], np.random.default_rng(42))
    assert qty.shape == down.shape == (300,)
    assert np.issubdtype(qty.dtype, np.integer) and np.issubdtype(down.dtype, np.integer)
    assert (qty >= 0).all() and (down >= 0).all()


def test_simulate_output_no_downtime(cfg):
    prod = cfg_with(cfg, downtime_prob=0.0)["production"]
    ws_types = pd.Series(["machine"] * 20_000)
    qty, down = simulate_output(ws_types, prod, np.random.default_rng(42))
    expected = prod["rate_per_hour"]["machine"] * prod["net_hours_per_shift"]
    assert (down == 0).all()
    assert qty.mean() == pytest.approx(expected, rel=0.02)
    assert qty.std() / qty.mean() == pytest.approx(prod["qty_cv"], rel=0.1)


def test_simulate_output_downtime_frequency_and_cap(cfg):
    prod = cfg["production"]
    ws_types = pd.Series(["machine"] * 20_000)
    _, down = simulate_output(ws_types, prod, np.random.default_rng(42))
    assert (down > 0).mean() == pytest.approx(prod["downtime_prob"], abs=0.01)
    assert down.max() <= prod["net_hours_per_shift"] * 60


def test_simulate_output_downtime_reduces_qty(cfg):
    prod = cfg_with(cfg, downtime_prob=1.0, downtime_mean_min=120)["production"]
    ws_types = pd.Series(["machine"] * 5_000)
    qty, down = simulate_output(ws_types, prod, np.random.default_rng(42))
    full = prod["rate_per_hour"]["machine"] * prod["net_hours_per_shift"]
    assert qty.mean() < 0.8 * full
    # Plus l'arrêt est long, moins on produit
    assert np.corrcoef(down, qty)[0, 1] < -0.5


# --- build_shift_reports (intégration) -----------------------------------------


@pytest.fixture(scope="module")
def reports(cfg):
    return build_shift_reports(cfg, seed=42)


def test_build_columns_and_ids(reports):
    assert list(reports.columns) == SHIFT_REPORT_COLUMNS
    assert reports["report_id"].is_unique
    assert reports["report_id"].iloc[0] == 1


def test_build_volume(reports):
    assert 15_000 < len(reports) < 20_000


def test_build_parts_match_zone(cfg, reports):
    zone = {w["workstation_id"]: w["zone_id"] for w in cfg["workstations"]}
    allowed = cfg["production"]["parts_by_zone"]
    ok = [p in allowed[zone[w]] for w, p in zip(reports["workstation_id"], reports["part_ref"])]
    assert all(ok)


def test_build_reproducible(cfg, reports):
    pd.testing.assert_frame_equal(reports, build_shift_reports(cfg, seed=42))


def test_order_refs_new_lot_on_part_change():
    reports = pd.DataFrame({
        "workstation_id": ["M01", "M02", "M01", "C01", "M01", "M02"],
        "part_ref": ["A", "B", "A", "A", "C", "B"],
    })
    types = pd.Series(["machine", "machine", "machine", "controle", "machine", "machine"])
    lots = order_refs(reports, types)
    assert pd.isna(lots[3])                                   # poste de contrôle : pas de lot
    assert list(lots.drop(3)) == ["OF-00001", "OF-00002", "OF-00001", "OF-00003", "OF-00002"]
