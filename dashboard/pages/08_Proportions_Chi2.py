"""Chapitre 8 — Proportions et χ².

Question : le nouveau fournisseur de barres donne-t-il plus de bavures ?
Calculs : qhse.metrics (comparaison de deux proportions, χ², pièces nécessaires),
qhse.simulation (pièces mauvaises de deux fournisseurs, taux de détection, pièces par équipe),
qhse.spc (carte p), qhse.plots.
Données : défauts par type et par étape de détection, rapports d'équipe, embauches,
changements d'outil (operator_interventions).
"""

import numpy as np
import pandas as pd
import streamlit as st

from chapters import get_chapter
from loader import load_tables
from qhse import plots
from qhse.generate.scenarios import shifts_since_tool_change
from qhse.metrics import (
    chi2_test,
    late_detection_share,
    pieces_needed_two_proportions,
    proportion_ci,
    scrap_by_group,
    seniority_period,
    two_proportion_test,
    week_start,
)
from qhse.simulation import (
    simulate_defectives,
    simulate_proportion_detection_rate,
    simulate_two_proportions,
)
from qhse.spc import p_chart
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

CHAPTER = get_chapter(8)
ALPHA = 0.05
POWER = 0.8          # « 80 % de chances de voir l'effet » : la puissance visée d'habitude
N_RUNS = 2000        # comparaisons simulées pour le taux de détection
N_SHIFTS, CHANGE_AT = 40, 20   # carte p : 40 équipes, nouveau fournisseur à partir de la 21e
# Application : faits connus de l'atelier (achats, RH, équipement), pas des paramètres du générateur
SUPPLIER_CHANGE = pd.Timestamp("2025-02-03")   # 1re livraison du nouveau fournisseur de barres
COMPARE_WINDOW = pd.Timedelta(weeks=8)         # « deux mois » avant / après, pour le χ²
UNMEASURED = ["M09", "M10"]                    # fraiseuses sans mesure de Ø1 / Ø2 au poste
UNMEASURED_LABEL, OTHER_MACHINES = " et ".join(UNMEASURED), "autres machines"
NEW_OPERATOR, NEW_OPERATOR_POST = "E041", "M07"
OTHER_OPERATORS = "autres opérateurs"
MAX_SINCE_TOOL = 8                             # « 8 équipes ou plus » : peu d'outils durent plus
WEAR_EXCLUDED = ["M07", "M12"]                 # rebut dominé par une autre cause (ch. 4 et 5)


@st.cache_data(show_spinner=False)
def workshop_tables() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Les quatre tableaux du bloc 4 (bavures par semaine, défauts tardifs, ancienneté, usure)."""
    t = load_tables()
    reports, defects, posts = t["shift_reports"], t["defect_counts"], t["workstations"]
    by_report = reports.set_index("report_id")
    # A. Bavures à l'ébavurage, par semaine
    deburring = posts.loc[posts["ws_type"] == "ebavurage", "workstation_id"]
    eb = by_report[by_report["workstation_id"].isin(deburring)]
    supplier = scrap_by_group(reports, defects, week_start(eb["date"]), "BAV")
    # B. Défauts trouvés tard : machines sans autocontrôle contre les autres
    machines = posts.loc[posts["ws_type"] == "machine", "workstation_id"]
    groups = pd.Series(np.where(machines.isin(UNMEASURED), UNMEASURED_LABEL, OTHER_MACHINES),
                       index=machines.to_numpy())
    late = late_detection_share(defects, groups).loc[[OTHER_MACHINES, UNMEASURED_LABEL]]
    # C. Nouvel opérateur : tranches d'ancienneté, et les autres opérateurs du poste
    hire = pd.Timestamp(t["employees"].set_index("employee_id").loc[NEW_OPERATOR, "hire_date"])
    post = by_report[by_report["workstation_id"] == NEW_OPERATOR_POST]
    mine = post["employee_id"] == NEW_OPERATOR
    period = seniority_period(post.loc[mine, "date"], hire)
    order = [c for c in period.cat.categories if (period == c).any()]  # ordre de l'ancienneté
    labels = pd.concat([period.astype(str),
                        pd.Series(OTHER_OPERATORS, index=post.index[~mine])])
    newcomer = scrap_by_group(reports, defects, labels).loc[[*order, OTHER_OPERATORS]]
    newcomer.attrs["hire"] = hire
    # D. Usure d'outil : équipes depuis le dernier changement d'outil
    tooled = [m for m in machines if m not in WEAR_EXCLUDED]
    since = shifts_since_tool_change(reports, t["operator_interventions"], tooled)
    wear = scrap_by_group(reports, defects, since.clip(upper=MAX_SINCE_TOOL))
    return supplier, late, newcomer, wear


def pct(p: float, decimals: int = 1) -> str:
    """Proportion (0 à 1) écrite en % à la française : 0.0123 -> '1,2 %'."""
    return fr(100 * p, decimals, unit=" %")


page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "À l'ébavurage, on compte les pièces **bonnes** et **mauvaises** : pas de mesure, un "
    "comptage. Depuis le changement de fournisseur, le taux de bavures paraît plus haut. Mais "
    "avec des défauts rares, quelques pièces de plus ou de moins changent tout : combien de "
    "pièces faut-il pour conclure ?",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    "On choisit le **vrai** taux de bavures de l'ancien et du nouveau fournisseur, et le nombre "
    "de pièces contrôlées chez chacun. Le test, lui, ne voit que les pièces comptées."
)
c1, c2, c3 = st.columns(3)
p_old = c1.slider("Vrai taux, ancien fournisseur (%)", 0.5, 5.0, 1.0, 0.5) / 100
p_new = c2.slider("Vrai taux, nouveau fournisseur (%)", 0.5, 5.0, 2.0, 0.5) / 100
n = c3.select_slider("Pièces contrôlées par fournisseur", [200, 500, 1000, 2000, 5000, 10000],
                     value=500)
seed = simulation_seed("ch08")

# A. Un tirage : deux taux observés, leur fourchette (chapitre 6) et le test
bad_old, bad_new = simulate_two_proportions(n, p_old, p_new, seed)
test = two_proportion_test(bad_old, n, bad_new, n)
ci = [proportion_ci(bad_old, n), proportion_ci(bad_new, n)]
show_chart(plots.ci_ranking(
    ["ancien", "nouveau"], [100 * test["p_a"], 100 * test["p_b"]],
    [100 * c["low"] for c in ci], [100 * c["high"] for c in ci],
    "% de pièces avec bavures (fourchette à 95 %)", highlight=["nouveau"]))
significant = test["p_value"] < ALPHA
cols = st.columns(3)
cols[0].metric("Pièces mauvaises", f"{bad_old} → {bad_new}",
               help=f"Sur {fr(n, 0)} pièces chez chaque fournisseur")
cols[1].metric("p-value (χ²)", fr_p(test["p_value"]))
cols[2].metric("Décision", "✅ écart significatif" if significant else "— pas de preuve",
               help=f"Significatif si p < α = {fr(100 * ALPHA, 0)} %")

# B. Sur beaucoup d'essais : puissance, et pièces nécessaires
detected = simulate_proportion_detection_rate(n, p_old, p_new, ALPHA, N_RUNS, seed)
cols = st.columns(2)
if p_new != p_old:
    needed = pieces_needed_two_proportions(p_old, p_new, ALPHA, POWER)
    cols[0].metric(f"Écart {pct(p_old)} → {pct(p_new)} détecté", f"{fr(detected, 0)} % des essais",
                   help=f"Sur {fr(N_RUNS, 0)} essais simulés avec {fr(n, 0)} pièces chacun")
    cols[1].metric(f"Pièces pour le voir {fr(100 * POWER, 0)} fois sur 100",
                   f"{fr(needed, 0)} par fournisseur")
    if not significant:
        st.info(
            f"Le nouveau fournisseur est vraiment {fr(max(p_new, p_old) / min(p_new, p_old), 1)} "
            f"fois {'pire' if p_new > p_old else 'meilleur'}, mais avec {fr(n, 0)} pièces les "
            "fourchettes se chevauchent : « pas de preuve » ne veut pas dire « pas d'écart ». "
            f"Avec des défauts rares, il faut environ **{fr(needed, 0)} pièces** par fournisseur."
        )
else:
    cols[0].metric("Fausses alertes (aucun écart)", f"{fr(detected, 1)} %",
                   help=f"≈ α = {fr(100 * ALPHA, 0)} % par construction")
    st.info("Les deux fournisseurs sont identiques : un écart « significatif » est une "
            "fausse alerte, qui arrive dans environ α = 5 % des essais"
            + (" — et ce tirage en est justement une." if significant else "."))

# C. D'où vient le χ² : observé contre attendu
st.markdown("##### D'où vient le χ² ?")
st.markdown(
    "Si le fournisseur n'avait **aucun** effet, les pièces mauvaises se répartiraient comme le "
    f"total : {fr(bad_old + bad_new, 0)} mauvaises sur {fr(2 * n, 0)} pièces, donc autant chez "
    "chacun. On compare ce qu'on **observe** à ce qu'on **attendrait** :"
)
expected = test["expected"]
st.dataframe(pd.DataFrame({
    "fournisseur": ["ancien", "nouveau"],
    "mauvaises observées": [bad_old, bad_new],
    "mauvaises attendues": [fr(e, 1) for e in expected[:, 0]],
    "bonnes observées": [n - bad_old, n - bad_new],
    "bonnes attendues": [fr(e, 1) for e in expected[:, 1]],
}), hide_index=True)
st.markdown(
    f"χ² additionne les écarts de chaque case, rapportés à l'attendu : **χ² = "
    f"{fr(test['chi2'], 2)}**. Plus il est grand, moins le hasard l'explique (p = "
    f"{fr_p(test['p_value'])}). Les cases « mauvaises » pèsent presque tout : un écart de "
    "quelques pièces sur un attendu petit compte beaucoup."
)
if test["min_expected"] < 5:
    st.warning(
        f"Une case attend moins de 5 pièces ({fr(test['min_expected'], 1)}) : la loi du χ² "
        f"devient approximative. Le test exact de Fisher donne p = {fr_p(test['fisher_p'])}."
    )

# D. Carte p : suivre le taux équipe par équipe
st.markdown("##### Au fil des équipes : la carte p")
st.markdown(
    f"Même atelier, vu dans le temps : {N_SHIFTS} équipes, nouveau fournisseur à partir de "
    f"l'équipe {CHANGE_AT + 1}. Les limites sont calculées sur les {CHANGE_AT} premières "
    "équipes (ancien fournisseur)."
)
size = st.select_slider("Pièces par équipe", [100, 400, 1000], value=400)
defectives = simulate_defectives(N_SHIFTS, size, p_old, CHANGE_AT, p_new, seed + 1)
chart, p_bar = p_chart(defectives, [size] * N_SHIFTS, reference=CHANGE_AT)
shifts = list(range(1, N_SHIFTS + 1))
fig = plots.control_chart(shifts, 100 * chart["p"], 100 * p_bar, 100 * chart["lcl"].iloc[0],
                          100 * chart["ucl"].iloc[0], "% de pièces mauvaises",
                          out=chart["out"], center_label="p̄", x_title="équipe")
plots.add_center(fig, CHANGE_AT + 0.5, "nouveau fournisseur")
show_chart(fig)
after = chart.iloc[CHANGE_AT:]
caught = int(after["out"].sum())
first = int(after.index[after["out"]][0]) + 1 if caught else None
cumulative = two_proportion_test(int(defectives[:CHANGE_AT].sum()), CHANGE_AT * size,
                                 int(defectives[CHANGE_AT:].sum()), (N_SHIFTS - CHANGE_AT) * size)
cols = st.columns(3)
cols[0].metric("Équipes hors limites après le changement", f"{caught} / {N_SHIFTS - CHANGE_AT}")
cols[1].metric("Première alerte", f"équipe {first}" if first else "aucune",
               help=f"Le changement a lieu avant l'équipe {CHANGE_AT + 1}")
cols[2].metric("χ² avant / après (cumulé)", fr_p(cumulative["p_value"]),
               help=f"{fr(CHANGE_AT * size, 0)} pièces de chaque côté")
st.markdown(
    "La carte p juge **chaque équipe seule** : elle sonne vite si le taux saute fort, mais une "
    "hausse modérée reste souvent sous la limite. Le χ² **cumule** toutes les équipes : il voit "
    "des écarts plus petits, mais seulement après coup. Les deux se complètent : la carte pour "
    "réagir, le χ² pour trancher."
)
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"\hat{p} = \frac{\text{pièces mauvaises}}{\text{pièces contrôlées}}"
         r"\qquad\qquad \chi^2 = \sum_{\text{cases}} \frac{(O - E)^2}{E}"
         r"\qquad E = \frac{\text{total ligne} \times \text{total colonne}}{\text{total}}")
st.markdown(
    "- **O** = observé dans une case, **E** = attendu si le groupe n'a aucun effet. "
    "Degrés de liberté : (lignes − 1) × (colonnes − 1), soit 1 pour deux fournisseurs × "
    "bon/mauvais. Le même χ² marche pour 3 fournisseurs, 5 jours, 7 types de défauts…\n"
    "- Pour deux groupes, le χ² est exactement le test de comparaison de deux proportions "
    "(χ² = z²) : un seul test, deux noms.\n"
    "- **Règle d'usage** : chaque attendu E ≥ 5. Sinon (défauts très rares), test **exact de "
    "Fisher**.\n"
    "- Le χ² dit « différent ou pas », pas « de combien » : toujours donner les deux taux et "
    "le **ratio** (ici ×" + fr(p_new / p_old, 1) + "), avec leur fourchette (chapitre 6)."
)
st.latex(r"\text{carte p : } \bar{p} \pm 3\sqrt{\frac{\bar{p}(1-\bar{p})}{n}}"
         r"\qquad\qquad n_{\text{nécessaire}} \approx "
         r"\frac{(z_{1-\alpha/2} + z_{\text{puissance}})^2\,[p_A(1-p_A) + p_B(1-p_B)]}"
         r"{(p_B - p_A)^2}")
st.markdown(
    "La carte p, c'est la carte X̄ des comptages : le bruit d'une proportion vaut "
    "√(p̄(1 − p̄)/n), plus large quand l'équipe produit peu. La formule de droite dit combien "
    "de pièces il faut : l'écart à voir est **au carré** au dénominateur. Un écart deux fois "
    "plus petit demande quatre fois plus de pièces."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
supplier, unmeasured_late, newcomer, wear = workshop_tables()

# A. Nouveau fournisseur : carte p hebdomadaire des bavures à l'ébavurage
st.markdown("##### Nouveau fournisseur : la carte p des bavures")
st.markdown(
    f"Pièces avec bavures (BAV) trouvées à l'ébavurage, semaine par semaine "
    f"({fr(supplier['produced'].sum(), 0)} pièces en 2 ans). Les limites sont calculées sur "
    f"les semaines **avant** la première livraison du nouveau fournisseur "
    f"({SUPPLIER_CHANGE.strftime('%d/%m/%Y')}) ; elles sont plus larges les semaines où "
    "l'atelier a peu produit (congés)."
)
reference = int((supplier.index < SUPPLIER_CHANGE).sum())
weekly, p_bar_bav = p_chart(supplier["defects"], supplier["produced"], reference=reference)
fig = plots.control_chart(supplier.index, 100 * weekly["p"], 100 * p_bar_bav,
                          100 * weekly["lcl"], 100 * weekly["ucl"], "% de pièces avec bavures",
                          out=weekly["out"], center_label="p̄", x_title="semaine")
show_chart(fig)
alarm_weeks = supplier.index[weekly["out"].to_numpy()]
before = supplier[(supplier.index >= SUPPLIER_CHANGE - COMPARE_WINDOW)
                  & (supplier.index < SUPPLIER_CHANGE)]
after = supplier[(supplier.index >= SUPPLIER_CHANGE)
                 & (supplier.index < SUPPLIER_CHANGE + COMPARE_WINDOW)]
bav_test = two_proportion_test(int(before["defects"].sum()), int(before["produced"].sum()),
                               int(after["defects"].sum()), int(after["produced"].sum()))
cols = st.columns(3)
cols[0].metric("Semaines hors limites", f"{len(alarm_weeks)} / {len(supplier)}",
               help=(f"du {alarm_weeks[0].strftime('%d/%m/%Y')} au "
                     f"{alarm_weeks[-1].strftime('%d/%m/%Y')}" if len(alarm_weeks) else None))
cols[1].metric("Bavures, 8 semaines avant → après", f"{pct(bav_test['p_a'], 2)} → "
               f"{pct(bav_test['p_b'], 2)}", help=f"× {fr(bav_test['ratio'], 1)}")
cols[2].metric("p-value (χ²)", fr_p(bav_test["p_value"]))
st.markdown(
    f"Le taux de bavures est multiplié par **{fr(bav_test['ratio'], 1)}** dès la première "
    f"semaine, et la carte sonne **{len(alarm_weeks)} semaines de suite**, puis revient dans "
    "ses limites : sans aucune fausse alerte le reste des deux ans. La carte dit **quand** "
    "et **combien de temps** ; le χ² confirme l'écart. Que le fournisseur en soit la cause, "
    "c'est l'explication la plus simple (même date, même défaut) ; elle se vérifie sur les "
    "barres elles-mêmes (bavures à la coupe, état de surface)."
)

# B. Postes sans autocontrôle : défauts trouvés tard
st.markdown("##### Sans autocontrôle : des défauts trouvés plus tard ?")
st.markdown(
    f"Les fraiseuses {UNMEASURED_LABEL} ne mesurent pas Ø1 / Ø2 au poste. Parmi tous les "
    "défauts des machines, quelle part n'est découverte qu'au **contrôle final** ou chez le "
    "**client** ?"
)
late_test = two_proportion_test(
    int(unmeasured_late.loc[OTHER_MACHINES, "late"]),
    int(unmeasured_late.loc[OTHER_MACHINES, "defects"]),
    int(unmeasured_late.loc[UNMEASURED_LABEL, "late"]),
    int(unmeasured_late.loc[UNMEASURED_LABEL, "defects"]))
late_ci = [proportion_ci(row["late"], row["defects"]) for _, row in unmeasured_late.iterrows()]
show_chart(plots.ci_ranking(
    unmeasured_late.index, unmeasured_late["pct"], [100 * c["low"] for c in late_ci],
    [100 * c["high"] for c in late_ci], "% des défauts trouvés tard (fourchette à 95 %)",
    highlight=[UNMEASURED_LABEL]))
st.markdown(
    f"**{pct(late_test['p_b'])}** des défauts de {UNMEASURED_LABEL} sont trouvés tard, "
    f"contre **{pct(late_test['p_a'])}** sur les autres machines (× "
    f"{fr(late_test['ratio'], 1)}, p {fr_p(late_test['p_value'])}). Le contrôle au poste "
    "arrête les défauts là où ils coûtent le moins : une pièce, au lieu d'un tri au contrôle "
    "final ou d'une réclamation client (le coût est chiffré au chapitre « coût »)."
)

# C. Nouvel opérateur : le rebut selon l'ancienneté
st.markdown(f"##### Nouvel opérateur : {NEW_OPERATOR} sur {NEW_OPERATOR_POST}")
st.markdown(
    f"Embauche de {NEW_OPERATOR} le {newcomer.attrs['hire'].strftime('%d/%m/%Y')} sur "
    f"{NEW_OPERATOR_POST}. Son rebut (défauts déclarés au poste), tranche d'ancienneté par "
    "tranche d'ancienneté, comparé aux autres opérateurs du même poste :"
)
newcomer_ci = [proportion_ci(row["defects"], row["produced"]) for _, row in newcomer.iterrows()]
show_chart(plots.ci_ranking(
    newcomer.index, newcomer["pct"], [100 * c["low"] for c in newcomer_ci],
    [100 * c["high"] for c in newcomer_ci], "% de rebut (fourchette à 95 %)",
    highlight=[label for label in newcomer.index if label != OTHER_OPERATORS]))
others = newcomer.loc[OTHER_OPERATORS]
first, last = newcomer.index[0], newcomer.index[-2]
start_test = two_proportion_test(int(others["defects"]), int(others["produced"]),
                                 int(newcomer.loc[first, "defects"]),
                                 int(newcomer.loc[first, "produced"]))
late_period = two_proportion_test(int(others["defects"]), int(others["produced"]),
                                  int(newcomer.loc[last, "defects"]),
                                  int(newcomer.loc[last, "produced"]))
st.markdown(
    f"- **{first}** : {pct(start_test['p_b'])} contre {pct(start_test['p_a'])} pour les "
    f"autres (× {fr(start_test['ratio'], 1)}, p {fr_p(start_test['p_value'])}).\n"
    f"- **{last}** : {pct(late_period['p_b'])}, p = {fr_p(late_period['p_value'])} : "
    + ("plus d'écart démontrable avec les autres." if late_period["p_value"] >= ALPHA
       else "l'écart reste démontrable.")
    + "\n\nC'est une **courbe d'apprentissage**, pas un « mauvais opérateur » : la question "
    "utile est la durée et l'accompagnement de la formation (la forme de la courbe : "
    "chapitre 10)."
)

# D. Usure d'outil : χ² sur plus de deux groupes
st.markdown("##### Usure d'outil : le χ² sur plusieurs groupes")
st.markdown(
    "Sur les tours et fraiseuses (sauf M07 et M12, dont le rebut a d'autres causes : chapitres "
    "4 et 5), chaque équipe est classée selon le nombre d'équipes écoulées depuis le dernier "
    f"changement d'outil (0 = outil neuf ; {MAX_SINCE_TOOL} = {MAX_SINCE_TOOL} ou plus)."
)
show_chart(plots.column_chart([str(s) for s in wear.index], wear["pct"], "% de rebut",
                              highlight=[str(wear.index[-1])]))
wear_test = chi2_test(np.column_stack([wear["defects"], wear["produced"] - wear["defects"]]))
st.markdown(
    f"Tableau {len(wear)} groupes × (mauvaises, bonnes) : χ² = {fr(wear_test['chi2'], 0)} "
    f"pour {wear_test['dof']} degrés de liberté, p {fr_p(wear_test['p_value'])}. Le rebut passe "
    f"de **{pct(wear['pct'].iloc[0] / 100, 2)}** avec un outil neuf à "
    f"**{pct(wear['pct'].iloc[-1] / 100, 2)}** après {MAX_SINCE_TOOL} équipes. Le χ² dit "
    "seulement « les groupes ne sont pas pareils » ; la régularité de la montée (combien de "
    "rebut en plus par équipe) se mesure par une pente : chapitre 10."
)
data_note()
common_mistake(
    f"Croire qu'une p-value minuscule prouve un effet **important**. Ici, "
    f"{fr(wear['produced'].sum() / 1e6, 1)} millions de pièces : entre deux groupes d'un "
    "million de pièces, même 0,80 % contre 0,85 % serait « significatif ». Le χ² répond à "
    "« est-ce le hasard ? », jamais à « est-ce grave ? » : pour décider, regarder les "
    "**taux** et le **ratio** (ici, le rebut double avant le changement d'outil)."
)

footer(CHAPTER)
