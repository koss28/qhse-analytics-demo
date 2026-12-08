"""Chapitre 3 — Échantillonnage et théorème central limite.

Question : pourquoi mesurer 5 pièces suffit-il à suivre une machine ?
Calculs : qhse.simulation (sous-groupes de pièces), qhse.spc (σ des moyennes = σ/√n),
qhse.metrics (écart-type, asymétrie), qhse.plots (graphiques).
Données : autocontrôle du diamètre 1 (sous-groupe = les 5 pièces d'une équipe).
"""

import numpy as np
import pandas as pd
import streamlit as st

from chapters import get_chapter
from loader import load_measurements
from qhse import plots
from qhse.metrics import out_of_tolerance_pct, skewness, summary_stats
from qhse.simulation import SHAPES, simulate_subgroups
from qhse.spc import (
    MEANS_RATIO_ALERT,
    means_dispersion_table,
    means_zone,
    sigma_of_means,
    subgroup_stats,
)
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

CHAPTER = get_chapter(3)
SIGMA = 3.0          # σ des pièces simulées (µm), fixe : seule la taille n et la forme varient
N_SUBGROUPS = 500    # nombre d'équipes simulées (un sous-groupe par équipe)
N_MAX = 25           # taille maximale du sous-groupe proposée par le curseur
X_RANGE = (-12.0, 18.0)  # axe commun des deux panneaux (µm) : la queue asymétrique va à droite
DEFAULT_MACHINE = "M01"  # machine stable : la formule σ/√5 s'y vérifie


def _autocontrol() -> pd.DataFrame:
    """Mesures de l'opérateur sur sa propre machine (le contrôleur mélange les machines)."""
    m = load_measurements()
    return m[m["measured_by_ws"] == m["origin_workstation_id"]]


@st.cache_data(show_spinner=False)
def machine_means_dispersion() -> pd.DataFrame:
    """σ des moyennes observé / attendu pour chaque machine (diamètre 1, sous-groupe = équipe)."""
    return means_dispersion_table(_autocontrol(), "d1_pos", "origin_workstation_id",
                                  "report_id")


page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "À chaque équipe, l'opérateur mesure **5 pièces** sur les centaines qu'il produit, et la "
    "gamme de contrôle n'en demande pas plus. Comment 5 pièces peuvent-elles dire si la "
    "machine a bougé ? Et pourquoi pas 1, ou 20 ?",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    f"Une machine **stable** (σ = {fr(SIGMA, 0)} µm) fait {N_SUBGROUPS} équipes. À chaque "
    "équipe, on mesure **n pièces** et on calcule leur **moyenne**. En haut : toutes les pièces. "
    "En bas : les moyennes. Changez n, puis la forme des pièces."
)
c1, c2 = st.columns([1, 2])
n = c1.slider("Taille du sous-groupe n (pièces par équipe)", 1, N_MAX, 5)
shape = c2.radio("Forme de la distribution des pièces", list(SHAPES), index=1,
                 format_func=SHAPES.get)
seed = simulation_seed("ch03")

# A. Simulation : une ligne = une équipe, n pièces par ligne
groups = simulate_subgroups(N_SUBGROUPS, n, shape, 0.0, SIGMA, seed)
pieces, means = groups.ravel(), groups.mean(axis=1)
sigma_pieces = summary_stats(pieces)["std"]
sigma_means = summary_stats(means)["std"]
expected = sigma_of_means(SIGMA, n)

# B. Deux panneaux, même axe : les moyennes sont plus serrées que les pièces
fig = plots.histogram_panels(
    {f"Pièces ({fr(len(pieces), 0)})": pieces,
     f"Moyennes de n = {n} pièces ({N_SUBGROUPS} équipes)": means},
    "écart au nominal (µm)", X_RANGE, 0.5)
plots.add_center(fig, 0)
show_chart(fig)

cols = st.columns(4)
cols[0].metric("σ des pièces", f"{fr(sigma_pieces, 2)} µm")
cols[1].metric("σ des moyennes (tirage)", f"{fr(sigma_means, 2)} µm")
cols[2].metric("σ / √n (formule)", f"{fr(expected, 2)} µm",
               help="Ce que prévoit la formule du bloc 3")
cols[3].metric("Asymétrie : pièces → moyennes",
               f"{fr(skewness(pieces), 2)} → {fr(skewness(means), 2)}",
               help="≈ 0 : symétrique (cloche) ; > 0 : longue queue à droite")

# C. Ce qu'il faut voir
if n == 1:
    st.info("Avec **n = 1**, la « moyenne » est la pièce elle-même : les deux panneaux sont "
            "identiques. Augmentez n.")
else:
    st.success(
        f"Avec n = {n}, les moyennes sont **{fr(np.sqrt(n), 1)} fois plus serrées** que les "
        f"pièces (√{n} = {fr(np.sqrt(n), 2)}). Une moyenne qui sort de sa zone habituelle est donc "
        "un signal bien plus net qu'une pièce isolée."
    )
if shape != "normale" and n > 1:
    st.markdown(
        "Les pièces ne forment **pas** une cloche, et pourtant les moyennes, elles, s'en "
        "rapprochent déjà : c'est le **théorème central limite**. Les outils des chapitres "
        "suivants (cartes de contrôle) s'appliquent aux moyennes, même quand les pièces ne "
        "sont pas « normales »."
    )

# D. Rendements décroissants : que gagne-t-on à mesurer plus ?
st.markdown("##### Mesurer plus de pièces : ce qu'on gagne")
sizes = np.arange(1, N_MAX + 1)
fig = plots.line_chart(sizes, {"σ des moyennes": 100 * sigma_of_means(1.0, sizes)},
                       "taille du sous-groupe n", "σ des moyennes (% de σ des pièces)",
                       height=260)
plots.add_center(fig, n, f"n = {n}")
show_chart(fig)
st.markdown(
    f"De 1 à 5 pièces, la dispersion des moyennes tombe à **{fr(100 / np.sqrt(5), 0)} %**. "
    f"Passer de 5 à 10 pièces double le temps de mesure pour descendre seulement à "
    f"{fr(100 / np.sqrt(10), 0)} % : la courbe s'aplatit. C'est pourquoi on prend de petits "
    "sous-groupes (4 ou 5 pièces) **souvent**, plutôt que de gros sous-groupes rarement."
)
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"\sigma_{\bar{x}} = \frac{\sigma}{\sqrt{n}}")
st.markdown(
    "- **σ** : dispersion des pièces ; **σ_x̄** : dispersion des moyennes de n pièces "
    "(on dit aussi *erreur type*, standard error).\n"
    "- Dans une moyenne, une pièce un peu grosse et une pièce un peu petite **se compensent** "
    "en partie : la moyenne bouge moins qu'une pièce seule. Mais pas n fois moins : **√n fois "
    "moins**. Pour diviser la dispersion par 2, il faut 4 fois plus de pièces.\n"
    "- **Théorème central limite** (TCL) : quelle que soit la forme des pièces, la moyenne de "
    "plusieurs pièces suit à peu près une **loi normale**, d'autant mieux que n est grand. "
    "Avec une forme raisonnable, 4 ou 5 pièces suffisent déjà.\n"
    "- Condition : les n pièces sont prises **au même moment** sur une machine stable "
    "(un *sous-groupe rationnel*). Mélanger le début et la fin d'une équipe mélangerait aussi "
    "une éventuelle dérive."
)
# Table calculée : ce que vaut σ_x̄ pour les tailles courantes
table = pd.DataFrame({"n": [1, 2, 3, 4, 5, 10, 25]})
table["σ des moyennes (% de σ)"] = 100 * sigma_of_means(1.0, table["n"].to_numpy())
table["Dispersion divisée par √n"] = np.sqrt(table["n"])
st.dataframe(table, hide_index=True,
             column_config={"σ des moyennes (% de σ)":
                            st.column_config.NumberColumn(format="%.0f %%"),
                            "Dispersion divisée par √n":
                            st.column_config.NumberColumn(format="%.2f")})
st.markdown(
    "**Conséquence pour le chapitre 4.** La tolérance s'applique à **chaque pièce** ; la carte "
    "de contrôle surveille la **moyenne** des 5 pièces. Ses limites sont donc calculées avec "
    "σ/√5, bien plus étroites que la tolérance : ce n'est pas une erreur, c'est ce qui la rend "
    "sensible."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
st.markdown(
    "Données : l'**autocontrôle** du diamètre 1 sur 12 machines pendant 2 ans. Un sous-groupe "
    "= les **5 pièces** mesurées par l'opérateur pendant une équipe (environ 950 équipes par "
    "machine). Les cotes sont en **position dans la tolérance** : −1 et +1 = limites, 0 = "
    "nominal (comme aux chapitres 1 et 2)."
)
dispersion = machine_means_dispersion()
machines = list(dispersion["origin_workstation_id"].sort_values())
machine = st.selectbox("Machine", machines, index=machines.index(DEFAULT_MACHINE))
row = dispersion.set_index("origin_workstation_id").loc[machine]

# A. Pièces et moyennes de cette machine, avec tolérance et zone habituelle des moyennes
data = _autocontrol()
data = data[data["origin_workstation_id"] == machine]
subgroups = subgroup_stats(data["d1_pos"], data["report_id"])
zone_low, zone_high = means_zone(row["mean"], row["sigma_within"], int(row["n"]))
fig = plots.histogram_panels(
    {f"Pièces ({fr(len(data), 0)})": data["d1_pos"],
     f"Moyennes de 5 pièces ({fr(len(subgroups), 0)} équipes)": subgroups["mean"]},
    "position dans la tolérance (−1 = limite basse, +1 = limite haute)", (-1.25, 1.25), 0.025)
plots.add_limits(fig, -1, 1)
plots.add_limits(fig, zone_low, zone_high, kind="control")
show_chart(fig)
st.caption("LIC / LSC : zone habituelle des moyennes, x̄ ± 3 σ/√5 (99,7 % des moyennes d'une "
           "machine stable). Tol. : limites de tolérance, pour les pièces.")

cols = st.columns(4)
cols[0].metric("σ intra (pièces)", fr(row["sigma_within"], 3),
               help="Dispersion à l'intérieur d'une équipe, R̄ / d2 (chapitre 2)")
cols[1].metric("σ des moyennes (observé)", fr(row["sigma_means"], 3))
cols[2].metric("σ intra / √5 (attendu)", fr(row["sigma_means_expected"], 3))
cols[3].metric("Rapport observé / attendu", fr(row["ratio"], 2),
               help=f"≈ 1 : la moyenne ne bouge que par hasard ; > {fr(MEANS_RATIO_ALERT, 1)} : "
                    "elle se déplace")
outside = out_of_tolerance_pct(subgroups["mean"], zone_low, zone_high)
st.markdown(
    f"**{machine}.** La zone habituelle des moyennes va de {fr(zone_low, 2, sign=True)} à "
    f"{fr(zone_high, 2, sign=True)} : elle occupe **{fr(100 * (zone_high - zone_low) / 2, 0)} %** "
    "de la largeur de la tolérance. Une moyenne qui en sort signale un changement, bien avant "
    f"que les pièces n'atteignent la tolérance. Ici, **{fr(outside, 1)} %** des moyennes sont "
    "hors zone (environ 0,3 % attendus si la machine est stable)."
)

# B. Les 12 machines : leurs moyennes bougent-elles plus que le hasard ?
st.markdown("##### Les 12 machines : la moyenne bouge-t-elle plus que le hasard ?")
moving = dispersion[dispersion["moves"]]
fig = plots.bar_ranking(list(dispersion["origin_workstation_id"]), list(dispersion["ratio"]),
                        "σ des moyennes observé / attendu (σ intra / √5)",
                        highlight=list(moving["origin_workstation_id"]))
plots.add_center(fig, 1.0, "hasard seul")
show_chart(fig)

stable = dispersion[~dispersion["moves"]]
moving_text = ", ".join(
    f"{r.origin_workstation_id} ({fr(r.ratio, 2)})" for r in moving.itertuples())
if moving.empty:
    drift = "Aucune machine ne bouge plus que le hasard."
else:
    drift = (f"**Moyenne qui se déplace** (rapport > {fr(MEANS_RATIO_ALERT, 1)}) : "
             f"{moving_text}. Ces moyennes bougent plus que le tirage des 5 pièces ne "
             "l'explique : la machine **dérive** (c'est aussi pourquoi Pp < Cp au chapitre 2). "
             "Le chapitre 4 dira **quand**.")
st.markdown(
    f"**Conclusion.** Pour {len(stable)} machines sur {len(dispersion)}, la formule σ/√5 "
    f"prévoit la dispersion des moyennes (rapport entre {fr(stable['ratio'].min(), 2)} et "
    f"{fr(stable['ratio'].max(), 2)}) : leurs moyennes ne bougent que par le hasard du tirage, "
    f"et 5 pièces par équipe suffisent pour les suivre. {drift}"
)
with st.expander("Détail par machine"):
    st.dataframe(
        dispersion[["origin_workstation_id", "n_subgroups", "sigma_within", "sigma_means",
                    "sigma_means_expected", "ratio"]]
        .rename(columns={"origin_workstation_id": "machine", "n_subgroups": "équipes",
                         "sigma_within": "σ intra", "sigma_means": "σ moyennes (observé)",
                         "sigma_means_expected": "σ intra / √5", "ratio": "rapport"}),
        hide_index=True,
        column_config={c: st.column_config.NumberColumn(format="%.3f")
                       for c in ["σ intra", "σ moyennes (observé)", "σ intra / √5", "rapport"]},
    )
data_note()
common_mistake(
    "Juger une **moyenne** avec la **tolérance** (« la moyenne est dans la tolérance, tout va "
    "bien »), ou tracer la tolérance sur une carte des moyennes. La tolérance concerne les "
    "pièces : une moyenne peut rester au milieu alors que des pièces sont dehors, et la "
    "machine peut avoir nettement bougé sans que sa moyenne approche la tolérance. Une moyenne "
    "se juge avec σ/√n."
)

footer(CHAPTER)
