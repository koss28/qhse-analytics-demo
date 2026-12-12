"""Construit le pilote stlite : copie des fichiers du dépôt dans stlite_pilot/build/<cible>/.

Expérience hors plan (branche exp/stlite-pilot) : les ORIGINAUX ne sont jamais modifiés,
uniquement copiés. Le résultat est un site statique (HTML + fichiers) que n'importe quel
serveur de fichiers peut servir : python -m http.server, GitHub Pages…

Deux cibles :
  - chapitre08 : le chapitre 8 seul (fichiers relevés à la main depuis ses imports) ;
  - guide      : l'accueil et toutes les pages de dashboard/pages, tout le paquet qhse.

Étapes :
  A. vider build/<cible>/ (toujours repartir de zéro : pas de fichier oublié d'une version
     précédente) ;
  B. copier les fichiers de la cible dans build/<cible>/app/, EN GARDANT les chemins du dépôt :
     qhse calcule ses chemins depuis son propre emplacement (ROOT = deux dossiers au-dessus de
     src/qhse/), donc data/app, config/ et reports/ doivent être au même endroit relatif ;
  C. copier le lanceur de la cible dans build/<cible>/app/dashboard/ ;
  D. écrire build/<cible>/files.json : la liste des fichiers que stlite monte dans Pyodide ;
  E. copier index.html (page d'accueil avec l'écran de chargement) et .nojekyll (sans lui,
     GitHub Pages ignore les fichiers commençant par « _ », donc les __init__.py).
Les styles (téléphone) ne sont plus propres au pilote : ui.page_setup les lit dans
dashboard/style.css, copié avec les autres fichiers du dépôt.

Entrée : --target chapitre08 | guide. Sortie : dossier build/<cible>/, résumé affiché.
Exemple :
    python stlite_pilot/build.py --target guide
    python -m http.server 8000 --directory stlite_pilot/build/guide
"""

import argparse
import json
import shutil
from pathlib import Path

PILOT_DIR = Path(__file__).resolve().parent
REPO_ROOT = PILOT_DIR.parent
BUILD_ROOT = PILOT_DIR / "build"
APP_SUBDIR = "app"                       # build/<cible>/app/ = copie partielle du dépôt

# Les 11 tables : qhse.data.read_app_tables exige qu'elles soient TOUTES présentes.
DATA_FILES = [f"data/app/{p.name}" for p in sorted((REPO_ROOT / "data/app").glob("*.parquet"))]

CHAPTER08_FILES = [
    "dashboard/pages/08_Proportions_Chi2.py",
    "dashboard/chapters.py",
    "dashboard/loader.py",
    "dashboard/ui.py",
    "dashboard/style.css",              # lu par ui.page_setup (styles communs)
    "src/qhse/__init__.py",
    "src/qhse/config.py",
    "src/qhse/data.py",
    "src/qhse/load.py",                 # importé par qhse.data (ROOT, LOAD_ORDER)
    "src/qhse/metrics.py",
    "src/qhse/plots.py",
    "src/qhse/simulation.py",
    "src/qhse/spc.py",
    "src/qhse/generate/__init__.py",
    "src/qhse/generate/scenarios.py",   # shifts_since_tool_change
    "src/qhse/generate/maintenance.py",  # importé par scenarios
    "src/qhse/generate/calendar.py",    # importé par maintenance (paquet holidays)
    "src/qhse/generate/reference.py",   # importé par load et maintenance
    "config/plant.yaml",
    *DATA_FILES,
]


def repo_files(folder: str, pattern: str = "*.py") -> list[str]:
    """Fichiers d'un dossier du dépôt (sous-dossiers compris, sans __pycache__), chemins relatifs.

    Exemple : repo_files("dashboard/pages") -> ["dashboard/pages/01_Moyenne_et_dispersion.py", …]
    """
    return sorted(p.relative_to(REPO_ROOT).as_posix() for p in (REPO_ROOT / folder).rglob(pattern)
                  if "__pycache__" not in p.parts)


GUIDE_FILES = [
    *(f"dashboard/{name}" for name in ["app.py", "chapters.py", "loader.py", "ui.py",
                                       "style.css"]),
    *repo_files("dashboard/pages"),
    *repo_files("src/qhse"),            # tout le paquet : plus simple que relever chaque import
    "config/plant.yaml",
    "reports/synthese_direction.pdf",   # page 14 : bouton de téléchargement
    *DATA_FILES,
]

# cible -> (fichiers du dépôt, lanceur dans stlite_pilot/, titre de l'onglet)
TARGETS = {
    "chapitre08": (CHAPTER08_FILES, "pilot_app.py", "Proportions et χ²"),
    "guide": (GUIDE_FILES, "pilot_guide.py", "Accueil"),
}


def build(target: str) -> list[str]:
    """Construit build/<target>/ et renvoie la liste des fichiers montés (relatifs à app/).

    Erreurs : KeyError si la cible est inconnue ; FileNotFoundError si un fichier manque.
    """
    files, launcher, title = TARGETS[target]
    out_dir = BUILD_ROOT / target
    # A. repartir de zéro
    if out_dir.exists():
        shutil.rmtree(out_dir)
    app_dir = out_dir / APP_SUBDIR
    app_dir.mkdir(parents=True)

    # B. copie des fichiers du dépôt, mêmes chemins
    for rel in files:
        source = REPO_ROOT / rel
        if not source.exists():
            raise FileNotFoundError(f"fichier absent du dépôt : {rel}")
        target_path = app_dir / rel
        target_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target_path)

    # C. lanceur propre au pilote
    entrypoint = f"dashboard/{launcher}"
    shutil.copy2(PILOT_DIR / launcher, app_dir / entrypoint)
    mounted = [*files, entrypoint]

    # D. manifeste lu par index.html : chemin dans Pyodide -> URL relative du fichier
    manifest = {"entrypoint": entrypoint,
                "files": {rel: f"{APP_SUBDIR}/{rel}" for rel in mounted}}
    (out_dir / "files.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # E. page d'accueil (titre de l'onglet selon la cible) et .nojekyll
    html = (PILOT_DIR / "index.html").read_text(encoding="utf-8")
    (out_dir / "index.html").write_text(html.replace("{{TITLE}}", title), encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    return mounted


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Construit le pilote stlite.")
    parser.add_argument("--target", choices=sorted(TARGETS), default="chapitre08")
    args = parser.parse_args()
    mounted = build(args.target)
    out = BUILD_ROOT / args.target
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print(f"build/{args.target}/ prêt : {len(mounted)} fichiers montés, {size / 1024:.0f} Ko")
    print(f"Tester : python -m http.server 8000 --directory stlite_pilot/build/{args.target}")
