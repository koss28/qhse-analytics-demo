"""Chapitre 11 — Erreur de mesure (MSA).

Question : peut-on faire confiance à la mesure, et à tous les contrôleurs de la même façon ?
Calculs : qhse.spc (faux rebuts et fausses acceptations, %R&R et son verdict, Cp),
qhse.simulation (vraies cotes et mesures d'un instrument imparfait), qhse.plots (nuage).
Données (bloc 4, prochaine session) : mesures de Ø1 des contrôleurs sur les mêmes machines.
"""

import streamlit as st

from chapters import get_chapter
from qhse import plots
from qhse.simulation import simulate_gauge
from qhse.spc import (
    GRR_GOOD,
    GRR_MAX,
    capability_indices,
    gauge_ratio,
    gauge_verdict,
    measurement_decisions,
    misclassified,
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

CHAPTER = get_chapter(11)
TOL = 10.0        # tolérance ± 10 µm, comme un Ø1 typique de l'atelier
N_PIECES = 5000   # pièces simulées : assez pour voir quelques pièces vraiment mauvaises
UNIT = "µm d'écart au nominal"

page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "Toutes les décisions des chapitres précédents reposent sur des **mesures**. Mais un "
    "instrument n'est jamais parfait, et deux contrôleurs ne mesurent pas tout à fait de la "
    "même façon. Une pièce à la limite peut être déclarée bonne le matin et mauvaise "
    "l'après-midi. Combien de bonnes pièces jette-t-on à tort, et combien de mauvaises "
    "part-il chez le client ?",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    f"On simule {fr(N_PIECES, 0)} pièces d'une machine, tolérance ± {fr(TOL, 0)} µm. La "
    "simulation connaît la **vraie cote** de chaque pièce ; le contrôle, lui, ne voit que la "
    "**mesure**. Deux défauts possibles de la mesure : le **biais** (elle se trompe toujours "
    "dans le même sens, comme une balance mal tarée) et la **répétabilité** (mesurée deux "
    "fois, la même pièce ne donne pas le même chiffre)."
)
c1, c2, c3 = st.columns(3)
bias = c1.slider("Biais de la mesure (µm)", -5.0, 5.0, 0.0, 0.5,
                 help="Erreur systématique : toutes les mesures décalées d'autant")
gauge_sigma = c2.slider("Répétabilité : σ de la mesure (µm)", 0.0, 3.0, 1.0, 0.25,
                        help="Erreur aléatoire d'une mesure à l'autre")
cp = c3.select_slider("Capabilité Cp de la machine", [0.67, 0.8, 1.0, 1.33, 1.67, 2.0],
                      value=1.0, help="Chapitre 2 : Cp = 1 -> la machine remplit la tolérance")
seed = simulation_seed("ch11")

# A. Simulation : vraies cotes, mesures, décisions
process_sigma = 2 * TOL / (6 * cp)
true_values, measured = simulate_gauge(N_PIECES, process_sigma, gauge_sigma, bias, seed=seed)
decisions = measurement_decisions(true_values, measured, -TOL, TOL)
wrong = misclassified(true_values, measured, -TOL, TOL)

# B. Nuage vraie cote / mesure, avec la tolérance sur les deux axes
fig = plots.scatter(true_values, measured, f"vraie cote ({UNIT})", f"mesure ({UNIT})",
                    highlight=wrong, highlight_name="pièces mal classées", height=420)
plots.add_limits(fig, -TOL, TOL, axis="x")
plots.add_limits(fig, -TOL, TOL, axis="y")
edge = max(abs(true_values).max(), abs(measured).max())
plots.add_trend(fig, [-edge, edge], [-edge, edge], "mesure parfaite",
                color=plots.TEXT_SECONDARY, dash=True)
show_chart(fig)
st.caption(
    "Entre les lignes verticales : les pièces vraiment bonnes. Entre les lignes horizontales : "
    "celles que la mesure déclare bonnes. Les points orange sont du mauvais côté d'une des "
    "deux paires de lignes : la mesure les a mal classées."
)
ratio = gauge_ratio(gauge_sigma, -TOL, TOL)
cols = st.columns(4)
cols[0].metric("Pièces vraiment mauvaises", f"{decisions['bad']}",
               help=f"{fr(decisions['bad_pct'], 2)} % des pièces")
cols[1].metric("Faux rebuts", f"{decisions['false_reject']}",
               help=f"Bonnes pièces déclarées mauvaises : {fr(decisions['false_reject_pct'], 2)} %")
cols[2].metric("Fausses acceptations", f"{decisions['false_accept']}",
               help="Mauvaises pièces déclarées bonnes : elles partent chez le client")
cols[3].metric("%R&R (part de la tolérance)", f"{fr(ratio, 0)} %",
               help=f"Verdict : {gauge_verdict(ratio)} (bon < {fr(GRR_GOOD, 0)} %, "
                    f"inacceptable > {fr(GRR_MAX, 0)} %)")

# C. Ce qu'il faut voir
observed_cp = capability_indices(measured.mean(), measured.std(ddof=1), -TOL, TOL)["cp"]
if gauge_sigma == 0 and bias == 0:
    st.info("Mesure parfaite : aucune pièce mal classée. Ce cas n'existe pas à l'atelier.")
else:
    st.markdown(
        f"Sur {fr(N_PIECES, 0)} pièces, {decisions['bad']} sont vraiment hors tolérance ; le "
        f"contrôle en refuse **{decisions['declared_bad']}**. Parmi elles, "
        f"{decisions['false_reject']} bonnes pièces jetées à tort ; et "
        f"{decisions['false_accept']} mauvaises pièces acceptées. Les erreurs se concentrent "
        "**près des limites** : une pièce au centre de la tolérance est bien classée même par "
        "une mesure médiocre."
    )
if bias != 0:
    side = "haute" if bias > 0 else "basse"
    st.warning(
        f"Avec un biais de {fr(bias, 1, sign=True)} µm, toutes les pièces paraissent décalées : "
        f"le contrôle **fabrique du rebut** près de la limite {side} et laisse passer des "
        "pièces hors tolérance de l'autre côté. Un biais ne se voit pas en mesurant la même "
        "pièce plusieurs fois (le chiffre est stable, mais faux) : il faut une **pièce étalon** "
        "de cote connue, ou comparer les contrôleurs entre eux."
    )
if gauge_sigma > 0:
    st.markdown(
        f"La mesure ajoute aussi sa propre dispersion : le Cp **calculé sur les mesures** vaut "
        f"{fr(observed_cp, 2)}, pour un vrai Cp de {fr(cp, 2)}. Une machine peut sembler moins "
        "capable qu'elle ne l'est : avant de régler la machine, vérifier la mesure."
    )
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"\text{mesure} = \text{vraie cote} + \text{biais} + \text{erreur aléatoire}"
         r"\qquad \sigma^2_{\text{observé}} = \sigma^2_{\text{machine}} + "
         r"\sigma^2_{\text{mesure}}")
st.markdown(
    "- **Biais** = moyenne des mesures d'une pièce étalon − sa cote connue. Il **décale** "
    "toutes les décisions du même côté ; il se corrige (étalonnage, méthode commune).\n"
    "- **Répétabilité et reproductibilité (R&R)** : σ de la mesure quand on mesure "
    "plusieurs fois les mêmes pièces (même personne : répétabilité ; personnes différentes : "
    "reproductibilité). Elle **brouille** les décisions près des limites.\n"
    "- Les variances **s'additionnent** : la dispersion qu'on voit est celle de la machine "
    "plus celle de la mesure. D'où un Cp mesuré plus bas que le vrai."
)
st.latex(r"\%R\&R = \frac{6\,\sigma_{\text{mesure}}}{LT_s - LT_i} \times 100")
st.markdown(
    f"- Lecture courante (règle AIAG MSA) : moins de **{fr(GRR_GOOD, 0)} %**, la mesure est "
    f"bonne ; de {fr(GRR_GOOD, 0)} à **{fr(GRR_MAX, 0)} %**, acceptable selon l'enjeu ; "
    "au-delà, l'instrument ne peut pas trier les pièces de cette tolérance.\n"
    "- Exemple : un comparateur de σ = 1 µm sur une tolérance de ± 10 µm : "
    f"6 × 1 / 20 = {fr(gauge_ratio(1.0, -TOL, TOL), 0)} %, à la limite. Sur une goupille "
    f"à ± 5 µm, le même instrument fait {fr(gauge_ratio(1.0, -5, 5), 0)} % : inutilisable.\n"
    "- On estime σ_mesure par une **étude R&R** : par exemple 10 pièces, 3 contrôleurs, "
    "chaque pièce mesurée 2 ou 3 fois sans savoir laquelle c'est."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
st.info("Prochaine version : les contrôleurs mesurent-ils tous pareil ? Comparaison de leurs "
        "mesures de Ø1 sur les mêmes machines (ANOVA).")

footer(CHAPTER)
