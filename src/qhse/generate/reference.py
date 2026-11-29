"""Référentiels de l'usine : config/plant.yaml -> DataFrames -> CSV (data/raw/).

Les colonnes et leur ordre suivent docs/data_model.md (source de vérité).
"""

from pathlib import Path

import pandas as pd

# Dossier de sortie par défaut : <racine du projet>/data/raw
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parents[3] / "data" / "raw"

# Nom de la table -> colonnes dans l'ordre de docs/data_model.md
REFERENCE_COLUMNS: dict[str, list[str]] = {
    "zones": ["zone_id", "name", "responsible_id"],
    "workstations": [
        "workstation_id", "name", "zone_id", "ws_type", "operation",
        "schedule", "commissioning_year", "risk_assessment_date",
    ],
    "employees": ["employee_id", "role", "team", "default_workstation_id", "hire_date"],
    "parts": [
        "part_ref", "designation",
        "d1_nominal", "d1_tol_low", "d1_tol_high",
        "d2_nominal", "d2_tol_low", "d2_tol_high",
        "unit_cost_eur",
    ],
    "defect_types": ["code", "label", "category"],
}


def build_reference_tables(cfg: dict) -> dict[str, pd.DataFrame]:
    """Transforme les listes du fichier de configuration en DataFrames.

    Entrée :
        cfg : configuration renvoyée par load_plant_config().

    Sortie :
        dict {nom de table: DataFrame} avec exactement les colonnes de REFERENCE_COLUMNS.
        Une colonne absente du YAML lève une KeyError (on préfère échouer tôt).
    """
    tables = {}
    for table, columns in REFERENCE_COLUMNS.items():
        # Chaque élément de la liste YAML est un dict = une ligne du tableau
        df = pd.DataFrame(cfg[table])
        tables[table] = df[columns]  # sélection + ordre des colonnes
    return tables


def write_reference_csv(
    tables: dict[str, pd.DataFrame],
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
) -> list[Path]:
    """Écrit chaque référentiel dans <output_dir>/<table>.csv (UTF-8, sans index).

    Sortie :
        liste des chemins des fichiers écrits.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for table, df in tables.items():
        path = output_dir / f"{table}.csv"
        df.to_csv(path, index=False, encoding="utf-8")
        paths.append(path)
    return paths
