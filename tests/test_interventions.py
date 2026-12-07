"""Tests du générateur d'interventions de l'opérateur (operator_interventions)."""

import numpy as np
import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.generate.interventions import (
    INTERVENTION_COLUMNS,
    KIND_ORDER,
    build_operator_interventions,
    last_day_of_week,
    tool_change_flags,
    write_interventions_csv,
)
from qhse.generate.shift_reports import build_shift_reports


@pytest.fixture(scope="module")
def cfg():
    return load_plant_config()


@pytest.fixture(scope="module")
def reports(cfg):
    return build_shift_reports(cfg, seed=42)


@pytest.fixture(scope="module")
def interventions(cfg, reports):
    return build_operator_interventions(cfg, reports, seed=42)


# --- tool_change_flags --------------------------------------------------------


def test_tool_change_fixed_life():
    flags = tool_change_flags(60, mean_life=6, cv=0, rng=np.random.default_rng(1))
    positions = np.flatnonzero(flags)
    assert positions[0] < 6  # outil déjà entamé au départ
    assert (np.diff(positions) == 6).all()


def test_tool_change_mean_life():
    flags = tool_change_flags(20_000, mean_life=6, cv=0.3, rng=np.random.default_rng(1))
    assert np.diff(np.flatnonzero(flags)).mean() == pytest.approx(6, rel=0.05)


def test_tool_change_empty():
    assert len(tool_change_flags(0, 6, 0.3, np.random.default_rng(1))) == 0


# --- last_day_of_week ---------------------------------------------------------


def test_last_day_of_week():
    # Semaine du 29/04/2024 : mercredi 1er mai férié, vendredi normal
    dates = pd.Series(["2024-04-29", "2024-05-03", "2024-05-03", "2024-05-06"])
    assert last_day_of_week(dates).tolist() == [False, True, True, True]


def test_last_day_of_week_friday_holiday():
    # Vendredi 15/08/2025 férié : le jeudi 14 est le dernier jour ouvré
    dates = pd.Series(["2025-08-13", "2025-08-14", "2025-08-18"])
    assert last_day_of_week(dates).tolist() == [False, True, True]


# --- build_operator_interventions ---------------------------------------------


def test_columns_and_kinds(interventions, reports):
    assert list(interventions.columns) == INTERVENTION_COLUMNS
    assert set(interventions["kind"]) == set(KIND_ORDER)
    assert set(interventions["report_id"]) <= set(reports["report_id"])
    assert not interventions.duplicated(["report_id", "kind"]).any()


def test_no_intervention_on_control(cfg, interventions, reports):
    ws_type = pd.DataFrame(cfg["workstations"]).set_index("workstation_id")["ws_type"]
    df = interventions.merge(reports[["report_id", "workstation_id"]], on="report_id")
    assert (df["workstation_id"].map(ws_type) != "controle").all()


def test_series_change_matches_part_change(interventions, reports):
    # Un changement de série exactement quand la pièce du poste change
    r = reports.sort_values("report_id")
    changed = r["part_ref"] != r.groupby("workstation_id")["part_ref"].shift(1)
    changed &= r.groupby("workstation_id").cumcount() > 0
    expected = set(r.loc[changed, "report_id"]) - set(
        r.loc[r["workstation_id"].str.startswith("C"), "report_id"]
    )
    series = interventions[interventions["kind"] == "changement_serie"]
    assert set(series["report_id"]) == expected
    assert series["detail"].str.contains(" -> ").all()


def test_tool_change_only_on_tooled_workstations(cfg, interventions, reports):
    ws_type = pd.DataFrame(cfg["workstations"]).set_index("workstation_id")["ws_type"]
    df = interventions.merge(reports[["report_id", "workstation_id"]], on="report_id")
    tool = df[df["kind"] == "changement_outil"]
    assert set(tool["workstation_id"].map(ws_type)) <= set(cfg["interventions"]["tool_life_shifts"])


def test_cleaning_more_frequent_at_end_of_week(interventions, reports):
    clean = set(interventions.loc[interventions["kind"] == "nettoyage", "report_id"])
    prod = reports[~reports["workstation_id"].str.startswith("C")]
    is_last = last_day_of_week(prod["date"])
    rate_last = prod.loc[is_last.to_numpy(), "report_id"].isin(clean).mean()
    rate_other = prod.loc[~is_last.to_numpy(), "report_id"].isin(clean).mean()
    assert rate_last > 0.7 and rate_other < 0.1


def test_reproducible(cfg, reports, interventions):
    pd.testing.assert_frame_equal(interventions, build_operator_interventions(cfg, reports, 42))


def test_write_csv(tmp_path, interventions):
    path = write_interventions_csv(interventions, tmp_path)
    back = pd.read_csv(path, keep_default_na=False)
    assert list(back.columns) == INTERVENTION_COLUMNS
    assert len(back) == len(interventions)
