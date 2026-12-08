"""Chapitre 7 — Tests et p-value.

Question : les accidents sont-ils plus fréquents en fin d'équipe, ou est-ce le hasard ?
Calculs : qhse.metrics (test de Welch / Mann-Whitney, écarts sous H0 par permutation, p-value),
qhse.simulation (deux groupes de pièces, taux de détection), qhse.plots.
"""

import streamlit as st

from chapters import get_chapter
from qhse import plots
from qhse.metrics import permutation_differences, permutation_p_value, two_sample_test
from qhse.simulation import simulate_detection_rate, simulate_two_groups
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

CHAPTER = get_chapter(7)
SIGMA = 3.0          # dispersion des pièces (µm)
N_PERMUTATIONS = 5000
N_RUNS = 2000        # comparaisons simulées pour le taux de détection
ALPHAS = [0.01, 0.05, 0.10]

page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "Deux groupes diffèrent presque toujours un peu : les équipes du matin et de l'après-midi, "
    "les pièces avant et après un changement de fournisseur… La question n'est pas « y a-t-il "
    "un écart ? » mais « cet écart est-il **plus grand que ce que le hasard fabrique tout "
    "seul** ? ». C'est le rôle d'un test.",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    f"On mesure le diamètre de n pièces **avant** (A) et n pièces **après** (B) un changement "
    f"de fournisseur de barres (σ = {fr(SIGMA, 0)} µm). Ici, on choisit le **vrai** effet du "
    "changement ; le test, lui, ne voit que les pièces."
)
c1, c2, c3 = st.columns(3)
effect = c1.slider("Vrai effet du changement (µm)", 0.0, 4.0, 1.5, 0.5)
n = c2.select_slider("Pièces par groupe", [5, 10, 20, 50, 100], value=10)
alpha = c3.select_slider("Seuil α", ALPHAS, value=0.05,
                         format_func=lambda a: f"{fr(100 * a, 0)} %",
                         help="Risque accepté de crier à l'effet alors qu'il n'y en a pas")
seed = simulation_seed("ch07")

# A. Les deux groupes et le test
a, b = simulate_two_groups(n, effect, SIGMA, 0.0, seed)
test = two_sample_test(a, b)
show_chart(plots.histogram_panels({"A : avant": a, "B : après": b},
                                  "écart au nominal (µm)", (-12.0, 14.0), 1.0, 130))
significant = test["p_value"] < alpha
cols = st.columns(3)
cols[0].metric("Écart observé B − A", f"{fr(test['diff'], 2, sign=True)} µm",
               help=f"Vrai effet choisi : {fr(effect, 1)} µm")
cols[1].metric("p-value", fr_p(test["p_value"]))
cols[2].metric("Décision", "✅ effet significatif" if significant else "— pas de preuve",
               help=f"Significatif si p < α = {fr(100 * alpha, 0)} %")

# B. La p-value sur les doigts : ce que fait le hasard seul
st.markdown("##### D'où vient la p-value ?")
st.markdown(
    f"Si le changement n'avait **aucun** effet, les étiquettes « avant » et « après » ne "
    f"voudraient rien dire. On mélange donc les {2 * n} pièces, on refait deux groupes au "
    f"hasard, et on note l'écart ; {fr(N_PERMUTATIONS, 0)} fois. Voici les écarts que le "
    "**hasard seul** produit :"
)
null = permutation_differences(a, b, N_PERMUTATIONS, seed)
p_perm = permutation_p_value(test["diff"], null)
fig = plots.histogram(null, "écart B − A si le changement n'a aucun effet (µm)", 50,
                      plots.MUTED, "mélanges", height=260)
plots.add_center(fig, abs(test["diff"]), "observé")
plots.add_center(fig, -abs(test["diff"]), "−observé")
show_chart(fig)
st.markdown(
    f"Seuls **{fr(100 * p_perm, 1)} %** des mélanges donnent un écart au moins aussi grand que "
    f"celui observé ({fr(abs(test['diff']), 2)} µm, d'un côté ou de l'autre) : c'est la "
    f"**p-value** (le test de Welch donne {fr(100 * test['p_value'], 1)} %, presque pareil). "
    + ("C'est rare : le hasard explique mal cet écart." if significant else
       "Le hasard fait souvent aussi bien : cet écart ne prouve rien.")
)

# C. Sur beaucoup d'essais : fausses alertes et puissance
st.markdown("##### Et si on refaisait l'essai 2 000 fois ?")
detected = simulate_detection_rate(n, effect, SIGMA, alpha, N_RUNS, seed)
false_alarms = simulate_detection_rate(n, 0.0, SIGMA, alpha, N_RUNS, seed)
cols = st.columns(2)
cols[0].metric(f"Effet de {fr(effect, 1)} µm détecté", f"{fr(detected, 0)} % des essais",
               help="La puissance du test (si l'effet est nul : les fausses alertes)")
cols[1].metric("Fausses alertes (effet nul)", f"{fr(false_alarms, 1)} %",
               help=f"≈ α = {fr(100 * alpha, 0)} % par construction")
if effect > 0 and significant and detected < 50:
    st.warning(
        f"Ce tirage est significatif, mais le test ne voit cet effet que dans "
        f"**{fr(detected, 0)} %** des essais : on a eu de la chance. Et l'écart observé "
        f"({fr(test['diff'], 1)} µm) **exagère** sans doute le vrai effet "
        f"({fr(effect, 1)} µm) : avec peu de pièces, seuls les écarts gonflés par le hasard "
        "passent le seuil."
    )
elif effect > 0 and not significant:
    st.info(
        f"L'effet existe ({fr(effect, 1)} µm), mais avec {n} pièces par groupe le test ne le "
        f"voit que dans {fr(detected, 0)} % des essais. « Pas de preuve » ne veut pas dire "
        "« pas d'effet » : augmentez le nombre de pièces."
    )
elif effect == 0:
    st.info(
        f"Il n'y a aucun effet, et pourtant le test crie « significatif » dans "
        f"{fr(false_alarms, 1)} % des essais : c'est α, le prix accepté. Faites 20 tests sur du "
        "bruit, et vous en trouverez un « significatif » : c'est le piège des tests multiples "
        "(prochaine version de ce chapitre)."
    )
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"t = \frac{\bar{x}_B - \bar{x}_A}{\sqrt{\dfrac{s_A^2}{n_A} + \dfrac{s_B^2}{n_B}}}")
st.markdown(
    "- En haut : l'**écart** entre les deux moyennes. En bas : le **bruit** attendu sur cet "
    "écart (chapitre 3 : chaque moyenne a une dispersion s/√n). t compte combien de « bruits » "
    "tient l'écart.\n"
    "- La **p-value** est la probabilité, si H0 (« aucun effet ») est vraie, d'obtenir un t au "
    "moins aussi grand. Ce **n'est pas** la probabilité que H0 soit vraie.\n"
    "- **α** (souvent 5 %) est fixé **avant** de regarder : c'est le taux de fausses alertes "
    "qu'on accepte. p < α → « significatif ».\n"
    "- Significatif ne veut pas dire **important** : avec 10 000 pièces, un écart de 0,1 µm "
    "devient significatif. Toujours regarder la taille de l'écart (et sa fourchette, "
    "chapitre 6).\n"
    "- **Mann-Whitney** fait la même chose avec les **rangs** au lieu des valeurs : pour des "
    "comptages, des données asymétriques ou avec des points aberrants."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
st.info("Prochaine version : la fin d'équipe et les accidents, les accidents autour des "
        "réparations, et l'effet de la consignation (LOTO).")

footer(CHAPTER)
