"""MODÈLE DE CHAPITRE — à copier dans dashboard/pages/NN_Nom.py, puis à remplacer bloc par bloc.

Plan imposé (4 blocs, 5 à 10 minutes de lecture) :
    1. Question atelier : le problème, 1–2 phrases.
    2. Intuition        : curseurs sur une SIMULATION (numpy default_rng), graphique Plotly.
    3. Formule          : st.latex + explication en mots simples.
    4. Application      : la MÊME fonction sur les DONNÉES de l'atelier + conclusion + erreur
                          fréquente.
Règles :
    - curseurs seulement sur la simulation, conclusions seulement sur les données ;
    - aucun calcul ici : la page appelle des fonctions de src/qhse/ (testées) et dessine ;
    - textes en français simple, chaque terme technique expliqué.

Ce modèle fonctionne tel quel (streamlit run dashboard/_template.py) avec un exemple minimal :
la dispersion d'un diamètre. Les calculs y sont faits avec numpy/pandas pour rester court ;
dans un vrai chapitre, ils sont dans qhse.metrics / qhse.spc.
"""

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from chapters import Chapter
from loader import load_measurements
from ui import (
    block_header,
    chapter_header,
    common_mistake,
    data_note,
    footer,
    page_setup,
    question_block,
    simulation_note,
    simulation_seed,
)

# Dans un vrai chapitre : CHAPTER = get_chapter(NN)
CHAPTER = Chapter(0, "_template", "Modèle de chapitre",
                  "La dispersion d'une machine est-elle compatible avec la tolérance ?",
                  "exemple : écart-type et pièces hors tolérance")

page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "Une tolérance de ± 10 µm est demandée. La machine produit des diamètres qui varient un peu "
    "d'une pièce à l'autre : combien sortiront de la tolérance ?",
)

# --- 2. Intuition (simulation) ------------------------------------------------------------
block_header(2)
left, right = st.columns([1, 2])
with left:
    sigma = st.slider("Écart-type σ de la machine (µm)", 1.0, 8.0, 3.0, 0.5)
    shift = st.slider("Décalage du réglage (µm)", -8.0, 8.0, 0.0, 0.5)
    n = st.select_slider("Pièces simulées", [100, 500, 2000], value=500)
    seed = simulation_seed("template")
# A. Simulation : n diamètres autour du nominal (écart en µm)
rng = np.random.default_rng(seed)
deviations = rng.normal(shift, sigma, n)
out_pct = 100 * np.mean(np.abs(deviations) > 10)
# B. Graphique : histogramme + limites de tolérance
fig = go.Figure(go.Histogram(x=deviations, nbinsx=40, name="pièces"))
for limit in (-10, 10):
    fig.add_vline(x=limit, line_dash="dash", line_color="red")
fig.update_layout(xaxis_title="écart au nominal (µm)", yaxis_title="pièces", height=320,
                  margin=dict(t=10, b=10), showlegend=False)
with right:
    st.plotly_chart(fig, width="stretch")
    st.metric("Pièces hors tolérance", f"{out_pct:.1f} %")
simulation_note()

# --- 3. Formule ------------------------------------------------------------------------------
block_header(3)
st.latex(r"\sigma = \sqrt{\frac{1}{n-1}\sum_{i=1}^{n}\left(x_i - \bar{x}\right)^2}")
st.markdown(
    "L'écart-type σ est la distance **typique** entre une pièce et la moyenne. "
    "Plus σ est grand, plus l'histogramme est large et plus de pièces dépassent les limites."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
measurements = load_measurements()
autocontrol = measurements[measurements["measured_by_ws"] == measurements["origin_workstation_id"]]
machine = st.selectbox("Machine", sorted(autocontrol["origin_workstation_id"].unique()))
d1 = autocontrol.loc[autocontrol["origin_workstation_id"] == machine, "d1_pos"]
st.metric(f"{machine} : σ de d1 (en demi-tolérances)", f"{d1.std():.3f}")
st.markdown(
    "**Conclusion.** Exemple de conclusion : une phrase qui répond à la question de l'atelier, "
    "chiffrée, à partir des données."
)
data_note()
common_mistake("Exemple : comparer des σ de pièces différentes sans les ramener à la tolérance.")

footer(CHAPTER)
