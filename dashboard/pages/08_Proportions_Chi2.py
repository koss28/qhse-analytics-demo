"""Chapitre 8 — Proportions et χ².

Question : le nouveau fournisseur de barres donne-t-il plus de bavures ?
Calculs : qhse.metrics (comparaison de deux proportions, χ², pièces nécessaires),
qhse.simulation (pièces mauvaises de deux fournisseurs, taux de détection, pièces par équipe),
qhse.spc (carte p), qhse.plots.
Données (bloc 4, session S34) : défauts par type et par étape de détection, rapports d'équipe.
"""

import pandas as pd
import streamlit as st

from chapters import get_chapter
from qhse import plots
from qhse.metrics import pieces_needed_two_proportions, proportion_ci, two_proportion_test
from qhse.simulation import (
    simulate_defectives,
    simulate_proportion_detection_rate,
    simulate_two_proportions,
)
from qhse.spc import p_chart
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

CHAPTER = get_chapter(8)
ALPHA = 0.05
POWER = 0.8          # « 80 % de chances de voir l'effet » : la puissance visée d'habitude
N_RUNS = 2000        # comparaisons simulées pour le taux de détection
N_SHIFTS, CHANGE_AT = 40, 20   # carte p : 40 équipes, nouveau fournisseur à partir de la 21e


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
st.info("Prochaine version : le nouveau fournisseur et les bavures, les défauts trouvés tard "
        "sur les postes sans autocontrôle, le nouvel opérateur, et la carte p du rebut après "
        "un changement d'outil.")

footer(CHAPTER)
