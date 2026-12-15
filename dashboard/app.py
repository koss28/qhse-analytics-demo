"""Page d'accueil du « Guide statistique de l'atelier » : présentation et table des matières.

Lancement local (depuis la racine du dépôt) :
    streamlit run dashboard/app.py
Les chapitres sont les fichiers de dashboard/pages/ ; leur liste est dans chapters.py.
"""

from datetime import date, timedelta

import streamlit as st

from chapters import CHAPTERS, PAGES_DIR, chapter_of_the_week, week_start
from loader import load_tables
from ui import APP_TITLE, BLOCKS, REPO_URL, page_link, page_setup

SYNTHESIS_PAGE = PAGES_DIR / "14_Synthese_direction.py"  # pages hors chapitres
CONTROLLER_PAGE = PAGES_DIR / "15_Tableau_du_controleur.py"

page_setup("Accueil")


def shown_day() -> date:
    """Jour utilisé pour le « chapitre de la semaine » : aujourd'hui, ou ?jour=AAAA-MM-JJ.

    Pourquoi le paramètre : voir le bloc avant le début de la série (et le tester).
    Une date mal écrite est ignorée : on garde aujourd'hui.
    Aujourd'hui = date du serveur (Streamlit Cloud, UTC) ou du navigateur (version sans
    serveur) : au pire une heure d'écart avec Paris, la nuit du lundi au mardi.
    """
    try:
        return date.fromisoformat(st.query_params.get("jour", ""))
    except ValueError:
        return date.today()


st.title(f"📐 {APP_TITLE}")
st.markdown(
    "La statistique utile à l'atelier, **un chapitre = une question de l'atelier**. "
    "On manipule d'abord des curseurs sur des pièces simulées pour comprendre, "
    "puis on applique la même méthode aux données de deux ans d'une usine de micromécanique."
)

# --- A0. Chapitre de la semaine (série LinkedIn) : rien hors de la série ---------------------
day = shown_day()
featured = chapter_of_the_week(day)
if featured is not None:
    with st.container(border=True):
        st.markdown("#### 📅 Chapitre de la semaine")
        page_link(f"pages/{featured.page}.py", f"{featured.number}. {featured.title}")
        st.markdown(f"_{featured.question}_")
        upcoming = chapter_of_the_week(day + timedelta(days=7))
        note = f"Semaine du mardi {week_start(day):%d/%m/%Y}."
        if upcoming is not None:
            note += f" Mardi prochain : {upcoming.number}. {upcoming.title}."
        st.caption(note + " Tous les chapitres restent ouverts, dans l'ordre qu'on veut.")

# --- A. Comment lire un chapitre ------------------------------------------------------
st.subheader("Comment se lit un chapitre")
columns = st.columns(len(BLOCKS))
explanations = [
    "Le problème concret, en une ou deux phrases.",
    "Des curseurs sur une **simulation** : on voit l'effet de chaque réglage.",
    "La formule, et ce qu'elle veut dire en mots simples.",
    "La même méthode sur les **données de l'atelier**, la conclusion et l'erreur fréquente.",
]
for column, (icon, title), text in zip(columns, BLOCKS, explanations):
    with column:
        st.markdown(f"#### {icon} {title}")
        st.caption(text)
st.caption("Compter 5 à 10 minutes par chapitre.")

# --- B. Table des matières --------------------------------------------------------------
# Un chapitre déjà écrit = lien ; les autres sont annoncés « à venir »
st.subheader("Table des matières")
for chapter in CHAPTERS:
    label = f"{chapter.number}. {chapter.title}"
    if chapter.available:
        page_link(f"pages/{chapter.page}.py", label)
        st.caption(chapter.question)
    else:
        st.markdown(f"**{label}** · _à venir_  \n{chapter.question}")
if SYNTHESIS_PAGE.exists():
    page_link("pages/14_Synthese_direction.py", "Synthèse pour la direction", "📄")
    st.caption("Cinq constats chiffrés, cinq actions : le guide résumé en une page.")
if CONTROLLER_PAGE.exists():
    page_link("pages/15_Tableau_du_controleur.py", "Tableau du contrôleur qualité production",
              "🧭")
    st.caption("Les méthodes du guide au service d'un poste : quelles machines contrôler ce "
               "matin, et les 6 indicateurs du mois.")

# --- C. Les données ----------------------------------------------------------------------
st.subheader("Les données : l'atelier MicroMéca Demo")
tables = load_tables()
reports = tables["shift_reports"]
first, last = reports["date"].min(), reports["date"].max()
metrics = st.columns(5)
metrics[0].metric("Postes de travail", len(tables["workstations"]))
metrics[1].metric("Jours ouvrés", reports["date"].nunique())
metrics[2].metric("Rapports « Fin de poste »", f"{len(reports):,}".replace(",", " "))
metrics[3].metric("Mesures Ø", f"{len(tables['measurements']):,}".replace(",", " "))
metrics[4].metric("Événements santé-sécurité", len(tables["safety_events"]))
st.markdown(
    f"Du {first:%d/%m/%Y} au {last:%d/%m/%Y} : production et rebut par équipe, mesures des "
    "diamètres, maintenance, santé-sécurité. Des phénomènes réalistes y sont cachés "
    "(usure d'outil, machine ancienne, nouvel opérateur…) : les chapitres les retrouvent."
)
st.warning(
    "⚠️ **Données entièrement fictives** : usine, personnes (codes E001…), pièces et chiffres "
    "sont inventés par un générateur. Aucune donnée réelle d'entreprise."
)
st.caption(f"[Code source, générateur et dictionnaire des données]({REPO_URL})")
