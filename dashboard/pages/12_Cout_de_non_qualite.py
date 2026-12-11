"""Page 12 — Coût de la non-qualité.

Question : combien coûtent le rebut et les arrêts, et où agir en premier ?
Calculs : qhse.costs (coût d'un défaut selon l'étape de détection, arrêts, mois, postes,
Pareto), qhse.simulation (où sont trouvés les défauts d'un mois), qhse.plots.
Données : défauts déclarés (étape de détection), rapports « Fin de poste » (arrêts), prix
des pièces ; paramètres de coût : config/plant.yaml, section costs.
"""

import streamlit as st

from chapters import get_chapter
from loader import load_tables
from qhse import plots
from qhse.config import load_plant_config
from qhse.costs import (
    defect_costs,
    downtime_costs,
    monthly_costs,
    post_costs,
    share_pct,
    stage_costs,
    stage_summary,
)
from qhse.simulation import simulate_defect_stages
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

CHAPTER = get_chapter(12)
COSTS = load_plant_config()["costs"]
FACTORS = COSTS["detection_stage_factor"]
N_DEFECTS = 1000      # pièces défectueuses simulées en un mois
UNIT_COST = 2.0       # prix moyen d'une pièce de l'atelier (0,35 à 3,90 €)
STAGE_NAMES = {"au_poste": "au poste", "ebavurage": "à l'ébavurage",
               "controle_final": "au contrôle final", "client": "chez le client"}
TOP = 3               # postes mis en évidence dans le Pareto
# Ce que les chapitres précédents ont appris sur certains postes
KNOWN_CAUSES = {
    "M12": "machine ancienne : rebut et pannes × 2 (chapitres 2, 5, 9)",
    "M09": "sans autocontrôle : défauts trouvés tard (chapitre 8)",
    "M10": "sans autocontrôle : défauts trouvés tard (chapitre 8)",
    "M07": "dérive avant les casses de broche (chapitre 4)",
}


@st.cache_data(show_spinner="Calcul des coûts…")
def workshop_costs() -> dict:
    """Coûts du rebut et des arrêts, par mois, par étape et par poste."""
    t = load_tables()
    defects = defect_costs(t["defect_counts"], t["shift_reports"], t["parts"], FACTORS)
    downtime = downtime_costs(t["shift_reports"], COSTS["downtime_eur_per_hour"])
    return {"monthly": monthly_costs(defects, downtime), "stages": stage_summary(defects),
            "posts": post_costs(defects, downtime),
            "overcost": float(defects["overcost_eur"].sum()),
            "downtime_hours": float(downtime["hours"].sum())}


page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "Les chapitres précédents ont trouvé des causes : une machine ancienne, des outils usés, "
    "un contrôleur mal étalonné, des postes sans autocontrôle… Le budget, lui, ne permet pas "
    "de tout traiter. Pour choisir, il faut parler la langue de la direction : **les euros**.",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    f"Un mois de {fr(N_DEFECTS, 0)} pièces défectueuses, à {fr(UNIT_COST, 2)} € la pièce. "
    "Une pièce mauvaise coûte d'autant plus cher qu'on la trouve **tard** : au poste, on jette "
    "la pièce ; au contrôle final, on a payé les opérations suivantes et il faut trier le "
    "lot ; chez le client, s'ajoutent le retour, la réclamation, la confiance perdue."
)
c1, c2, c3 = st.columns(3)
escape = c1.slider("Défauts qui échappent au poste (%)", 0, 40, 10, 1)
client = c2.slider("… et qui passent aussi le contrôle final (%)", 0, 30, 5, 1)
client_factor = c3.select_slider("Coût d'une pièce chez le client (× le prix)",
                                 [3, 5, 10, 20, 30], value=int(FACTORS["client"]))
seed = simulation_seed("ch12")
factors = {**FACTORS, "client": client_factor}

# A. Où sont trouvés les défauts du mois, et ce qu'ils coûtent
counts = simulate_defect_stages(N_DEFECTS, escape / 100, client / 100, seed)
euros = stage_costs(counts, UNIT_COST, factors)
labels = [STAGE_NAMES[s] for s in counts]
fig = plots.column_chart(labels, euros, "€ dans le mois",
                         highlight=[STAGE_NAMES[s] for s in counts if s != "au_poste"],
                         value_format=",.0f")
show_chart(fig)
total = float(euros.sum())
late_share = share_pct(total - euros["au_poste"], total)
all_at_post = N_DEFECTS * UNIT_COST * FACTORS["au_poste"]
cols = st.columns(3)
cols[0].metric("Coût du mois", f"{fr(total, 0)} €")
cols[1].metric("Part des euros trouvés tard", f"{fr(late_share, 0)} %",
               help=f"Pour {fr(share_pct(N_DEFECTS - counts['au_poste'], N_DEFECTS), 0)} % "
                    "des pièces")
cols[2].metric("Si tout était trouvé au poste", f"{fr(all_at_post, 0)} €")

# B. Deux plans d'action, même effort apparent
fewer = stage_costs(simulate_defect_stages(int(N_DEFECTS * 0.9), escape / 100, client / 100,
                                           seed), UNIT_COST, factors).sum()
tighter = stage_costs(simulate_defect_stages(N_DEFECTS, escape / 200, client / 100, seed),
                      UNIT_COST, factors).sum()
st.markdown(
    f"Les pièces trouvées tard sont {fr(share_pct(N_DEFECTS - counts['au_poste'], N_DEFECTS), 0)}"
    f" % des défauts, mais **{fr(late_share, 0)} %** des euros. Deux plans pour le mois "
    f"suivant : **10 % de défauts en moins** : {fr(total - fewer, 0)} € économisés ; "
    f"**moitié moins de fuites** au poste (meilleur autocontrôle) : "
    f"{fr(total - tighter, 0)} € économisés. "
    + ("Ici, **mieux trouver** rapporte plus que moins produire de défauts : jouez sur le coût "
       "client et les fuites pour voir le point de bascule." if tighter < fewer else
       "Ici, **moins de défauts** rapporte plus : les fuites sont rares ou peu coûteuses. "
       "Augmentez les fuites ou le coût client pour voir le point de bascule.")
)
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"\text{Coût} = \sum_{\text{défauts}} \text{qté} \times \text{prix} \times "
         r"f_{\text{étape}} \;+\; \text{heures d'arrêt} \times "
         + str(int(COSTS["downtime_eur_per_hour"])) + r"\ \text{€/h}")
st.markdown(
    "- **Facteur d'étape** f (paramètres de l'atelier) : "
    + " ; ".join(f"{STAGE_NAMES[s]} × {fr(f, 1)}" for s, f in FACTORS.items())
    + ". Une pièce trouvée chez le client coûte autant que "
    f"{fr(FACTORS['client'], 0)} pièces jetées au poste.\n"
    "- **Surcoût de la détection tardive** = Σ qté × prix × (f − 1) : ce qu'on aurait "
    "économisé en trouvant chaque défaut au poste.\n"
    "- **Pareto** : classer les postes du plus cher au moins cher et cumuler les "
    "pourcentages. Souvent, quelques postes font l'essentiel du coût (« 80/20 ») ; quand ce "
    "n'est pas le cas, le problème est diffus et se traite par une règle générale "
    "(changement d'outil, autocontrôle) plutôt que poste par poste."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
data = workshop_costs()
monthly, stages, posts = data["monthly"], data["stages"], data["posts"]

# A. Euros par mois
st.markdown("##### Combien par mois ?")
months = [m.strftime("%m/%y") for m in monthly.index]
show_chart(plots.line_chart(months, {"arrêts machine": monthly["downtime_eur"],
                                     "rebut": monthly["scrap_eur"]}, y_title="€ par mois",
                            markers=True))
cols = st.columns(3)
cols[0].metric("Non-qualité par mois (moyenne)", f"{fr(monthly['total_eur'].mean(), 0)} €")
cols[1].metric("dont arrêts machine", f"{fr(monthly['downtime_eur'].mean(), 0)} €",
               help=f"{fr(data['downtime_hours'], 0)} heures d'arrêt en deux ans, à "
                    f"{fr(COSTS['downtime_eur_per_hour'], 0)} €/h")
cols[2].metric("dont rebut", f"{fr(monthly['scrap_eur'].mean(), 0)} €")
downtime_share = share_pct(monthly["downtime_eur"].sum(), monthly["total_eur"].sum())
st.markdown(
    f"En deux ans, la non-qualité coûte **{fr(monthly['total_eur'].sum() / 1000, 0)} k€**, "
    f"soit {fr(monthly['total_eur'].mean(), 0)} € par mois. Les **arrêts** en font "
    f"{fr(downtime_share, 0)} % : le rebut se voit dans les bacs, les arrêts beaucoup moins, "
    "et pourtant ils coûtent " + ("plus." if downtime_share > 50 else "moins.")
)

# B. Selon l'étape de détection
st.markdown("##### Trouver tôt ou trouver tard")
stage_labels = [STAGE_NAMES[s] for s in stages.index]
left, right = st.columns(2)
with left:
    st.markdown("**Part des pièces**")
    show_chart(plots.bar_ranking(stage_labels, stages["qty_pct"].to_numpy(), "% des pièces",
                                 highlight=[STAGE_NAMES["client"]], value_format=",.1f"))
with right:
    st.markdown("**Part des euros**")
    show_chart(plots.bar_ranking(stage_labels, stages["cost_pct"].to_numpy(), "% des euros",
                                 highlight=[STAGE_NAMES["client"]], value_format=",.1f"))
late = stages.drop("au_poste")
st.markdown(
    f"Les défauts trouvés après le poste sont {fr(late['qty_pct'].sum(), 1)} % des pièces "
    f"mais {fr(late['cost_pct'].sum(), 1)} % des euros ; ceux trouvés chez le client, "
    f"{fr(stages.loc['client', 'qty_pct'], 1)} % des pièces pour "
    f"{fr(stages.loc['client', 'cost_pct'], 1)} % des euros. Surcoût total de la détection "
    f"tardive : **{fr(data['overcost'] / 1000, 1)} k€** en deux ans, la somme qu'un meilleur "
    "autocontrôle peut récupérer."
)

# C. Où agir en premier : Pareto des postes
st.markdown("##### Où agir en premier ?")
top = posts.index[:TOP].tolist()
show_chart(plots.bar_ranking(posts.index.tolist(), (posts["total_eur"] / 1000).to_numpy(),
                             "k€ en deux ans (rebut + arrêts)", highlight=top,
                             value_format=",.1f"))
st.markdown(
    f"Les {TOP} postes les plus chers font **{fr(posts['cum_pct'].iloc[TOP - 1], 0)} %** du "
    f"coût ; il faut {int((posts['cum_pct'] < 80).sum()) + 1} postes sur {len(posts)} pour "
    "atteindre 80 % : pas de « 80/20 » marqué, une partie du coût est **diffuse** (usure "
    "d'outil sur toutes les machines, chapitre 10). En tête :\n"
    + "\n".join(f"- **{p}** : {fr(posts.loc[p, 'total_eur'] / 1000, 1)} k€"
                + (f" — {KNOWN_CAUSES[p]}" if p in KNOWN_CAUSES else "") for p in top)
)
data_note()
by_qty = posts["scrap_qty"].rank(ascending=False)
by_eur = posts["scrap_eur"].rank(ascending=False)
climbers = [p for p in posts.index if by_eur[p] < by_qty[p] - 1]
common_mistake(
    "Classer les postes par **nombre** de pièces rebutées. Une pièce chère ou trouvée chez le "
    "client pèse bien plus qu'une goupille jetée au poste : "
    + (f"{', '.join(climbers)} montent dans le classement quand on compte en euros. "
       if climbers else "le classement change quand on compte en euros. ")
    + "Et oublier les arrêts : ils ne laissent pas de pièces dans le bac."
)

footer(CHAPTER)
