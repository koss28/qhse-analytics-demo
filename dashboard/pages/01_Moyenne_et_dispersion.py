"""Chapitre 1 — Moyenne et dispersion.

Question : deux machines ont la même moyenne ; pourquoi l'une fait-elle plus de rebut ?
Calculs : qhse.metrics (indicateurs), qhse.simulation (pièces simulées), qhse.plots (graphiques).
"""

import streamlit as st

from chapters import get_chapter
from loader import load_measurements, load_tables
from qhse import plots
from qhse.metrics import (
    expected_out_of_tolerance_pct,
    group_dispersion,
    out_of_tolerance_pct,
    scrap_rate_pct,
    summary_stats,
)
from qhse.simulation import simulate_normal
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

CHAPTER = get_chapter(1)
TOL = 10.0            # tolérance ± 10 µm (axe Ø4 ± 0,010 mm)
SIGMA_A = 2.5         # machine A : bien réglée et stable
X_RANGE = (-25.0, 25.0)

page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "Deux tours usinent le même axe **Ø4 ± 0,010 mm**. Sur la feuille de relevés, la "
    "moyenne des diamètres est la même pour les deux, pile au nominal. Pourtant, le tour A "
    "ne rebute presque rien et le tour B envoie régulièrement des pièces à la poubelle.",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    "Le tour A est fixe (bien réglé, σ = 2,5 µm). Réglez le tour B et regardez où tombent "
    "ses pièces par rapport aux limites de tolérance (pointillés rouges)."
)
c1, c2, c3 = st.columns(3)
sigma_b = c1.slider("Dispersion σ du tour B (µm)", 1.0, 8.0, 5.0, 0.5,
                    help="Écart typique entre une pièce et la moyenne de la machine")
shift_b = c2.slider("Décalage de la moyenne du tour B (µm)", -8.0, 8.0, 0.0, 0.5,
                    help="0 = réglé pile au nominal")
n = c3.select_slider("Pièces par tour", [200, 1000, 5000], value=1000)
seed = simulation_seed("ch01")

# A. Simulation : deux tirages indépendants (graines différentes pour A et B)
parts_a = simulate_normal(n, 0.0, SIGMA_A, seed)
parts_b = simulate_normal(n, shift_b, sigma_b, seed + 10_000)

# B. Graphique : un panneau par tour, mêmes classes de 1 µm
fig = plots.histogram_panels({"Tour A": parts_a, "Tour B": parts_b},
                             "écart au nominal (µm)", X_RANGE, 1.0)
plots.add_center(fig, 0)
plots.add_limits(fig, -TOL, TOL)
show_chart(fig)

# C. Les chiffres, côte à côte
for name, parts, sigma, mean in (("Tour A", parts_a, SIGMA_A, 0.0),
                                 ("Tour B", parts_b, sigma_b, shift_b)):
    stats = summary_stats(parts)
    observed = out_of_tolerance_pct(parts, -TOL, TOL)
    expected = expected_out_of_tolerance_pct(mean, sigma, -TOL, TOL)
    cols = st.columns(4)
    cols[0].markdown(f"**{name}**")
    cols[1].metric("Moyenne", fr(stats["mean"], 1, sign=True, unit=" µm"))
    cols[2].metric("Écart-type σ", fr(stats["std"], 1, unit=" µm"))
    cols[3].metric("Hors tolérance", fr(observed, 1, unit=" %"),
                   help=f"Attendu en théorie : {fr(expected, 2)} %")

st.success(
    "**À retenir.** La moyenne dit **où** la machine vise ; l'écart-type σ dit **si elle tient "
    "la cote**. Deux machines de même moyenne peuvent avoir des taux de rebut très différents."
)
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"\bar{x} = \frac{1}{n}\sum_{i=1}^{n} x_i"
         r"\qquad\qquad"
         r"\sigma = \sqrt{\frac{1}{n-1}\sum_{i=1}^{n}\left(x_i - \bar{x}\right)^2}")
st.markdown(
    "- **Moyenne x̄** : on additionne les mesures et on divise par leur nombre.\n"
    "- **Écart-type σ** : la distance *typique* d'une pièce à la moyenne. On met les écarts "
    "au carré (sinon les écarts positifs et négatifs s'annulent), on en fait la moyenne, puis "
    "on prend la racine pour revenir en µm. On divise par *n − 1* et non *n* parce qu'on "
    "estime la dispersion de la machine à partir de quelques pièces seulement."
)
st.markdown(
    "Pour une machine « normale » (courbe en cloche), σ suffit à prévoir le rebut : "
    "**99,7 % des pièces tombent entre x̄ − 3σ et x̄ + 3σ**. Si la tolérance est plus étroite "
    "que ± 3σ, des pièces sortent forcément. Le pourcentage attendu hors tolérance vaut :"
)
st.latex(r"p = \Phi\!\left(\frac{LT_{inf}-\bar{x}}{\sigma}\right) + "
         r"1 - \Phi\!\left(\frac{LT_{sup}-\bar{x}}{\sigma}\right)")
st.caption("Φ : la loi normale « centrée réduite » (tables statistiques, ou scipy.stats.norm). "
           "LT : limites de tolérance.")

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
st.markdown(
    "Données : l'**autocontrôle** des 12 machines (5 pièces mesurées par équipe, 2 ans). "
    "Les pièces n'ont pas toutes la même tolérance : on exprime donc chaque diamètre d1 par sa "
    "**position dans la tolérance**, en % de la demi-tolérance : 0 % = milieu de la tolérance, "
    "± 100 % = limites. Ainsi, toutes les machines se comparent sur la même échelle."
)

# A. Mesures d'autocontrôle (le contrôleur mélange plusieurs machines : exclu ici)
measurements = load_measurements()
auto = measurements[measurements["measured_by_ws"] == measurements["origin_workstation_id"]]
auto = auto.assign(d1_pct=100 * auto["d1_pos"])
by_machine = group_dispersion(auto, "d1_pct", "origin_workstation_id", -100, 100)
tables = load_tables()
scrap = scrap_rate_pct(tables["shift_reports"], tables["defect_counts"])
by_machine["scrap_pct"] = scrap.reindex(by_machine.index)

# B. Toutes les machines : σ sur la même échelle
pair_default = ("M04", "M12")
st.markdown("**Dispersion σ de chaque machine** (en % de la demi-tolérance)")
show_chart(plots.bar_ranking(list(by_machine.index), list(by_machine["std"]),
                             "σ de d1 (% de la demi-tolérance)", highlight=pair_default,
                             value_format=".0f"))

# C. Deux machines côte à côte
machines = list(by_machine.index)
c1, c2 = st.columns(2)
first = c1.selectbox("Machine 1", machines, index=machines.index(pair_default[0]))
second = c2.selectbox("Machine 2", machines, index=machines.index(pair_default[1]))
groups = {name: auto.loc[auto["origin_workstation_id"] == name, "d1_pct"]
          for name in dict.fromkeys([first, second])}
fig = plots.histogram_panels(groups, "position de d1 dans la tolérance (%)", (-110, 110), 4.0)
plots.add_center(fig, 0, "Milieu")
plots.add_limits(fig, -100, 100)
show_chart(fig)
table = by_machine.loc[list(groups), ["n", "mean", "std", "out_pct", "scrap_pct"]]
st.dataframe(
    table.rename(columns={"n": "mesures", "mean": "moyenne (%)", "std": "σ (%)",
                          "out_pct": "mesures hors tol. (%)", "scrap_pct": "rebut total (%)"}),
    column_config={c: st.column_config.NumberColumn(format="%.2f")
                   for c in ["moyenne (%)", "σ (%)", "mesures hors tol. (%)", "rebut total (%)"]},
)

# D. Conclusion : calculée sur la paire de référence, quel que soit le choix ci-dessus
a, b = (by_machine.loc[m] for m in pair_default)
st.markdown(
    f"**Conclusion.** {pair_default[0]} et {pair_default[1]} visent au même endroit : moyenne "
    f"{fr(a['mean'], 0, sign=True)} % et {fr(b['mean'], 0, sign=True)} % (toutes deux un peu "
    f"au-dessus du milieu). Mais {pair_default[1]} est plus dispersée : σ = {fr(b['std'], 0)} % "
    f"contre {fr(a['std'], 0)} %. Résultat : un rebut total de {fr(b['scrap_pct'], 2)} % contre "
    f"{fr(a['scrap_pct'], 2)} %, soit {fr(b['scrap_pct'] / a['scrap_pct'], 1)} fois plus. "
    f"Pour réduire ce rebut, recentrer ne suffit pas : il faut réduire la dispersion de "
    f"{pair_default[1]} (usure, jeu, vibrations…)."
)
m07 = by_machine.loc["M07"]
st.info(
    f"**À surveiller : M07.** Avec sa moyenne et son σ, une cloche normale prévoit "
    f"{fr(m07['expected_pct'], 2)} % de mesures hors tolérance ; on en observe "
    f"{fr(m07['out_pct'], 2)} %. Un σ calculé sur deux ans mélange des périodes calmes et des "
    "périodes où la machine dérive : il ne décrit aucune des deux. Repérer ces périodes, c'est "
    "le rôle des cartes de contrôle (chapitre 4)."
)
data_note()
common_mistake(
    "Juger une machine sur sa moyenne seule. Une moyenne au nominal ne garantit rien : c'est σ "
    "qui dit combien de pièces sortent. Et comparer des σ en µm entre pièces de tolérances "
    "différentes : 3 µm, c'est peu sur ± 10 µm et beaucoup sur ± 5 µm."
)

footer(CHAPTER)
