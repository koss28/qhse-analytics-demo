"""Chapitre 9 — Événements rares : loi de Poisson.

Question : trois accidents ce mois-ci : alerte ou malchance ?
Calculs : qhse.metrics (probabilités de Poisson, seuil d'alerte, intervalle d'une fréquence,
risque de fausse alerte sur plusieurs mois), qhse.simulation (accidents par mois), qhse.plots.
Données (bloc 4, session S36) : événements santé-sécurité, heures travaillées, pannes.
"""

import streamlit as st

from chapters import get_chapter
from qhse import plots
from qhse.metrics import (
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
st.info("Prochaine version : TF, TG et MTBF de l'atelier et par poste, avec leur fourchette ; "
        "les mois « à trois accidents » des deux dernières années.")

footer(CHAPTER)
