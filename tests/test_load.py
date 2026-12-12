"""Tests du chargement dans SQLite (sql/schema.sql, qhse.load)."""

import datetime as dt
import sqlite3

import numpy as np
import pandas as pd
import pytest

from qhse.generate.pipeline import write_all
from qhse.load import (
    LOAD_ORDER,
    create_database,
    load_tables,
    main,
    prepare_for_sqlite,
    read_csv_dir,
)


@pytest.fixture(scope="module")
def tables(one_year_tables):
    return one_year_tables  # tests/conftest.py : 1 an, graine 42


@pytest.fixture(scope="module")
def db(one_year_db):
    return one_year_db


def query(path, sql):
    with sqlite3.connect(path) as con:
        return con.execute(sql).fetchall()


# --- prepare_for_sqlite -------------------------------------------------------


def test_prepare_for_sqlite_types():
    df = pd.DataFrame({
        "ts": pd.to_datetime(["2024-01-02 05:30", None]).tz_localize("Europe/Paris"),
        "day": [dt.date(2024, 1, 2), dt.date(2024, 1, 3)],
        "flag": [True, False],
        "text": ["a", ""],
        "num": [1.5, np.nan],
        "nullable": pd.array([3, pd.NA], dtype="Int64"),
    })
    out = prepare_for_sqlite(df)
    assert out["ts"].tolist() == ["2024-01-02 05:30:00+01:00", None]
    assert out["day"].tolist() == ["2024-01-02", "2024-01-03"]
    assert out["flag"].tolist() == [1, 0]
    assert out["text"].tolist() == ["a", None]
    assert out["num"].iloc[1] is None
    assert out["nullable"].tolist() == [3, None]
    assert df["text"].tolist() == ["a", ""]  # l'entrée n'est pas modifiée


# --- load_tables --------------------------------------------------------------


def test_counts_match(tables, db):
    _, counts = db
    assert list(counts) == LOAD_ORDER
    for name in LOAD_ORDER:
        assert counts[name] == len(tables[name]), name


def test_foreign_keys_and_integrity(db):
    path, _ = db
    assert query(path, "PRAGMA foreign_key_check") == []
    assert query(path, "PRAGMA integrity_check") == [("ok",)]


def test_stored_types(db):
    path, _ = db
    row = query(path, "SELECT typeof(machine_stopped), typeof(start_at), typeof(event_id) "
                      "FROM maintenance_events LIMIT 1")
    assert row == [("integer", "text", "integer")]
    assert query(path, "SELECT date FROM shift_reports LIMIT 1")[0][0] == "2024-01-02"
    linked = query(path, "SELECT DISTINCT typeof(linked_maintenance_id) FROM safety_events")
    assert set(t for (t,) in linked) <= {"integer", "null"}


def test_index_used(db):
    path, _ = db
    plan = query(path, "EXPLAIN QUERY PLAN SELECT * FROM shift_reports "
                       "WHERE workstation_id = 'M07' AND date >= '2024-05-01'")
    assert "idx_shift_reports_ws_date" in plan[0][-1]


def test_check_constraint_rejects_bad_value(tables, tmp_path):
    bad = {name: df.copy() for name, df in tables.items()}
    bad["safety_events"].loc[0, "severity"] = 9
    with pytest.raises(sqlite3.IntegrityError):
        load_tables(bad, tmp_path / "bad.db")


def test_foreign_key_rejects_unknown_workstation(tables, tmp_path):
    bad = {name: df.copy() for name, df in tables.items()}
    bad["shift_reports"].loc[0, "workstation_id"] = "M99"
    with pytest.raises(sqlite3.IntegrityError):
        load_tables(bad, tmp_path / "bad.db")


def test_reload_replaces_database(tables, tmp_path):
    path = tmp_path / "qhse.db"
    load_tables(tables, path)
    counts = load_tables(tables, path)  # deuxième chargement : base recréée, pas de doublons
    assert counts["shift_reports"] == len(tables["shift_reports"])


# --- CSV -> SQLite ------------------------------------------------------------


def test_csv_round_trip(tables, tmp_path, capsys):
    write_all(tables, tmp_path / "csv")
    read = read_csv_dir(tmp_path / "csv")
    assert set(read) == set(LOAD_ORDER)
    main(["--csv", str(tmp_path / "csv"), "--db", str(tmp_path / "from_csv.db")])
    assert "shift_reports" in capsys.readouterr().out
    n = query(tmp_path / "from_csv.db", "SELECT COUNT(*) FROM measurements")[0][0]
    assert n == len(tables["measurements"])
    same = query(tmp_path / "from_csv.db", "SELECT start_at FROM maintenance_events "
                                           "ORDER BY event_id LIMIT 1")[0][0]
    assert same == str(tables["maintenance_events"]["start_at"].iloc[0])


def test_create_database_replaces_old_file(tmp_path):
    path = tmp_path / "sub" / "x.db"
    path.parent.mkdir()
    path.write_text("pas une base")                  # ancien fichier : doit disparaître
    con = create_database(path)
    try:
        names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert set(LOAD_ORDER) <= names
        assert con.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        con.close()
