"""Chargement des tables dans une base SQLite (data/qhse.db) selon sql/schema.sql.

Exemples (depuis la racine du projet) :
    python -m qhse.load                      # data/raw/*.csv -> data/qhse.db
    python -m qhse.load --csv data/raw_normal --db data/qhse_normal.db

Étapes : supprimer l'ancienne base -> créer le schéma -> insérer les tables dans l'ordre
des clés étrangères (référentiels d'abord) -> vérifier les liens (PRAGMA foreign_key_check).
La base n'est jamais commitée (.gitignore : data/*.db) : on la recrée en quelques secondes.
"""

import argparse
import datetime as dt
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from qhse.generate.reference import DEFAULT_OUTPUT_DIR

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = ROOT / "data" / "qhse.db"
SCHEMA_PATH = ROOT / "sql" / "schema.sql"

# Ordre d'insertion : une table après celles qu'elle référence
LOAD_ORDER = [
    "zones", "workstations", "employees", "parts", "defect_types",
    "shift_reports", "maintenance_events", "operator_interventions",
    "defect_counts", "measurements", "safety_events",
    "red_list", "control_checks", "audit_remeasures", "hold_decisions", "corrective_actions",
]


def prepare_for_sqlite(df: pd.DataFrame) -> pd.DataFrame:
    """Convertit les colonnes en types que SQLite comprend, sans modifier l'entrée.

    Règles :
        - date-heure avec fuseau -> texte '2024-01-02 05:30:00+01:00' ; NaT -> NULL ;
        - datetime.date -> texte '2024-01-02' ;
        - booléen -> 0/1 ;
        - valeurs manquantes (NaN, NA, None) et texte vide -> NULL.
    """
    def to_python(v):
        """Une valeur -> type simple accepté par sqlite3 (None = NULL)."""
        if v is None or v is pd.NA or v is pd.NaT or (isinstance(v, float) and np.isnan(v)):
            return None
        if isinstance(v, pd.Timestamp):
            return str(v)                      # '2024-01-02 05:30:00+01:00'
        if isinstance(v, dt.date):
            return v.isoformat()               # '2024-01-02'
        if isinstance(v, (bool, np.bool_)):
            return int(v)
        if isinstance(v, np.integer):
            return int(v)
        if isinstance(v, np.floating):
            return float(v)
        return None if v == "" else v

    # Colonnes « object » construites à la main : pandas ne remplace pas None par NaN
    return pd.DataFrame(
        {col: pd.Series([to_python(v) for v in df[col]], index=df.index, dtype=object)
         for col in df.columns}
    )


def create_database(
    db_path: Path | str,
    schema_path: Path | str = SCHEMA_PATH,
) -> sqlite3.Connection:
    """Supprime la base si elle existe, la recrée avec le schéma, renvoie la connexion."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.unlink(missing_ok=True)
    con = sqlite3.connect(db_path)
    con.executescript(Path(schema_path).read_text(encoding="utf-8"))
    con.execute("PRAGMA foreign_keys = ON")
    return con


def load_tables(
    tables: dict[str, pd.DataFrame],
    db_path: Path | str = DEFAULT_DB_PATH,
    schema_path: Path | str = SCHEMA_PATH,
) -> dict[str, int]:
    """Crée la base et y insère les tables (référentiels d'abord).

    Entrée :
        tables : {nom: DataFrame} (sortie de generate_all ou de read_csv_dir).
        db_path : fichier SQLite à (re)créer ; schema_path : script SQL du schéma.

    Sortie :
        {nom: nombre de lignes dans la base}.

    Erreurs :
        sqlite3.IntegrityError si une ligne viole un CHECK ou une clé ;
        ValueError si PRAGMA foreign_key_check trouve des liens cassés.
    """
    con = create_database(db_path, schema_path)
    try:
        with con:  # une seule transaction : tout ou rien
            for name in LOAD_ORDER:
                try:
                    prepare_for_sqlite(tables[name]).to_sql(
                        name, con, if_exists="append", index=False
                    )
                except pd.errors.DatabaseError as exc:
                    # pandas emballe l'erreur SQLite : on la ressort avec le nom de la table
                    raise sqlite3.IntegrityError(f"{name} : {exc.__cause__}") from exc
        broken = con.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            raise ValueError(f"{len(broken)} lien(s) cassé(s), ex. {broken[:3]}")
        return {
            name: con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in LOAD_ORDER
        }
    finally:
        con.close()


def read_csv_dir(csv_dir: Path | str = DEFAULT_OUTPUT_DIR) -> dict[str, pd.DataFrame]:
    """Lit <csv_dir>/<table>.csv pour chaque table de LOAD_ORDER (texte vide -> manquant)."""
    csv_dir = Path(csv_dir)
    return {name: pd.read_csv(csv_dir / f"{name}.csv", encoding="utf-8") for name in LOAD_ORDER}


def main(argv: list[str] | None = None) -> None:
    """python -m qhse.load : CSV -> SQLite, puis résumé des lignes chargées."""
    parser = argparse.ArgumentParser(prog="python -m qhse.load",
                                     description="Charge les CSV de l'usine dans SQLite.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_OUTPUT_DIR, help="dossier des CSV")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="fichier SQLite")
    args = parser.parse_args(argv)

    counts = load_tables(read_csv_dir(args.csv), args.db)
    print(f"{args.csv} -> {args.db}")
    for name, n in counts.items():
        print(f"  {name:<24} {n:>7} lignes")


if __name__ == "__main__":
    main()
