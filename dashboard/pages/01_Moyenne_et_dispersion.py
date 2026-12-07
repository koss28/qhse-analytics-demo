"""Chapitre 1 — Moyenne et dispersion.

Question : deux machines ont la même moyenne ; pourquoi l'une fait-elle plus de rebut ?
Calculs : qhse.metrics (indicateurs), qhse.simulation (pièces simulées), qhse.plots (graphiques).
"""

import streamlit as st

from chapters import get_chapter
from qhse import plots
from qhse.metrics import expected_out_of_tolerance_pct, out_of_tolerance_pct, summary_stats
from qhse.simulation import simulate_normal
from ui import (
    block_header,
    chapter_header,
    footer,
    page_setup,
    question_block,
    show_chart,
    simulation_note,
    simulation_seed,
)

CHAPTER = get_chapter(1)
TOL = 10.0            # tolérance ± 10 µm (axe Ø4 ± 0,010 mm)
SIGMA_A = 2.5         # machine A : bien réglée et stable
X_RANGE = (-25.0, 25.0)

page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "Deux tours usinent le même axe **Ø4 ± 0,010 mm**. Sur la feuille de relevés, la "
    "moyenne des diamètres est la même pour les deux, pile au nominal. Pourtant, le tour A "
    "ne rebute presque rien et le tour B envoie régulièrement des pièces à la poubelle.",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    "Le tour A est fixe (bien réglé, σ = 2,5 µm). Réglez le tour B et regardez où tombent "
    "ses pièces par rapport aux limites de tolérance (pointillés rouges)."
)
c1, c2, c3 = st.columns(3)
sigma_b = c1.slider("Dispersion σ du tour B (µm)", 1.0, 8.0, 5.0, 0.5,
                    help="Écart typique entre une pièce et la moyenne de la machine")
shift_b = c2.slider("Décalage de la moyenne du tour B (µm)", -8.0, 8.0, 0.0, 0.5,
                    help="0 = réglé pile au nominal")
n = c3.select_slider("Pièces par tour", [200, 1000, 5000], value=1000)
seed = simulation_seed("ch01")

# A. Simulation : deux tirages indépendants (graines différentes pour A et B)
parts_a = simulate_normal(n, 0.0, SIGMA_A, seed)
parts_b = simulate_normal(n, shift_b, sigma_b, seed + 10_000)

# B. Graphique : un panneau par tour, mêmes classes de 1 µm
fig = plots.histogram_panels({"Tour A": parts_a, "Tour B": parts_b},
                             "écart au nominal (µm)", X_RANGE, 1.0)
plots.add_center(fig, 0)
plots.add_limits(fig, -TOL, TOL)
show_chart(fig)

# C. Les chiffres, côte à côte
for name, parts, sigma, mean in (("Tour A", parts_a, SIGMA_A, 0.0),
                                 ("Tour B", parts_b, sigma_b, shift_b)):
    stats = summary_stats(parts)
    observed = out_of_tolerance_pct(parts, -TOL, TOL)
    expected = expected_out_of_tolerance_pct(mean, sigma, -TOL, TOL)
    cols = st.columns(4)
    cols[0].markdown(f"**{name}**")
    cols[1].metric("Moyenne", f"{stats['mean']:+.1f} µm".replace(".", ","))
    cols[2].metric("Écart-type σ", f"{stats['std']:.1f} µm".replace(".", ","))
    cols[3].metric("Hors tolérance", f"{observed:.1f} %".replace(".", ","),
                   help=f"Attendu en théorie : {expected:.2f} %".replace(".", ","))

st.success(
    "**À retenir.** La moyenne dit **où** la machine vise ; l'écart-type σ dit **si elle tient "
    "la cote**. Deux machines de même moyenne peuvent avoir des taux de rebut très différents."
)
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"\bar{x} = \frac{1}{n}\sum_{i=1}^{n} x_i"
         r"\qquad\qquad"
         r"\sigma = \sqrt{\frac{1}{n-1}\sum_{i=1}^{n}\left(x_i - \bar{x}\right)^2}")
st.markdown(
    "- **Moyenne x̄** : on additionne les mesures et on divise par leur nombre.\n"
    "- **Écart-type σ** : la distance *typique* d'une pièce à la moyenne. On met les écarts "
    "au carré (sinon les écarts positifs et négatifs s'annulent), on en fait la moyenne, puis "
    "on prend la racine pour revenir en µm. On divise par *n − 1* et non *n* parce qu'on "
    "estime la dispersion de la machine à partir de quelques pièces seulement."
)
st.markdown(
    "Pour une machine « normale » (courbe en cloche), σ suffit à prévoir le rebut : "
    "**99,7 % des pièces tombent entre x̄ − 3σ et x̄ + 3σ**. Si la tolérance est plus étroite "
    "que ± 3σ, des pièces sortent forcément. Le pourcentage attendu hors tolérance vaut :"
)
st.latex(r"p = \Phi\!\left(\frac{LT_{inf}-\bar{x}}{\sigma}\right) + "
         r"1 - \Phi\!\left(\frac{LT_{sup}-\bar{x}}{\sigma}\right)")
st.caption("Φ : la loi normale « centrée réduite » (tables statistiques, ou scipy.stats.norm). "
           "LT : limites de tolérance.")

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
st.info("Prochaine version : les 12 machines de l'atelier, leurs moyennes et leurs σ, et les "
        "deux tours qui illustrent cette question dans les vraies données.")

footer(CHAPTER)
