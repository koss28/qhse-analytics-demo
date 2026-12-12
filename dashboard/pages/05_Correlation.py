"""Chapitre 5 — Corrélation.

Question : le rebut monte-t-il vraiment avant une panne ?
Calculs : qhse.metrics (r de Pearson, r de Spearman, corrélation à facteur égal),
qhse.simulation (paires corrélées, points aberrants, facteur caché), qhse.plots (nuage).
Données : rebut par jour autour des pannes, pannes et rebut par poste, blessures par jour.
"""

import numpy as np
import pandas as pd
import streamlit as st

from chapters import get_chapter
from loader import load_tables
from qhse import plots
from qhse.choices import OLD_MACHINE
from qhse.metrics import (
    correlation,
    daily_scrap,
    event_study,
    linear_residuals,
    partial_correlation,
    scrap_rate_pct,
    weekday_profile,
)
from qhse.simulation import add_outliers, simulate_confounded, simulate_correlated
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

CHAPTER = get_chapter(5)
N_CONFOUNDED = 200  # équipes simulées pour l'exemple du facteur caché
BEFORE, AFTER = 10, 5  # jours ouvrés regardés avant / après une panne
PEAK_WINDOW = 8        # jours avant la casse résumés dans le texte


@st.cache_data(show_spinner="Rebut autour des pannes…")
def scrap_around_breakdowns() -> dict[str, pd.DataFrame]:
    """Étude d'événement : casses de broche (registre) et autres pannes."""
    t = load_tables()
    daily = daily_scrap(t["shift_reports"], t["defect_counts"])
    events = t["maintenance_events"]
    pannes = events[events["kind"] == "panne"].assign(
        date=lambda e: e["start_at"].dt.tz_localize(None).dt.normalize())
    spindle = pannes["parts_replaced"] == "broche"
    return {"spindle": event_study(daily, pannes[spindle], BEFORE, AFTER),
            "other": event_study(daily, pannes[~spindle], BEFORE, AFTER)}


@st.cache_data(show_spinner=False)
def posts_pannes_scrap() -> pd.DataFrame:
    """Par poste qui fabrique : pannes en 2 ans, taux de rebut, type et année de mise en service."""
    t = load_tables()
    scrap = scrap_rate_pct(t["shift_reports"], t["defect_counts"])
    events = t["maintenance_events"]
    pannes = events[events["kind"] == "panne"].groupby("workstation_id").size()
    info = t["workstations"].set_index("workstation_id")[["ws_type", "commissioning_year"]]
    return pd.DataFrame({"scrap_pct": scrap,
                         "pannes": pannes.reindex(scrap.index, fill_value=0)}).join(info)


@st.cache_data(show_spinner=False)
def injuries_by_weekday() -> tuple[pd.DataFrame, float]:
    """Blessures (événement avec une victime) par jour ouvré, selon le jour de la semaine."""
    t = load_tables()
    safety = t["safety_events"]
    return weekday_profile(safety.loc[safety["victim_id"].notna(), "occurred_at"],
                           t["shift_reports"]["date"])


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
tables = load_tables()

# A. Le rebut monte-t-il avant une panne ? (étude d'événement)
st.markdown("##### Le rebut monte-t-il avant une panne ?")
st.markdown(
    f"On aligne toutes les pannes sur le même jour 0 et on regarde le rebut du poste les "
    f"{BEFORE} jours ouvrés d'avant et les {AFTER} d'après, comparé à son rebut habituel "
    "(1 = habituel). Deux groupes : les **casses de broche** (registre de maintenance) et "
    "**toutes les autres pannes** (fuites, courroies, capteurs…)."
)
study = scrap_around_breakdowns()
spindle, other = study["spindle"], study["other"]
fig = plots.line_chart(spindle["k"], {
    f"casses de broche ({int(spindle['events'].max())})": spindle["ratio"],
    f"autres pannes ({int(other['events'].max())})": other["ratio"],
}, "jours ouvrés avant (−) / après (+) la panne", "rebut / rebut habituel", markers=True)
plots.add_center(fig, 1.0, "habituel", axis="y")
plots.add_center(fig, 0, "panne")
show_chart(fig)
before = spindle[spindle["k"].between(-PEAK_WINDOW, -1)]["ratio"]
st.markdown(
    f"Avant une **casse de broche**, le rebut est **{fr(before.min(), 1)} à "
    f"{fr(before.max(), 1)} fois** l'habituel pendant les {PEAK_WINDOW} jours qui précèdent ; "
    f"avant les **autres pannes**, il reste à {fr(other['ratio'].min(), 2)}–"
    f"{fr(other['ratio'].max(), 2)} : aucun signe. Le régleur a raison… pour une seule panne : "
    "celle qui vient de l'**usure de l'outil** (chapitre 4). Et l'ordre dans le temps (le rebut "
    "monte **avant**) exclut la « cause à l'envers »."
)

# B. Plus de pannes, plus de rebut ? Le poids d'une seule machine
st.markdown("##### Plus de pannes, plus de rebut ? Le poids d'une seule machine")
posts = posts_pannes_scrap()
machines = posts[posts["ws_type"] == "machine"]
fig = plots.scatter(posts["pannes"], posts["scrap_pct"], "pannes en 2 ans", "rebut (%)",
                    highlight=posts.index == OLD_MACHINE, highlight_name=OLD_MACHINE)
show_chart(fig)
without = machines.drop(OLD_MACHINE)
r_all = correlation(posts["pannes"], posts["scrap_pct"])
r_machines = correlation(machines["pannes"], machines["scrap_pct"])
r_machines_s = correlation(machines["pannes"], machines["scrap_pct"], "spearman")
r_without = correlation(without["pannes"], without["scrap_pct"])
cols = st.columns(3)
cols[0].metric(f"r, {len(posts)} postes", fr(r_all, 2))
cols[1].metric(f"r, {len(machines)} machines", fr(r_machines, 2),
               help=f"Spearman (rangs) : {fr(r_machines_s, 2)}")
cols[2].metric(f"r, machines sans {OLD_MACHINE}", fr(r_without, 2))
old = posts.loc[OLD_MACHINE]
st.markdown(
    f"Sur les {len(posts)} postes, r = {fr(r_all, 2)} : mais on mélange des machines de "
    "décolletage et des postes de finition, qui diffèrent sur les deux axes à la fois — le "
    f"**type de poste** est un facteur commun. Entre machines seulement, r = "
    f"{fr(r_machines, 2)}… et **{fr(r_without, 2)} sans {OLD_MACHINE}** (Spearman : "
    f"{fr(r_machines_s, 2)}). Le lien « fort » tient à un seul point : **{OLD_MACHINE}**, "
    f"machine de {int(old['commissioning_year'])}, avec {int(old['pannes'])} pannes et "
    f"{fr(old['scrap_pct'], 2)} % de rebut, à la fois la plus fragile et la moins précise. "
    "Plutôt que « les pannes causent le rebut », l'explication la plus simple est un facteur "
    "commun aux deux : **l'âge de la machine** (la plus ancienne de l'atelier). Action : un "
    "plan pour M12, pas une règle générale."
)

# C. Le piège : le jour de la semaine
st.markdown("##### Un piège : le jour de la semaine et les blessures")
profile, r_weekday = injuries_by_weekday()
show_chart(plots.column_chart(profile["day"], profile["per_day"], "blessures par jour ouvré",
                              highlight=["vendredi"]))
friday, monday = profile.iloc[4], profile.iloc[0]
st.markdown(
    f"Le vendredi a l'air pire : {fr(friday['per_day'], 2)} blessure par jour contre "
    f"{fr(monday['per_day'], 2)} le lundi. Mais ce sont **{int(friday['events'])} blessures "
    f"contre {int(monday['events'])}** en deux ans, et la corrélation entre le jour et le "
    f"nombre de blessures vaut **r = {fr(r_weekday, 2)}** : lien faible ou absent. Avec si peu "
    "d'événements, le hasard peut suffire à faire un écart de cette taille ; le chapitre 7 "
    "(tests) "
    "dira s'il le dépasse. Lancer une campagne « vendredi sécurité » sur ce graphique serait "
    "réagir à du bruit."
)
data_note()
common_mistake(
    f"Calculer r sur des postes de types différents, ou laisser un seul point ({OLD_MACHINE}) "
    "faire toute la corrélation, puis conclure « A cause B ». Toujours : regarder le nuage, "
    "comparer ce qui est comparable (même type de poste), et chercher le facteur commun."
)

footer(CHAPTER)
