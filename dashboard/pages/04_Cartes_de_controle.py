"""Chapitre 4 — Cartes de contrôle.

Question : quand faut-il arrêter la machine, et quand faut-il la laisser tranquille ?
Calculs : qhse.spc (carte X̄/R : constantes, limites, règles de lecture, vitesse de détection ;
carte p), qhse.simulation (machine qui change, rebut), qhse.plots (carte de contrôle).
"""

import numpy as np
import pandas as pd
import streamlit as st

from chapters import get_chapter
from qhse import plots
from qhse.simulation import simulate_defectives, simulate_process_change
from qhse.spc import (
    A2,
    D2,
    D3,
    D4,
    RULES,
    arl_limits_only,
    p_chart,
    simulate_run_length,
    xbar_r,
    xbar_r_limits,
    xbar_r_signal,
)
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
P_BEFORE, P_AFTER, P_SIZE = 0.01, 0.025, 400  # exemple de carte p : rebut 1 % puis 2,5 %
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

# Carte p : même idée pour un comptage
st.markdown("##### Et pour le rebut ? La carte p")
st.latex(r"\bar{p} \pm 3\sqrt{\frac{\bar{p}\,(1-\bar{p})}{n}}")
st.markdown(
    "Quand on **compte** des pièces mauvaises au lieu de mesurer, on suit la proportion p de "
    "chaque équipe. **p̄** : proportion moyenne sur la période de référence ; **n** : pièces "
    "produites par l'équipe. Plus l'équipe produit, plus ses limites sont serrées. La LIC est "
    "souvent 0 : un rebut faible ne se voit qu'avec beaucoup de pièces."
)
defectives = simulate_defectives(N_SUBGROUPS, P_SIZE, P_BEFORE, CHANGE_AT, P_AFTER, seed)
p_table, p_bar = p_chart(defectives, np.full(N_SUBGROUPS, P_SIZE), reference=REFERENCE)
x = np.arange(1, N_SUBGROUPS + 1)
fig = plots.control_chart(x, 100 * p_table["p"], 100 * p_bar, 100 * p_table["lcl"].iloc[0],
                          100 * p_table["ucl"].iloc[0], "rebut de l'équipe (%)",
                          p_table["out"], "p̄", "équipe")
show_chart(_marks(fig))
st.caption(f"Exemple simulé : {P_SIZE} pièces par équipe, rebut {fr(100 * P_BEFORE, 1)} % "
           f"puis {fr(100 * P_AFTER, 1)} % à partir de l'équipe {CHANGE_AT + 1} (nouvel outil, "
           "nouvelle matière…). Limites calculées sur les 20 premières équipes.")

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
st.info("Prochaine version : la carte X̄/R du diamètre 1 de la machine M07, dont l'outil "
        "s'use, et ce qu'elle montre avant les casses ; la carte p du rebut selon le nombre "
        "d'équipes depuis le changement d'outil.")

footer(CHAPTER)
