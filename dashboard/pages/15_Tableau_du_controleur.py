"""Page 15 — Tableau du contrôleur qualité production : où aller ce matin, et le contrôle sert-il ?

Ce n'est pas un chapitre : pas de simulation ni de curseurs. C'est l'outil du contrôleur
(E042, personne fictive), bâti avec les méthodes du guide sur les données de l'atelier :
  A. les machines du jour : les 5 premiers postes par score pondéré (qhse.control) ;
  B. d'où viennent les poids : régression de Poisson apprise sur 2024 (chapitres 9 et 10) ;
  C. la règle tient-elle ? comparaison des règles sur 2025 (données jamais vues) ;
  D. les 6 indicateurs du plan de travail (mois et semaine du jour choisi) ;
  E. ce qu'il ne faut pas conclure.
Calculs : qhse.control (réutilisé par le projet 2, Django). Paramètres : plant.yaml, « control ».
"""

from datetime import timedelta

import numpy as np
import pandas as pd
import streamlit as st

from loader import load_tables
from qhse import plots
from qhse.config import load_plant_config
from qhse.control import (
    ALL_FACTORS,
    FACTOR_LABELS,
    actions_on_time,
    after_intervention_nok,
    checks_weekly,
    compare_rules,
    daily_counts,
    factor_effects,
    lot_quality,
    post_day_scrap,
    rejected_lots_monthly,
    risk_factors,
    risk_of_the_day,
    scrap_kpi_monthly,
)
from ui import REPO_URL, fr, page_link, page_setup, show_chart


@st.cache_data(show_spinner="Le contrôleur prépare sa tournée…")
def controller_data() -> dict:
    """Tout ce que la page affiche, calculé une fois (moins de 3 secondes).

    Étapes : A. facteurs de chaque poste-jour ; B. poids appris avant
    control.weights_train_until (2024) ; C. règles comparées après (2025) ;
    D. indicateurs du plan de travail.
    """
    tables, cfg = load_tables(), load_plant_config()
    control = cfg["control"]
    risk = risk_factors(tables, cfg)                                          # A.
    scrap = post_day_scrap(tables)
    effects = factor_effects(risk, scrap, until=control["weights_train_until"])   # B.
    rules = compare_rules(risk, scrap, effects["weight"], control["weights_train_until"],
                          n=control["daily_machines"])                        # C.
    last_day = tables["shift_reports"]["date"].max()
    return {                                                                  # D.
        "cfg": control, "risk": risk, "effects": effects, "rules": rules,
        "busy": daily_counts(risk),
        "scrap_kpi": scrap_kpi_monthly(tables, cfg),
        "lots": rejected_lots_monthly(lot_quality(tables),
                                      control["kpi"]["rejected_lot_threshold"]),
        "weekly": checks_weekly(tables["control_checks"]),
        "after": after_intervention_nok(tables["control_checks"]),
        "actions": actions_on_time(tables["corrective_actions"], last_day),
    }


def factor_list(row: pd.Series) -> str:
    """Les facteurs présents sur un poste-jour, en français, séparés par « · »."""
    return " · ".join(FACTOR_LABELS[f] for f in ALL_FACTORS if row[f])


page_setup("Tableau du contrôleur")
data = controller_data()
control, risk, effects = data["cfg"], data["risk"], data["effects"]
n_machines = control["daily_machines"]
n_posts = risk["workstation_id"].nunique()

st.title("Tableau du contrôleur qualité production")
st.caption("Un outil, pas un chapitre : les méthodes du guide au service d'un poste de travail.")
st.info(
    f"**Chaque matin, le contrôleur n'a le temps de voir que {n_machines} machines sur "
    f"{n_posts}. Lesquelles d'abord ? Et ses contrôles servent-ils à quelque chose ?**"
)
st.markdown(
    "Le contrôleur qualité production (E042, personne fictive) passe aux postes : première "
    "pièce après un réglage, recontrôle, audit de poste, sondage. Le plan de travail donne "
    "8 **facteurs de risque** (tolérance serrée, réglage, réparation, nouvel opérateur…). "
    "Cette page les **pèse** avec les données, choisit les machines du jour et suit les "
    "6 indicateurs du plan."
)

# --- A. Les machines du jour ------------------------------------------------------------
st.subheader("1. Les machines du jour")
first, last = risk["date"].min().date(), risk["date"].max().date()
day = st.date_input("Jour", value=last, min_value=first, max_value=last, format="DD/MM/YYYY")
day_risk = risk[risk["date"] == pd.Timestamp(day)]
if day_risk.empty:
    st.warning("Pas de production ce jour-là (week-end, jour férié ou fermeture) : "
               "choisir un jour ouvré.")
else:
    top = risk_of_the_day(day_risk, effects["weight"], n_machines)
    st.dataframe(pd.DataFrame({
        "machine": top["workstation_id"],
        "rebut attendu": [f"× {fr(np.exp(s), 2)}" for s in top["score"]],
        "liste rouge": np.where(top["on_red_list"], "oui", ""),
        "pièce": top["part_ref"],
        "lot": top["order_ref"],
        "facteurs présents": top.apply(factor_list, axis=1),
    }), hide_index=True)   # colonnes courtes d'abord : lisibles sans faire défiler
    busy = int(data["busy"].get(pd.Timestamp(day), 0))
    st.markdown(
        f"**Rebut attendu** : par rapport à un poste sans facteur pesé (× 1 = rien de "
        f"particulier). Ce jour-là, **{busy} postes** ont au moins 2 facteurs du plan : la "
        f"règle « 2 facteurs ou plus → dans les premières heures » demande plus que les "
        f"{n_machines} machines possibles. D'où le classement par **poids**."
    )

# --- B. D'où viennent les poids --------------------------------------------------------
st.subheader("2. D'où viennent les poids")
train_end = pd.Timestamp(control["weights_train_until"])
labels = [FACTOR_LABELS[f] for f in effects.index]
weighted = [FACTOR_LABELS[f] for f in effects.index if effects.loc[f, "weight"] > 0]
fig = plots.ci_ranking(labels, effects["rate_ratio"], effects["ci_low"], effects["ci_high"],
                       "rebut du poste ce jour-là (× par rapport à sans le facteur)",
                       highlight=weighted)
plots.add_center(fig, 1.0, "sans effet", axis="x")
show_chart(fig)
st.markdown(
    f"Chaque poste-jour **avant le {train_end:%d/%m/%Y}** : nombre de défauts, pièces "
    "produites, facteurs présents. Une **régression de Poisson** (des comptages, chapitre 9 ; "
    "plusieurs facteurs à la fois, chapitre 10) donne pour chaque facteur un **rapport de "
    "taux** et sa fourchette à 95 % (chapitre 6)."
)
st.latex(r"\text{poids} = \ln(\text{rapport de taux}) \ \text{ si la fourchette est "
         r"entièrement au-dessus de 1, sinon } 0")
strongest = effects["rate_ratio"].idxmax()
st.markdown(
    f"- **{len(weighted)} facteurs pèsent** : {', '.join(weighted).lower()}. Le plus fort, rebut "
    f"× {fr(effects.loc[strongest, 'rate_ratio'])} : « {FACTOR_LABELS[strongest].lower()} », "
    "un facteur que le plan ne citait pas, trouvé dans les données.\n"
    f"- **Pièce chère, critique client : poids 0 exprès.** Ils disent ce que **coûte** un "
    "défaut, pas s'il **arrivera** (gravité contre probabilité, comme dans une AMDEC). On les "
    "lit dans la colonne « facteurs présents » pour décider quoi faire, pas pour classer.\n"
    "- **Une fourchette sous 1** (tolérance serrée) ne veut pas dire qu'une tolérance serrée "
    "protège : machine par machine, l'écart disparaît. Il vient de M07, la machine qui "
    "s'use (beaucoup de rebut), qui ne fabrique aucune pièce à tolérance serrée : un "
    "facteur commun (chapitre 5)."
)

# --- C. La règle tient-elle ? ------------------------------------------------------------
st.subheader("3. La règle tient-elle sur des jours jamais vus ?")
rules = data["rules"]
st.dataframe(pd.DataFrame({
    "règle (chaque jour, 5 machines)": rules.index,
    "rebut des machines choisies (ppm)": [fr(v, 0) for v in rules["ppm"]],
    "part du rebut du jour sur ces machines": [f"{fr(100 * v, 1)} %" for v in rules["captured"]],
}), hide_index=True)
cols = st.columns(3)
for col, name in zip(cols, rules.index):
    col.metric(name.capitalize(), f"{fr(100 * rules.loc[name, 'captured'], 1)} %",
               help="Part du rebut de la journée produite sur les machines choisies")
gain = 100 * (rules.loc["score pondéré", "captured"] - rules.loc["au hasard", "captured"])
st.markdown(
    f"Évaluation sur **{int(rules['days'].iloc[0])} jours ouvrés** après le "
    f"{train_end:%d/%m/%Y}, avec les poids appris avant : le score pondéré envoie le "
    f"contrôleur là où se fait le rebut (**+{fr(gain, 1)} points** par rapport au hasard). "
    "Compter les facteurs du plan, sans les peser, fait à peine mieux que le hasard : "
    "c'est l'argument pour mesurer avant de décider."
)

# --- D. Les 6 indicateurs ---------------------------------------------------------------
st.subheader("4. Les 6 indicateurs du plan de travail")
kpi = control["kpi"]
month = pd.Timestamp(day).to_period("M").to_timestamp()
monday = pd.Timestamp(day - timedelta(days=day.weekday()))
st.caption(f"Mois de {month:%m/%Y} et semaine du lundi {monday:%d/%m/%Y} (jour choisi plus haut).")

scrap_kpi = data["scrap_kpi"]
m_row = scrap_kpi.loc[month] if month in scrap_kpi.index else None
lots = data["lots"]
l_row = lots.loc[month] if month in lots.index else None
weekly = data["weekly"]
w_row = weekly.loc[monday] if monday in weekly.index else None
actions = data["actions"]
a_row = actions.loc[month] if month in actions.index else None

c1, c2, c3 = st.columns(3)
c1.metric("1. Rebut € (3 mois) / base",
          "—" if m_row is None or pd.isna(m_row["eur_vs_base_pct"])
          else f"{fr(m_row['eur_vs_base_pct'], 0)} %",
          help=f"Objectif : {fr(kpi['scrap_target_pct'], 0)} % par rapport aux "
               f"{kpi['base_months']} premiers mois")
c2.metric(f"2. Lots > {fr(100 * kpi['rejected_lot_threshold'], 0)} % NC",
          "—" if l_row is None else f"{int(l_row['rejected'])} / {int(l_row['lots'])}",
          help="Lots terminés dans le mois au-dessus du seuil de non-conformes")
c3.metric("3. Contrôles NOK (semaine)",
          "—" if w_row is None else f"{int(w_row['nok_checks'])} / {int(w_row['checks'])}",
          help="Contrôles avec au moins une pièce non conforme")
c4, c5, c6 = st.columns(3)
after = data["after"]
c4.metric("4. 1re pièce NOK après réparation",
          f"{fr(100 * after.loc['après réparation', 'rate'], 1)} %",
          help="Sur les deux ans ; ordinaire : "
               f"{fr(100 * after.loc['ordinaire', 'rate'], 1)} %")
c5.metric("5. Audits de poste (semaine)",
          "—" if w_row is None else f"{int(w_row['audits'])} / {kpi['audits_per_week']}",
          help="Réalisés / objectif ; écarts détaillés dans le graphique plus bas")
c6.metric("6. Actions dans les délais (mois)",
          "—" if a_row is None else f"{fr(100 * a_row['share'], 0)} %",
          help=f"Objectif : plus de {fr(100 * kpi['actions_on_time_target'], 0)} %")

base_eur = scrap_kpi["eur"].iloc[:kpi["base_months"]].mean()
target_eur = base_eur * (1 + kpi["scrap_target_pct"] / 100)
show_chart(plots.line_chart(
    scrap_kpi.index,
    {"Rebut € par mois (moyenne sur 3 mois)": scrap_kpi["eur_3m"],
     f"Objectif ({fr(kpi['scrap_target_pct'], 0)} % / base)": [target_eur] * len(scrap_kpi)},
    y_title="€ par mois"))
met = int(scrap_kpi["target_met"].sum())
st.markdown(
    f"**Indicateur 1.** L'objectif ({fr(kpi['scrap_target_pct'], 0)} %) "
    + ("n'est **jamais** atteint. " if met == 0 else f"n'est atteint que {met} mois. ")
    + "Ce n'est pas un échec du contrôleur : dans ces données fictives, son journal est ajouté "
    "**à côté** de la production, sans effet sur elle (le générateur ne fait pas baisser le "
    "rebut quand on contrôle mieux). À l'atelier, c'est cette courbe qui dira si le poste "
    "rapporte."
)

show_chart(plots.ci_ranking(
    after.index, 100 * after["rate"], 100 * after["low"], 100 * after["high"],
    "premières pièces NOK (%), fourchette à 95 %", highlight=["après réparation"]))
st.markdown(
    "**Indicateur 4.** Une première pièce après réparation est NOK "
    f"**{fr(after.loc['après réparation', 'rate'] / after.loc['ordinaire', 'rate'], 1)} fois** "
    "plus souvent qu'une première pièce ordinaire, et les fourchettes ne se touchent pas. "
    "C'est la preuve que la règle « contrôle après intervention » vise juste "
    "(phénomène caché n° 13, voir la page Vérification)."
)

months = [f"{m:%m/%y}" for m in actions.index]
good = [lab for lab, s in zip(months, actions["share"]) if s >= kpi["actions_on_time_target"]]
show_chart(plots.column_chart(months, 100 * actions["share"],
                              "% des actions réalisées dans les délais", highlight=good,
                              value_format=",.0f", show_values=False))
on_time = 100 * actions["on_time"].sum() / actions["due"].sum()
st.markdown(
    f"**Indicateur 6.** En moyenne **{fr(on_time, 0)} %** des actions sont faites à temps ; "
    f"l'objectif ({fr(100 * kpi['actions_on_time_target'], 0)} %) n'est tenu que "
    f"{len(good)} mois sur {len(actions)} (colonnes en couleur)."
)
worst_lot = lots["worst_rate"].max()
st.markdown(
    f"**Indicateurs 2, 3, 5.** Aucun lot ne dépasse "
    f"{fr(100 * kpi['rejected_lot_threshold'], 0)} % de non-conformes (le pire : "
    f"{fr(100 * worst_lot, 1)} %) : avec un rebut de l'ordre de 0,7 %, ce seuil ne se "
    f"déclenche jamais, il faudrait le fixer d'après les lots de l'atelier. En moyenne par "
    f"semaine : {fr(weekly['checks'].mean(), 0)} contrôles, "
    f"{fr(weekly['nok_checks'].mean(), 1)} NOK, {fr(weekly['audits'].mean(), 1)} audits "
    f"de poste (objectif {kpi['audits_per_week']})."
)

# --- E. Limites ---------------------------------------------------------------------------
st.subheader("Ce qu'il ne faut pas conclure")
st.markdown(
    "- **« Le contrôleur ne sert à rien, le rebut ne baisse pas. »** Les données sont "
    "fictives et n'ont pas cet effet en retour : on ne peut juger ici que le choix des "
    "machines (bloc 3), pas le gain final.\n"
    "- **« Les poids sont valables partout. »** Ils sont appris sur une année d'un atelier "
    "inventé ; dans une vraie usine, les réapprendre chaque année, et les comparer encore au "
    "hasard.\n"
    "- **« Un facteur sans poids est sans importance. »** Pièce chère et critique client ne "
    "rendent pas un défaut plus probable, mais plus grave : ils restent dans la décision."
)
st.divider()
page_link("pages/13_Verification.py", "13. Vérification", "🔎")
page_link("app.py", "Table des matières", "🏠")
st.caption("Toutes les données, personnes et références sont inventées · "
           f"[code source]({REPO_URL})")
