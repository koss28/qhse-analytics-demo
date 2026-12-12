"""Chapitre 6 — Intervalle de confiance (loi de Student).

Question : avec si peu de données, quelle confiance accorder à un taux de rebut ou à un Cpk ?
Calculs : qhse.metrics (valeur critique t / z, intervalle de la moyenne, couverture),
qhse.simulation (échantillons de pièces), qhse.plots (intervalles, courbes) ;
données : qhse.metrics (fourchette d'un taux de rebut, Wilson), qhse.spc (fourchette du Cpk).
"""

import numpy as np
import pandas as pd
import streamlit as st

from chapters import get_chapter
from loader import load_measurements, load_tables
from qhse import plots
from qhse.choices import OLD_MACHINE
from qhse.metrics import (
    coverage_pct,
    critical_value,
    daily_scrap,
    mean_ci_table,
    scrap_ci_by_post,
    t_vs_normal_density,
)
from qhse.simulation import simulate_subgroups
from qhse.spc import CPK_TARGET, capability_ci_table
from ui import (
    block_header,
    chapter_header,
    common_mistake,
    data_note,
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
# Périodes d'observation du rebut (dates incluses / exclues) ; None = les 2 ans
PERIODS = {
    "une semaine": ("2025-01-06", "2025-01-11"),
    "un mois": ("2025-01-01", "2025-02-01"),
    "deux ans": None,
}
# Taille de l'étude de capabilité ; 0 = toutes les pièces des 2 ans
STUDY_SIZES = {25: "25 pièces", 50: "50 pièces", 125: "125 pièces", 0: "toutes (2 ans)"}


@st.cache_data(show_spinner=False)
def machine_scrap_ci(period: str) -> pd.DataFrame:
    """Rebut des 12 machines sur la période choisie, avec fourchette de Wilson."""
    t = load_tables()
    daily = daily_scrap(t["shift_reports"], t["defect_counts"])
    machines = daily.index.get_level_values("workstation_id").str.startswith("M")
    daily = daily[machines]
    if PERIODS[period] is not None:
        start, end = (pd.Timestamp(d) for d in PERIODS[period])
        dates = daily.index.get_level_values("date")
        daily = daily[(dates >= start) & (dates < end)]
    return scrap_ci_by_post(daily)


@st.cache_data(show_spinner=False)
def machine_cpk_ci(n_pieces: int) -> pd.DataFrame:
    """Cpk du diamètre 1 sur les n premières pièces de chaque machine (0 = toutes)."""
    m = load_measurements()
    own = m[m["measured_by_ws"] == m["origin_workstation_id"]].sort_values("measured_at")
    return capability_ci_table(own, "d1_pos", "origin_workstation_id", "report_id", -1, 1,
                               n_pieces or None)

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

# A. Le taux de rebut de M12 : la fourchette dépend de la durée observée
st.markdown(f"##### Le rebut de {OLD_MACHINE} est-il vraiment plus élevé ?")
st.markdown(
    f"Au chapitre 1, {OLD_MACHINE} faisait deux fois plus de rebut que les autres machines. "
    "Mais sur combien de pièces ? Choisissez la durée observée : la fourchette (95 %, méthode "
    "de Wilson, adaptée aux petits pourcentages) dit ce que ces pièces permettent d'affirmer."
)
period = st.radio("Période observée", list(PERIODS), index=1, horizontal=True)
scrap = machine_scrap_ci(period)
show_chart(plots.ci_ranking(scrap.index, scrap["pct"], scrap["low_pct"], scrap["high_pct"],
                            "rebut (%) et fourchette à 95 %", highlight=[OLD_MACHINE]))
old = scrap.loc[OLD_MACHINE]
others = scrap.drop(OLD_MACHINE)
separated = old["low_pct"] > others["high_pct"].max()
cols = st.columns(3)
cols[0].metric(f"Rebut {OLD_MACHINE}", f"{fr(old['pct'], 2)} %",
               help=f"{fr(old['scrap'], 0)} pièces sur {fr(old['produced'], 0)}")
cols[1].metric("Fourchette à 95 %", f"{fr(old['low_pct'], 2)} – {fr(old['high_pct'], 2)} %")
cols[2].metric("Pièces produites", fr(old["produced"], 0))
if separated:
    st.success(
        f"Sur « {period} », la fourchette de {OLD_MACHINE} commence à "
        f"{fr(old['low_pct'], 2)} % : au-dessus de la plus haute des autres "
        f"({fr(others['high_pct'].max(), 2)} %). **{OLD_MACHINE} fait vraiment plus de "
        "rebut**, ce n'est pas le hasard des pièces observées."
    )
else:
    st.warning(
        f"Sur « {period} », la fourchette de {OLD_MACHINE} ({fr(old['low_pct'], 2)} à "
        f"{fr(old['high_pct'], 2)} %) chevauche celles d'autres machines : avec si peu de "
        f"pièces, on **ne peut pas** encore dire que {OLD_MACHINE} est pire. Il faut observer "
        "plus longtemps."
    )

# B. Le Cpk d'une étude courte
st.markdown("##### Le Cpk d'une étude de lancement : 25 pièces suffisent-elles ?")
st.markdown(
    "Un client demande souvent un Cpk sur les **premières pièces** d'une machine. Voici le Cpk "
    "du diamètre 1 de chaque machine calculé sur ses n premières pièces mesurées, avec sa "
    f"fourchette à 95 %. La ligne marque l'objectif {fr(CPK_TARGET, 2)}."
)
n_pieces = st.select_slider("Pièces de l'étude", list(STUDY_SIZES), value=25,
                            format_func=lambda k: STUDY_SIZES[k])
caps = machine_cpk_ci(n_pieces)
fig = plots.ci_ranking(caps["origin_workstation_id"], caps["cpk"], caps["cpk_low"],
                       caps["cpk_high"], "Cpk et fourchette à 95 %")
plots.add_center(fig, CPK_TARGET, f"objectif {fr(CPK_TARGET, 2)}")
show_chart(fig)
counts = caps["verdict"].value_counts()
cols = st.columns(3)
cols[0].metric("Capables (prouvé)", int(counts.get("capable", 0)),
               help="Toute la fourchette au-dessus de l'objectif")
cols[1].metric("Indécis", int(counts.get("indécis", 0)),
               help="La fourchette contient l'objectif : plus de pièces nécessaires")
cols[2].metric("Non capables (prouvé)", int(counts.get("non capable", 0)))
widths = (caps["cpk_high"] - caps["cpk_low"]) / 2
st.markdown(
    f"Avec **{STUDY_SIZES[n_pieces]}**, la fourchette d'un Cpk fait **± "
    f"{fr(widths.min(), 2)} à ± {fr(widths.max(), 2)}** : {int(counts.get('indécis', 0))} "
    f"machines sur {len(caps)} restent indécises. Un Cpk de 1,4 annoncé sur 25 pièces peut "
    "cacher une machine à 1,0 comme une machine à 1,8."
)
full = machine_cpk_ci(0).set_index("origin_workstation_id")["cpk"]
study = caps.set_index("origin_workstation_id")
outside = study[(full < study["cpk_low"]) | (full > study["cpk_high"])]
if n_pieces and not outside.empty:
    names = ", ".join(f"{m} ({fr(study.loc[m, 'cpk'], 2)} sur l'étude, {fr(full[m], 2)} sur "
                      "2 ans)" for m in outside.index)
    st.info(
        f"Attention : pour {names}, le Cpk de 2 ans tombe **hors** de la fourchette de "
        "l'étude. La fourchette ne couvre que le hasard du tirage des pièces ; elle ne voit pas "
        "que la machine change ensuite (usure, réglages, autres pièces). Une étude courte ne "
        "remplace pas le suivi (cartes du chapitre 4, Pp du chapitre 2)."
    )
data_note()
common_mistake(
    "Annoncer « Cpk = 1,45, capable » sur 25 pièces sans fourchette. Toujours donner le "
    "nombre de pièces et la fourchette, et ne dire « capable » que si **toute** la fourchette "
    "est au-dessus de l'objectif."
)

footer(CHAPTER)
