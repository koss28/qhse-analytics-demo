"""Chargement des données pour les pages Streamlit du « Guide statistique de l'atelier ».

Toutes les pages passent par load_tables() : les fichiers data/app/*.parquet sont lus UNE fois,
puis gardés en mémoire par Streamlit (@st.cache_data) — changer un curseur ne relit rien.

La lecture elle-même est dans qhse.data.read_app_tables (sans Streamlit) : le projet 2
(Django) la réutilise telle quelle. Ici, on n'ajoute que le cache.

Exemple dans une page :
    from loader import load_tables
    t = load_tables()
    st.dataframe(t["shift_reports"].head())
"""

import pandas as pd
import streamlit as st

from qhse.data import APP_DIR, measurements_with_parts, read_app_tables


@st.cache_data(show_spinner="Chargement des données de l'atelier…")
def load_tables(app_dir: str = str(APP_DIR)) -> dict[str, pd.DataFrame]:
    """Les 11 tables de l'usine (data/app/*.parquet), mises en cache par Streamlit.

    Règle du cache : Streamlit garde le résultat tant que l'argument (le dossier) ne change
    pas, et renvoie une COPIE à chaque appel : une page peut modifier ses DataFrames sans
    gêner les autres pages.

    Entrée : dossier des parquet (texte, car la clé du cache doit être simple).
    Sortie : {table: DataFrame}.
    """
    return read_app_tables(app_dir)


@st.cache_data(show_spinner=False)
def load_measurements(app_dir: str = str(APP_DIR)) -> pd.DataFrame:
    """Mesures avec la pièce mesurée et la position dans la tolérance (chapitres 2, 3, 4, 11).

    Voir qhse.data.measurements_with_parts : pour une mesure du contrôleur, la pièce est celle
    du poste d'origine, pas celle de son rapport.
    """
    return measurements_with_parts(load_tables(app_dir))
