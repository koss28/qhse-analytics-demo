"""Chapitre 7 — Tests et p-value.

Question : les accidents sont-ils plus fréquents en fin d'équipe, ou est-ce le hasard ?
Calculs : qhse.metrics (test de Welch / Mann-Whitney, écarts sous H0 par permutation, p-value),
qhse.simulation (deux groupes de pièces, taux de détection), qhse.plots.
Données : événements santé-sécurité (heure dans l'équipe), interventions de maintenance
(fenêtre de réparation, consignation) ; horaires des équipes : config/plant.yaml.
"""

import pandas as pd
import streamlit as st

from chapters import get_chapter
from loader import load_tables
from qhse import plots
from qhse.config import load_plant_config
from qhse.metrics import (
    bonferroni_alpha,
    events_per_intervention,
    family_false_alarm_pct,
    hourly_counts,
    hours_into_shift,
    permutation_differences,
    permutation_p_value,
    share_vs_chance,
    two_sample_test,
)
from qhse.simulation import (
    simulate_detection_rate,
    simulate_null_p_values,
    simulate_two_groups,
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

CHAPTER = get_chapter(7)
SIGMA = 3.0          # dispersion des pièces (µm)
N_PERMUTATIONS = 5000
N_RUNS = 2000        # comparaisons simulées pour le taux de détection
ALPHAS = [0.01, 0.05, 0.10]
N_MULTI = 20          # valeurs par groupe dans chaque test sur du bruit
N_FAMILIES = 2000     # séries de k tests pour « au moins une fausse alerte »
# Décalage de graine de la section « tests multiples », choisi (essais 1…29) pour qu'au premier
# affichage, 20 tests sur du bruit donnent une fausse « découverte » (p ≈ 0,008) que
# Bonferroni écarte, comme dans une série typique ; le bloc 2 garde la graine 42.
MULTI_SEED_OFFSET = 8
# Application : choix d'analyse (pas des paramètres du générateur)
ALPHA = 0.05
SHIFT_LENGTH, LAST_HOURS = 8, 2   # équipes de 8 h ; « fin d'équipe » = 2 dernières heures
ATTENTION_KINDS = ["soins", "accident_sans_arret", "presqu_accident"]  # liés à l'inattention
AFTER_REPAIR_H = 24               # redémarrage et réglages après une réparation


@st.cache_data(show_spinner=False)
def hse_tables() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Événements HSE, interventions terminées et horaires des équipes."""
    t = load_tables()
    maintenance = t["maintenance_events"]
    done = maintenance[maintenance["status"] == "termine"].reset_index(drop=True)
    return t["safety_events"], done, load_plant_config()["shifts"]["hours"]

page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "Deux groupes diffèrent presque toujours un peu : les équipes du matin et de l'après-midi, "
    "les pièces avant et après un changement de fournisseur… La question n'est pas « y a-t-il "
    "un écart ? » mais « cet écart est-il **plus grand que ce que le hasard fabrique tout "
    "seul** ? ». C'est le rôle d'un test.",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    f"On mesure le diamètre de n pièces **avant** (A) et n pièces **après** (B) un changement "
    f"de fournisseur de barres (σ = {fr(SIGMA, 0)} µm). Ici, on choisit le **vrai** effet du "
    "changement ; le test, lui, ne voit que les pièces."
)
c1, c2, c3 = st.columns(3)
effect = c1.slider("Vrai effet du changement (µm)", 0.0, 4.0, 1.5, 0.5)
n = c2.select_slider("Pièces par groupe", [5, 10, 20, 50, 100], value=10)
alpha = c3.select_slider("Seuil α", ALPHAS, value=0.05,
                         format_func=lambda a: f"{fr(100 * a, 0)} %",
                         help="Risque accepté de crier à l'effet alors qu'il n'y en a pas")
seed = simulation_seed("ch07")

# A. Les deux groupes et le test
a, b = simulate_two_groups(n, effect, SIGMA, 0.0, seed)
test = two_sample_test(a, b)
show_chart(plots.histogram_panels({"A : avant": a, "B : après": b},
                                  "écart au nominal (µm)", (-12.0, 14.0), 1.0, 130))
significant = test["p_value"] < alpha
cols = st.columns(3)
cols[0].metric("Écart observé B − A", f"{fr(test['diff'], 2, sign=True)} µm",
               help=f"Vrai effet choisi : {fr(effect, 1)} µm")
cols[1].metric("p-value", fr_p(test["p_value"]))
cols[2].metric("Décision", "✅ effet significatif" if significant else "— pas de preuve",
               help=f"Significatif si p < α = {fr(100 * alpha, 0)} %")

# B. La p-value sur les doigts : ce que fait le hasard seul
st.markdown("##### D'où vient la p-value ?")
st.markdown(
    f"Si le changement n'avait **aucun** effet, les étiquettes « avant » et « après » ne "
    f"voudraient rien dire. On mélange donc les {2 * n} pièces, on refait deux groupes au "
    f"hasard, et on note l'écart ; {fr(N_PERMUTATIONS, 0)} fois. Voici les écarts que le "
    "**hasard seul** produit :"
)
null = permutation_differences(a, b, N_PERMUTATIONS, seed)
p_perm = permutation_p_value(test["diff"], null)
fig = plots.histogram(null, "écart B − A si le changement n'a aucun effet (µm)", 50,
                      plots.MUTED, "mélanges", height=260)
plots.add_center(fig, abs(test["diff"]), "observé")
plots.add_center(fig, -abs(test["diff"]), "−observé")
show_chart(fig)
st.markdown(
    f"Seuls **{fr(100 * p_perm, 1)} %** des mélanges donnent un écart au moins aussi grand que "
    f"celui observé ({fr(abs(test['diff']), 2)} µm, d'un côté ou de l'autre) : c'est la "
    f"**p-value** (le test de Welch donne {fr(100 * test['p_value'], 1)} %, presque pareil). "
    + ("C'est rare : le hasard explique mal cet écart." if significant else
       "Le hasard fait souvent aussi bien : cet écart ne prouve rien.")
)

# C. Sur beaucoup d'essais : fausses alertes et puissance
st.markdown("##### Et si on refaisait l'essai 2 000 fois ?")
detected = simulate_detection_rate(n, effect, SIGMA, alpha, N_RUNS, seed)
false_alarms = simulate_detection_rate(n, 0.0, SIGMA, alpha, N_RUNS, seed)
cols = st.columns(2)
cols[0].metric(f"Effet de {fr(effect, 1)} µm détecté", f"{fr(detected, 0)} % des essais",
               help="La puissance du test (si l'effet est nul : les fausses alertes)")
cols[1].metric("Fausses alertes (effet nul)", f"{fr(false_alarms, 1)} %",
               help=f"≈ α = {fr(100 * alpha, 0)} % par construction")
if effect > 0 and significant and detected < 50:
    st.warning(
        f"Ce tirage est significatif, mais le test ne voit cet effet que dans "
        f"**{fr(detected, 0)} %** des essais : on a eu de la chance. Et l'écart observé "
        f"({fr(test['diff'], 1)} µm) **exagère** sans doute le vrai effet "
        f"({fr(effect, 1)} µm) : avec peu de pièces, seuls les écarts gonflés par le hasard "
        "passent le seuil."
    )
elif effect > 0 and not significant:
    st.info(
        f"L'effet existe ({fr(effect, 1)} µm), mais avec {n} pièces par groupe le test ne le "
        f"voit que dans {fr(detected, 0)} % des essais. « Pas de preuve » ne veut pas dire "
        "« pas d'effet » : augmentez le nombre de pièces."
    )
elif effect == 0:
    st.info(
        f"Il n'y a aucun effet, et pourtant le test crie « significatif » dans "
        f"{fr(false_alarms, 1)} % des essais : c'est α, le prix accepté. Faites 20 tests sur du "
        "bruit, et vous en trouverez un « significatif » : c'est le piège des tests multiples "
        "(voir juste en dessous)."
    )

# D. Le piège des tests multiples
st.markdown("##### Le piège des tests multiples")
st.markdown(
    "On cherche « ce qui cloche » : on compare chaque poste aux autres, chaque jour de la "
    "semaine, chaque fournisseur… **sans qu'aucun effet n'existe** (ici, du bruit pur, "
    f"{N_MULTI} valeurs par groupe). Combien de tests sortent « significatifs » ?"
)
c1, c2 = st.columns(2)
k_tests = c1.slider("Nombre de tests faits", 1, 40, 20)
use_bonferroni = c2.toggle("Correction de Bonferroni (seuil α / k)")
threshold = bonferroni_alpha(alpha, k_tests) if use_bonferroni else alpha
p_values = simulate_null_p_values(k_tests, N_MULTI, 1, seed + MULTI_SEED_OFFSET)[0]
names = [f"test {i}" for i in range(1, k_tests + 1)]
false_hits = [name for name, p in zip(names, p_values) if p < threshold]
fig = plots.column_chart(names, p_values, "p-value", highlight=false_hits,
                         show_values=False, height=240)
plots.add_center(fig, threshold, f"seuil {fr(100 * threshold, 2)} %", axis="y")
fig.update_yaxes(type="log")
show_chart(fig)
families = simulate_null_p_values(k_tests, N_MULTI, N_FAMILIES, seed + MULTI_SEED_OFFSET)
any_alarm = 100 * (families < threshold).any(axis=1).mean()
cols = st.columns(3)
cols[0].metric("« Significatifs » ici", f"{len(false_hits)} / {k_tests}",
               help="Tous faux : il n'y a aucun effet")
cols[1].metric("Au moins une fausse alerte", f"{fr(any_alarm, 0)} % des séries",
               help=f"Sur {fr(N_FAMILIES, 0)} séries de {k_tests} tests simulées")
cols[2].metric("Formule 1 − (1 − α)^k" if not use_bonferroni else "Avec Bonferroni : ≤ α",
               f"{fr(family_false_alarm_pct(alpha, k_tests), 0)} %" if not use_bonferroni
               else f"{fr(100 * alpha, 0)} %")
if not use_bonferroni and k_tests >= 10:
    st.warning(
        f"Avec {k_tests} tests à {fr(100 * alpha, 0)} %, on trouve **au moins une** "
        f"« découverte » dans {fr(any_alarm, 0)} % des cas… sur du bruit. Annoncer le seul "
        "test qui « marche » sans dire combien on en a faits, c'est du *p-hacking*. Activez "
        "la correction."
    )
elif use_bonferroni:
    st.success(
        f"Avec le seuil α / k = {fr(100 * threshold, 2)} %, le risque d'au moins une fausse "
        f"alerte sur les {k_tests} tests revient à ≈ {fr(any_alarm, 0)} %. Le prix : un vrai "
        "effet doit être plus net pour passer ce seuil."
    )
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"t = \frac{\bar{x}_B - \bar{x}_A}{\sqrt{\dfrac{s_A^2}{n_A} + \dfrac{s_B^2}{n_B}}}")
st.markdown(
    "- En haut : l'**écart** entre les deux moyennes. En bas : le **bruit** attendu sur cet "
    "écart (chapitre 3 : chaque moyenne a une dispersion s/√n). t compte combien de « bruits » "
    "tient l'écart.\n"
    "- La **p-value** est la probabilité, si H0 (« aucun effet ») est vraie, d'obtenir un t au "
    "moins aussi grand. Ce **n'est pas** la probabilité que H0 soit vraie.\n"
    "- **α** (souvent 5 %) est fixé **avant** de regarder : c'est le taux de fausses alertes "
    "qu'on accepte. p < α → « significatif ».\n"
    "- Significatif ne veut pas dire **important** : avec 10 000 pièces, un écart de 0,1 µm "
    "devient significatif. Toujours regarder la taille de l'écart (et sa fourchette, "
    "chapitre 6).\n"
    "- **Mann-Whitney** fait la même chose avec les **rangs** au lieu des valeurs : pour des "
    "comptages, des données asymétriques ou avec des points aberrants."
)
st.latex(r"P(\text{au moins une fausse alerte}) = 1 - (1 - \alpha)^k"
         r"\qquad\qquad \text{Bonferroni : } p < \frac{\alpha}{k}")
st.markdown(
    "Avec k tests, les risques de fausse alerte s'additionnent. **Bonferroni** exige de chaque "
    "test p < α / k : simple et prudent. Mieux encore : décider **avant** de regarder quels "
    "tests on fera, et les annoncer tous."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
safety, interventions, shift_hours = hse_tables()

# A. Fin d'équipe : plus d'événements dans les 2 dernières heures ?
st.markdown("##### Fin d'équipe : plus d'événements quand la fatigue arrive ?")
st.markdown(
    "Événements liés à l'inattention (soins, accidents sans arrêt, presqu'accidents), placés "
    "selon l'heure de l'équipe où ils sont arrivés. Si l'heure n'avait aucun effet, chaque "
    f"heure en recevrait autant : les {LAST_HOURS} dernières en auraient "
    f"{fr(100 * LAST_HOURS / SHIFT_LENGTH, 0)} %."
)
attention = safety[safety["kind"].isin(ATTENTION_KINDS)]
hours = hours_into_shift(attention["occurred_at"], attention["shift"], shift_hours)
per_hour = hourly_counts(hours, SHIFT_LENGTH)
labels = [f"{h}e h" if h > 1 else "1re h" for h in per_hour.index]
last_labels = labels[-LAST_HOURS:]
show_chart(plots.column_chart(labels, per_hour, "événements en 2 ans", highlight=last_labels,
                              value_format=",.0f"))
in_last = int(per_hour.iloc[-LAST_HOURS:].sum())
fatigue = share_vs_chance(in_last, int(per_hour.sum()), LAST_HOURS / SHIFT_LENGTH, seed=42)
cols = st.columns(3)
cols[0].metric(f"Dans les {LAST_HOURS} dernières heures", f"{fr(100 * fatigue['share'], 0)} %",
               help=f"{in_last} événements sur {int(per_hour.sum())}")
cols[1].metric("Attendu si l'heure ne joue pas", f"{fr(100 * fatigue['expected'], 0)} %")
cols[2].metric("p-value", fr_p(fatigue["p_value"]))
st.markdown(
    f"**{fr(100 * fatigue['share'], 0)} %** des événements tombent dans les "
    f"{LAST_HOURS} dernières heures au lieu de {fr(100 * fatigue['expected'], 0)} % : "
    f"le hasard ne fait un écart pareil que {fr(100 * fatigue['p_value'], 1)} % du temps. "
    + ("La **fin d'équipe** est un vrai moment à risque : pauses, rotation des tâches, "
       "vigilance renforcée en fin de poste." if fatigue["p_value"] < ALPHA else
       "Pas de preuve d'un effet de fin d'équipe.")
)

# B. Après une panne : plus de blessures qu'après un entretien préventif ?
st.markdown("##### Réparations : plus de blessures autour d'une panne ?")
st.markdown(
    f"Pour chaque intervention, on compte les blessures sur le poste **pendant l'intervention "
    f"et jusqu'à {AFTER_REPAIR_H} h après** (redémarrage, réglages). On compare les "
    "**pannes** (réparation dans l'urgence) aux **entretiens préventifs** (planifiés)."
)
injuries = safety[safety["victim_id"].notna()]
around = events_per_intervention(interventions, injuries, AFTER_REPAIR_H)
repair = around[interventions["kind"] == "panne"]
planned = around[interventions["kind"] == "preventif"]
repair_test = two_sample_test(planned, repair, "mann_whitney")
ratio = repair.mean() / planned.mean()
cols = st.columns(3)
cols[0].metric("Blessures / 100 pannes", fr(100 * repair.mean(), 1),
               help=f"{int(repair.sum())} blessures, {len(repair)} pannes")
cols[1].metric("Blessures / 100 préventifs", fr(100 * planned.mean(), 1),
               help=f"{int(planned.sum())} blessures, {len(planned)} préventifs")
cols[2].metric("p-value (Mann-Whitney)", fr_p(repair_test["p_value"]))
st.markdown(
    f"Autour d'une panne, **{fr(ratio, 1)} fois plus** de blessures qu'autour d'un "
    f"préventif (p = {fr_p(repair_test['p_value'])}). Explication probable (à vérifier sur "
    "le terrain) : la panne se répare dans l'urgence, avec une production à relancer. "
    "Action possible : un point sécurité avant chaque redémarrage après panne."
)

# C. Consignation (LOTO) : moins d'événements quand la machine est consignée ?
st.markdown("##### Consignation : moins d'événements quand la machine est consignée ?")
st.markdown(
    "**Consigner** (LOTO, *lock-out tag-out*) : couper et cadenasser les énergies avant "
    "d'intervenir. On compte les événements HSE sur le poste **pendant** chaque intervention, "
    "avec et sans consignation."
)
during = events_per_intervention(interventions, safety, 0)
locked = interventions["lockout_done"].astype(bool)
no_loto, loto = during[~locked], during[locked]
loto_test = two_sample_test(loto, no_loto, "mann_whitney")
loto_welch = two_sample_test(loto, no_loto, "welch")
is_repair = interventions["kind"] == "panne"
repair_no, repair_yes = during[~locked & is_repair], during[locked & is_repair]
repair_only = two_sample_test(repair_yes, repair_no, "mann_whitney")
cols = st.columns(3)
cols[0].metric("Événements / 100 sans consignation", fr(100 * no_loto.mean(), 1),
               help=f"{int(no_loto.sum())} événements, {len(no_loto)} interventions")
cols[1].metric("Événements / 100 avec consignation", fr(100 * loto.mean(), 1),
               help=f"{int(loto.sum())} événements, {len(loto)} interventions")
cols[2].metric("p-value (Mann-Whitney)", fr_p(loto_test["p_value"]))
share_repairs = {k: 100 * is_repair[m].mean() for k, m in (("no", ~locked), ("yes", locked))}
st.markdown(
    f"Sans consignation, **{fr(no_loto.mean() / loto.mean(), 1)} fois plus** d'événements "
    f"(p = {fr_p(loto_test['p_value'])}). Mais attention au facteur commun (chapitre 5) : "
    f"les interventions sans consignation sont plus souvent des **pannes** "
    f"({fr(share_repairs['no'], 0)} % contre {fr(share_repairs['yes'], 0)} %), déjà plus "
    f"risquées. **Entre pannes seulement**, l'écart reste dans le même sens "
    f"({fr(100 * repair_no.mean(), 1)} contre {fr(100 * repair_yes.mean(), 1)} pour 100, "
    f"× {fr(repair_no.mean() / repair_yes.mean(), 1)}) mais la preuve est plus faible "
    f"(p = {fr_p(repair_only['p_value'])}) : il y a moins d'interventions à comparer."
)
if (loto_test["p_value"] < ALPHA) != (loto_welch["p_value"] < ALPHA):
    st.caption(
        f"Le test de Welch donne ici p = {fr_p(loto_welch['p_value'])} : sur des comptages "
        "presque tous égaux à 0, la moyenne et l'écart-type décrivent mal les données. "
        "Mann-Whitney (rangs) ou le mélange des étiquettes (bloc 2) conviennent mieux."
    )
chapter_tests = {"fin d'équipe": fatigue["p_value"], "pannes": repair_test["p_value"],
                 "consignation": loto_test["p_value"]}
chapter_threshold = bonferroni_alpha(ALPHA, len(chapter_tests))
kept = [name for name, p in chapter_tests.items() if p < chapter_threshold]
st.caption(
    f"Tests multiples : on a fait {len(chapter_tests)} tests sur ces données. Avec Bonferroni "
    f"(seuil {fr(100 * chapter_threshold, 2)} %), restent significatifs : "
    f"{', '.join(kept) if kept else 'aucun'}."
)
data_note()
common_mistake(
    f"Conclure « la consignation ne change rien » parce que, entre pannes, p = "
    f"{fr_p(repair_only['p_value'])} > 5 %. Un test non significatif dit « **pas assez de "
    "données pour prouver** », pas « pas d'effet » : l'écart va dans le même sens, et la "
    "consignation reste une obligation réglementaire."
)

footer(CHAPTER)
