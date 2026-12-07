"""Lecture des données de l'usine pour l'analyse (notebooks, puis tableau de bord).

SQLite ne connaît que TEXT, INTEGER, REAL : une date-heure y est un texte, un oui/non un 0/1.
Ce module relit la base et redonne à chaque colonne son vrai type pandas :
  - dates-heures (start_at…) -> datetime64 avec fuseau Europe/Paris ;
  - dates (date, hire_date…) -> datetime64 sans heure (minuit), pratique pour grouper ;
  - oui/non -> bool ; entiers pouvant être vides -> Int64 (entier « nullable »).

Exemple :
    from qhse.data import read_sqlite_tables
    t = read_sqlite_tables()               # data/qhse.db
    t["maintenance_events"]["start_at"].dt.hour   # heure de Paris, pas UTC
"""

import sqlite3
from pathlib import Path

import pandas as pd

from qhse.load import DEFAULT_DB_PATH, LOAD_ORDER

TIMEZONE = "Europe/Paris"

# Colonnes à convertir, par nom (un même nom a le même sens dans toutes les tables)
DATETIME_COLUMNS = ["start_at", "end_at", "occurred_at", "measured_at"]
DATE_COLUMNS = ["date", "hire_date", "risk_assessment_date"]
BOOL_COLUMNS = ["machine_stopped", "lockout_done", "first_piece_check_required"]
NULLABLE_INT_COLUMNS = ["days_lost", "linked_maintenance_id"]


def restore_types(df: pd.DataFrame) -> pd.DataFrame:
    """Redonne leurs types pandas aux colonnes d'une table lue dans SQLite.

    Règles (par nom de colonne, voir les listes en tête du module) :
      A. date-heure ISO avec fuseau -> lue en UTC puis convertie à l'heure de Paris : ainsi
         l'heure affichée est l'heure de l'atelier, été comme hiver ;
      B. date 'AAAA-MM-JJ' -> datetime64 (minuit), vide -> NaT ;
      C. 0/1 -> False/True ;
      D. entier pouvant être vide -> Int64 (sinon pandas passerait en décimal 3.0).
    Les autres colonnes ne changent pas. L'entrée n'est pas modifiée.

    Entrée : DataFrame brut (pd.read_sql_query).
    Sortie : nouveau DataFrame typé.
    Exemple : '2024-07-01 05:30:00+02:00' -> Timestamp('2024-07-01 05:30:00+0200',
              tz='Europe/Paris') ; 1 -> True.
    """
    out = df.copy()
    for column in out.columns:
        if column in DATETIME_COLUMNS:  # A
            out[column] = pd.to_datetime(out[column], utc=True).dt.tz_convert(TIMEZONE)
        elif column in DATE_COLUMNS:  # B
            out[column] = pd.to_datetime(out[column], format="%Y-%m-%d")
        elif column in BOOL_COLUMNS:  # C
            out[column] = out[column].astype(bool)
        elif column in NULLABLE_INT_COLUMNS:  # D
            out[column] = out[column].astype("Int64")
    return out


def read_sqlite_tables(db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, pd.DataFrame]:
    """Lit les 11 tables de la base et rétablit leurs types (restore_types).

    Entrée : chemin de la base (data/qhse.db, créée par python -m qhse.load).
    Sortie : {table: DataFrame}, dans l'ordre de chargement (référentiels d'abord).
    Exemple : read_sqlite_tables()["shift_reports"].shape -> (18192, 9)
    """
    db_path = Path(db_path)
    if not db_path.exists():
        raise FileNotFoundError(f"base introuvable : {db_path} (lancer python -m qhse.load)")
    with sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True) as con:
        return {
            name: restore_types(pd.read_sql_query(f"SELECT * FROM {name}", con))
            for name in LOAD_ORDER
        }
