"""Chapitre 9 — Événements rares : loi de Poisson.

Question : trois accidents ce mois-ci : alerte ou malchance ?
Calculs : qhse.metrics (probabilités de Poisson, seuil d'alerte, intervalle d'une fréquence,
risque de fausse alerte sur plusieurs mois), qhse.simulation (accidents par mois), qhse.plots.
Données : événements santé-sécurité, heures travaillées (rapports d'équipe), pannes ;
indicateurs : qhse.kpi (TF, TG, fréquences par poste, MTBF).
"""

import pandas as pd
import streamlit as st

from chapters import get_chapter
from loader import load_tables
from qhse import plots
from qhse.config import load_plant_config
from qhse.kpi import (
    frequency_rate,
    monthly_counts,
    mtbf_table,
    rates_by_group,
    report_hours,
    running_hours,
    severity_rate,
)
from qhse.metrics import (
    bonferroni_alpha,
    dispersion_index,
    family_false_alarm_pct,
    poisson_alert_threshold,
    poisson_ci,
    poisson_probabilities,
    poisson_rate_test,
)
from qhse.simulation import simulate_event_counts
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

CHAPTER = get_chapter(9)
MONTHS, CHANGE_AT = 24, 12   # deux ans simulés ; le « vrai taux » peut changer au mois 13
WORRY = 3                    # « trois accidents ce mois-ci » : le mois qui inquiète
ALERT_RISK = 0.01            # seuil d'alerte : moins de 1 % de chances par malchance seule
K_MAX = 10                   # nombres d'accidents affichés : 0 à 10
# Application : choix d'analyse
ALPHA = 0.05
STAFF_ROLES = ["operateur", "controleur"]      # personnel dont les heures sont connues
ACCIDENTS = ["accident_arret", "accident_sans_arret"]
INJURIES = ["soins", *ACCIDENTS]               # toutes les blessures (victime identifiée)
OLD_MACHINE = "M12"                            # machine ancienne (chapitres 2, 5, 6)


@st.cache_data(show_spinner=False)
def workshop_tables() -> dict:
    """Comptages et expositions du bloc 4 (personnel de production, machines)."""
    t = load_tables()
    cfg = load_plant_config()
    reports, safety, posts = t["shift_reports"], t["safety_events"], t["workstations"]
    start, end = (pd.Timestamp(f"2000-01-01 {cfg['shifts']['hours']['matin'][k]}")
                  for k in ("start", "end"))
    shift_h = (end - start).total_seconds() / 3600
    # A. Heures du personnel de production et ses événements
    hours = report_hours(reports, shift_h)
    roles = t["employees"].set_index("employee_id")["role"]
    staff = safety[safety["victim_id"].map(roles).isin(STAFF_ROLES)]
    months = pd.period_range(pd.Timestamp(cfg["period"]["start"]),
                             periods=12 * cfg["period"]["years"], freq="M")
    stops = staff[staff["kind"] == "accident_arret"]
    year = reports["date"].dt.year.to_numpy()
    stop_year = pd.to_datetime(stops["occurred_at"]).dt.year
    # B. Blessures par poste, heures par poste
    hours_by_post = hours.groupby(reports.set_index("report_id")["workstation_id"]).sum()
    injured = staff[staff["kind"].isin(INJURIES)].groupby("workstation_id").size()
    # C. Pannes et heures de marche
    failures = t["maintenance_events"].query("kind == 'panne'").groupby("workstation_id").size()
    return {
        "monthly": monthly_counts(staff.loc[staff["kind"].isin(ACCIDENTS), "occurred_at"],
                                  months),
        "hours": float(hours.sum()),
        "stops": len(stops), "days_lost": float(stops["days_lost"].sum()),
        "year_hours": {y: float(hours.to_numpy()[year == y].sum()) for y in sorted(set(year))},
        "year_stops": {y: int((stop_year == y).sum()) for y in sorted(set(year))},
        "by_post": rates_by_group(injured, hours_by_post, 1e5),
        "mtbf": mtbf_table(failures, running_hours(reports, shift_h)),
        "machines": posts.loc[posts["ws_type"] == "machine", "workstation_id"].tolist(),
    }



page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "L'atelier compte en moyenne un ou deux accidents par mois. Ce mois-ci, trois : la "
    "direction demande ce qui a changé. Mais les accidents sont **rares** et arrivent "
    "**au hasard** : un mois chargé peut n'être que de la malchance. Où passe la frontière ?",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    "On choisit le **vrai** taux d'accidents de l'atelier (la moyenne à long terme). Chaque "
    "mois, le nombre d'accidents varie au hasard autour de ce taux : c'est la **loi de "
    "Poisson**, la loi des événements rares et indépendants."
)
c1, c2 = st.columns(2)
lam = c1.slider("Vrai taux : accidents par mois en moyenne", 0.5, 5.0, 1.5, 0.5)
lam_after = c2.slider(f"Vrai taux à partir du mois {CHANGE_AT + 1}", 0.5, 5.0, 1.5, 0.5,
                      help="Égal au premier : rien ne change. Plus haut : vraie dégradation.")
seed = simulation_seed("ch09")

# A. La loi : combien d'accidents dans un mois, si le taux ne change pas ?
probs = poisson_probabilities(lam, K_MAX)
labels = [str(k) for k in probs["k"]]
fig = plots.column_chart(labels, 100 * probs["p"], "% des mois",
                         highlight=[k for k in labels if int(k) >= WORRY], value_format=",.0f")
fig.update_xaxes(title_text="accidents dans le mois")
show_chart(fig)
at_least = float(probs.loc[WORRY, "p_at_least"])
threshold = poisson_alert_threshold(lam, ALERT_RISK)
cols = st.columns(3)
cols[0].metric(f"Un mois à {WORRY} accidents ou plus", f"{fr(100 * at_least, 0)} %",
               help=f"≈ 1 mois sur {fr(1 / at_least, 0)}" if at_least > 0.01 else None)
cols[1].metric("Un mois sans accident", f"{fr(100 * probs.loc[0, 'p'], 0)} %")
cols[2].metric("Seuil d'alerte", f"{threshold} accidents",
               help=f"Le plus petit nombre qui a moins de {fr(100 * ALERT_RISK, 0)} % de "
                    "chances d'arriver par simple malchance")
st.markdown(
    f"Avec {fr(lam, 1)} accident par mois en moyenne, un mois à **{WORRY} ou plus** arrive "
    f"dans **{fr(100 * at_least, 0)} %** des mois, sans que rien n'ait changé. "
    f"Il faut **{threshold}** accidents dans un mois pour que la malchance devienne "
    "invraisemblable."
)

# B. Deux ans, mois par mois
st.markdown("##### Deux ans d'accidents, mois par mois")
counts = simulate_event_counts(MONTHS, lam, CHANGE_AT, lam_after, seed)
months = [f"{m}" for m in range(1, MONTHS + 1)]
fig = plots.column_chart(months, counts, "accidents",
                         highlight=[m for m, c in zip(months, counts) if c >= WORRY],
                         value_format=",.0f")
fig.update_xaxes(title_text="mois")
plots.add_center(fig, threshold - 0.5, f"seuil d'alerte ({threshold})", axis="y")
show_chart(fig)
busy = int((counts >= WORRY).sum())
alarms = int((counts >= threshold).sum())
cols = st.columns(2)
cols[0].metric(f"Mois à {WORRY} accidents ou plus", f"{busy} / {MONTHS}")
cols[1].metric("Mois au-dessus du seuil d'alerte", f"{alarms} / {MONTHS}",
               help=f"Risque d'au moins une fausse alerte en {MONTHS} mois : "
                    f"{fr(family_false_alarm_pct(ALERT_RISK, MONTHS), 0)} % (chapitre 7)")
if lam_after == lam:
    st.info(
        f"Le vrai taux n'a **jamais** changé, et pourtant {busy} mois sur {MONTHS} comptent "
        f"{WORRY} accidents ou plus. Chercher « ce qui a changé » ces mois-là, c'est expliquer "
        "le hasard."
    )

# C. Un an contre l'autre : la fourchette d'une fréquence
st.markdown("##### Un mois ne dit presque rien ; un an, davantage")
years = {"année 1": int(counts[:CHANGE_AT].sum()), "année 2": int(counts[CHANGE_AT:].sum())}
ci = {name: poisson_ci(total, CHANGE_AT) for name, total in years.items()}
one_month = poisson_ci(WORRY)
show_chart(plots.ci_ranking(
    list(ci), [c["rate"] for c in ci.values()], [c["low"] for c in ci.values()],
    [c["high"] for c in ci.values()], "accidents par mois (fourchette à 95 %)"))
rise = poisson_rate_test(years["année 1"], CHANGE_AT, years["année 2"], MONTHS - CHANGE_AT)
proven = rise["p_value"] < 0.05
st.markdown(
    f"Un seul mois à {WORRY} accidents laisse un vrai taux entre "
    f"**{fr(one_month['low'], 1)} et {fr(one_month['high'], 1)}** par mois : presque tout est "
    f"possible. Sur 12 mois, la fourchette se resserre (année 1 : {years['année 1']} "
    f"accidents, de {fr(ci['année 1']['low'], 1)} à {fr(ci['année 1']['high'], 1)} par mois). "
    + f"Année 2 : {years['année 2']} accidents. Le test exact de deux fréquences donne "
    f"p = {fr_p(rise['p_value'])} : "
    + ("l'écart entre les deux années est **démontré**." if proven else
       "**pas de preuve** d'un changement entre les deux années.")
)
if lam_after != lam and not proven:
    st.warning(
        f"Le vrai taux est pourtant passé de {fr(lam, 1)} à {fr(lam_after, 1)}. Avec des "
        "événements rares, même un an de données peut ne pas suffire : c'est pourquoi on suit "
        "aussi les presqu'accidents et les soins, bien plus nombreux."
    )
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"P(X = k) = \frac{e^{-\lambda}\,\lambda^k}{k!}"
         r"\qquad\qquad \text{moyenne} = \lambda \qquad \sigma = \sqrt{\lambda}")
st.markdown(
    "- **λ** = nombre moyen d'événements par période ; **k** = nombre observé ce mois-ci.\n"
    "- L'écart-type vaut √λ : à λ = 1,5, σ ≈ 1,2, presque autant que la moyenne. Pour les "
    "événements rares, **le bruit est aussi grand que le signal**.\n"
    f"- **Seuil d'alerte** : le plus petit k avec P(X ≥ k) < {fr(100 * ALERT_RISK, 0)} %. "
    "Sur des petits nombres, il remplace la limite λ + 3√λ des cartes de contrôle.\n"
    "- **Fourchette d'une fréquence** (exacte, de Garwood) : k événements sur une durée T "
    "donnent λ entre χ²(2,5 % ; 2k)/2T et χ²(97,5 % ; 2k + 2)/2T. Elle reste juste pour "
    "0, 1 ou 2 événements.\n"
    "- **Comparer deux périodes** : si le taux n'a pas changé, chaque événement tombe dans la "
    "période B avec la probabilité T_B / (T_A + T_B), comme un tirage à pile ou face : test "
    "binomial exact. Deux fourchettes qui se chevauchent ne prouvent **pas** l'absence d'écart."
)
st.latex(r"TF = \frac{\text{accidents avec arrêt} \times 10^6}{\text{heures travaillées}}"
         r"\qquad TG = \frac{\text{jours perdus} \times 10^3}{\text{heures travaillées}}"
         r"\qquad MTBF = \frac{\text{temps de marche}}{\text{nombre de pannes}}")
st.markdown(
    "Les indicateurs sécurité et maintenance sont des **fréquences** : un nombre d'événements "
    "rapporté à une exposition (heures travaillées, heures de marche). Ils héritent donc du "
    "bruit de Poisson : un TF calculé sur un mois ou sur un petit atelier saute d'un mois à "
    "l'autre sans que rien ne change. Toujours l'accompagner de sa fourchette."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
data = workshop_tables()
monthly, staff_hours, injuries, mtbf = data["monthly"], data["hours"], data["by_post"], data["mtbf"]
st.markdown(
    "Population : le **personnel de production** (opérateurs et contrôleurs), dont les heures "
    f"sont connues par les rapports d'équipe : {fr(staff_hours, 0)} heures en deux ans. Les "
    "accidents des techniciens pendant les réparations sont étudiés au chapitre 7."
)

# A. Les mois « à trois accidents »
st.markdown("##### Les mois à trois accidents")
lam_hat = float(monthly.mean())
data_threshold = poisson_alert_threshold(lam_hat, ALERT_RISK)
labels = [m.strftime("%m/%y") for m in monthly.index]
fig = plots.column_chart(labels, monthly, "accidents (avec ou sans arrêt)",
                         highlight=[m for m, c in zip(labels, monthly) if c >= WORRY],
                         value_format=",.0f")
plots.add_center(fig, data_threshold - 0.5, f"seuil d'alerte ({data_threshold})", axis="y")
show_chart(fig)
expected_busy = len(monthly) * float(poisson_probabilities(lam_hat, WORRY).loc[WORRY,
                                                                               "p_at_least"])
dispersion = dispersion_index(monthly)
cols = st.columns(3)
cols[0].metric("Accidents par mois (moyenne)", fr(lam_hat, 2))
cols[1].metric(f"Mois à {WORRY} ou plus", f"{int((monthly >= WORRY).sum())} / {len(monthly)}",
               help=f"Attendu par le seul hasard (Poisson) : {fr(expected_busy, 1)}")
cols[2].metric("Variance / moyenne", fr(dispersion, 2),
               help="≈ 1 pour une loi de Poisson ; nettement plus : des grappes, une cause "
                    "commune certains mois")
st.markdown(
    f"Avec {fr(lam_hat, 2)} accident par mois en moyenne, le hasard seul produit environ "
    f"{fr(expected_busy, 1)} mois à {WORRY} accidents ou plus en deux ans ; l'atelier en a "
    f"eu {int((monthly >= WORRY).sum())}. Aucun mois n'atteint le seuil d'alerte "
    f"({data_threshold}), et la variance vaut à peu près la moyenne ({fr(dispersion, 2)}) : "
    "ces mois chargés ressemblent à de la **malchance**, pas à une dérive."
    if (monthly < data_threshold).all() else
    f"Au moins un mois dépasse le seuil d'alerte ({data_threshold}) : celui-là mérite une "
    "analyse de causes."
)

# B. TF et TG de l'atelier, et l'évolution d'une année sur l'autre
st.markdown("##### TF et TG de l'atelier")
tf = frequency_rate(data["stops"], staff_hours, 1e6)
tg = severity_rate(data["days_lost"], staff_hours)
year_tf = {y: frequency_rate(k, data["year_hours"][y], 1e6) for y, k in data["year_stops"].items()}
y1, y2 = list(year_tf)
trend = poisson_rate_test(data["year_stops"][y1], data["year_hours"][y1],
                          data["year_stops"][y2], data["year_hours"][y2])
cols = st.columns(3)
cols[0].metric("TF (accidents avec arrêt / 10⁶ h)", fr(tf["rate"], 0),
               help=f"{data['stops']} accidents avec arrêt ; fourchette à 95 % : "
                    f"{fr(tf['low'], 0)} à {fr(tf['high'], 0)}")
cols[1].metric("TG (jours perdus / 10³ h)", fr(tg, 2),
               help=f"{fr(data['days_lost'], 0)} jours perdus")
cols[2].metric(f"TF {y1} → {y2}", f"{fr(year_tf[y1]['rate'], 0)} → {fr(year_tf[y2]['rate'], 0)}",
               help=f"Test exact de deux fréquences : p = {fr_p(trend['p_value'])}")
st.markdown(
    f"Le TF vaut {fr(tf['rate'], 0)}, mais avec {data['stops']} accidents seulement, sa "
    f"fourchette va de **{fr(tf['low'], 0)} à {fr(tf['high'], 0)}**. D'une année sur l'autre, "
    f"il passe de {fr(year_tf[y1]['rate'], 0)} à {fr(year_tf[y2]['rate'], 0)} : "
    + ("une évolution démontrée." if trend["p_value"] < ALPHA else
       f"p = {fr_p(trend['p_value'])}, **rien de démontré**. Annoncer « le TF a "
       + ("doublé" if year_tf[y2]["rate"] > 1.8 * year_tf[y1]["rate"] else
          "baissé" if year_tf[y2]["rate"] < year_tf[y1]["rate"] else "augmenté")
       + " », c'est commenter le hasard de quelques accidents.")
)

# C. Blessures par poste : un classement de bruit ?
st.markdown("##### Blessures par poste : un vrai classement ?")
bonferroni = bonferroni_alpha(ALPHA, len(injuries))
flagged = injuries.index[injuries["p_vs_rest"] < bonferroni].tolist()
naive = int((injuries["p_vs_rest"] < ALPHA).sum())   # « significatifs » sans correction
workshop_rate = 1e5 * injuries["events"].sum() / injuries["hours"].sum()
show_chart(plots.ci_ranking(
    injuries.index, injuries["rate"], injuries["low"], injuries["high"],
    "blessures pour 100 000 h (fourchette à 95 %)", highlight=flagged or None))
st.markdown(
    f"Blessures (soins, accidents avec ou sans arrêt) du personnel de production, rapportées "
    f"aux heures passées à chaque poste (atelier : {fr(workshop_rate, 0)} pour 100 000 h). "
    f"Chaque poste est comparé à tous les autres réunis ; avec {len(injuries)} comparaisons, "
    f"le seuil de Bonferroni est {fr(100 * bonferroni, 2)} % (au seuil naïf de 5 % : "
    f"{naive} poste(s) « significatif(s) », chapitre 7). "
    + (f"Se détachent vraiment : **{', '.join(flagged)}** (en couleur). Les autres fourchettes "
       "se chevauchent largement : leur ordre ne veut rien dire." if flagged else
       "Aucun poste ne se détache : le classement ne veut rien dire.")
)

# D. MTBF des machines
st.markdown("##### MTBF : quelle machine tombe le plus souvent en panne ?")
machines = mtbf.loc[mtbf.index.isin(data["machines"])]
show_chart(plots.ci_ranking(
    machines.index, machines["mtbf"], machines["low"], machines["high"],
    "MTBF : heures de marche entre deux pannes (fourchette à 95 %)", highlight=[OLD_MACHINE]))
others = machines.drop(OLD_MACHINE)
old_vs = poisson_rate_test(int(others["failures"].sum()), float(others["hours"].sum()),
                           int(machines.loc[OLD_MACHINE, "failures"]),
                           float(machines.loc[OLD_MACHINE, "hours"]))
st.markdown(
    f"{OLD_MACHINE} : **{fr(machines.loc[OLD_MACHINE, 'mtbf'], 0)} h** entre deux pannes "
    f"(de {fr(machines.loc[OLD_MACHINE, 'low'], 0)} à "
    f"{fr(machines.loc[OLD_MACHINE, 'high'], 0)} h), contre "
    f"{fr(others['hours'].sum() / others['failures'].sum(), 0)} h pour les autres machines "
    f"réunies : pannes × {fr(old_vs['ratio'], 1)}, p {fr_p(old_vs['p_value'])}. Avec "
    f"{int(machines['failures'].min())} à {int(machines['failures'].max())} pannes par "
    "machine, la fourchette du MTBF reste large (de − 20 à + 30 % environ) : deux machines "
    "dont les fourchettes se chevauchent ne se départagent pas."
)
data_note()
zero_posts = injuries.index[injuries["events"] == 0]
if len(zero_posts):
    zero = zero_posts[0]
    common_mistake(
        f"Féliciter le poste à zéro blessure. {zero} n'a eu aucune blessure en "
        f"{fr(injuries.loc[zero, 'hours'], 0)} heures, mais sa fourchette monte jusqu'à "
        f"{fr(injuries.loc[zero, 'high'], 0)} pour 100 000 h, au-dessus de la moyenne de "
        f"l'atelier ({fr(workshop_rate, 0)}) : zéro, sur si peu d'heures, ne prouve pas que le "
        "poste est plus sûr."
    )
else:
    common_mistake(
        "Classer les postes sur leurs taux sans fourchette : avec quelques événements par "
        "poste, l'ordre change d'une année sur l'autre par simple hasard."
    )

footer(CHAPTER)
