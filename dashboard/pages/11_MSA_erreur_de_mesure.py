"""Chapitre 11 — Erreur de mesure (MSA).

Question : peut-on faire confiance à la mesure, et à tous les contrôleurs de la même façon ?
Calculs : qhse.spc (faux rebuts et fausses acceptations, %R&R et son verdict, Cp),
qhse.simulation (vraies cotes et mesures d'un instrument imparfait), qhse.plots (nuage).
Données : mesures de Ø1 des contrôleurs du contrôle en cours (C01) et autocontrôle des
opérateurs sur les mêmes machines ; ANOVA : qhse.metrics.anova_oneway.
"""

import pandas as pd
import streamlit as st

from chapters import get_chapter
from loader import load_measurements, load_tables
from qhse import plots
from qhse.metrics import anova_oneway, mean_ci
from qhse.simulation import simulate_gauge
from qhse.spc import (
    GRR_GOOD,
    GRR_MAX,
    capability_indices,
    gap_to_reference,
    gauge_ratio,
    gauge_verdict,
    measurement_decisions,
    misclassified,
)
from ui import (
    block_header,
    chapter_header,
    common_mistake,
    data_note,
    footer,
    fr,
    fr_p,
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
# Application : faits connus de l'atelier (organisation du contrôle)
INSPECTION_POST = "C01"          # contrôle en cours : prélèvements sur les machines
SAME_CONDITIONS = ["origin_workstation_id", "date", "shift"]   # même machine, jour, équipe
SHIFT_NAMES = {"matin": "matin", "apres_midi": "après-midi"}
ALPHA = 0.05


@st.cache_data(show_spinner="Mesures des contrôleurs…")
def workshop_tables() -> dict:
    """Mesures de Ø1 (écart au milieu de la tolérance, en µm) : contrôleurs et autocontrôle."""
    t = load_tables()
    m = load_measurements()
    who = m["report_id"].map(t["shift_reports"].set_index("report_id")["employee_id"])
    middle = m["d1_nominal"] + (m["d1_tol_low"] + m["d1_tol_high"]) / 2
    half_tol_um = 1000 * (m["d1_tol_high"] - m["d1_tol_low"]) / 2
    m = m.assign(employee_id=who, um=1000 * (m["d1"] - middle), half_tol_um=half_tol_um)
    # A. Prélèvements des contrôleurs ; autocontrôle des opérateurs sur les MÊMES machines
    inspection = m[m["measured_by_ws"] == INSPECTION_POST]
    own = m[(m["measured_by_ws"] == m["origin_workstation_id"])
            & m["origin_workstation_id"].isin(inspection["origin_workstation_id"].unique())]
    # B. Quatre groupes : chaque contrôleur (une seule équipe chacun), opérateurs par équipe
    groups = {}
    for employee, rows in inspection.groupby("employee_id"):
        shift = SHIFT_NAMES[rows["shift"].mode().iloc[0]]
        groups[f"{employee} (contrôleur, {shift})"] = rows["um"]
    for shift, rows in own.groupby("shift"):
        groups[f"opérateurs ({SHIFT_NAMES[shift]})"] = rows["um"]
    # C. Écart de chaque prélèvement à l'autocontrôle (même machine, jour, équipe)
    gaps = pd.DataFrame({"employee_id": inspection["employee_id"],
                         "gap": gap_to_reference(inspection, own, SAME_CONDITIONS, "um")})
    return {"groups": groups, "gaps": gaps.dropna(),
            "own_pos": own["d1_pos"], "own_half_tol": own["half_tol_um"],
            "machines": sorted(own["origin_workstation_id"].unique())}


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

# --- Comparer plusieurs groupes : l'ANOVA (pour le bloc 4)
st.markdown("##### Comparer plusieurs contrôleurs : l'ANOVA")
st.latex(r"F = \frac{\text{dispersion ENTRE les groupes}}"
         r"{\text{dispersion À L'INTÉRIEUR des groupes}} = "
         r"\frac{\sum_g n_g(\bar{x}_g - \bar{x})^2 / (k-1)}"
         r"{\sum_g \sum_i (x_{gi} - \bar{x}_g)^2 / (N-k)}")
st.markdown(
    "- On a k groupes (contrôleurs, équipes…). Si tous mesurent pareil, leurs moyennes ne "
    "diffèrent que par hasard et F ≈ 1. Un grand F (p-value petite) dit : **au moins un** "
    "groupe est différent ; les fourchettes des moyennes disent **lequel**.\n"
    "- Avec deux groupes, l'ANOVA est le test t du chapitre 7 (F = t²). Son intérêt : un seul "
    "test pour k groupes, au lieu de k(k − 1)/2 comparaisons deux à deux (le piège des tests "
    "multiples, chapitre 7).\n"
    "- **η²** (êta carré) = part de la variation totale due aux groupes, comme un R²."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
data = workshop_tables()
groups, gaps = data["groups"], data["gaps"]
st.markdown(
    f"Au contrôle en cours ({INSPECTION_POST}), deux contrôleurs prélèvent des pièces sur "
    f"{len(data['machines'])} machines et mesurent Ø1 ; chacun travaille à **une seule "
    "équipe**. Les opérateurs de ces machines mesurent aussi leurs pièces (autocontrôle), aux "
    "deux équipes. Toutes les mesures sont ramenées en µm d'écart au milieu de la tolérance."
)

# A. Quatre groupes de mesures : ANOVA
st.markdown("##### Qui mesure différemment ?")
anova = anova_oneway(groups)
cis = {name: mean_ci(values) for name, values in groups.items()}
odd = max(cis, key=lambda name: abs(cis[name]["mean"]))
show_chart(plots.ci_ranking(
    list(cis), [c["mean"] for c in cis.values()], [c["low"] for c in cis.values()],
    [c["high"] for c in cis.values()], "Ø1 moyen : µm au-dessus du milieu de tolérance "
    "(fourchette à 95 %)", highlight=[odd]))
operators = [name for name in groups if name.startswith("opérateurs")]
shift_test = anova_oneway({name: groups[name] for name in operators})
cols = st.columns(3)
cols[0].metric("F (4 groupes)", fr(anova["f"], 0),
               help=f"{anova['dof_between']} et {fr(anova['dof_within'], 0)} degrés de "
                    f"liberté ; p {fr_p(anova['p_value'])}")
cols[1].metric("η² : part due au groupe", f"{fr(100 * anova['eta2'], 0)} %")
cols[2].metric("Opérateurs : matin contre après-midi", f"p = {fr_p(shift_test['p_value'])}")
st.markdown(
    f"L'ANOVA est sans appel (F = {fr(anova['f'], 0)}, p {fr_p(anova['p_value'])}) : les "
    f"quatre groupes ne mesurent pas pareil. Les fourchettes désignent **{odd}** : "
    f"{fr(cis[odd]['mean'], 1, sign=True)} µm, quand les autres sont proches de 0. Mais "
    "attention : ce contrôleur ne travaille qu'à une équipe. Est-ce lui, ou les pièces de "
    "cette équipe ? Les opérateurs répondent : matin et après-midi, leurs mesures sont "
    + (f"sans écart démontré (p = {fr_p(shift_test['p_value'])}). Les pièces ne changent pas d'une "
       "équipe à l'autre : c'est **la mesure** qui est décalée." if shift_test["p_value"] >= ALPHA
       else f"différentes (p {fr_p(shift_test['p_value'])}) : l'équipe joue aussi un rôle.")
    + f" Le groupe n'explique pourtant que {fr(100 * anova['eta2'], 0)} % de la variation "
    "totale : l'essentiel reste la dispersion des pièces elles-mêmes."
)

# B. Le biais de chaque contrôleur, à conditions égales
st.markdown("##### Le biais de chaque contrôleur, à pièces comparables")
st.markdown(
    "Pour séparer le contrôleur de l'équipe, on compare chaque pièce prélevée à "
    "l'autocontrôle de la **même machine, le même jour, à la même équipe** : la machine et "
    "l'équipe sont les mêmes pour les deux mesures ; l'écart moyen qui reste est le biais du "
    "contrôleur."
)
bias = {e: mean_ci(rows["gap"]) for e, rows in gaps.groupby("employee_id")}
biased = max(bias, key=lambda e: abs(bias[e]["mean"]))
show_chart(plots.ci_ranking(
    list(bias), [b["mean"] for b in bias.values()], [b["low"] for b in bias.values()],
    [b["high"] for b in bias.values()],
    "écart moyen à l'autocontrôle, µm (fourchette à 95 %)", highlight=[biased]))
b = bias[biased]["mean"]
effect = measurement_decisions(data["own_pos"], data["own_pos"] + b / data["own_half_tol"],
                               -1, 1)
cols = st.columns(3)
cols[0].metric(f"Biais de {biased}", f"{fr(b, 1, sign=True)} µm",
               help=f"Fourchette à 95 % : {fr(bias[biased]['low'], 2)} à "
                    f"{fr(bias[biased]['high'], 2)} µm ({fr(bias[biased]['n'], 0)} pièces)")
cols[1].metric("Pièces vraiment hors tolérance", f"{fr(effect['bad_pct'], 2)} %",
               help="Selon l'autocontrôle des opérateurs, pris comme référence")
cols[2].metric(f"Refusées si {biased} triait", f"{fr(effect['declared_bad_pct'], 2)} %",
               help=f"Dont bonnes pièces refusées à tort : {fr(effect['false_reject_pct'], 2)} %")
others = [e for e in bias if e != biased]
st.markdown(
    f"**Réponse à la question.** {biased} mesure **{fr(b, 1)} µm trop haut** (de "
    f"{fr(bias[biased]['low'], 2)} à {fr(bias[biased]['high'], 2)}) ; "
    + ", ".join(f"{e} : {fr(bias[e]['mean'], 2, sign=True)} µm" for e in others)
    + f". Sur des tolérances de ± {fr(data['own_half_tol'].min(), 0)} à "
    f"± {fr(data['own_half_tol'].max(), 0)} µm, c'est beaucoup : si les mesures de {biased} "
    f"servaient à trier les pièces de ces machines, **{fr(effect['declared_bad_pct'], 1)} %** "
    f"seraient refusées, pour {fr(effect['bad_pct'], 2)} % vraiment hors tolérance : "
    f"{fr(effect['declared_bad_pct'] / effect['bad_pct'], 0)} fois trop, presque uniquement "
    "des bonnes pièces. "
    f"Action : faire mesurer une **pièce étalon** à {biased}, revoir l'instrument et la "
    "méthode (appui, température, force de mesure)."
)
st.info(
    "Ce que ces données ne disent pas : la **répétabilité**. Aucune pièce n'y est mesurée "
    "deux fois, donc σ de la mesure et %R&R restent inconnus. Pour les connaître, il faut une "
    "étude R&R (bloc 3) : quelques pièces, chaque contrôleur, plusieurs mesures."
)
data_note()
common_mistake(
    "Conclure que l'équipe d'après-midi « fabrique trop gros » parce que ses pièces mesurent "
    "plus haut au contrôle. Quand une personne ne travaille qu'à une équipe, son effet et "
    "celui de l'équipe sont **confondus** : il faut une référence commune (autocontrôle, "
    "pièce étalon) pour les séparer, sinon on règle des machines qui n'ont rien."
)

footer(CHAPTER)
