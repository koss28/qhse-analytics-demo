"""Requêtes SQL d'analyse (sql/queries/NN_nom.sql) : lecture, paramètres, exécution.

Chaque fichier .sql contient UNE requête SELECT, précédée d'un en-tête en commentaires :
    -- 01 · Titre
    -- Question : ...
    -- Techniques : ...

Les nombres du modèle (coût d'une heure d'arrêt, durée d'une équipe…) ne sont pas écrits dans
le SQL : la requête utilise des paramètres nommés (:downtime_eur_per_hour) que query_params()
calcule depuis config/plant.yaml.

Ligne de commande :
    python -m qhse.queries                 # liste des requêtes
    python -m qhse.queries 03 --limit 12   # exécute la requête 03 sur data/qhse.db
"""

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

from qhse.config import load_plant_config
from qhse.load import DEFAULT_DB_PATH, ROOT

QUERIES_DIR = ROOT / "sql" / "queries"


def list_queries(queries_dir: Path | str = QUERIES_DIR) -> list[Path]:
    """Liste les fichiers de requêtes, triés par numéro.

    Entrée : dossier des requêtes (sql/queries par défaut).
    Sortie : liste de Path « NN_nom.sql » triée.
    Exemple : list_queries()[0].name -> '01_taux_rebut_par_poste.sql'
    """
    return sorted(Path(queries_dir).glob("[0-9][0-9]_*.sql"))


def find_query(name: str, queries_dir: Path | str = QUERIES_DIR) -> Path:
    """Retrouve un fichier de requête par son numéro ou son nom.

    Règles : « 3 », « 03 », « 03_taux_rebut_mensuel » et « 03_taux_rebut_mensuel.sql »
    désignent le même fichier. Un nom inconnu lève une erreur avec la liste disponible.

    Entrée : name (texte), dossier.
    Sortie : Path du fichier .sql.
    Exemple : find_query("2").name -> '02_pareto_defauts.sql'
    """
    files = list_queries(queries_dir)
    key = name.removesuffix(".sql")
    if key.isdigit():
        key = f"{int(key):02d}"
    for path in files:
        if path.stem == key or path.stem.split("_", 1)[0] == key:
            return path
    available = ", ".join(p.stem for p in files)
    raise KeyError(f"requête inconnue : {name!r} (disponibles : {available})")


def read_query(name: str, queries_dir: Path | str = QUERIES_DIR) -> str:
    """Lit le texte SQL d'une requête (voir find_query pour les noms acceptés)."""
    return find_query(name, queries_dir).read_text(encoding="utf-8")


def query_title(sql: str) -> str:
    """Titre d'une requête = première ligne de commentaire, sans « -- ».

    Exemple : query_title("-- 01 · Taux de rebut\\nSELECT 1") -> '01 · Taux de rebut'
    """
    for line in sql.splitlines():
        if line.startswith("--"):
            return line.removeprefix("--").strip()
    return ""


def _shift_minutes(hours: dict) -> int:
    """Durée d'une équipe en minutes à partir de {start: 'HH:MM', end: 'HH:MM'}."""
    start = datetime.strptime(hours["start"], "%H:%M")
    end = datetime.strptime(hours["end"], "%H:%M")
    return int((end - start).total_seconds() // 60)


def query_params(cfg: dict) -> dict:
    """Paramètres nommés communs à toutes les requêtes, lus dans plant.yaml.

    Règles :
      - downtime_eur_per_hour : costs.downtime_eur_per_hour ;
      - factor_<étape> : costs.detection_stage_factor (au_poste, ebavurage, controle_final,
        client) — un défaut trouvé tard coûte plus cher ;
      - minutes_<équipe> : durée de chaque équipe de shifts.hours (matin, apres_midi, journee) ;
      - workstation_id : poste suivi par la requête 09 (scénario M07 par défaut).
    SQLite ignore les paramètres qu'une requête n'utilise pas : on peut toujours tout passer.

    Entrée : configuration (load_plant_config()).
    Sortie : dict {nom: valeur}.
    Exemple : query_params(cfg)["minutes_matin"] -> 480
    """
    costs = cfg["costs"]
    params = {"downtime_eur_per_hour": costs["downtime_eur_per_hour"]}
    for stage, factor in costs["detection_stage_factor"].items():
        params[f"factor_{stage}"] = factor
    for shift, hours in cfg["shifts"]["hours"].items():
        params[f"minutes_{shift}"] = _shift_minutes(hours)
    params["workstation_id"] = "M07"
    return params


def run_query(
    name: str,
    db_path: Path | str = DEFAULT_DB_PATH,
    params: dict | None = None,
    cfg: dict | None = None,
    queries_dir: Path | str = QUERIES_DIR,
) -> pd.DataFrame:
    """Exécute une requête de sql/queries sur la base SQLite et renvoie un DataFrame.

    Étapes :
      A. lire le SQL du fichier ;
      B. paramètres = query_params(cfg) puis les valeurs données dans params (prioritaires) ;
      C. exécuter en lecture seule (mode=ro) : une requête d'analyse ne doit rien modifier.

    Entrée : nom/numéro de requête, chemin de la base, paramètres en plus, configuration.
    Sortie : DataFrame (colonnes = colonnes du SELECT).
    Exemple : run_query("05", params={"workstation_id": "M12"})
    """
    # A. Texte SQL
    sql = read_query(name, queries_dir)

    # B. Paramètres : ceux du modèle, puis ceux de l'appelant
    all_params = query_params(cfg if cfg is not None else load_plant_config())
    all_params.update(params or {})

    # C. Connexion en lecture seule (uri=True pour l'option mode=ro)
    db_path = Path(db_path)
    if not db_path.exists():
        raise FileNotFoundError(f"base introuvable : {db_path} (lancer python -m qhse.load)")
    with sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True) as con:
        return pd.read_sql_query(sql, con, params=all_params)


def main(argv: list[str] | None = None) -> None:
    """Ligne de commande : sans argument liste les requêtes, sinon exécute la requête."""
    parser = argparse.ArgumentParser(
        prog="python -m qhse.queries", description=__doc__.split("\n")[0]
    )
    parser.add_argument("name", nargs="?", help="numéro ou nom de la requête (ex. 03)")
    parser.add_argument("--db", default=DEFAULT_DB_PATH, help="base SQLite (data/qhse.db)")
    parser.add_argument("--limit", type=int, default=30, help="lignes affichées (défaut 30)")
    parser.add_argument("--set", action="append", default=[], metavar="NOM=VALEUR",
                        help="paramètre en plus, ex. --set workstation_id=M12")
    args = parser.parse_args(argv)

    if args.name is None:
        for path in list_queries():
            print(query_title(path.read_text(encoding="utf-8")))
        return

    params = dict(item.split("=", 1) for item in args.set)
    df = run_query(args.name, args.db, params=params)
    print(query_title(read_query(args.name)))
    with pd.option_context("display.width", 160, "display.max_columns", 20):
        print(df.head(args.limit).to_string(index=False))
    if len(df) > args.limit:
        print(f"... {len(df)} lignes au total")


if __name__ == "__main__":
    main()
