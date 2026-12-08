"""Chapitre 5 — Corrélation.

Question : le rebut monte-t-il vraiment avant une panne ?
Calculs : qhse.metrics (r de Pearson, r de Spearman, corrélation à facteur égal),
qhse.simulation (paires corrélées, points aberrants, facteur caché), qhse.plots (nuage).
"""

import numpy as np
import pandas as pd
import streamlit as st

from chapters import get_chapter
from qhse import plots
from qhse.metrics import correlation, linear_residuals, partial_correlation
from qhse.simulation import add_outliers, simulate_confounded, simulate_correlated
from ui import (
    block_header,
    chapter_header,
    footer,
    fr,
    page_setup,
    question_block,
    show_chart,
    simulation_note,
    simulation_seed,
)

CHAPTER = get_chapter(5)
N_CONFOUNDED = 200  # équipes simulées pour l'exemple du facteur caché

page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "Le régleur est sûr de lui : « quand le rebut monte, la panne n'est pas loin ». Le "
    "responsable HSE, lui, remarque que les équipes qui font le plus de rebut ont aussi le "
    "plus de petites blessures. Deux grandeurs qui bougent ensemble : est-ce un vrai lien, "
    "un hasard, ou une troisième cause cachée ?",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown("##### Le coefficient r et les points aberrants")
st.markdown(
    "Chaque point est une équipe : x et y sont deux grandeurs mesurées sur cette équipe. "
    "Réglez la force du lien **r**, puis ajoutez quelques **points aberrants** (une erreur de "
    "saisie, une équipe très particulière) et regardez ce que devient r."
)
c1, c2 = st.columns(2)
r_true = c1.slider("Force du lien r (simulé)", -1.0, 1.0, 0.6, 0.1)
n = c2.select_slider("Nombre d'équipes", [20, 50, 200], value=50)
c3, c4 = st.columns(2)
n_outliers = c3.slider("Points aberrants", 0, 3, 0)
corner = c4.radio("Où les placer", ["bas", "haut"], horizontal=True,
                  format_func=lambda c: f"à droite, en {c}")
seed = simulation_seed("ch05")

# A. Simulation : paires corrélées, puis points aberrants ajoutés à la fin
x, y = simulate_correlated(n, r_true, seed)
x_all, y_all = add_outliers(x, y, n_outliers, corner, seed=seed)
is_outlier = np.arange(len(x_all)) >= n

# B. Nuage et coefficients
show_chart(plots.scatter(x_all, y_all, "grandeur x (écart réduit)", "grandeur y (écart réduit)",
                         is_outlier, "points aberrants"))
r_pearson = correlation(x_all, y_all)
r_spearman = correlation(x_all, y_all, "spearman")
cols = st.columns(3)
cols[0].metric("r de Pearson", fr(r_pearson, 2), help="Le coefficient habituel (bloc 3)")
cols[1].metric("r de Spearman (rangs)", fr(r_spearman, 2),
               help="Même calcul sur les rangs : beaucoup moins sensible aux points aberrants")
cols[2].metric("r sans les points aberrants", fr(correlation(x, y), 2))

# C. Ce qu'il faut voir
if n_outliers:
    st.warning(
        f"**{n_outliers} point(s) sur {len(x_all)}** font passer r de "
        f"{fr(correlation(x, y), 2)} à **{fr(r_pearson, 2)}**. Le r de Spearman bouge beaucoup "
        f"moins ({fr(correlation(x, y, 'spearman'), 2)} → {fr(r_spearman, 2)}). Avant de "
        "calculer r, **regarder le nuage** : un point aberrant se voit tout de suite."
    )
else:
    st.info(
        f"Le r observé ({fr(r_pearson, 2)}) n'est pas exactement le r simulé "
        f"({fr(r_true, 1)}) : sur {n} équipes, le hasard le déplace. Essayez 20 équipes et "
        "« Nouveau tirage » : avec peu de points, un r de 0,4 peut apparaître sans aucun lien."
    )

# D. Corrélation ≠ cause : le facteur caché
st.markdown("##### Corrélation n'est pas cause : le facteur caché")
st.markdown(
    "Ici, le rebut et les petites blessures **n'agissent pas l'un sur l'autre**. Mais tous "
    "deux augmentent quand la **cadence** monte (on se presse : plus d'erreurs, plus de "
    "gestes risqués). Réglez l'influence de la cadence."
)
strength = st.slider("Influence de la cadence sur le rebut et sur les blessures", 0.0, 1.0,
                     0.8, 0.1)
team = simulate_confounded(N_CONFOUNDED, strength, seed)
left, right = st.columns(2)
with left:
    st.markdown("**Tel quel**")
    show_chart(plots.scatter(team["scrap"], team["injuries"], "rebut", "blessures légères",
                             height=280))
with right:
    st.markdown("**À cadence égale**")
    show_chart(plots.scatter(linear_residuals(team["scrap"], team["cadence"]),
                             linear_residuals(team["injuries"], team["cadence"]),
                             "rebut (cadence retirée)", "blessures (cadence retirée)",
                             height=280))
r_raw = correlation(team["scrap"], team["injuries"])
r_partial = partial_correlation(team["scrap"], team["injuries"], team["cadence"])
cols = st.columns(2)
cols[0].metric("r rebut × blessures", fr(r_raw, 2))
cols[1].metric("r à cadence égale", fr(r_partial, 2))
st.markdown(
    f"Tel quel, r = **{fr(r_raw, 2)}** : on croirait que le rebut « cause » des blessures. "
    f"Une fois la cadence retirée, il reste **{fr(r_partial, 2)}** : le lien venait entièrement "
    "de la cadence. Agir sur le rebut ne réduirait pas les blessures ; agir sur la cadence, si."
)
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"r = \frac{\sum (x_i - \bar{x})(y_i - \bar{y})}"
         r"{\sqrt{\sum (x_i - \bar{x})^2}\ \sqrt{\sum (y_i - \bar{y})^2}}")
st.markdown(
    "- Le numérateur additionne, point par point, « x au-dessus de sa moyenne » × « y "
    "au-dessus de sa moyenne » : positif quand ils montent ensemble, négatif quand l'un "
    "monte et l'autre descend. Le dénominateur ramène le tout entre **−1 et +1**.\n"
    "- r ne mesure qu'un lien **en ligne droite** : un lien en U peut donner r ≈ 0.\n"
    "- **Spearman** : le même calcul sur les rangs ; il dit si y monte quand x monte, et un "
    "point aberrant n'y compte que pour un rang.\n"
    "- **À facteur égal** (corrélation partielle) : on retire de x et de y ce que le facteur "
    "explique, puis on corrèle les restes."
)
st.dataframe(pd.DataFrame({
    "|r|": ["moins de 0,3", "0,3 à 0,7", "plus de 0,7"],
    "Lecture courante": ["lien faible ou absent", "lien moyen", "lien fort"],
}), hide_index=True)
st.markdown(
    "**Trois raisons d'une corrélation sans cause directe :** le **hasard** (peu de points), "
    "un **facteur commun** (la cadence), ou une **cause à l'envers** (la panne fait monter le "
    "rebut, et non l'inverse). Seuls l'ordre dans le temps et la connaissance de la machine "
    "permettent de trancher."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
st.info("Prochaine version : le rebut des jours qui précèdent une panne, la machine M12, "
        "et un piège à éviter (le jour de la semaine et les accidents).")

footer(CHAPTER)
