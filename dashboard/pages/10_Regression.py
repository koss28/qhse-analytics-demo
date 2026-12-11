"""Chapitre 10 — Régression.

Question : de combien le rebut augmente-t-il à chaque équipe depuis le changement d'outil ?
Calculs : qhse.metrics (droite des moindres carrés, fourchette de la pente, R², résidus,
moyennes par tranche), qhse.simulation (équipes simulées : usure de l'outil -> rebut),
qhse.plots (nuage + droite).
Données (bloc 4, prochaine session) : rebut par équipe et équipes depuis le changement
d'outil ; courbe d'apprentissage d'un nouvel opérateur.
"""

import streamlit as st

from chapters import get_chapter
from qhse import plots
from qhse.metrics import linear_regression, linear_residuals, mean_by_band
from qhse.simulation import simulate_regression, true_trend
from ui import (
    block_header,
    chapter_header,
    footer,
    fr,
    fr_p,
    page_setup,
    question_block,
    show_chart,
    simulation_note,
    simulation_seed,
)

CHAPTER = get_chapter(10)
X_MAX = 12            # équipes depuis le changement d'outil : 0 (outil neuf) à 12
NEW_TOOL_SCRAP = 0.6  # rebut à outil neuf (%), comme une machine de l'atelier
BANDS = 3             # résidus résumés en début / milieu / fin
BAND_NAMES = ["début", "milieu", "fin"]
ALPHA = 0.05
LOW_R2 = 0.3          # en dessous : « beaucoup de bruit autour de la droite »
X_TITLE = "équipes depuis le changement d'outil"


def p_text(p: float) -> str:
    """« p = 0,012 » ou « p < 0,001 » (jamais « p = < 0,001 »)."""
    return f"p {fr_p(p)}" if p < 0.001 else f"p = {fr_p(p)}"


page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "Le régleur le sait : un outil neuf coupe net, un outil usé fait des bavures et des cotes "
    "limites. Mais **de combien** le rebut monte-t-il à chaque équipe ? La réponse fixe la "
    "fréquence de changement d'outil : trop tôt, on jette des outils encore bons ; trop "
    "tard, on jette des pièces. Le chapitre 5 disait « ça monte ensemble » (r) ; ici, on "
    "veut un **chiffre** : la pente.",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    "Chaque point est une **équipe** simulée : en x, le nombre d'équipes travaillées depuis le "
    "dernier changement d'outil ; en y, le taux de rebut de l'équipe. On choisit le **vrai** "
    "effet de l'usure et le **bruit** d'une équipe à l'autre (quelques pièces de plus ou de "
    "moins, par hasard), puis on regarde ce que la droite retrouve."
)
c1, c2 = st.columns(2)
slope_true = c1.slider("Vraie pente : rebut ajouté à chaque équipe (points de %)",
                       0.0, 0.15, 0.07, 0.01)
noise = c2.slider("Bruit d'une équipe à l'autre (σ, points de %)", 0.05, 0.6, 0.3, 0.05)
c3, c4 = st.columns(2)
n = c3.select_slider("Équipes observées", [30, 100, 500], value=100)
shape = c4.radio("Forme du vrai lien", ["droite", "courbe"], horizontal=True,
                 format_func=lambda s: {"droite": "en ligne droite",
                                        "courbe": "courbe : l'effet plafonne"}[s])
seed = simulation_seed("ch10")

# A. Simulation et droite ajustée
x, y = simulate_regression(n, slope_true, noise, NEW_TOOL_SCRAP, X_MAX, shape, seed)
fit = linear_regression(x, y)
ends = [0, X_MAX]
fig = plots.scatter(x, y, X_TITLE, "rebut de l'équipe (%)")
plots.add_trend(fig, ends, [fit["intercept"] + fit["slope"] * e for e in ends],
                "droite ajustée")
grid = [X_MAX * i / 48 for i in range(49)]
plots.add_trend(fig, grid, true_trend(grid, slope_true, NEW_TOOL_SCRAP, X_MAX, shape),
                "vrai lien (simulé)", color=plots.TEXT_SECONDARY, dash=True)
show_chart(fig)
proven = fit["p_value"] < ALPHA
cols = st.columns(3)
cols[0].metric("Pente retrouvée", f"{fr(fit['slope'], 3, sign=True)} pt / équipe",
               help=f"Fourchette à 95 % : {fr(fit['slope_low'], 3)} à "
                    f"{fr(fit['slope_high'], 3)} ; {p_text(fit['p_value'])}")
cols[1].metric("R²", f"{fr(100 * fit['r2'], 0)} %",
               help="Part des écarts de rebut entre équipes expliquée par la droite")
cols[2].metric("Rebut à outil neuf (droite)", f"{fr(fit['intercept'], 2)} %",
               help=f"Vrai : {fr(NEW_TOOL_SCRAP, 2)} %")

# B. Lire la pente, puis le R²
st.markdown(
    f"La droite dit : chaque équipe ajoute **{fr(fit['slope'], 3)} point** de rebut "
    f"(fourchette à 95 % : {fr(fit['slope_low'], 3)} à {fr(fit['slope_high'], 3)}), soit "
    f"**{fr(fit['slope'] * X_MAX, 2, sign=True)} point** après {X_MAX} équipes. "
    + (f"{p_text(fit['p_value'])} : la hausse est **démontrée**." if proven else
       f"{p_text(fit['p_value'])} : **pas de preuve** d'une pente, la fourchette contient 0.")
)
if proven and fit["r2"] < LOW_R2:
    st.info(
        f"R² = {fr(100 * fit['r2'], 0)} % seulement, et pourtant la pente est démontrée. Le R² "
        "ne mesure pas la **force de l'effet**, mais la part du **bruit** qui reste : chaque "
        "équipe a ses aléas, l'usure n'en explique qu'une partie. Avec beaucoup d'équipes, un "
        "effet réel se démontre même noyé dans le bruit."
    )
elif slope_true == 0:
    st.info(
        "Ici l'usure n'a **aucun** effet : la droite trouve quand même une pente, car le "
        "hasard ne tombe jamais exactement à plat. C'est la fourchette (qui contient 0) qui "
        "dit de ne pas y croire. Une fois sur 20, au seuil de 5 %, le hasard seul donnera "
        "une pente « démontrée » (chapitre 7)."
    )
elif not proven:
    st.warning(
        f"La vraie pente vaut pourtant {fr(slope_true, 2)} point par équipe : avec {n} équipes "
        "et ce bruit, la droite ne peut pas la distinguer de 0. Plus d'équipes, ou moins de "
        "bruit (une mesure plus fine), resserrent la fourchette."
    )

# C. Les résidus : ce que la droite n'explique pas
st.markdown("##### Les résidus : ce que la droite n'explique pas")
st.markdown(
    "Un **résidu** est l'écart vertical entre un point et la droite. Si la droite décrit bien "
    "le lien, les résidus sont un nuage sans forme autour de 0, partout. Pour lire leur "
    f"forme malgré le bruit, on fait leur moyenne en {BANDS} tranches d'équipes."
)
residuals = linear_residuals(y, x)
bands = mean_by_band(x, residuals, BANDS)
fig = plots.scatter(x, residuals, X_TITLE, "résidu (points de %)", height=280)
plots.add_center(fig, 0, "0", axis="y")
plots.add_trend(fig, (bands["x_low"] + bands["x_high"]) / 2, bands["mean"],
                "moyenne par tranche")
show_chart(fig)
cols = st.columns(BANDS)
for col, name, (_, band) in zip(cols, BAND_NAMES, bands.iterrows()):
    col.metric(f"Résidu moyen, {name}", fr(band["mean"], 3, sign=True),
               help=f"Équipes {fr(band['x_low'], 1)} à {fr(band['x_high'], 1)} depuis le "
                    f"changement d'outil ({int(band['n'])} points)")
if shape == "courbe":
    st.warning(
        "Le vrai lien est **courbe** : le rebut monte vite sur les premières équipes, puis "
        "plafonne. La droite passe sous les points au milieu et au-dessus aux deux bouts : "
        "les résidus forment un **arc** (− + −). La pente moyenne cache alors l'essentiel : "
        "les premières équipes comptent bien plus que les dernières."
    )
else:
    st.markdown(
        "Ici le vrai lien est une droite : les moyennes par tranche restent proches de 0. "
        "Passez la forme sur « courbe » pour voir ce que la droite manque."
    )
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"\hat{y} = a + b\,x \qquad "
         r"b = \frac{\sum (x_i - \bar{x})(y_i - \bar{y})}{\sum (x_i - \bar{x})^2} \qquad "
         r"a = \bar{y} - b\,\bar{x}")
st.markdown(
    "- **b, la pente** : de combien y change quand x augmente de 1 (ici : rebut ajouté par "
    "équipe). Même numérateur que le r du chapitre 5, mais divisé par la dispersion de x "
    "seulement : b garde les **unités** (points de % par équipe), r n'en a pas.\n"
    "- **a, l'ordonnée à l'origine** : la valeur de la droite en x = 0 (outil neuf).\n"
    "- **Moindres carrés** : parmi toutes les droites possibles, celle qui rend la somme des "
    "résidus² la plus petite."
)
st.latex(r"R^2 = 1 - \frac{\sum (y_i - \hat{y}_i)^2}{\sum (y_i - \bar{y})^2} = r^2"
         r"\qquad\qquad b \pm t_{n-2}\,\frac{s}{\sqrt{\sum (x_i - \bar{x})^2}}")
st.markdown(
    "- **R²** : la part de la variation de y que la droite explique (0 à 100 %). C'est le r "
    "du chapitre 5 au carré. Il dit combien il reste de bruit, **pas** si l'effet est grand "
    "ni s'il est démontré.\n"
    "- **Fourchette de la pente** : s est l'écart-type des résidus ; t vient de la loi de "
    "Student (chapitre 6) avec n − 2 degrés de liberté (on a estimé a et b). Plus il y a de "
    "points et plus les x sont étalés, plus la fourchette est étroite.\n"
    "- **Trois vérifications avant de croire une droite** : regarder le nuage ; regarder les "
    "résidus (pas d'arc, pas d'entonnoir qui s'ouvre) ; ne pas prolonger la droite au-delà "
    "des x observés (rien ne dit que le rebut continue de monter après 12 équipes)."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
st.info("Prochaine version : le rebut des machines en fonction des équipes depuis le "
        "changement d'outil, et la courbe d'apprentissage d'un nouvel opérateur.")

footer(CHAPTER)
