"""Lecture de la configuration de l'usine (config/plant.yaml)."""

from pathlib import Path

import yaml

# Chemin par défaut : <racine du projet>/config/plant.yaml
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "plant.yaml"


def load_plant_config(path: Path | str = DEFAULT_CONFIG_PATH) -> dict:
    """Charge le fichier YAML de configuration de l'usine.

    Entrée :
        path : chemin du fichier YAML (Path ou str). Par défaut config/plant.yaml.

    Sortie :
        dict avec les clés de premier niveau du YAML :
        "period", "shifts", "costs", "production", "zones", "workstations",
        "employees", "parts", "defect_types".

    Erreurs :
        FileNotFoundError si le fichier n'existe pas.

    Exemple :
        >>> cfg = load_plant_config()
        >>> len(cfg["workstations"])
        22
        >>> cfg["workstations"][0]["workstation_id"]
        'M01'
    """
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)
