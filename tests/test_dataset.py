"""Tests des données publiées (graine period.seed, 2 ans) : intégrité et clé des réponses.

Ces tests construisent le jeu de données complet (~20 s). Si un paramètre de plant.yaml
change, ils disent si la clé des réponses (docs/scenarios.md) est toujours vraie.
"""

import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.data import read_app_tables, read_sqlite_tables, tables_differences
from qhse.dictionary import DICTIONARY_PATH, profile_markdown, read_tables, replace_profile
from qhse.generate.checks import integrity_errors, scenario_indicators
from qhse.generate.pipeline import generate_all
from qhse.load import load_tables


@pytest.fixture(scope="module")
def cfg():
    return load_plant_config()


@pytest.fixture(scope="module")
def published(cfg):
    return generate_all(cfg, seed=cfg["period"]["seed"])


@pytest.fixture(scope="module")
def indicators(cfg, published):
    return scenario_indicators(published, cfg)


# --- Intégrité ------------------------------------------------------------------


def test_published_data_integrity(cfg, published):
    assert integrity_errors(published, cfg) == []


def test_published_volumes(published):
    expected = {  # ordres de grandeur, docs/PLAN.md
        "shift_reports": (17_000, 20_000),
        "maintenance_events": (1_000, 1_500),
        "defect_counts": (50_000, 75_000),
        "measurements": (60_000, 70_000),
        "operator_interventions": (7_000, 10_000),
        "safety_events": (150, 250),
    }
    for table, (low, high) in expected.items():
        assert low <= len(published[table]) <= high, table


@pytest.mark.parametrize("corrupt, message", [
    (lambda t: t["shift_reports"].__setitem__("qty_produced", -1), "qty_produced"),
    (lambda t: t["defect_counts"].__setitem__("defect_code", "XXX"), "defect_code"),
    (lambda t: t["safety_events"].__setitem__("severity", 9), "severity"),
    (lambda t: t["maintenance_events"].__setitem__("kind", "inconnu"), "maintenance_events.kind"),
])
def test_integrity_detects_corruption(cfg, published, corrupt, message):
    tables = {name: df.copy() for name, df in published.items()}
    corrupt(tables)
    errors = integrity_errors(tables, cfg)
    assert any(message in e for e in errors), errors


def test_integrity_detects_report_before_hire(cfg, published):
    tables = {name: df.copy() for name, df in published.items()}
    e041 = tables["shift_reports"]["employee_id"] == "E041"
    tables["shift_reports"].loc[e041.idxmax(), "date"] = pd.Timestamp("2024-01-03").date()
    assert any("embauche" in e for e in integrity_errors(tables, cfg))


# --- Clé des réponses -------------------------------------------------------------


def test_all_scenarios_present(indicators):
    assert sorted(indicators["scenario"].unique()) == list(range(1, 13))


@pytest.mark.parametrize("scenario", [s for s in range(1, 13) if s != 9])
def test_scenario_detected(indicators, scenario):
    rows = indicators[indicators["scenario"] == scenario]
    assert rows["detected"].all(), rows.to_string()
    assert (rows["value"] > rows["reference"]).all(), rows.to_string()  # effet dans le bon sens


def test_decoy_not_detected(indicators):
    decoy = indicators[indicators["scenario"] == 9]
    assert not decoy["detected"].any(), decoy.to_string()


def test_normal_factory_shows_no_scenario(cfg):
    # Sans scénarios, les indicateurs ne doivent (presque) rien trouver : ils mesurent bien
    # les scénarios et pas un artefact du générateur. 13 tests à α = 0,05 -> 0,65 fausse
    # alarme en moyenne. Vérifié sur les graines 1–5 : 0 ou 1 fausse alarme, jamais le
    # même indicateur ; la graine 43 en donne 2 (n° 10 et 11, p ≈ 0,01) : le hasard.
    normal = generate_all(cfg, seed=cfg["period"]["seed"], with_scenarios=False)
    ind = scenario_indicators(normal, cfg)
    false_alarms = ind[ind["detected"] & (ind["value"] > ind["reference"])]
    assert len(false_alarms) <= 2, false_alarms.to_string()
    assert ind.loc[ind["scenario"] != 9, "detected"].mean() < 0.25  # vs 100 % avec scénarios


# --- Dictionnaire des données -----------------------------------------------------


@pytest.fixture(scope="module")
def published_db(published, tmp_path_factory):
    path = tmp_path_factory.mktemp("published") / "qhse.db"
    load_tables(published, path)
    return path


def test_data_dictionary_profile_up_to_date(published_db):
    # Le profil chiffré de docs/data_dictionary.md doit décrire exactement les données publiées
    expected = profile_markdown(read_tables(published_db))
    doc = DICTIONARY_PATH.read_text(encoding="utf-8")
    assert replace_profile(doc, expected) == doc, "lancer python -m qhse.dictionary"


# --- Fichiers de l'application (data/app, commités) -------------------------------


def test_app_parquet_matches_published_data(published_db):
    # data/app/*.parquet (lus par Streamlit en ligne) = données de la graine publiée
    problems = tables_differences(read_sqlite_tables(published_db), read_app_tables())
    assert problems == [], "lancer python -m qhse.data puis committer data/app"
