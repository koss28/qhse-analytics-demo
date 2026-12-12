"""Éléments d'interface communs à toutes les pages du guide (titres, blocs, tirages, pied de page).

Chaque chapitre suit le même plan en 4 blocs (voir _template.py) :
    1. Question atelier  2. Intuition (curseurs, SIMULATION)  3. Formule  4. Application (DONNÉES)
Ces fonctions donnent à ces blocs le même aspect partout : une page de chapitre ne contient que
son contenu propre.
"""

from pathlib import Path

import plotly.graph_objects as go
import streamlit as st
from streamlit.errors import StreamlitPageNotFoundError

from chapters import Chapter, next_available

APP_TITLE = "Guide statistique de l'atelier"
STYLE_PATH = Path(__file__).resolve().parent / "style.css"   # styles communs (téléphone d'abord)
REPO_URL = "https://github.com/koss28/qhse-analytics-demo"

# Les 4 blocs d'un chapitre : (icône, titre). L'ordre est le plan de chaque page.
BLOCKS = [
    ("🏭", "Question atelier"),
    ("🎛️", "Intuition"),
    ("📐", "Formule"),
    ("📊", "Application aux données de l'atelier"),
]


def fr(value: float, decimals: int = 1, sign: bool = False, unit: str = "") -> str:
    """Nombre écrit à la française : virgule décimale, espace des milliers, unité éventuelle.

    Ne formater que le NOMBRE (jamais une phrase entière : ses points deviendraient des virgules).
    Exemples : fr(1234.5) -> '1 234,5' ; fr(0.15, 0, sign=True, unit=" %") -> '+0 %'
    """
    text = f"{value:{'+' if sign else ''},.{decimals}f}"
    return text.replace(",", " ").replace(".", ",") + unit


def fr_p(p: float) -> str:
    """p-value écrite à la française, sans faux zéro : 0.0004 -> '< 0,001' ; 0.0123 -> '0,012'.

    Pourquoi : « p = 0,000 » laisse croire à une certitude ; une p-value n'est jamais nulle.
    """
    return "< 0,001" if p < 0.001 else fr(p, 3)


def page_style(path: Path = STYLE_PATH) -> str:
    """Les styles communs du guide, prêts à insérer dans la page : « <style>…</style> ».

    Pourquoi un fichier .css à part : les règles (titres plus petits sur téléphone, liens en
    cartes, chiffres clés, titres centrés sur ordinateur) se lisent et se modifient sans toucher
    au Python ; voir les explications A à F en tête de dashboard/style.css.

    Entrée : chemin de la feuille de style (par défaut dashboard/style.css).
    Sortie : texte HTML d'une balise <style>.
    Exemple : page_style().startswith("<style>") -> True
    """
    return f"<style>\n{path.read_text(encoding='utf-8')}\n</style>"


def page_setup(title: str) -> None:
    """Configure l'onglet du navigateur et applique les styles communs ; à appeler en PREMIER.

    Étapes :
      A. mise en page « centered » : une colonne de lecture au centre de l'écran (~730 px),
         comme un livre ; texte et graphiques restent centrés même sur un grand écran ;
      B. styles communs (page_style) : st.html et non st.markdown, car un bloc qui ne contient
         que <style> n'occupe alors aucune place dans la page.

    Exemple : page_setup("1. Moyenne et dispersion")
    """
    # A. onglet et mise en page
    st.set_page_config(page_title=f"{title} · {APP_TITLE}", page_icon="📐", layout="centered")
    # B. styles communs
    st.html(page_style())


def chapter_header(chapter: Chapter) -> None:
    """Titre du chapitre et ce qu'on y apprend."""
    st.title(f"{chapter.number}. {chapter.title}")
    st.caption(f"Notions : {chapter.notions}")


def block_header(index: int) -> None:
    """Titre du bloc n° index (1 à 4), toujours le même texte et la même icône.

    Exemple : block_header(2) -> « 🎛️ 2. Intuition »
    """
    icon, title = BLOCKS[index - 1]
    st.header(f"{icon} {index}. {title}", divider="gray")


def question_block(question: str, context: str = "") -> None:
    """Bloc 1 : la question de l'atelier, mise en évidence, et une phrase de contexte."""
    block_header(1)
    st.info(question)
    if context:
        st.markdown(context)


def simulation_seed(key: str, default: int = 42) -> int:
    """Graine des simulations d'une page, avec un bouton « Nouveau tirage ».

    Règles :
      - au premier affichage, graine = default : tout le monde voit le même premier tirage ;
      - chaque clic sur le bouton ajoute 1 : nouveau tirage, toujours reproductible ;
      - la graine est gardée dans st.session_state[key] tant que l'onglet est ouvert.

    Entrée : key (unique par page, ex. "ch01"), graine de départ.
    Sortie : la graine à donner à numpy.random.default_rng.
    """
    if key not in st.session_state:
        st.session_state[key] = default
    if st.button("🎲 Nouveau tirage", key=f"{key}_button",
                 help="Même réglage, nouvelles pièces simulées"):
        st.session_state[key] += 1
    return st.session_state[key]


def show_chart(fig: go.Figure, key: str | None = None) -> None:
    """Affiche une figure de qhse.plots telle quelle.

    theme=None : sinon Streamlit repeint la figure avec ses propres couleurs et polices,
    et le style commun (qhse.plots) serait perdu. Barre d'outils réduite au strict utile.
    """
    st.plotly_chart(fig, theme=None, width="stretch", key=key,
                    config={"displaylogo": False,
                            "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d"]})


def simulation_note() -> None:
    """Rappel sous le bloc Intuition : ici, ce sont des données simulées."""
    st.caption("Données **simulées** à partir des curseurs : pour comprendre, pas pour conclure.")


def data_note() -> None:
    """Rappel sous le bloc Application : ici, ce sont les données de l'atelier (fictives)."""
    st.caption("Données de l'atelier MicroMéca Demo (2024–2025, entièrement fictives).")


def common_mistake(text: str) -> None:
    """Encadré « erreur fréquente », à la fin du bloc Application."""
    st.warning(f"**Erreur fréquente.** {text}")


def page_link(page: str, label: str, icon: str | None = None) -> None:
    """Lien vers une autre page du guide ; simple texte si la page est lancée seule.

    Pourquoi : st.page_link ne connaît que les pages du site lancé par app.py. Une page lancée
    seule (le modèle, un test AppTest, streamlit run pages/…) ne connaît pas les autres :
    au lieu d'une erreur, on affiche le titre sans lien.

    Entrée : chemin relatif à dashboard/ (« app.py », « pages/01_….py »), texte, icône.
    """
    try:
        st.page_link(page, label=label, icon=icon)
    except StreamlitPageNotFoundError:
        st.markdown(f"{icon or ''} {label}")


def footer(chapter: Chapter) -> None:
    """Pied de page : lien vers le chapitre suivant disponible et mention « données fictives »."""
    st.divider()
    following = next_available(chapter.number)
    if following is not None:
        page_link(f"pages/{following.page}.py",
                  f"Chapitre suivant : {following.number}. {following.title}", "➡️")
    page_link("app.py", "Table des matières", "🏠")
    st.caption("Toutes les données, personnes et références sont inventées · "
               f"[code source]({REPO_URL})")
