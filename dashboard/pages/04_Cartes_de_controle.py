"""Chapitre 4 — Cartes de contrôle.

Question : quand faut-il arrêter la machine, et quand faut-il la laisser tranquille ?
Calculs : qhse.spc (carte X̄/R : constantes, limites, règles de lecture, vitesse de détection,
alerte avant une casse), qhse.simulation (machine qui change), qhse.plots (carte de contrôle).
Données : autocontrôle du diamètre 1 de M07 et registre de maintenance (casses de broche).
La carte p (proportion de rebut) est au chapitre 8, avec les proportions.
"""

import numpy as np
import pandas as pd
import streamlit as st

from chapters import get_chapter
from loader import load_measurements, load_tables
from qhse import plots
from qhse.simulation import simulate_process_change
from qhse.spc import (
    A2,
    D2,
    D3,
    D4,
    RULES,
    alert_lead_times,
    arl_limits_only,
    simulate_run_length,
    xbar_r,
    xbar_r_limits,
    xbar_r_signal,
)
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

CHAPTER = get_chapter(4)
SIGMA = 3.0        # σ de la machine simulée (µm)
N = 5              # pièces par sous-groupe (comme l'autocontrôle de l'atelier)
N_SUBGROUPS = 40   # équipes affichées
REFERENCE = 20     # les 20 premières équipes servent à calculer les limites
CHANGE_AT = 25     # la machine change à partir de la 26e équipe
# Graine du premier tirage, choisie (recherche sur 42…600) pour que l'exemple soit lisible :
# machine inchangée -> aucun signal (avec ou sans règles des séries) ; décalage 1,5σ -> signal
# sur X̄ seulement ; dispersion × 2 -> signal sur R ; décalage 0,5σ -> aucun point hors
# limites, mais les règles des séries le détectent (sans fausse alerte avant).
# Avec « Nouveau tirage », une fausse alerte peut apparaître : c'est réel (bloc « vitesse »).
DEFAULT_SEED = 49
SHIFTS = np.arange(0.0, 3.01, 0.25)  # décalages de la courbe « vitesse de détection »
# Application : M07, limites sur ses 100 premières équipes (janvier – mars 2024, avant toute
# casse) ; une alerte « utile » tombe dans les 3 semaines qui précèdent une casse de broche.
MACHINE = "M07"
DATA_REFERENCE = 100
WINDOW_DAYS = 21
SHIFTS_PER_WEEK = 10  # 2 équipes × 5 jours : pour traduire des équipes en semaines


@st.cache_data(show_spinner="Simulation de milliers de cartes…")
def detection_speed() -> pd.DataFrame:
    """Nombre moyen d'équipes avant l'alerte, pour chaque décalage : limites seules / + règles."""
    return pd.DataFrame({
        "shift": SHIFTS,
        "limits": [arl_limits_only(s, N) for s in SHIFTS],
        "rules": [simulate_run_length(s, N, rules=True, runs=1000, max_subgroups=1000).mean()
                  for s in SHIFTS],
    })


@st.cache_data(show_spinner=False)
def machine_subgroups(machine: str) -> pd.DataFrame:
    """Mesures d1 d'autocontrôle d'une machine, triées dans l'ordre du temps."""
    m = load_measurements()
    m = m[(m["measured_by_ws"] == machine) & (m["origin_workstation_id"] == machine)]
    return m.sort_values("measured_at")


@st.cache_data(show_spinner=False)
def spindle_breaks(machine: str) -> pd.DataFrame:
    """Casses de broche de la machine, lues dans le registre de maintenance."""
    events = load_tables()["maintenance_events"]
    return events[(events["workstation_id"] == machine) & (events["kind"] == "panne")
                  & (events["parts_replaced"] == "broche")].sort_values("start_at")


page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "Les moyennes de 5 pièces bougent toujours un peu (chapitre 3). Si l'opérateur corrige "
    "à chaque petit écart, il ajoute du désordre ; s'il ne réagit jamais, il laisse partir "
    "une dérive. Il faut une règle simple pour distinguer **le bruit normal** d'un **vrai "
    "changement** de la machine.",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    f"Une machine (σ = {fr(SIGMA, 0)} µm) fait {N_SUBGROUPS} équipes de {N} pièces. Les "
    f"limites sont calculées sur les **{REFERENCE} premières équipes** (machine normale), puis "
    f"gardées. À partir de l'équipe **{CHANGE_AT + 1}**, on change la machine : décalez sa "
    "moyenne, ou augmentez sa dispersion, et regardez **quelle carte** réagit."
)
c1, c2 = st.columns(2)
shift = c1.slider("Décalage de la moyenne (en σ)", 0.0, 3.0, 1.5, 0.25,
                  help="Décentrage : usure d'outil, réglage déplacé")
factor = c2.slider("Dispersion multipliée par", 1.0, 3.0, 1.0, 0.25,
                   help="Machine moins régulière : jeu, vibration, matière irrégulière")
use_rules = st.toggle(
    "Ajouter les règles des séries (7 points du même côté, 7 points qui montent ou descendent)",
    help="Sans elles, seule la règle « point hors limites » déclenche une alerte")
seed = simulation_seed("ch04", DEFAULT_SEED)

# A. Simulation et carte X̄/R (limites sur la période de référence)
groups = simulate_process_change(N_SUBGROUPS, N, CHANGE_AT, shift, factor, 0.0, SIGMA, seed)
ids = pd.Series(np.repeat(np.arange(1, N_SUBGROUPS + 1), N))
stats, limits = xbar_r(pd.Series(groups.ravel()), ids, reference=REFERENCE, rules=use_rules)


# B. Les deux cartes, l'une sous l'autre, avec les repères « référence » et « changement »
def _marks(fig):
    plots.add_center(fig, REFERENCE + 0.5, "fin réf.")
    plots.add_center(fig, CHANGE_AT + 0.5, "changement")
    return fig


st.markdown("**Carte R** (étendue de chaque équipe) : la **dispersion** a-t-elle changé ?")
show_chart(_marks(plots.control_chart(
    stats.index, stats["range"], limits["r_center"], limits["r_lcl"], limits["r_ucl"],
    "étendue R (µm)", stats["r_out"], "R̄", "équipe")))
st.markdown("**Carte X̄** (moyenne de chaque équipe) : le **centrage** a-t-il changé ?")
show_chart(_marks(plots.control_chart(
    stats.index, stats["mean"], limits["xbar_center"], limits["xbar_lcl"],
    limits["xbar_ucl"], "moyenne x̄ (µm)", stats["xbar_out"], "x̿", "équipe")))

after = stats.index > CHANGE_AT
cols = st.columns(3)
cols[0].metric("Points signalés, carte R", int(stats.loc[after, "r_out"].sum()),
               help=f"Après le changement ({N_SUBGROUPS - CHANGE_AT} équipes)")
cols[1].metric("Points signalés, carte X̄", int(stats.loc[after, "xbar_out"].sum()),
               help=f"Après le changement ({N_SUBGROUPS - CHANGE_AT} équipes)")
cols[2].metric("Fausses alertes avant", int((stats.loc[~after, ["r_out", "xbar_out"]])
                                             .any(axis=1).sum()),
               help="Points signalés alors que la machine n'avait pas changé")

# C. Lecture : la carte R d'abord
signal = xbar_r_signal(stats)
if signal == "dispersion":
    st.error("⛔ **Carte R : la dispersion a augmenté.** Chercher ce qui rend la machine moins "
             "régulière (jeu, vibration, outil, matière). Tant que R n'est pas revenue dans ses "
             "limites, ne pas lire la carte X̄ : ses limites sont calculées avec R̄.")
elif signal == "centrage":
    st.warning("🎯 **Carte X̄ : la moyenne a bougé**, la dispersion est normale (carte R "
               "dans ses limites). Recentrer la machine, puis noter la cause (usure, réglage).")
else:
    st.success("✅ **Aucun signal : on ne touche à rien.** Les moyennes bougent, "
               "mais pas plus que le hasard. Régler la machine maintenant ajouterait du "
               "désordre au lieu d'en enlever.")
if shift > 0 and factor == 1.0 and signal == "stable" and not use_rules:
    st.info("Le décalage existe, mais aucun point n'est sorti : un petit décalage se voit mal "
            "avec la seule règle « point hors limites ». **Activez les règles des séries** : "
            "les points restent dans les limites, mais trop souvent du même côté.")

# D. Vitesse de détection : combien d'équipes avant l'alerte ?
st.markdown("##### Combien d'équipes avant l'alerte ?")
st.markdown(
    "Une carte ne réagit pas toujours au premier point. On fait tourner **des milliers de "
    "cartes** simulées et on compte, en moyenne, combien d'équipes passent entre le "
    "changement et la première alerte. Sans changement (décalage 0), ce nombre est l'écart "
    "moyen entre deux **fausses alertes**."
)
speed = detection_speed()
fig = plots.line_chart(speed["shift"], {"point hors limites seul": speed["limits"],
                                        "+ règles des séries": speed["rules"]},
                       "décalage de la moyenne (en σ)",
                       "équipes avant l'alerte (échelle log)", height=300, markers=True)
fig.update_yaxes(type="log")
plots.add_center(fig, shift, f"{fr(shift, 2)} σ")
show_chart(fig)
now = speed.set_index("shift").loc[min(SHIFTS, key=lambda s: abs(s - shift))]
cols = st.columns(2)
cols[0].metric(f"Point hors limites seul, décalage {fr(shift, 2)} σ",
               f"{fr(now['limits'], 1)} équipes")
cols[1].metric(f"+ règles des séries, décalage {fr(shift, 2)} σ",
               f"{fr(now['rules'], 1)} équipes")
st.markdown(
    f"Un gros décalage (≥ 1,5σ) est vu tout de suite, avec ou sans règles. Pour un **petit "
    f"décalage** (0,5σ), le point hors limites seul attend en moyenne "
    f"**{fr(speed['limits'][2], 0)} équipes** (≈ {fr(speed['limits'][2] / SHIFTS_PER_WEEK, 1)} "
    f"semaines en 2×8) ; avec les règles des séries, **{fr(speed['rules'][2], 0)}** "
    f"(≈ {fr(speed['rules'][2] / SHIFTS_PER_WEEK, 1)} semaine). Le prix : sans aucun changement, "
    f"une fausse alerte toutes les **{fr(speed['rules'][0], 0)}** équipes au lieu de "
    f"{fr(speed['limits'][0], 0)}. Plus de règles = plus rapide, mais plus souvent dérangé "
    "pour rien."
)
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"\text{Carte } \bar{X} :\ \bar{\bar{x}} \pm A_2\,\bar{R}"
         r"\qquad\qquad"
         r"\text{Carte } R :\ LIC = D_3\,\bar{R},\ \ LSC = D_4\,\bar{R}")
st.markdown(
    "- **x̿** : moyenne des moyennes ; **R̄** : étendue moyenne (max − min de chaque équipe), "
    "toutes deux calculées sur une **période de référence** où la machine tourne normalement.\n"
    "- **A2 · R̄ = 3σ/√n** : c'est exactement la zone habituelle des moyennes du chapitre 3 ; "
    "A2 transforme l'étendue (facile à calculer à l'atelier) en 3σ/√n.\n"
    "- Les limites de contrôle sont la **voix de la machine** (ce qu'elle fait d'habitude), la "
    "tolérance est la **voix du client**. Les deux ne se mélangent pas sur une carte.\n"
    "- Les limites sont **fixées** après la référence : les recalculer avec des points "
    "anormaux les élargirait et cacherait le problème."
)
with st.expander("Constantes A2, D3, D4 et exemple chiffré"):
    # Constantes : tables MSP, n = 5 vérifié avec Pillet ; A2 se retrouve par 3 / (d2·√n)
    constants = pd.DataFrame({"n": list(A2)})
    constants["A2"] = constants["n"].map(A2)
    constants["D3"] = constants["n"].map(D3)
    constants["D4"] = constants["n"].map(D4)
    constants["d2"] = constants["n"].map(D2)
    st.dataframe(constants, hide_index=True,
                 column_config={c: st.column_config.NumberColumn(format="%.3f")
                                for c in ["A2", "D3", "D4", "d2"]})
    example = xbar_r_limits(10.0, 0.04, 5)
    st.markdown(
        "**Exemple** (M. Pillet, *Appliquer la maîtrise statistique des processus*, p. 57) : "
        "usinage d'un diamètre de 10 mm, sous-groupes de 5 pièces, R̄ = 0,04 mm.\n"
        f"- Carte X̄ : 10 ± 0,577 × 0,04 → de **{fr(example['xbar_lcl'], 3)}** à "
        f"**{fr(example['xbar_ucl'], 3)} mm** (tolérance : 9,9 à 10,1 mm, quatre fois plus "
        "large).\n"
        f"- Carte R : de **{fr(example['r_lcl'], 3)}** à **{fr(example['r_ucl'], 3)} mm**."
    )

# Règles de lecture et vitesse de détection
st.markdown("##### Règles de lecture")
st.dataframe(pd.DataFrame({"Règle": list(RULES.values()),
                           "Ce qu'elle repère": ["un changement net", "un petit décalage",
                                                 "une dérive (usure)"]}),
             hide_index=True)
st.markdown(
    "Pourquoi 7 ? Si la machine n'a pas changé, chaque point a une chance sur deux d'être "
    "au-dessus du centre : 7 fois de suite du même côté, c'est 2 × (1/2)⁷ ≈ **1,6 %**, rare. "
    "(Règles françaises reprises par Pillet ; les règles américaines Western Electric / Nelson "
    "disent 8 ou 9 points, même idée.) Un point **proche d'une limite** (dans le sixième "
    "extérieur) n'est pas une alerte : on prélève d'autres pièces avant de décider."
)
st.latex(r"\text{ARL} = \frac{1}{p}\qquad p = P(\text{un point sort des limites})")
st.markdown(
    "L'**ARL** (*average run length*) est le nombre moyen de points avant une alerte : avec "
    "une chance sur 370 de sortir des limites ± 3σ par hasard, une fausse alerte arrive en "
    "moyenne tous les 370 points. Avec les règles des séries, il n'y a plus de formule simple : "
    "on simule (bloc 2)."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
st.markdown(
    f"Données : l'**autocontrôle** du diamètre 1 de **{MACHINE}** pendant 2 ans (5 pièces par "
    f"équipe), en position dans la tolérance (−1 et +1 = limites). Les limites de contrôle "
    f"sont calculées sur ses **{DATA_REFERENCE} premières équipes** (début 2024, avant toute "
    "casse), puis gardées. Les **casses de broche** viennent du registre de maintenance."
)
data_rules = st.toggle("Ajouter les règles des séries", key="rules_data",
                       help="Comme au bloc 2 : plus d'alertes, plus tôt, mais aussi pour rien")
measures = machine_subgroups(MACHINE)
breaks = spindle_breaks(MACHINE)
data_stats, data_limits = xbar_r(measures["d1_pos"], measures["report_id"],
                                 reference=DATA_REFERENCE, rules=data_rules)
data_stats = data_stats.join(measures.groupby("report_id")["measured_at"].min().rename("time"))


# A. Les deux cartes sur 2 ans, casses de broche en repère
def _breaks(fig):
    for when in breaks["start_at"]:
        plots.add_center(fig, when, "casse")
    return fig


st.markdown(f"**Carte R de {MACHINE}**")
show_chart(_breaks(plots.control_chart(
    data_stats["time"], data_stats["range"], data_limits["r_center"], data_limits["r_lcl"],
    data_limits["r_ucl"], "étendue R", data_stats["r_out"], "R̄", "date")))
st.markdown(f"**Carte X̄ de {MACHINE}**")
show_chart(_breaks(plots.control_chart(
    data_stats["time"], data_stats["mean"], data_limits["xbar_center"],
    data_limits["xbar_lcl"], data_limits["xbar_ucl"], "moyenne x̄", data_stats["xbar_out"],
    "x̿", "date")))

# B. Avant chaque casse : quand la carte X̄ a-t-elle donné l'alerte ?
lead, others = alert_lead_times(data_stats["time"], data_stats["xbar_out"],
                                list(breaks["start_at"]), WINDOW_DAYS)
st.dataframe(
    pd.DataFrame({
        "casse de broche": lead["event"].dt.strftime("%d/%m/%Y"),
        "première alerte X̄": lead["first_alert"].dt.strftime("%d/%m/%Y %Hh"),
        "jours avant": lead["days_before"],
        "équipes avant": lead["subgroups_before"],
    }),
    hide_index=True,
)
hours_lost = float((breaks["end_at"] - breaks["start_at"]).dt.total_seconds().sum() / 3600)
cols = st.columns(3)
cols[0].metric("Casses annoncées à l'avance", f"{int(lead['days_before'].notna().sum())} / "
               f"{len(lead)}", help=f"Alerte dans les {WINDOW_DAYS} jours avant la casse")
cols[1].metric("Autres alertes en 2 ans", others,
               help="Alertes sans casse dans les 3 semaines suivantes")
cols[2].metric("Arrêt des casses", f"{fr(hours_lost, 0)} h",
               help="Durée totale des réparations de broche (registre de maintenance)")

# C. Conclusion calculée
r_alerts = int(data_stats["r_out"].sum())
announced = lead.dropna(subset=["days_before"])
if announced.empty:
    st.markdown("**Conclusion.** La carte n'a annoncé aucune casse.")
else:
    st.markdown(
        f"**Conclusion.** La carte X̄ a donné l'alerte **{int(announced['days_before'].min())} à "
        f"{int(announced['days_before'].max())} jours avant** chacune des {len(announced)} "
        f"casses de broche ({int(announced['subgroups_before'].min())} à "
        f"{int(announced['subgroups_before'].max())} équipes). La carte R reste presque calme "
        f"({r_alerts} points signalés en 2 ans) : ce n'est pas la dispersion qui change, c'est "
        "la **moyenne qui dérive** — l'usure de l'outil. Changer l'outil à la première alerte "
        f"aurait évité {len(announced)} arrêts, soit {fr(hours_lost, 0)} h de réparation. "
        f"En échange : {others} autres alertes en 2 ans, à vérifier (sans casse à la suite)."
    )
if data_rules:
    st.caption("Avec les règles des séries, l'alerte n'arrive guère plus tôt (la dérive est "
               "rapide), mais les autres alertes se multiplient : sur cette machine, le point "
               "hors limites seul suffit.")

# D. Erreur fréquente, chiffrée sur ces données
beyond_tolerance = data_stats["mean"].abs() > 1  # moyenne hors tolérance (± 1)
tol_lead, _ = alert_lead_times(data_stats["time"], beyond_tolerance, list(breaks["start_at"]),
                               WINDOW_DAYS)
data_note()
common_mistake(
    "Surveiller les moyennes avec les **limites de tolérance** au lieu des limites de "
    f"contrôle. Sur {MACHINE}, en 2 ans, **{int(beyond_tolerance.sum())}** moyenne(s) de "
    "5 pièces sont sorties de la tolérance : une telle « carte » aurait annoncé "
    f"**{int(tol_lead['days_before'].notna().sum())} casse(s) sur {len(tol_lead)}**. Les limites "
    "de contrôle (voix de la machine) voient la dérive bien avant que la tolérance (voix du "
    "client) ne soit touchée."
)

footer(CHAPTER)
