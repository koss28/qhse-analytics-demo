"""Tests des référentiels (qhse.generate.reference)."""

import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.generate.reference import (
    REFERENCE_COLUMNS,
    build_reference_tables,
    write_reference_csv,
)


@pytest.fixture(scope="module")
def cfg():
    return load_plant_config()


@pytest.fixture(scope="module")
def tables(cfg):
    return build_reference_tables(cfg)


# --- build_reference_tables -------------------------------------------------


def test_all_tables_present(tables):
    assert set(tables) == set(REFERENCE_COLUMNS)


@pytest.mark.parametrize("table", list(REFERENCE_COLUMNS))
def test_columns_follow_data_model(tables, table):
    assert list(tables[table].columns) == REFERENCE_COLUMNS[table]


@pytest.mark.parametrize("table", list(REFERENCE_COLUMNS))
def test_row_count_matches_config(cfg, tables, table):
    assert len(tables[table]) == len(cfg[table])


@pytest.mark.parametrize(
    ("table", "pk"),
    [
        ("zones", "zone_id"),
        ("workstations", "workstation_id"),
        ("employees", "employee_id"),
        ("parts", "part_ref"),
        ("defect_types", "code"),
    ],
)
def test_primary_keys_unique(tables, table, pk):
    assert tables[table][pk].is_unique


def test_foreign_keys(tables):
    zones = set(tables["zones"]["zone_id"])
    employees = set(tables["employees"]["employee_id"])
    workstations = set(tables["workstations"]["workstation_id"])

    assert set(tables["zones"]["responsible_id"]) <= employees
    assert set(tables["workstations"]["zone_id"]) <= zones
    # default_workstation_id peut être vide (direction, HSE)
    assert set(tables["employees"]["default_workstation_id"].dropna()) <= workstations


def test_missing_column_raises(cfg):
    broken = {**cfg, "zones": [{"zone_id": "Z9", "name": "Sans responsable"}]}
    with pytest.raises(KeyError):
        build_reference_tables(broken)


# --- write_reference_csv ----------------------------------------------------


def test_write_creates_one_csv_per_table(tables, tmp_path):
    paths = write_reference_csv(tables, tmp_path)
    assert sorted(p.name for p in paths) == sorted(f"{t}.csv" for t in REFERENCE_COLUMNS)
    assert all(p.exists() for p in paths)


def test_csv_roundtrip_keeps_accents_and_rows(tables, tmp_path):
    write_reference_csv(tables, tmp_path)
    zones = pd.read_csv(tmp_path / "zones.csv", encoding="utf-8")
    assert len(zones) == len(tables["zones"])
    assert "Décolletage" in set(zones["name"])
