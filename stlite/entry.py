"""Point d'entrée du guide sans serveur (stlite) : accueil + toutes les pages, dans le navigateur.

Pourquoi un lanceur au lieu de lancer dashboard/app.py directement :
  A. en ligne (Streamlit Cloud), le paquet qhse est installé (pip install -e .) ; dans le
     navigateur il n'y a pas d'installation : on ajoute src/ au chemin des modules (sys.path) ;
  B. Streamlit Cloud construit le menu tout seul depuis dashboard/pages/ ; ici on le construit
     avec st.navigation, dans le même ordre (01_…, 02_…) et avec les mêmes titres. Les liens
     st.page_link("pages/…") des chapitres trouvent ainsi leur page. expanded=True : les 15
     pages visibles, sans bouton « View more » ;
  C. les versions réellement chargées (Python, Streamlit, pandas…) sont écrites dans la console
     du navigateur (F12) : utile pour comparer avec le serveur si un chiffre diffère.
Ce fichier est copié dans build/app/dashboard/stlite_entry.py par build.py.
"""

import platform
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

# A. src/ à côté de dashboard/, comme dans le dépôt
DASHBOARD_DIR = Path(__file__).resolve().parent
SRC_DIR = DASHBOARD_DIR.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import streamlit as st  # noqa: E402  (après le réglage du chemin)

DIAGNOSTIC_PACKAGES = ["streamlit", "pandas", "numpy", "scipy", "pyarrow", "plotly", "PyYAML"]


def package_versions(names: list[str]) -> dict[str, str]:
    """Version installée de chaque paquet ; « absent » s'il n'est pas installé.

    Exemple : package_versions(["pandas"]) -> {"pandas": "3.0.2"}
    """
    found = {}
    for name in names:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = "absent"
    return found


def page_title(file_name: str) -> str:
    """Titre d'une page dans le menu, comme le menu automatique de Streamlit.

    Règle : on retire le numéro et on remplace « _ » par une espace.
    Exemple : page_title("08_Proportions_Chi2.py") -> "Proportions Chi2"
    """
    return Path(file_name).stem.split("_", 1)[1].replace("_", " ")


def guide_pages(dashboard_dir: Path = DASHBOARD_DIR) -> list:
    """Accueil puis pages du guide, chemins relatifs à ce fichier (règle de st.Page)."""
    pages = [st.Page("app.py", title="app", default=True)]
    for path in sorted((dashboard_dir / "pages").glob("*.py")):
        pages.append(st.Page(f"pages/{path.name}", title=page_title(path.name)))
    return pages


if __name__ == "__main__":
    # B. navigation
    page = st.navigation(guide_pages(), expanded=True)

    # C. diagnostic, une fois par session (texte repérable : « stlite-diag »)
    if "stlite_diag" not in st.session_state:
        versions = package_versions(DIAGNOSTIC_PACKAGES)
        st.session_state["stlite_diag"] = [f"python={platform.python_version()}",
                                           *(f"{k}={v}" for k, v in versions.items())]
        print("stlite-diag", *st.session_state["stlite_diag"])

    page.run()
