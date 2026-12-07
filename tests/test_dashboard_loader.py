"""Tests du chargement des données des pages Streamlit (dashboard/loader.py)."""

import pytest

from loader import load_measurements, load_tables
from qhse.data import export_app_tables, read_sqlite_tables
from qhse.load import LOAD_ORDER


@pytest.fixture(scope="module")
def app_dir(one_year_db, tmp_path_factory):
    path = tmp_path_factory.mktemp("app")
    export_app_tables(read_sqlite_tables(one_year_db[0]), path)
    return str(path)


def test_load_tables(app_dir):
    t = load_tables(app_dir)
    assert list(t) == LOAD_ORDER
    assert len(t["shift_reports"]) > 0


def test_cache_returns_copies(app_dir):
    # Une page qui modifie ses données ne doit pas changer celles des autres pages
    first = load_tables(app_dir)
    first["zones"].loc[0, "name"] = "modifié"
    assert load_tables(app_dir)["zones"].loc[0, "name"] != "modifié"


def test_load_measurements(app_dir):
    m = load_measurements(app_dir)
    assert {"part_ref", "d1_pos", "d2_pos", "measured_by_ws"} <= set(m.columns)
    assert m["part_ref"].notna().all()
