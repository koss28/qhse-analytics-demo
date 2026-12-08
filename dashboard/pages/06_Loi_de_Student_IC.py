"""Chapitre 6 — Intervalle de confiance (loi de Student).

Question : avec si peu de données, quelle confiance accorder à un taux de rebut ou à un Cpk ?
Calculs : qhse.metrics (valeur critique t / z, intervalle de la moyenne, couverture),
qhse.simulation (échantillons de pièces), qhse.plots (intervalles, courbes).
"""

import numpy as np
import pandas as pd
import streamlit as st

from chapters import get_chapter
from qhse import plots
from qhse.metrics import coverage_pct, critical_value, mean_ci_table, t_vs_normal_density
from qhse.simulation import simulate_subgroups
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

CHAPTER = get_chapter(6)
TRUE_MEAN, SIGMA = 0.0, 3.0  # machine simulée : écart au nominal (µm)
N_SAMPLES = 50               # intervalles affichés
N_LONG_RUN = 10_000          # tirages pour la couverture « à long terme »
LEVELS = [0.80, 0.90, 0.95, 0.99]

page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "Après un réglage, on mesure 5 pièces : moyenne + 2 µm. Le réglage est-il vraiment "
    "décalé de 2 µm, ou est-ce le hasard des 5 pièces ? Un chiffre seul ne le dit pas. Il "
    "faut une **fourchette** : « la vraie moyenne est entre … et … », avec un niveau de "
    "confiance annoncé.",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    f"On connaît ici la **vraie moyenne** de la machine (μ = {fr(TRUE_MEAN, 0)} µm, σ = "
    f"{fr(SIGMA, 0)} µm). On tire {N_SAMPLES} fois n pièces et on calcule à chaque fois une "
    "fourchette. Une fourchette « réussie » contient μ ; une fourchette **rouge** la manque."
)
c1, c2 = st.columns(2)
n = c1.slider("Pièces par échantillon n", 2, 30, 5)
level = c2.select_slider("Niveau de confiance", LEVELS, value=0.95,
                         format_func=lambda v: f"{fr(100 * v, 0)} %")
use_z = st.toggle("Utiliser la loi normale (z) au lieu de la loi de Student (t)",
                  help="L'erreur fréquente : prendre 1,96 quel que soit le nombre de pièces")
method = "z" if use_z else "t"
seed = simulation_seed("ch06")

# A. 50 échantillons et leurs intervalles
samples = simulate_subgroups(N_SAMPLES, n, "normale", TRUE_MEAN, SIGMA, seed)
intervals = mean_ci_table(samples, level, method)
hit = (intervals["low"] <= TRUE_MEAN) & (intervals["high"] >= TRUE_MEAN)
show_chart(plots.interval_chart(intervals["mean"], intervals["low"], intervals["high"], hit,
                                TRUE_MEAN, "vraie moyenne μ", "écart au nominal (µm)"))

# B. Couverture : sur ces 50, et sur 10 000 tirages
long_run = simulate_subgroups(N_LONG_RUN, n, "normale", TRUE_MEAN, SIGMA, seed + 1)
coverage = {m: coverage_pct(mean_ci_table(long_run, level, m), TRUE_MEAN) for m in ("t", "z")}
cols = st.columns(3)
cols[0].metric("Contiennent μ (sur ces 50)", f"{int(hit.sum())} / {N_SAMPLES}")
cols[1].metric(f"À long terme, avec {method}", f"{fr(coverage[method], 1)} %",
               help=f"Sur {fr(N_LONG_RUN, 0)} tirages ; promis : {fr(100 * level, 0)} %")
half_width = (intervals["high"] - intervals["low"]).mean() / 2
cols[2].metric("Largeur moyenne", f"± {fr(half_width, 2)} µm")

# C. Ce qu'il faut voir
if use_z and coverage["z"] < 100 * level - 2:
    st.error(
        f"⛔ Avec z et seulement {n} pièces, la fourchette ne contient μ que **"
        f"{fr(coverage['z'], 0)} % du temps** au lieu des {fr(100 * level, 0)} % annoncés : "
        "elle est trop étroite. s, estimé sur peu de pièces, est souvent trop petit ; la loi de "
        "Student (t) élargit la fourchette pour compenser."
    )
else:
    st.success(
        f"Avec {'t' if method == 't' else 'z'}, environ **{fr(coverage[method], 0)} %** des "
        f"fourchettes contiennent μ, comme promis ({fr(100 * level, 0)} %). Plus de pièces = "
        "fourchette plus **étroite** (÷ √n) ; plus de confiance = fourchette plus **large**."
    )
st.caption(f"Pour comparer, à n = {n} et {fr(100 * level, 0)} % : t tient "
           f"{fr(coverage['t'], 1)} %, z seulement {fr(coverage['z'], 1)} %.")
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"\bar{x} \pm t_{n-1}\ \frac{s}{\sqrt{n}}")
st.markdown(
    "- **x̄** : moyenne des n pièces ; **s / √n** : dispersion d'une moyenne de n pièces "
    "(chapitre 3), avec s estimé sur ces mêmes pièces.\n"
    "- **t** : combien de ces écarts prendre de chaque côté. Il vient de la **loi de "
    "Student**, une cloche aux bords plus épais que la loi normale, parce que s lui-même "
    "est incertain quand n est petit. Il dépend de n − 1 (les *degrés de liberté*).\n"
    "- Lecture correcte : « avec cette méthode, 95 % des fourchettes contiennent la vraie "
    "valeur ». La vraie moyenne ne bouge pas ; c'est la fourchette qui change à chaque tirage."
)
# Courbes : Student à n − 1 ddl contre loi normale
curves = t_vs_normal_density(np.linspace(-5, 5, 201), n)
fig = plots.line_chart(curves["x"], {f"Student, n = {n} ({n - 1} ddl)": curves["student"],
                                     "loi normale": curves["normal"]},
                       "écarts-types", "densité", height=260)
show_chart(fig)
# Table calculée des valeurs critiques au niveau choisi
sizes = [2, 3, 5, 10, 30]
st.dataframe(pd.DataFrame({
    "n pièces": [str(k) for k in sizes] + ["très grand (loi normale)"],
    f"t ({fr(100 * level, 0)} %)": [critical_value(level, k) for k in sizes]
    + [critical_value(level, 2, "z")],
}), hide_index=True,
    column_config={f"t ({fr(100 * level, 0)} %)": st.column_config.NumberColumn(format="%.2f")})
st.caption("Quand n grandit, t rejoint la valeur de la loi normale (dernière ligne). Avec 2 ou "
           "3 pièces, la fourchette honnête est très large.")

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
st.info("Prochaine version : la fourchette du taux de rebut de M12 et celle du Cpk des "
        "machines, selon le nombre de pièces mesurées.")

footer(CHAPTER)
