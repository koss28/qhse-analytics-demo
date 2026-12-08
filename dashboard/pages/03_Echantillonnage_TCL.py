"""Chapitre 3 — Échantillonnage et théorème central limite.

Question : pourquoi mesurer 5 pièces suffit-il à suivre une machine ?
Calculs : qhse.simulation (sous-groupes de pièces), qhse.spc (σ des moyennes = σ/√n),
qhse.metrics (écart-type, asymétrie), qhse.plots (graphiques).
"""

import numpy as np
import pandas as pd
import streamlit as st

from chapters import get_chapter
from qhse import plots
from qhse.metrics import skewness, summary_stats
from qhse.simulation import SHAPES, simulate_subgroups
from qhse.spc import sigma_of_means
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

CHAPTER = get_chapter(3)
SIGMA = 3.0          # σ des pièces simulées (µm), fixe : seule la taille n et la forme varient
N_SUBGROUPS = 500    # nombre d'équipes simulées (un sous-groupe par équipe)
N_MAX = 25           # taille maximale du sous-groupe proposée par le curseur
X_RANGE = (-12.0, 18.0)  # axe commun des deux panneaux (µm) : la queue asymétrique va à droite

page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "À chaque équipe, l'opérateur mesure **5 pièces** sur les centaines qu'il produit, et la "
    "gamme de contrôle n'en demande pas plus. Comment 5 pièces peuvent-elles dire si la "
    "machine a bougé ? Et pourquoi pas 1, ou 20 ?",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    f"Une machine **stable** (σ = {fr(SIGMA, 0)} µm) fait {N_SUBGROUPS} équipes. À chaque "
    "équipe, on mesure **n pièces** et on calcule leur **moyenne**. En haut : toutes les pièces. "
    "En bas : les moyennes. Changez n, puis la forme des pièces."
)
c1, c2 = st.columns([1, 2])
n = c1.slider("Taille du sous-groupe n (pièces par équipe)", 1, N_MAX, 5)
shape = c2.radio("Forme de la distribution des pièces", list(SHAPES), index=1,
                 format_func=SHAPES.get)
seed = simulation_seed("ch03")

# A. Simulation : une ligne = une équipe, n pièces par ligne
groups = simulate_subgroups(N_SUBGROUPS, n, shape, 0.0, SIGMA, seed)
pieces, means = groups.ravel(), groups.mean(axis=1)
sigma_pieces = summary_stats(pieces)["std"]
sigma_means = summary_stats(means)["std"]
expected = sigma_of_means(SIGMA, n)

# B. Deux panneaux, même axe : les moyennes sont plus serrées que les pièces
fig = plots.histogram_panels(
    {f"Pièces ({fr(len(pieces), 0)})": pieces,
     f"Moyennes de n = {n} pièces ({N_SUBGROUPS} équipes)": means},
    "écart au nominal (µm)", X_RANGE, 0.5)
plots.add_center(fig, 0)
show_chart(fig)

cols = st.columns(4)
cols[0].metric("σ des pièces", f"{fr(sigma_pieces, 2)} µm")
cols[1].metric("σ des moyennes (tirage)", f"{fr(sigma_means, 2)} µm")
cols[2].metric("σ / √n (formule)", f"{fr(expected, 2)} µm",
               help="Ce que prévoit la formule du bloc 3")
cols[3].metric("Asymétrie : pièces → moyennes",
               f"{fr(skewness(pieces), 2)} → {fr(skewness(means), 2)}",
               help="≈ 0 : symétrique (cloche) ; > 0 : longue queue à droite")

# C. Ce qu'il faut voir
if n == 1:
    st.info("Avec **n = 1**, la « moyenne » est la pièce elle-même : les deux panneaux sont "
            "identiques. Augmentez n.")
else:
    st.success(
        f"Avec n = {n}, les moyennes sont **{fr(np.sqrt(n), 1)} fois plus serrées** que les "
        f"pièces (√{n} = {fr(np.sqrt(n), 2)}). Une moyenne qui sort de sa zone habituelle est donc "
        "un signal bien plus net qu'une pièce isolée."
    )
if shape != "normale" and n > 1:
    st.markdown(
        "Les pièces ne forment **pas** une cloche, et pourtant les moyennes, elles, s'en "
        "rapprochent déjà : c'est le **théorème central limite**. Les outils des chapitres "
        "suivants (cartes de contrôle) s'appliquent aux moyennes, même quand les pièces ne "
        "sont pas « normales »."
    )

# D. Rendements décroissants : que gagne-t-on à mesurer plus ?
st.markdown("##### Mesurer plus de pièces : ce qu'on gagne")
sizes = np.arange(1, N_MAX + 1)
fig = plots.line_chart(sizes, {"σ des moyennes": 100 * sigma_of_means(1.0, sizes)},
                       "taille du sous-groupe n", "σ des moyennes (% de σ des pièces)",
                       height=260)
plots.add_center(fig, n, f"n = {n}")
show_chart(fig)
st.markdown(
    f"De 1 à 5 pièces, la dispersion des moyennes tombe à **{fr(100 / np.sqrt(5), 0)} %**. "
    f"Passer de 5 à 10 pièces double le temps de mesure pour descendre seulement à "
    f"{fr(100 / np.sqrt(10), 0)} % : la courbe s'aplatit. C'est pourquoi on prend de petits "
    "sous-groupes (4 ou 5 pièces) **souvent**, plutôt que de gros sous-groupes rarement."
)
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"\sigma_{\bar{x}} = \frac{\sigma}{\sqrt{n}}")
st.markdown(
    "- **σ** : dispersion des pièces ; **σ_x̄** : dispersion des moyennes de n pièces "
    "(on dit aussi *erreur type*, standard error).\n"
    "- Dans une moyenne, une pièce un peu grosse et une pièce un peu petite **se compensent** "
    "en partie : la moyenne bouge moins qu'une pièce seule. Mais pas n fois moins : **√n fois "
    "moins**. Pour diviser la dispersion par 2, il faut 4 fois plus de pièces.\n"
    "- **Théorème central limite** (TCL) : quelle que soit la forme des pièces, la moyenne de "
    "plusieurs pièces suit à peu près une **loi normale**, d'autant mieux que n est grand. "
    "Avec une forme raisonnable, 4 ou 5 pièces suffisent déjà.\n"
    "- Condition : les n pièces sont prises **au même moment** sur une machine stable "
    "(un *sous-groupe rationnel*). Mélanger le début et la fin d'une équipe mélangerait aussi "
    "une éventuelle dérive."
)
# Table calculée : ce que vaut σ_x̄ pour les tailles courantes
table = pd.DataFrame({"n": [1, 2, 3, 4, 5, 10, 25]})
table["σ des moyennes (% de σ)"] = 100 * sigma_of_means(1.0, table["n"].to_numpy())
table["Dispersion divisée par √n"] = np.sqrt(table["n"])
st.dataframe(table, hide_index=True,
             column_config={"σ des moyennes (% de σ)":
                            st.column_config.NumberColumn(format="%.0f %%"),
                            "Dispersion divisée par √n":
                            st.column_config.NumberColumn(format="%.2f")})
st.markdown(
    "**Conséquence pour le chapitre 4.** La tolérance s'applique à **chaque pièce** ; la carte "
    "de contrôle surveille la **moyenne** des 5 pièces. Ses limites sont donc calculées avec "
    "σ/√5, bien plus étroites que la tolérance : ce n'est pas une erreur, c'est ce qui la rend "
    "sensible."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
st.info("Prochaine version : les sous-groupes de 5 pièces de l'autocontrôle de l'atelier, "
        "la dispersion des moyennes comparée à σ/√5, et pourquoi les limites d'une carte X̄ "
        "sont plus étroites que la tolérance.")

footer(CHAPTER)
