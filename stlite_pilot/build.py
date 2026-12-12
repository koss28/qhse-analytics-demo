"""Construit le pilote stlite : copie le chapitre 8 et ce dont il a besoin dans stlite_pilot/build/.

Expérience hors plan (branche exp/stlite-pilot) : les ORIGINAUX ne sont jamais modifiés,
uniquement copiés. Le résultat est un site statique (HTML + fichiers) que n'importe quel
serveur de fichiers peut servir : python -m http.server, GitHub Pages…

Étapes :
  A. vider build/ (toujours repartir de zéro : pas de fichier oublié d'une version précédente) ;
  B. copier les fichiers de APP_FILES dans build/app/, EN GARDANT les chemins du dépôt :
     qhse calcule ses chemins depuis son propre emplacement (ROOT = deux dossiers au-dessus de
     src/qhse/), donc data/app et config/ doivent être au même endroit relatif ;
  C. copier le lanceur pilot_app.py dans build/app/dashboard/ ;
  D. écrire build/files.json : la liste des fichiers que stlite doit monter dans Pyodide ;
  E. copier index.html (page d'accueil avec l'écran de chargement).

Entrée : rien (chemins fixés ci-dessous). Sortie : dossier build/, résumé affiché.
Exemple :
    python stlite_pilot/build.py
    python -m http.server 8000 --directory stlite_pilot/build
"""

import json
import shutil
from pathlib import Path

PILOT_DIR = Path(__file__).resolve().parent
REPO_ROOT = PILOT_DIR.parent
BUILD_DIR = PILOT_DIR / "build"
APP_SUBDIR = "app"                       # build/app/ = copie partielle du dépôt
ENTRYPOINT = "dashboard/pilot_app.py"    # relatif à build/app/

# Fichiers du dépôt nécessaires au chapitre 8 (relevés à la main depuis ses imports).
# Les 11 tables : qhse.data.read_app_tables exige qu'elles soient TOUTES présentes.
APP_FILES = [
    "dashboard/pages/08_Proportions_Chi2.py",
    "dashboard/chapters.py",
    "dashboard/loader.py",
    "dashboard/ui.py",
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
    *(f"data/app/{p.name}" for p in sorted((REPO_ROOT / "data" / "app").glob("*.parquet"))),
]


def build() -> list[str]:
    """Construit build/ et renvoie la liste des fichiers montés (chemins relatifs à app/).

    Erreur : FileNotFoundError si un fichier de APP_FILES n'existe plus dans le dépôt.
    """
    # A. repartir de zéro
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    app_dir = BUILD_DIR / APP_SUBDIR
    app_dir.mkdir(parents=True)

    # B. copie des fichiers du dépôt, mêmes chemins
    for rel in APP_FILES:
        source = REPO_ROOT / rel
        if not source.exists():
            raise FileNotFoundError(f"fichier absent du dépôt : {rel}")
        target = app_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    # C. lanceur propre au pilote
    shutil.copy2(PILOT_DIR / "pilot_app.py", app_dir / ENTRYPOINT)
    mounted = [*APP_FILES, ENTRYPOINT]

    # D. manifeste lu par index.html : chemin dans Pyodide -> URL relative du fichier
    manifest = {"entrypoint": ENTRYPOINT,
                "files": {rel: f"{APP_SUBDIR}/{rel}" for rel in mounted}}
    (BUILD_DIR / "files.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # E. page d'accueil
    shutil.copy2(PILOT_DIR / "index.html", BUILD_DIR / "index.html")
    return mounted


if __name__ == "__main__":
    files = build()
    size = sum(f.stat().st_size for f in BUILD_DIR.rglob("*") if f.is_file())
    print(f"build/ prêt : {len(files)} fichiers montés, {size / 1024:.0f} Ko au total")
    print("Tester : python -m http.server 8000 --directory stlite_pilot/build")
