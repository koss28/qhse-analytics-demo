"""Page 13 — Vérification : le guide a-t-il retrouvé les phénomènes cachés ?

Question : le guide a-t-il retrouvé les phénomènes cachés dans les données ?
Calculs : qhse.verification (clé des réponses, conclusions des chapitres refaites sur les
données, verdicts), qhse.simulation (des milliers de guides : trouvés, fausses alertes).
Données : toutes les tables de l'atelier ; clé : docs/scenarios.md et config/plant.yaml.
"""

import pandas as pd
import streamlit as st

from chapters import get_chapter
from loader import load_tables
from qhse import plots
from qhse.config import load_plant_config
from qhse.metrics import family_false_alarm_pct
from qhse.simulation import simulate_guide_runs
from qhse.verification import KEY, guide_findings, verdict_counts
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

CHAPTER = get_chapter(13)
N_REAL = sum(1 for *_, decoy in KEY if not decoy)   # vrais phénomènes cachés : 11
VERDICT_ICONS = {"trouvé": "✅ trouvé", "manqué": "❌ manqué", "fausse alerte": "⚠️ fausse alerte",
                 "leurre écarté": "✅ leurre écarté", "non étudié": "⬜ non étudié"}


@st.cache_data(show_spinner="Les chapitres refont leurs tests…")
def findings() -> pd.DataFrame:
    """Conclusions du guide et verdicts, scénario par scénario."""
    return guide_findings(load_tables(), load_plant_config())


page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    f"Les données de l'atelier sont fictives : on y a caché {N_REAL} phénomènes, plus un "
    "**leurre** (un effet qui n'existe pas). C'est une chance qu'on n'a jamais dans une vraie "
    "usine : vérifier, avec la clé des réponses, ce que les méthodes du guide ont trouvé, "
    "manqué, ou inventé.",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    f"Imaginons des milliers de guides comme celui-ci, chacun cherchant les {N_REAL} vrais "
    "phénomènes et quelques leurres. Chaque test trouve un vrai effet avec une probabilité "
    "appelée **puissance** (chapitre 7), et crie à tort sur un leurre avec la probabilité "
    "**α**."
)
c1, c2, c3 = st.columns(3)
power = c1.slider("Puissance des tests (%)", 50, 99, 80, 1,
                  help="Chance de trouver un effet qui existe vraiment")
n_decoys = c2.slider("Leurres cherchés", 1, 20, 1)
alpha = c3.select_slider("Seuil α", [0.01, 0.05, 0.10], value=0.05,
                         format_func=lambda a: f"{fr(100 * a, 0)} %")
seed = simulation_seed("ch13")

runs = simulate_guide_runs(N_REAL, power / 100, n_decoys, alpha, seed=seed)
counts = pd.Series(runs["found"]).value_counts().reindex(range(N_REAL + 1), fill_value=0)
labels = [str(k) for k in counts.index]
show_chart(plots.column_chart(labels, 100 * counts / counts.sum(), "% des guides simulés",
                              highlight=[str(N_REAL)], value_format=",.0f"))
all_found = 100 * (runs["found"] == N_REAL).mean()
any_false = 100 * (runs["false_alarms"] > 0).mean()
cols = st.columns(3)
cols[0].metric("Trouvés en moyenne", f"{fr(runs['found'].mean(), 1)} / {N_REAL}")
cols[1].metric(f"Tout trouver ({N_REAL} sur {N_REAL})", f"{fr(all_found, 0)} %")
cols[2].metric("Au moins une fausse alerte", f"{fr(any_false, 0)} %",
               help=f"Calcul direct : 1 − (1 − α)^{n_decoys} = "
                    f"{fr(family_false_alarm_pct(alpha, n_decoys), 0)} %")
st.markdown(
    f"Avec des tests puissants à {power} %, un guide trouve en moyenne "
    f"{fr(runs['found'].mean(), 1)} phénomènes sur {N_REAL}, mais ne les trouve **tous** que "
    f"dans {fr(all_found, 0)} % des cas. Et plus on cherche d'effets qui n'existent pas, plus "
    f"le risque d'en « trouver » un grandit : {fr(any_false, 0)} % avec {n_decoys} leurre(s). "
    "Un score parfait n'est donc jamais garanti, même avec de bonnes méthodes."
)
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.markdown("Chaque phénomène cherché tombe dans une des quatre cases :")
st.dataframe(pd.DataFrame({
    "": ["le guide conclut « effet »", "le guide conclut « rien »"],
    "phénomène réel": ["✅ trouvé (vrai positif)", "❌ manqué (faux négatif, risque β)"],
    "leurre (aucun effet)": ["⚠️ fausse alerte (faux positif, risque α)",
                             "✅ leurre écarté (vrai négatif)"],
}), hide_index=True)
st.latex(r"\text{sensibilité} = \frac{\text{trouvés}}{\text{phénomènes réels cherchés}}"
         r"= 1 - \beta \qquad \text{taux de fausses alertes} = "
         r"\frac{\text{fausses alertes}}{\text{leurres cherchés}} \approx \alpha")
st.markdown(
    "- La **puissance** (1 − β) dépend de la taille de l'effet, du bruit et du nombre de "
    "données (chapitre 7) : un petit effet sur peu d'événements HSE se manque facilement.\n"
    "- α est fixé par celui qui teste : 5 % de fausses alertes **par test**, qui "
    "s'accumulent sur beaucoup de tests (chapitre 7, Bonferroni).\n"
    "- Une cinquième case existe à l'atelier : le phénomène que **personne n'a cherché**. "
    "Aucun test ne le trouvera jamais."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
table = findings()
verdicts = verdict_counts(table)
studied = N_REAL - int(verdicts["non étudié"])
st.markdown(
    "Pour chaque phénomène caché, la page **refait le test du chapitre** sur les données "
    "(mêmes fonctions, mêmes choix), puis le confronte à la clé des réponses."
)
st.dataframe(pd.DataFrame({
    "n°": table.index,
    "phénomène caché (clé)": table["title"],
    "effet caché": table["hidden"],
    "chapitre": table["chapters"],
    "conclusion du guide": table["result"],
    "p-value": [fr_p(p) if pd.notna(p) else "—" for p in table["p_value"]],
    "verdict": table["verdict"].map(VERDICT_ICONS),
}), hide_index=True)
cols = st.columns(4)
cols[0].metric("Trouvés", f"{verdicts['trouvé']} / {studied}",
               help=f"Phénomènes réels cherchés par au moins un chapitre ({N_REAL} cachés)")
cols[1].metric("Manqués", f"{verdicts['manqué']}")
cols[2].metric("Fausses alertes", f"{verdicts['fausse alerte']}",
               help="Le leurre a-t-il été pris pour un vrai effet ?")
cols[3].metric("Non étudiés", f"{verdicts['non étudié']}")
missing = table[table["verdict"] == "non étudié"]
decoy = table[table["decoy"]].iloc[0]
st.markdown(
    f"**Bilan.** Sur les {studied} phénomènes réels que le guide a cherchés, il en trouve "
    f"**{verdicts['trouvé']}**"
    + (f", en manque {verdicts['manqué']}" if verdicts["manqué"] else "")
    + f". Le leurre (scénario {decoy.name}) est "
    + ("**bien écarté** : " if decoy["verdict"] == "leurre écarté" else "**pris pour un effet** : ")
    + f"{decoy['result']}"
    + (f" (p = {fr_p(decoy['p_value'])})." if pd.notna(decoy["p_value"]) else ".")
    + ("" if missing.empty else
       f" **Non étudié** : {', '.join(f'scénario {n} ({t.lower()})' for n, t in
                                       zip(missing.index, missing['title']))} — aucune page "
       "ne l'a cherché, il reste invisible.")
)
st.markdown(
    "**Trouvé ne veut pas dire bien mesuré.** Comparer « effet caché » et « conclusion » : "
    "les effets de production, mesurés sur des millions de pièces, sont retrouvés presque "
    "exactement ; les effets santé-sécurité, sur quelques dizaines d'événements, sont "
    "trouvés mais avec une taille approximative (et un facteur commun, comme les pannes "
    "plus souvent sans consignation, peut fausser la comparaison : chapitre 5)."
)
data_note()
common_mistake(
    "Croire qu'un tableau tout vert prouve que les méthodes sont infaillibles. Ici on "
    "connaît la clé ; à l'atelier, jamais. La simulation du bloc 2 le rappelle : même de bons "
    "tests manquent des effets et inventent des alertes. Et un phénomène que personne ne "
    "cherche (la fin de mois) ne sort d'aucun test : la liste des questions compte autant "
    "que les statistiques."
)

footer(CHAPTER)
