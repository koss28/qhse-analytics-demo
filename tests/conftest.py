"""Fixtures partagées par plusieurs fichiers de tests.

Générer l'usine prend plusieurs secondes : le jeu « 1 an, graine 42 » est construit une seule
fois par lancement de pytest (scope="session") et réutilisé par test_scenarios, test_load et
test_queries. Les tests ne doivent pas modifier ces tables (faire .copy() avant de les changer).
"""

import copy

import pytest

from qhse.config import load_plant_config
from qhse.generate.pipeline import generate_all
from qhse.load import load_tables


@pytest.fixture(scope="session")
def cfg_one_year():
    """Configuration de plant.yaml réduite à 1 an (tests plus rapides)."""
    cfg = copy.deepcopy(load_plant_config())
    cfg["period"]["years"] = 1
    return cfg


@pytest.fixture(scope="session")
def one_year_tables(cfg_one_year):
    """Les 11 tables d'un an d'usine, scénarios compris, graine 42."""
    return generate_all(cfg_one_year, seed=42)


@pytest.fixture(scope="session")
def one_year_db(one_year_tables, tmp_path_factory):
    """Base SQLite temporaire chargée avec one_year_tables : (chemin, nombre de lignes)."""
    path = tmp_path_factory.mktemp("db") / "qhse.db"
    counts = load_tables(one_year_tables, path)
    return path, counts
