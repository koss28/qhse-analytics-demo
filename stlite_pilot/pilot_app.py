"""Point d'entrée du pilote stlite : lance le chapitre 8 tel quel, dans le navigateur.

Pourquoi un lanceur au lieu de dashboard/app.py :
  A. en ligne, le paquet qhse est installé (pip install -e .) ; dans Pyodide il n'y a pas
     d'installation : on ajoute src/ au chemin de recherche des modules (sys.path) ;
  B. on n'enregistre QUE le chapitre 8 (st.navigation) : les liens vers les autres pages
     deviennent du texte simple (ui.page_link le prévoit déjà) ;
  C. un encadré « Diagnostic » dans la barre latérale donne les versions réellement chargées
     dans le navigateur (Python, Streamlit, pandas…) pour RESULTS.md.
Ce fichier est copié dans build/app/dashboard/ par build.py ; le chapitre n'est pas modifié.
"""

import platform
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

# A. src/ à côté de dashboard/, comme dans le dépôt
SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import streamlit as st  # noqa: E402  (après le réglage du chemin)

DIAGNOSTIC_PACKAGES = ["streamlit", "pandas", "numpy", "scipy", "pyarrow", "plotly", "holidays",
                       "PyYAML"]


def package_versions(names: list[str]) -> dict[str, str]:
    """Version installée de chaque paquet ; « absent » s'il n'est pas installé.

    Exemple : package_versions(["pandas"]) -> {"pandas": "2.2.3"}
    """
    found = {}
    for name in names:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = "absent"
    return found


# B. une seule page : le chapitre 8, chemin relatif à ce fichier
page = st.navigation([st.Page("pages/08_Proportions_Chi2.py")], position="hidden")

# C. diagnostic (texte repérable par le script de test : « stlite-diag »)
with st.sidebar.expander("Diagnostic stlite"):
    versions = package_versions(DIAGNOSTIC_PACKAGES)
    lines = [f"python={platform.python_version()}"] + [f"{k}={v}" for k, v in versions.items()]
    st.code("stlite-diag " + " ".join(lines), language=None)
    print("stlite-diag", *lines)   # aussi dans la console du navigateur (F12)

page.run()
