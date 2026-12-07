"""Chapitre 2 — Capabilité Cp / Cpk.

Question : ce poste est-il capable de tenir la tolérance, et que faut-il régler en premier ?
Calculs : qhse.spc (indices, verdict, diagnostic), qhse.metrics (ppm attendus),
qhse.simulation (pièces simulées), qhse.plots (graphiques).
"""

import pandas as pd
import streamlit as st

from chapters import get_chapter
from loader import load_measurements
from qhse import plots
from qhse.metrics import expected_out_of_tolerance_pct, out_of_tolerance_pct
from qhse.simulation import simulate_normal
from qhse.spc import (
    CPK_MINIMUM,
    CPK_TARGET,
    capability_indices,
    capability_table,
    capability_verdict,
    diagnose,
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

CHAPTER = get_chapter(2)
N_PARTS = 1000


@st.cache_data(show_spinner=False)
def machine_capability(column: str) -> pd.DataFrame:
    """Cp, Cpk, Pp, Ppk de chaque machine (autocontrôle, sous-groupe = rapport d'équipe)."""
    return capability_table(_autocontrol(), column, ["origin_workstation_id"], "report_id",
                            -1, 1)


@st.cache_data(show_spinner=False)
def part_capability(column: str) -> pd.DataFrame:
    """Même calcul, machine × pièce."""
    return capability_table(_autocontrol(), column, ["origin_workstation_id", "part_ref"],
                            "report_id", -1, 1)


def _autocontrol() -> pd.DataFrame:
    """Mesures de l'opérateur sur sa propre machine (le contrôleur mélange les machines)."""
    m = load_measurements()
    return m[m["measured_by_ws"] == m["origin_workstation_id"]]

page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    f"Le client exige pour chaque cote un **Cpk ≥ {fr(CPK_TARGET, 2)}**. Un tour sort des "
    "pièces presque toutes bonnes, mais son Cpk est en dessous. Faut-il changer la machine, "
    "ou un simple réglage suffit-il ?",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    "Deux barres résument tout : la **tolérance** (ce que le client accepte) et la **machine** "
    "(l'intervalle μ ± 3σ où tombent 99,7 % de ses pièces). Réglez la machine et la tolérance."
)
c1, c2, c3 = st.columns(3)
sigma = c1.slider("Dispersion σ (µm)", 1.0, 6.0, 2.5, 0.25)
shift = c2.slider("Décalage de la moyenne μ (µm)", -8.0, 8.0, 3.0, 0.5)
half_tol = c3.slider("Demi-tolérance ± (µm)", 4.0, 15.0, 10.0, 0.5)
low, high = -half_tol, half_tol

# A. Indices (formules du bloc 3) et pièces attendues hors tolérance
idx = capability_indices(shift, sigma, low, high)
ppm = 1e4 * expected_out_of_tolerance_pct(shift, sigma, low, high)
verdict = capability_verdict(idx["cpk"])

# B. Les deux barres
show_chart(plots.tolerance_vs_process(low, high, shift, sigma))
cols = st.columns(4)
cols[0].metric("Cp", fr(idx["cp"], 2), help="Précision seule : tolérance / 6σ")
cols[1].metric("Cpk", fr(idx["cpk"], 2), help="Précision ET centrage : marge du côté le plus serré")
cols[2].metric("Pièces hors tolérance attendues", f"{fr(ppm, 0)} ppm",
               help="ppm = pièces par million")
icons = {"capable": "✅", "limite": "⚠️", "non capable": "⛔"}
cols[3].metric("Verdict", f"{icons[verdict]} {verdict}")

# C. Que régler en premier ?
action = diagnose(idx["cp"], idx["cpk"])
if action == "ok":
    st.success(f"✅ **Capable.** Cpk = {fr(idx['cpk'], 2)} ≥ {fr(CPK_TARGET, 2)} : "
               "rien d'urgent, surveiller que ça dure (chapitre 4).")
elif action == "recentrer":
    st.warning(f"🎯 **Recentrer d'abord.** La machine est assez précise (Cp = "
               f"{fr(idx['cp'], 2)}) mais elle vise à côté : en ramenant la moyenne au milieu "
               f"({fr(-shift, 1, sign=True)} µm), le Cpk remonterait à {fr(idx['cp'], 2)}. "
               "Un réglage suffit, pas besoin de toucher à la machine.")
else:
    st.error(f"⛔ **Réduire la dispersion.** Même parfaitement centrée, la machine plafonnerait "
             f"à Cpk = Cp = {fr(idx['cp'], 2)} < {fr(CPK_TARGET, 2)} : recentrer ne suffit pas. "
             "Il faut agir sur σ (outil, jeu, vibrations, température…).")

# D. Les mêmes réglages, pièce par pièce
with st.expander(f"Voir {N_PARTS} pièces simulées avec ces réglages"):
    seed = simulation_seed("ch02")
    parts = simulate_normal(N_PARTS, shift, sigma, seed)
    fig = plots.histogram(parts, "écart au nominal (µm)", height=260)
    plots.add_center(fig, 0)
    plots.add_limits(fig, low, high)
    show_chart(fig)
    st.caption(f"Hors tolérance dans ce tirage : {fr(out_of_tolerance_pct(parts, low, high), 1)} % "
               f"· attendu : {fr(ppm / 1e4, 2)} %. Les ppm se lisent sur des milliers de pièces : "
               "un petit tirage peut n'en montrer aucune.")
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"C_p = \frac{LT_{sup} - LT_{inf}}{6\,\sigma}"
         r"\qquad\qquad"
         r"C_{pk} = \min\left(\frac{LT_{sup} - \mu}{3\,\sigma},\ "
         r"\frac{\mu - LT_{inf}}{3\,\sigma}\right)")
st.markdown(
    "- **Cp** compare la largeur de la tolérance à la largeur de la machine (6σ). Il ignore où "
    "la machine vise : c'est sa **précision**.\n"
    "- **Cpk** mesure la marge entre la moyenne et la limite **la plus proche**, en unités de 3σ. "
    "Il tient compte du **centrage**.\n"
    "- Toujours **Cpk ≤ Cp**, et Cpk = Cp quand la machine est parfaitement centrée. L'écart entre "
    "les deux, c'est ce qu'on gagne en recentrant."
)
# Table calculée (pas recopiée) : machine centrée, limites à ± 3·Cpk·σ
reference = pd.DataFrame({
    "Cpk": [2 / 3, 1.0, 4 / 3, 5 / 3, 2.0],  # valeurs exactes : limites à ± 2σ … ± 6σ
    "Limites à": ["± 2σ", "± 3σ", "± 4σ", "± 5σ", "± 6σ"],
})
reference["Hors tolérance (ppm, centré)"] = [
    1e4 * expected_out_of_tolerance_pct(0, 1, -3 * c, 3 * c) for c in reference["Cpk"]
]
st.dataframe(reference, hide_index=True,
             column_config={"Cpk": st.column_config.NumberColumn(format="%.2f"),
                            "Hors tolérance (ppm, centré)":
                            st.column_config.NumberColumn(format="%.1f")})
st.caption(f"Repères du guide : ≥ {fr(CPK_TARGET, 2)} capable · entre {fr(CPK_MINIMUM, 2)} et "
           f"{fr(CPK_TARGET, 2)} limite · < {fr(CPK_MINIMUM, 2)} non capable (rebut certain).")

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
st.markdown(
    "Données : l'**autocontrôle** des 12 machines sur 2 ans. Un **sous-groupe** = les 5 pièces "
    "mesurées par l'opérateur pendant une équipe. Les cotes sont exprimées en position dans la "
    "tolérance (comme au chapitre 1) : Cp et Cpk ne dépendent pas de l'unité."
)
dimension = st.radio("Cote", ["d1", "d2"], horizontal=True,
                     format_func=lambda d: f"Diamètre {d[1]}")
caps = machine_capability(f"{dimension}_pos")

# A. De Cpk (aujourd'hui) à Cp (si la machine était centrée), machine par machine
st.markdown(f"**Cpk actuel et Cp (Cpk si centrée)**, objectif {fr(CPK_TARGET, 2)}")
fig = plots.dumbbell(caps["origin_workstation_id"], caps["cpk"], caps["cp"],
                     "Cpk (actuel)", "Cp (si centrée)", "indice de capabilité")
plots.add_center(fig, CPK_TARGET, f"Objectif {fr(CPK_TARGET, 2)}")
show_chart(fig)

ACTIONS = {"ok": "—", "recentrer": "🎯 recentrer", "reduire_sigma": "⛔ réduire σ"}
VERDICTS = {"capable": "✅ capable", "limite": "⚠️ limite", "non capable": "⛔ non capable"}
st.dataframe(
    caps.assign(verdict=caps["verdict"].map(VERDICTS), action=caps["action"].map(ACTIONS),
                stable=caps["stable"].map({True: "oui", False: "⚠️ non"}))
    [["origin_workstation_id", "cp", "cpk", "pp", "ppk", "verdict", "action", "stable"]]
    .rename(columns={"origin_workstation_id": "machine", "cp": "Cp", "cpk": "Cpk",
                     "pp": "Pp", "ppk": "Ppk", "stable": "stable (Pp ≈ Cp)"}),
    hide_index=True,
    column_config={c: st.column_config.NumberColumn(format="%.2f")
                   for c in ["Cp", "Cpk", "Pp", "Ppk"]},
)

# B. Conclusion calculée : qui recentrer, qui réduire σ
def _names(mask) -> str:
    names = list(caps.loc[mask, "origin_workstation_id"])
    return ", ".join(names) if names else "aucune"


to_center = caps["action"] == "recentrer"
to_reduce = caps["action"] == "reduire_sigma"
st.markdown(
    f"**Conclusion ({dimension}).** {int((caps['verdict'] == 'capable').sum())} machines sur "
    f"{len(caps)} sont capables. **À recentrer** (assez précises, mal visées) : "
    f"{_names(to_center)} — un réglage suffit. **À rendre plus précises** (même centrées, "
    f"elles resteraient sous l'objectif) : {_names(to_reduce)}."
)

# C. Cp contre Pp : la machine est-elle stable dans le temps ?
st.markdown("##### Cp ou Pp : ce que la machine sait faire, ce qu'elle a fait")
st.markdown(
    "**Cp** utilise la dispersion *à l'intérieur* d'une équipe (σ = R̄ / d2, voir la formule "
    "ci-dessous) : ce que la machine sait faire. **Pp** utilise la dispersion de *toutes* les "
    "pièces sur deux ans : ce qu'elle a vraiment fait, dérives et réglages compris. "
    "Si Pp est nettement plus petit que Cp, la machine **bouge** d'une équipe à l'autre."
)
st.latex(r"\sigma_{intra} = \frac{\bar{R}}{d_2}\ (d_2 = 2{,}326\ \text{pour } n = 5)"
         r"\qquad P_p = \frac{LT_{sup} - LT_{inf}}{6\,\sigma_{globale}}")
unstable = caps[~caps["stable"]]
for row in unstable.itertuples():
    st.info(f"**{row.origin_workstation_id} n'est pas stable** : Cp = {fr(row.cp, 2)} mais "
            f"Pp = {fr(row.pp, 2)}. Sa dispersion sur deux ans dépasse celle d'une équipe : "
            "la moyenne se déplace par moments. Le recentrer une fois ne suffira pas ; il faut "
            "savoir **quand** elle bouge : c'est le rôle des cartes de contrôle (chapitre 4).")
if unstable.empty:
    st.caption("Sur cette cote, toutes les machines ont Pp ≈ Cp : pas de dérive visible.")

with st.expander("Détail par machine et par pièce"):
    st.dataframe(
        part_capability(f"{dimension}_pos")[["origin_workstation_id", "part_ref", "n", "cp",
                                             "cpk", "verdict"]]
        .rename(columns={"origin_workstation_id": "machine", "part_ref": "pièce",
                         "n": "mesures", "cp": "Cp", "cpk": "Cpk"}),
        hide_index=True,
        column_config={c: st.column_config.NumberColumn(format="%.2f") for c in ["Cp", "Cpk"]},
    )
    st.caption("Une machine fait plusieurs pièces : son Cpk global mélange des cotes différentes. "
               "Le détail par pièce dit sur laquelle agir.")
data_note()
common_mistake(
    "Annoncer au client un « Cpk » calculé avec l'écart-type de toutes les pièces : c'est un "
    "**Ppk**. Les deux se valent seulement si la machine est stable ; sinon le Cpk affiché est "
    "trop optimiste ou trop pessimiste selon la formule choisie. Toujours dire lequel."
)

footer(CHAPTER)
