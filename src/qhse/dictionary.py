"""Dictionnaire des données : colonnes du schéma et profil chiffré des données publiées.

docs/data_dictionary.md a deux parties :
  - les descriptions, écrites à la main (une table Markdown par table SQL) ;
  - le profil (lignes, % vide, min–max, valeurs fréquentes), CALCULÉ ici et recopié entre
    les marqueurs PROFILE_START et PROFILE_END.

Ligne de commande (après python -m qhse.generate puis python -m qhse.load) :
    python -m qhse.dictionary          # réécrit le profil dans docs/data_dictionary.md
    python -m qhse.dictionary --check  # erreur si le document n'est plus à jour
"""

import argparse
import re
import sqlite3
from pathlib import Path

import pandas as pd

from qhse.load import DEFAULT_DB_PATH, LOAD_ORDER, ROOT, SCHEMA_PATH

DICTIONARY_PATH = ROOT / "docs" / "data_dictionary.md"
PROFILE_START = "<!-- profil:debut (généré par python -m qhse.dictionary, ne pas modifier) -->"
PROFILE_END = "<!-- profil:fin -->"

# Au-delà de ce nombre de valeurs différentes, une colonne texte est « libre » :
# on n'affiche plus ses valeurs fréquentes (identifiants, dates, textes)
MAX_CATEGORIES = 12
TOP_VALUES = 3


def schema_columns(schema_path: Path | str = SCHEMA_PATH) -> dict[str, list[tuple[str, str]]]:
    """Colonnes de chaque table de sql/schema.sql, dans l'ordre du schéma.

    Règle : plutôt que d'analyser le texte SQL, on crée la base en mémoire et on demande à
    SQLite la liste des colonnes (PRAGMA table_info) : c'est exactement ce que voit l'analyste.

    Entrée : chemin du schéma.
    Sortie : {table: [(colonne, type SQL), ...]} dans l'ordre de chargement (LOAD_ORDER).
    Exemple : schema_columns()["zones"] -> [('zone_id', 'TEXT'), ('name', 'TEXT'), ...]
    """
    with sqlite3.connect(":memory:") as con:
        con.executescript(Path(schema_path).read_text(encoding="utf-8"))
        return {
            table: [(row[1], row[2]) for row in con.execute(f"PRAGMA table_info({table})")]
            for table in LOAD_ORDER
        }


def documented_columns(markdown: str) -> dict[str, list[str]]:
    """Colonnes décrites dans le dictionnaire écrit à la main.

    Règles :
      - une section commence par un titre « ### `table` » ;
      - une colonne décrite = ligne de tableau qui commence par « | `colonne` | » ;
      - on s'arrête au profil généré (PROFILE_START), qui a ses propres tableaux.

    Entrée : texte Markdown.
    Sortie : {table: [colonnes dans l'ordre du document]}.
    Exemple : documented_columns("### `zones`\\n| `zone_id` | TEXT |") -> {'zones': ['zone_id']}
    """
    manual = markdown.split(PROFILE_START)[0]
    columns: dict[str, list[str]] = {}
    table = None
    for line in manual.splitlines():
        title = re.match(r"^###\s+`(\w+)`", line)
        if title:
            table = title.group(1)
            columns[table] = []
            continue
        cell = re.match(r"^\|\s*`(\w+)`\s*\|", line)
        if cell and table is not None:
            columns[table].append(cell.group(1))
    return columns


def _fmt_number(value: float) -> str:
    """Nombre court, virgule décimale à la française : 0.0035 -> '0,0035', 1200.0 -> '1200'."""
    text = f"{value:.4f}".rstrip("0").rstrip(".") if value % 1 else f"{value:.0f}"
    return text.replace(".", ",")


def profile_column(series: pd.Series) -> dict:
    """Profil d'une colonne telle que lue dans SQLite.

    Règles :
      - empty_pct = % de NULL ;
      - nombres : min et max ;
      - textes à ≤ MAX_CATEGORIES valeurs différentes, dont au moins une répétée : les
        TOP_VALUES plus fréquentes avec % (ce sont les « enum ») ;
      - autres textes (identifiants, dates ISO, valeurs toutes différentes) : min et max dans
        l'ordre alphabétique, ce qui donne la première et la dernière date pour les dates ISO.

    Entrée : Series (une colonne).
    Sortie : dict {empty_pct, distinct, range} — range est un texte prêt à afficher.
    Exemple : profile_column(pd.Series(["a", "a", None])) -> {'empty_pct': 33.3, 'distinct': 1,
              'range': 'a (100 %)'}
    """
    values = series.dropna()
    empty_pct = round(100 * (1 - len(values) / len(series)), 1) if len(series) else 0.0
    distinct = int(values.nunique())
    if values.empty:
        shown = "—"
    elif pd.api.types.is_numeric_dtype(values):
        shown = f"{_fmt_number(values.min())} … {_fmt_number(values.max())}"
    elif distinct <= MAX_CATEGORIES and distinct < len(values):
        shares = values.value_counts(normalize=True).head(TOP_VALUES)
        shown = ", ".join(f"{v} ({100 * s:.0f} %)" for v, s in shares.items())
        if distinct > TOP_VALUES:
            shown += ", …"
    else:
        shown = f"{values.min()} … {values.max()}"
    return {"empty_pct": empty_pct, "distinct": distinct, "range": shown}


def read_tables(db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, pd.DataFrame]:
    """Lit les 11 tables de la base SQLite (types tels que stockés : TEXT, INTEGER, REAL)."""
    with sqlite3.connect(Path(db_path)) as con:
        return {name: pd.read_sql_query(f"SELECT * FROM {name}", con) for name in LOAD_ORDER}


def profile_markdown(tables: dict[str, pd.DataFrame]) -> str:
    """Profil de toutes les tables, en Markdown (partie générée de data_dictionary.md).

    Étapes :
      A. une ligne de synthèse : nombre de lignes par table ;
      B. pour chaque table, un tableau : colonne | % vide | valeurs différentes | min … max
         ou valeurs fréquentes.
    Le texte ne dépend que des données : deux fois les mêmes données -> même texte (testé).

    Entrée : {table: DataFrame lu depuis SQLite} (voir read_tables).
    Sortie : texte Markdown.
    """
    # A. Synthèse
    lines = ["| Table | Lignes |", "| --- | ---: |"]
    lines += [f"| `{name}` | {len(df)} |" for name, df in tables.items()]

    # B. Une table de profil par table SQL
    for name, df in tables.items():
        lines += ["", f"#### {name} — {len(df)} lignes", "",
                  "| Colonne | % vide | Valeurs différentes | Étendue ou valeurs fréquentes |",
                  "| --- | ---: | ---: | --- |"]
        for column in df.columns:
            p = profile_column(df[column])
            empty = _fmt_number(p["empty_pct"])
            lines.append(f"| {column} | {empty} | {p['distinct']} | {p['range']} |")
    return "\n".join(lines)


def replace_profile(markdown: str, profile: str) -> str:
    """Remplace le texte entre PROFILE_START et PROFILE_END ; erreur si un marqueur manque."""
    if PROFILE_START not in markdown or PROFILE_END not in markdown:
        raise ValueError("marqueurs du profil absents de data_dictionary.md")
    before, rest = markdown.split(PROFILE_START, 1)
    after = rest.split(PROFILE_END, 1)[1]
    return f"{before}{PROFILE_START}\n\n{profile}\n\n{PROFILE_END}{after}"


def main(argv: list[str] | None = None) -> None:
    """Réécrit (ou vérifie avec --check) le profil de docs/data_dictionary.md."""
    parser = argparse.ArgumentParser(
        prog="python -m qhse.dictionary", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--db", default=DEFAULT_DB_PATH, help="base SQLite (data/qhse.db)")
    parser.add_argument("--doc", default=DICTIONARY_PATH, help="docs/data_dictionary.md")
    parser.add_argument("--check", action="store_true", help="vérifier sans écrire")
    args = parser.parse_args(argv)

    doc = Path(args.doc)
    current = doc.read_text(encoding="utf-8")
    updated = replace_profile(current, profile_markdown(read_tables(args.db)))
    if args.check:
        if updated != current:
            raise SystemExit(f"{doc} n'est pas à jour : lancer python -m qhse.dictionary")
        print(f"{doc} : à jour")
        return
    doc.write_text(updated, encoding="utf-8", newline="\n")
    print(f"{doc} : profil réécrit")


if __name__ == "__main__":
    main()
