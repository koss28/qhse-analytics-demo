"""Point d'entrée du pilote stlite, GUIDE COMPLET : accueil + toutes les pages, dans le navigateur.

Même principe que pilot_app.py (chapitre 8 seul) :
  A. src/ ajouté à sys.path (dans Pyodide, pas de pip install -e .) ;
  B. pages enregistrées avec st.navigation : l'accueil dashboard/app.py, puis chaque fichier de
     dashboard/pages/ dans l'ordre des noms (01_…, 02_…), comme le fait Streamlit en ligne.
     Les liens st.page_link("pages/…") des chapitres trouvent ainsi leur page ;
  C. encadré « Diagnostic stlite » : versions réellement chargées dans le navigateur.
Ce fichier est copié dans build/guide/app/dashboard/ par build.py ; les pages ne sont pas modifiées.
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

DIAGNOSTIC_PACKAGES = ["streamlit", "pandas", "numpy", "scipy", "pyarrow", "plotly", "holidays",
                       "PyYAML"]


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


def guide_pages() -> list:
    """Accueil puis pages du guide, chemins relatifs à ce fichier (règle de st.Page).

    Le titre de chaque page dans le menu reprend le nom du fichier sans numéro ni « _ »
    (« 08_Proportions_Chi2 » -> « Proportions Chi2 »), comme le menu automatique de Streamlit.
    """
    pages = [st.Page("app.py", title="app", default=True)]
    for path in sorted((DASHBOARD_DIR / "pages").glob("*.py")):
        title = path.stem.split("_", 1)[1].replace("_", " ")
        pages.append(st.Page(f"pages/{path.name}", title=title))
    return pages


# B. navigation
page = st.navigation(guide_pages())

# C. diagnostic (texte repérable par le script de test : « stlite-diag »)
with st.sidebar.expander("Diagnostic stlite"):
    versions = package_versions(DIAGNOSTIC_PACKAGES)
    lines = [f"python={platform.python_version()}"] + [f"{k}={v}" for k, v in versions.items()]
    st.code("stlite-diag " + " ".join(lines), language=None)
    print("stlite-diag", *lines)   # aussi dans la console du navigateur (F12)

page.run()
