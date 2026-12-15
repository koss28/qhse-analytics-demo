"""Tests de la configuration de l'usine (config/plant.yaml)."""

import datetime as dt

import pytest

from qhse.config import load_plant_config


@pytest.fixture(scope="module")
def cfg():
    """Configuration chargée une seule fois pour tout le module."""
    return load_plant_config()


def test_top_level_keys(cfg):
    expected = {
        "period", "shifts", "costs", "production", "zones",
        "workstations", "employees", "parts", "defect_types",
    }
    assert expected <= set(cfg)


def test_accepts_str_path():
    from qhse.config import DEFAULT_CONFIG_PATH

    assert load_plant_config(str(DEFAULT_CONFIG_PATH))["zones"]


def test_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        load_plant_config("config/inexistant.yaml")


def test_volumes(cfg):
    assert len(cfg["zones"]) == 5
    assert len(cfg["workstations"]) == 22
    assert 35 <= len(cfg["employees"]) <= 45
    assert len(cfg["parts"]) == 8
    assert len(cfg["defect_types"]) == 8


@pytest.mark.parametrize(
    "table, key",
    [
        ("zones", "zone_id"),
        ("workstations", "workstation_id"),
        ("employees", "employee_id"),
        ("parts", "part_ref"),
        ("defect_types", "code"),
    ],
)
def test_primary_keys_unique(cfg, table, key):
    ids = [row[key] for row in cfg[table]]
    assert len(ids) == len(set(ids)), f"doublon dans {table}.{key}"


def test_foreign_keys(cfg):
    zone_ids = {z["zone_id"] for z in cfg["zones"]}
    ws_ids = {w["workstation_id"] for w in cfg["workstations"]}
    emp_ids = {e["employee_id"] for e in cfg["employees"]}

    for z in cfg["zones"]:
        assert z["responsible_id"] in emp_ids
    for w in cfg["workstations"]:
        assert w["zone_id"] in zone_ids
    for e in cfg["employees"]:
        assert e["default_workstation_id"] is None or e["default_workstation_id"] in ws_ids


def test_enums(cfg):
    ws_types = {
        "machine", "rectification", "ebavurage", "polissage", "sablage",
        "gravage", "assemblage", "controle", "lavage",
    }
    operations = {
        "tournage", "fraisage", "décolletage", "rectification", "ébavurage",
        "polissage", "sablage", "gravage", "assemblage", "contrôle",
    }
    schedules = {"2x8", "journee"}
    roles = {"operateur", "controleur", "controleur_production", "maintenance", "hse",
             "direction", "admin"}
    teams = set(cfg["shifts"]["active"])
    categories = {"DIAM", "DIM", "ASP"}

    for w in cfg["workstations"]:
        assert w["ws_type"] in ws_types
        assert w["operation"] in operations
        assert w["schedule"] in schedules
    for e in cfg["employees"]:
        assert e["role"] in roles
        assert e["team"] in teams
    for d in cfg["defect_types"]:
        assert d["category"] in categories


def test_dates_are_dates(cfg):
    # YAML lit 2024-01-01 directement comme datetime.date
    assert isinstance(cfg["period"]["start"], dt.date)
    for w in cfg["workstations"]:
        assert isinstance(w["risk_assessment_date"], dt.date)
    for e in cfg["employees"]:
        assert isinstance(e["hire_date"], dt.date)


def test_tolerances(cfg):
    for p in cfg["parts"]:
        for d in ("d1", "d2"):
            low, high = p[f"{d}_tol_low"], p[f"{d}_tol_high"]
            assert low <= 0 <= high and low < high, f"{p['part_ref']} {d}"
            assert p[f"{d}_nominal"] > 0
        assert p["unit_cost_eur"] > 0


def test_shift_hours_are_strings(cfg):
    # Sans guillemets, YAML 1.1 lirait 05:00 comme le nombre 300 (base 60)
    for shift in cfg["shifts"]["active"]:
        hours = cfg["shifts"]["hours"][shift]
        assert isinstance(hours["start"], str) and isinstance(hours["end"], str)


def test_team_matches_workstation_schedule(cfg):
    # Une personne en 2x8 travaille sur un poste 2x8, une personne en journée sur un poste journée
    schedule = {w["workstation_id"]: w["schedule"] for w in cfg["workstations"]}
    for e in cfg["employees"]:
        ws_id = e["default_workstation_id"]
        if ws_id is None:
            continue
        expected = "journee" if e["team"] == "journee" else "2x8"
        assert schedule[ws_id] == expected, f"{e['employee_id']} sur {ws_id}"


def test_production_params(cfg):
    prod = cfg["production"]
    # Chaque type de poste utilisé a une cadence
    used_types = {w["ws_type"] for w in cfg["workstations"]}
    assert used_types <= set(prod["rate_per_hour"])
    assert all(rate > 0 for rate in prod["rate_per_hour"].values())
    # Probabilités entre 0 et 1
    for key in ("qty_cv", "absence_rate", "part_change_prob", "downtime_prob"):
        assert 0 <= prod[key] <= 1, key
    assert 0 < prod["net_hours_per_shift"] <= 8
    assert prod["downtime_mean_min"] > 0


def test_parts_by_zone(cfg):
    zone_ids = {z["zone_id"] for z in cfg["zones"]}
    part_refs = {p["part_ref"] for p in cfg["parts"]}
    assert set(cfg["production"]["parts_by_zone"]) == zone_ids
    for zone, parts in cfg["production"]["parts_by_zone"].items():
        assert parts, f"aucune pièce pour {zone}"
        assert set(parts) <= part_refs, zone


def test_backup_operator(cfg):
    # Le remplaçant est un opérateur de la même équipe, sur un poste 2x8
    employees = {e["employee_id"]: e for e in cfg["employees"]}
    schedule = {w["workstation_id"]: w["schedule"] for w in cfg["workstations"]}
    for team, mapping in cfg["production"]["backup_operator"].items():
        assert team in cfg["shifts"]["active"]
        for ws_id, emp_id in mapping.items():
            assert schedule[ws_id] == "2x8", ws_id
            assert employees[emp_id]["role"] == "operateur", emp_id
            assert employees[emp_id]["team"] == team, emp_id
