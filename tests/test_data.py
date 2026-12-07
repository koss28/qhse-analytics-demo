"""Tests de la lecture typée de la base (qhse.data)."""

import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.data import read_sqlite_tables, restore_types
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
