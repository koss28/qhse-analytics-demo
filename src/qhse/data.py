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


def measurements_with_parts(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Mesures complétées par la pièce mesurée, ses tolérances et la position dans la tolérance.

    Pourquoi : measurements ne stocke pas la pièce. Il faut la retrouver, et le piège est le
    contrôleur : la pièce qu'il mesure n'est PAS celle de son propre rapport (C01), mais celle
    que fabriquait le poste d'origine ce jour-là, dans cette équipe.

    Étapes :
      A. rattacher chaque mesure à son rapport (date, équipe, poste qui mesure) ;
      B. retrouver le rapport du poste d'ORIGINE, même date, même équipe -> sa part_ref
         (pour l'autocontrôle, c'est le même rapport) ;
      C. ajouter nominal et tolérances de la pièce ;
      D. d1_pos / d2_pos = (mesure - milieu de tolérance) / demi-tolérance :
         0 = milieu, ±1 = limites, |pos| > 1 = hors tolérance. Comparable entre pièces.

    Entrée : tables de read_sqlite_tables (ou de generate_all).
    Sortie : DataFrame measurements + [date, shift, measured_by_ws, part_ref, d1_nominal,
             d1_tol_low, d1_tol_high, d2_…, d1_pos, d2_pos], même ordre de lignes.
    Exemple : d1 = 4,005 sur AX-1042 (4 ± 0,010) -> d1_pos = 0,5.
    """
    reports = tables["shift_reports"]

    # A. Rapport de la personne qui mesure
    m = tables["measurements"].merge(
        reports[["report_id", "date", "shift", "workstation_id"]].rename(
            columns={"workstation_id": "measured_by_ws"}
        ),
        on="report_id", how="left", validate="many_to_one",
    )

    # B. Pièce du poste d'origine (un seul rapport par poste équipé, jour et équipe)
    origin_parts = reports[["workstation_id", "date", "shift", "part_ref"]].drop_duplicates(
        ["workstation_id", "date", "shift"]
    ).rename(columns={"workstation_id": "origin_workstation_id"})
    m = m.merge(origin_parts, on=["origin_workstation_id", "date", "shift"], how="left",
                validate="many_to_one")

    # C. Nominal et tolérances
    m = m.merge(tables["parts"].drop(columns=["designation", "unit_cost_eur"]), on="part_ref",
                how="left", validate="many_to_one")

    # D. Position dans la tolérance
    for d in ("d1", "d2"):
        low = m[f"{d}_nominal"] + m[f"{d}_tol_low"]
        high = m[f"{d}_nominal"] + m[f"{d}_tol_high"]
        m[f"{d}_pos"] = (m[d] - (low + high) / 2) / ((high - low) / 2)
    return m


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
