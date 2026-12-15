"""Construit le guide « sans serveur » : un site statique où Python tourne dans le navigateur.

Principe (stlite = Streamlit + Pyodide) : le navigateur télécharge Python, puis les fichiers du
guide, et exécute les pages lui-même. Aucun serveur de calcul : n'importe quel serveur de
fichiers suffit (python -m http.server, GitHub Pages…). Les ORIGINAUX ne sont jamais modifiés,
seulement copiés : le guide en ligne (Streamlit Cloud) et cette version lisent le même code.

Étapes :
  A. trouver les fichiers Python nécessaires EN SUIVANT LES IMPORTS depuis l'accueil et les
     pages (dashboard/app.py, dashboard/pages/*.py) : pas de liste tenue à la main, donc pas de
     fichier oublié quand une page importe un nouveau module ; on note au passage les paquets
     extérieurs (pandas, plotly…) ;
  B. vider build/ (toujours repartir de zéro : pas de fichier oublié d'une version précédente) ;
  C. copier ces fichiers + les fichiers lus par le code (DATA_FILES) dans build/app/, EN GARDANT
     les chemins du dépôt : qhse calcule ses chemins depuis son propre emplacement (ROOT = deux
     dossiers au-dessus de src/qhse/), donc data/app, config/ et reports/ doivent être au même
     endroit relatif ;
  D. copier le lanceur (entry.py) dans build/app/dashboard/ ;
  E. écrire build/files.json : fichiers à monter dans Python + paquets à installer ;
  F. copier index.html (écran de chargement) et .nojekyll (sans lui, GitHub Pages ignore les
     fichiers commençant par « _ », donc les __init__.py, et « import qhse » échoue).

Entrée : --output (dossier, par défaut stlite/build). Sortie : le dossier, résumé affiché.
Exemple :
    python stlite/build.py
    python -m http.server 8000 --directory stlite/build      # puis http://localhost:8000
"""

import argparse
import ast
import json
import shutil
import sys
from pathlib import Path

STLITE_DIR = Path(__file__).resolve().parent
REPO_ROOT = STLITE_DIR.parent
DEFAULT_OUTPUT = STLITE_DIR / "build"
APP_SUBDIR = "app"                    # build/app/ = copie partielle du dépôt
ENTRYPOINT = "dashboard/stlite_entry.py"

# Où chercher un module « local » (du dépôt) : dashboard/ pour chapters, loader, ui ; src/ pour qhse
SEARCH_DIRS = ["dashboard", "src"]

# Fichiers lus par le code (pas importés) : on ne peut pas les trouver en suivant les imports.
DATA_FILES = [
    "dashboard/style.css",              # ui.page_setup : styles communs (téléphone)
    "config/plant.yaml",                # qhse.config : coûts, postes (chapitre 12…)
    "reports/synthese_direction.pdf",   # page 14 : bouton de téléchargement
    # les 11 tables : qhse.data.read_app_tables exige qu'elles soient TOUTES présentes
    *(f"data/app/{p.name}" for p in sorted((REPO_ROOT / "data" / "app").glob("*.parquet"))),
]

# Paquets extérieurs. Streamlit, numpy et pandas sont livrés avec stlite / Pyodide ; les autres
# sont installés au démarrage. Versions : celles de Pyodide pour scipy, pyarrow, PyYAML (on ne
# choisit pas) ; celle du dépôt (requirements.txt) pour plotly, pur Python, pris sur PyPI.
BUILTIN_PACKAGES = {"streamlit", "numpy", "pandas"}
# tzdata : la base des fuseaux horaires. Windows et Linux l'ont, Pyodide non : sans elle,
# « heure de Paris » (qhse.control.to_day, page 15) plante dans le navigateur.
REQUIREMENTS = ["plotly==7.2.0", "scipy", "pyarrow", "pyyaml", "tzdata"]
IMPORT_NAMES = {"yaml": "pyyaml"}     # nom à l'import -> nom du paquet, quand ils diffèrent
# Importés seulement DANS une fonction qu'aucune page n'appelle : pas besoin dans le navigateur.
NOT_IN_BROWSER = {"matplotlib"}       # qhse.synthesis.render_pdf (ligne de commande, PDF commité)


def entry_files(root: Path = REPO_ROOT) -> list[str]:
    """Les points de départ : l'accueil puis chaque page du guide, chemins relatifs au dépôt.

    Exemple : entry_files()[:2]
              -> ["dashboard/app.py", "dashboard/pages/01_Moyenne_et_dispersion.py"]
    """
    pages = sorted((root / "dashboard" / "pages").glob("*.py"))
    return ["dashboard/app.py", *(p.relative_to(root).as_posix() for p in pages)]


def module_file(name: str, root: Path = REPO_ROOT) -> str | None:
    """Fichier du dépôt qui définit le module `name`, ou None s'il ne vient pas du dépôt.

    Règles : « a.b » -> a/b.py, ou a/b/__init__.py si c'est un paquet ; cherché dans
    dashboard/ puis src/. Un module de Python ou un paquet installé (pandas…) -> None.
    Exemples : module_file("qhse.metrics") -> "src/qhse/metrics.py" ;
               module_file("ui") -> "dashboard/ui.py" ; module_file("pandas") -> None
    """
    parts = name.split(".")
    for folder in SEARCH_DIRS:
        base = root / folder / Path(*parts)
        for candidate in (base.with_suffix(".py"), base / "__init__.py"):
            if candidate.is_file():
                return candidate.relative_to(root).as_posix()
    return None


def imported_names(path: Path) -> set[str]:
    """Noms complets des modules importés par un fichier Python (tous niveaux, même dans une
    fonction).

    Règles : « import a.b » -> a.b ; « from a import b » -> a et a.b (b peut être un module,
    comme dans « from qhse import plots », ou une simple fonction : module_file tranchera).
    Exemple : un fichier « from qhse.spc import xbar_r » -> {"qhse.spc", "qhse.spc.xbar_r"}
    """
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
            names |= {f"{node.module}.{alias.name}" for alias in node.names}
    return names


def collect(entries: list[str], root: Path = REPO_ROOT) -> tuple[list[str], set[str]]:
    """Suit les imports depuis `entries` : (fichiers du dépôt nécessaires, paquets extérieurs).

    Étapes : file d'attente de fichiers ; pour chacun, ses imports ; un import du dépôt ajoute
    son fichier ET les __init__.py des paquets parents (Python les exécute aussi) ; un import
    extérieur (hors bibliothèque standard) ajoute son premier nom (« plotly.graph_objects »
    -> « plotly »).
    Sortie : fichiers triés ; noms d'import des paquets extérieurs.
    Exemple : collect(["dashboard/app.py"]) -> (["dashboard/app.py", "dashboard/chapters.py", …],
                                               {"streamlit", …})
    """
    seen, external, queue = set(entries), set(), list(entries)
    while queue:
        for name in imported_names(root / queue.pop()):
            parts = name.split(".")
            local = module_file(name, root)
            if local is None and module_file(parts[0], root) is None:
                if parts[0] not in sys.stdlib_module_names:
                    external.add(parts[0])
                continue
            # le module et ses paquets parents (qhse/__init__.py pour qhse.metrics)
            for i in range(1, len(parts) + 1):
                found = module_file(".".join(parts[:i]), root)
                if found and found not in seen:
                    seen.add(found)
                    queue.append(found)
    return sorted(seen), external


def missing_requirements(external: set[str]) -> set[str]:
    """Paquets importés par le guide mais ni livrés avec stlite ni dans REQUIREMENTS.

    Règle : NOT_IN_BROWSER ne compte pas (import dans une fonction jamais appelée en ligne).
    Exemple : missing_requirements({"pandas", "plotly"}) -> set() ;
              missing_requirements({"holidays"}) -> {"holidays"}
    """
    declared = {r.split("==")[0].lower() for r in REQUIREMENTS}
    return {name for name in external - BUILTIN_PACKAGES - NOT_IN_BROWSER
            if IMPORT_NAMES.get(name, name).lower() not in declared}


def build(output: Path = DEFAULT_OUTPUT, root: Path = REPO_ROOT) -> dict:
    """Construit le site dans `output` et renvoie le manifeste (contenu de files.json).

    Erreurs : FileNotFoundError si un fichier de DATA_FILES manque ; RuntimeError si le guide
    importe un paquet absent de REQUIREMENTS (il planterait dans le navigateur).
    """
    # A. fichiers Python, en suivant les imports
    code_files, external = collect(entry_files(root), root)
    missing = missing_requirements(external)
    if missing:
        raise RuntimeError(f"paquets à ajouter à REQUIREMENTS : {sorted(missing)}")

    # B. repartir de zéro
    output = Path(output)
    if output.exists():
        shutil.rmtree(output)
    app_dir = output / APP_SUBDIR
    app_dir.mkdir(parents=True)

    # C. copie, mêmes chemins que dans le dépôt
    files = [*code_files, *DATA_FILES]
    for rel in files:
        source = root / rel
        if not source.exists():
            raise FileNotFoundError(f"fichier absent du dépôt : {rel}")
        (app_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, app_dir / rel)

    # D. lanceur
    shutil.copy2(STLITE_DIR / "entry.py", app_dir / ENTRYPOINT)
    files.append(ENTRYPOINT)

    # E. manifeste lu par index.html : chemin dans Python -> URL relative ; paquets à installer
    manifest = {"entrypoint": ENTRYPOINT, "requirements": REQUIREMENTS,
                "files": {rel: f"{APP_SUBDIR}/{rel}" for rel in files}}
    (output / "files.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # F. page d'accueil et .nojekyll
    shutil.copy2(STLITE_DIR / "index.html", output / "index.html")
    (output / ".nojekyll").write_text("", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Construit le guide sans serveur (stlite).")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="dossier du site")
    args = parser.parse_args(argv)
    manifest = build(args.output)
    size = sum(f.stat().st_size for f in args.output.rglob("*") if f.is_file())
    print(f"{args.output} prêt : {len(manifest['files'])} fichiers, {size / 1024:.0f} Ko")
    print(f"Tester : python -m http.server 8000 --directory {args.output}")


if __name__ == "__main__":
    main()
