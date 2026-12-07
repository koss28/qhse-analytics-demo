"""Tests de la lecture typée de la base (qhse.data)."""

import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.data import (
    export_app_tables,
    main,
    measurements_with_parts,
    read_app_tables,
    read_sqlite_tables,
    restore_types,
    tables_differences,
)
from qhse.generate.checks import integrity_errors
from qhse.load import LOAD_ORDER


def test_restore_types():
    raw = pd.DataFrame({
        "start_at": ["2024-01-02 05:30:00+01:00", "2024-07-01 05:30:00+02:00"],
        "date": ["2024-01-02", "2024-07-01"],
        "lockout_done": [1, 0],
        "days_lost": [3, None],
        "kind": ["panne", "preventif"],
    })
    out = restore_types(raw)
    # Heure de Paris conservée en hiver (+01:00) comme en été (+02:00)
    assert out["start_at"].dt.hour.tolist() == [5, 5]
    assert str(out["start_at"].dt.tz) == "Europe/Paris"
    assert out["date"].tolist() == [pd.Timestamp("2024-01-02"), pd.Timestamp("2024-07-01")]
    assert out["lockout_done"].tolist() == [True, False]
    assert str(out["days_lost"].dtype) == "Int64" and out["days_lost"].isna().tolist() == [
        False, True
    ]
    assert out["kind"].tolist() == ["panne", "preventif"]
    assert raw["lockout_done"].tolist() == [1, 0]  # l'entrée n'est pas modifiée


def test_restore_types_empty_end_at():
    out = restore_types(pd.DataFrame({"end_at": ["2024-01-02 06:00:00+01:00", None]}))
    assert out["end_at"].isna().tolist() == [False, True]


def test_round_trip_through_sqlite(one_year_db, one_year_tables):
    # Générateur -> SQLite -> read_sqlite_tables : mêmes valeurs, mêmes contrôles
    t = read_sqlite_tables(one_year_db[0])
    assert list(t) == LOAD_ORDER
    assert integrity_errors(t, load_plant_config()) == []
    for name in LOAD_ORDER:
        assert len(t[name]) == len(one_year_tables[name]), name
    original = one_year_tables["maintenance_events"]
    assert (t["maintenance_events"]["start_at"] == original["start_at"]).all()
    assert (t["maintenance_events"]["lockout_done"] == original["lockout_done"]).all()
    assert t["safety_events"]["days_lost"].equals(
        one_year_tables["safety_events"]["days_lost"].astype("Int64")
    )
    assert (t["shift_reports"]["date"] == pd.to_datetime(
        one_year_tables["shift_reports"]["date"])).all()


def test_read_sqlite_tables_missing_db(tmp_path):
    with pytest.raises(FileNotFoundError):
        read_sqlite_tables(tmp_path / "absente.db")


# --- measurements_with_parts ------------------------------------------------------


def _mini_tables():
    reports = pd.DataFrame({
        "report_id": [1, 2],
        "date": pd.to_datetime(["2024-01-02", "2024-01-02"]),
        "shift": ["matin", "matin"],
        "workstation_id": ["M01", "C01"],
        "part_ref": ["AX-1042", "GO-2010"],  # le contrôleur a sa propre pièce sur son rapport
    })
    parts = pd.DataFrame({
        "part_ref": ["AX-1042", "GO-2010"], "designation": ["a", "b"],
        "d1_nominal": [4.0, 2.0], "d1_tol_low": [-0.01, -0.005], "d1_tol_high": [0.01, 0.005],
        "d2_nominal": [2.5, 1.0], "d2_tol_low": [-0.008, 0.0], "d2_tol_high": [0.008, 0.01],
        "unit_cost_eur": [1.8, 0.5],
    })
    measurements = pd.DataFrame({
        "report_id": [1, 2], "origin_workstation_id": ["M01", "M01"],
        "d1": [4.005, 4.010], "d2": [2.5, 1.0],
    })
    return {"shift_reports": reports, "parts": parts, "measurements": measurements}


def test_measurements_with_parts_controller_gets_origin_part():
    m = measurements_with_parts(_mini_tables())
    # Autocontrôle (rapport 1) et contrôle (rapport 2) : même pièce, celle de M01
    assert m["part_ref"].tolist() == ["AX-1042", "AX-1042"]
    assert m["measured_by_ws"].tolist() == ["M01", "C01"]
    assert m["d1_pos"].tolist() == pytest.approx([0.5, 1.0])
    assert m["d2_pos"].iloc[0] == pytest.approx(0.0)


def test_measurements_with_parts_asymmetric_tolerance():
    tables = _mini_tables()
    tables["shift_reports"]["part_ref"] = ["GO-2010", "GO-2010"]
    tables["measurements"]["d2"] = [1.005, 1.0]  # tolérance 0 / +0,01 : milieu = 1,005
    m = measurements_with_parts(tables)
    assert m["d2_pos"].tolist() == pytest.approx([0.0, -1.0])


def test_measurements_with_parts_on_generated_data(one_year_db):
    t = read_sqlite_tables(one_year_db[0])
    m = measurements_with_parts(t)
    assert len(m) == len(t["measurements"])
    assert m["part_ref"].notna().all()
    auto = m[m["measured_by_ws"] == m["origin_workstation_id"]]
    own = auto.merge(t["shift_reports"][["report_id", "part_ref"]], on="report_id")
    assert (own["part_ref_x"] == own["part_ref_y"]).all()
    # Autocontrôle : processus capables, presque aucune mesure hors tolérance
    assert (auto["d1_pos"].abs() > 1).mean() < 0.01


# --- Parquet pour l'application --------------------------------------------------


@pytest.fixture(scope="module")
def typed(one_year_db):
    return read_sqlite_tables(one_year_db[0])


def test_parquet_round_trip_keeps_values_and_types(typed, tmp_path):
    sizes = export_app_tables(typed, tmp_path)
    assert set(sizes) == set(LOAD_ORDER)
    back = read_app_tables(tmp_path)
    assert tables_differences(typed, back) == []
    assert str(back["safety_events"]["occurred_at"].dt.tz) == "Europe/Paris"


def test_parquet_export_is_byte_reproducible(typed, tmp_path):
    export_app_tables(typed, tmp_path / "a")
    export_app_tables(typed, tmp_path / "b")
    for name in LOAD_ORDER:
        a = (tmp_path / "a" / f"{name}.parquet").read_bytes()
        assert a == (tmp_path / "b" / f"{name}.parquet").read_bytes(), name


def test_parquet_export_removes_old_files(typed, tmp_path):
    (tmp_path / "ancienne_table.parquet").write_bytes(b"x")
    export_app_tables(typed, tmp_path)
    assert not (tmp_path / "ancienne_table.parquet").exists()


def test_read_app_tables_missing(tmp_path):
    with pytest.raises(FileNotFoundError, match="python -m qhse.data"):
        read_app_tables(tmp_path)


def test_tables_differences_detects_changes(typed):
    changed = {name: df.copy() for name, df in typed.items()}
    changed["zones"].loc[0, "name"] = "Autre"
    changed["safety_events"]["days_lost"] = changed["safety_events"]["days_lost"].astype(float)
    del changed["parts"]
    problems = tables_differences(typed, changed)
    assert [p.split(" : ")[0] for p in problems] == ["parts", "safety_events", "zones"]


def test_cli_export_then_check(one_year_db, tmp_path, capsys):
    db, app = str(one_year_db[0]), str(tmp_path / "app")
    main(["--db", db, "--app-dir", app])
    main(["--db", db, "--app-dir", app, "--check"])
    assert "à jour" in capsys.readouterr().out
    t = read_app_tables(app)
    t["zones"].loc[0, "name"] = "Autre"
    t["zones"].to_parquet(tmp_path / "app" / "zones.parquet", index=False)
    with pytest.raises(SystemExit, match="zones"):
        main(["--db", db, "--app-dir", app, "--check"])
