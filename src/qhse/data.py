"""Lecture des données de l'usine pour l'analyse (notebooks, puis tableau de bord).

SQLite ne connaît que TEXT, INTEGER, REAL : une date-heure y est un texte, un oui/non un 0/1.
Ce module relit la base et redonne à chaque colonne son vrai type pandas :
  - dates-heures (start_at…) -> datetime64 avec fuseau Europe/Paris ;
  - dates (date, hire_date…) -> datetime64 sans heure (minuit), pratique pour grouper ;
  - oui/non -> bool ; entiers pouvant être vides -> Int64 (entier « nullable »).

Deux sources, mêmes tables, mêmes types :
  - data/qhse.db (SQLite) : pour SQL et les notebooks, recréée en local ;
  - data/app/*.parquet : copie compacte et typée, COMMITÉE dans git, lue par l'application
    en ligne (pas de SQLite sur Streamlit Cloud). Parquet garde les types (fuseau horaire,
    booléens, entiers vides) : pas besoin de restore_types à la relecture.

Exemple :
    from qhse.data import read_app_tables, read_sqlite_tables
    t = read_sqlite_tables()               # data/qhse.db
    t["maintenance_events"]["start_at"].dt.hour   # heure de Paris, pas UTC
    t = read_app_tables()                  # data/app/*.parquet, mêmes DataFrames

Ligne de commande (après python -m qhse.generate et python -m qhse.load) :
    python -m qhse.data            # data/qhse.db -> data/app/*.parquet
    python -m qhse.data --check    # erreur si data/app ne correspond plus à la base
"""

import argparse
import sqlite3
from pathlib import Path

import pandas as pd

from qhse.load import DEFAULT_DB_PATH, LOAD_ORDER, ROOT

APP_DIR = ROOT / "data" / "app"
# zstd : bonne compression et lecture rapide ; niveau fixé pour des fichiers reproductibles
PARQUET_OPTIONS = {"engine": "pyarrow", "compression": "zstd", "compression_level": 9,
                   "index": False}

TIMEZONE = "Europe/Paris"

# Colonnes à convertir, par nom (un même nom a le même sens dans toutes les tables)
DATETIME_COLUMNS = ["start_at", "end_at", "occurred_at", "measured_at", "checked_at",
                    "decided_at"]
DATE_COLUMNS = ["date", "hire_date", "risk_assessment_date", "drawing_rev_date", "added_on",
                "removed_on", "due_date", "done_at"]
BOOL_COLUMNS = ["machine_stopped", "lockout_done", "first_piece_check_required",
                "client_critical", "after_setup", "after_repair", "new_operator", "red_list"]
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


def export_app_tables(
    tables: dict[str, pd.DataFrame],
    app_dir: Path | str = APP_DIR,
) -> dict[str, int]:
    """Écrit chaque table en parquet (data/app/<table>.parquet) pour l'application.

    Règles :
      - une table = un fichier, nom de la table ;
      - les tables doivent déjà être typées (read_sqlite_tables) : parquet enregistre le type
        de chaque colonne avec les données ;
      - les anciens fichiers .parquet du dossier sont supprimés d'abord : pas de table fantôme ;
      - mêmes données -> mêmes octets (compression fixée, pas d'index, pas de date d'écriture),
        donc git ne voit un changement que si les données changent.

    Entrée : {table: DataFrame}, dossier de sortie.
    Sortie : {table: taille du fichier en octets}.
    Exemple : export_app_tables(read_sqlite_tables())["measurements"] -> ~ 400 000
    """
    app_dir = Path(app_dir)
    app_dir.mkdir(parents=True, exist_ok=True)
    for old in app_dir.glob("*.parquet"):
        old.unlink()
    sizes = {}
    for name, df in tables.items():
        path = app_dir / f"{name}.parquet"
        df.to_parquet(path, **PARQUET_OPTIONS)
        sizes[name] = path.stat().st_size
    return sizes


def read_app_tables(app_dir: Path | str = APP_DIR) -> dict[str, pd.DataFrame]:
    """Lit les 16 tables parquet de data/app (sans Streamlit : réutilisable partout).

    Entrée : dossier des fichiers parquet.
    Sortie : {table: DataFrame}, dans l'ordre de chargement, types conservés.
    Erreur : FileNotFoundError si une table manque (lancer python -m qhse.data).
    """
    app_dir = Path(app_dir)
    missing = [name for name in LOAD_ORDER if not (app_dir / f"{name}.parquet").exists()]
    if missing:
        raise FileNotFoundError(f"tables absentes de {app_dir} : {', '.join(missing)} "
                                "(lancer python -m qhse.data)")
    return {name: pd.read_parquet(app_dir / f"{name}.parquet") for name in LOAD_ORDER}


def tables_differences(
    left: dict[str, pd.DataFrame],
    right: dict[str, pd.DataFrame],
) -> list[str]:
    """Compare deux jeux de tables (valeurs ET types) ; liste vide = identiques.

    Sert à vérifier que data/app correspond à la base ou aux données publiées.
    Exemple : tables_differences(read_sqlite_tables(), read_app_tables()) -> []
    """
    problems = []
    for name in sorted(set(left) | set(right)):
        if name not in left or name not in right:
            problems.append(f"{name} : table présente d'un seul côté")
            continue
        try:
            pd.testing.assert_frame_equal(left[name], right[name], check_dtype=True)
        except AssertionError as exc:
            problems.append(f"{name} : {str(exc).splitlines()[0]}")
    return problems


def main(argv: list[str] | None = None) -> None:
    """python -m qhse.data : exporte data/qhse.db vers data/app (ou vérifie avec --check)."""
    parser = argparse.ArgumentParser(
        prog="python -m qhse.data", description="Export de la base vers data/app/*.parquet"
    )
    parser.add_argument("--db", default=DEFAULT_DB_PATH, help="base SQLite (data/qhse.db)")
    parser.add_argument("--app-dir", default=APP_DIR, help="dossier parquet (data/app)")
    parser.add_argument("--check", action="store_true", help="vérifier sans écrire")
    args = parser.parse_args(argv)

    tables = read_sqlite_tables(args.db)
    if args.check:
        problems = tables_differences(tables, read_app_tables(args.app_dir))
        if problems:
            raise SystemExit("data/app n'est pas à jour :\n" + "\n".join(problems))
        print(f"{args.app_dir} : à jour")
        return
    sizes = export_app_tables(tables, args.app_dir)
    for name, size in sizes.items():
        print(f"  {name:<24} {size / 1024:8.0f} Ko")
    print(f"  {'total':<24} {sum(sizes.values()) / 1024:8.0f} Ko -> {args.app_dir}")


if __name__ == "__main__":
    main()
