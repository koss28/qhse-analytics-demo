"""Chapitre 10 — Régression.

Question : de combien le rebut augmente-t-il à chaque équipe depuis le changement d'outil ?
Calculs : qhse.metrics (droite des moindres carrés, fourchette de la pente, R², résidus,
moyennes par tranche), qhse.simulation (équipes simulées : usure de l'outil -> rebut),
qhse.plots (nuage + droite).
Données : rebut de chaque équipe des tours et fraiseuses selon les équipes écoulées depuis
le changement d'outil ; rebut par semaine d'un nouvel opérateur depuis son embauche.
"""

import pandas as pd
import streamlit as st

from chapters import get_chapter
from loader import load_tables
from qhse import plots
from qhse.generate.scenarios import shifts_since_tool_change
from qhse.metrics import (
    before_events,
    linear_regression,
    linear_residuals,
    mean_by_band,
    scrap_by_group,
    weeks_since,
    x_at,
)
from qhse.simulation import simulate_regression, true_trend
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

CHAPTER = get_chapter(10)
X_MAX = 12            # équipes depuis le changement d'outil : 0 (outil neuf) à 12
NEW_TOOL_SCRAP = 0.6  # rebut à outil neuf (%), comme une machine de l'atelier
BANDS = 3             # résidus résumés en début / milieu / fin
BAND_NAMES = ["début", "milieu", "fin"]
ALPHA = 0.05
LOW_R2 = 0.3          # en dessous : « beaucoup de bruit autour de la droite »
X_TITLE = "équipes depuis le changement d'outil"
# Application : faits connus de l'atelier (équipement, RH, chapitres précédents)
WEAR_EXCLUDED = ["M07", "M12"]   # rebut dominé par une autre cause (chapitres 4 et 5)
MIN_SHIFTS = 50                  # moyenne par nombre d'équipes tracée s'il y a ≥ 50 équipes
X_REF = 6                        # 6 équipes = 3 jours en 2 × 8 : repère pour lire la pente
NEW_OPERATOR, NEW_OPERATOR_POST = "E041", "M07"
LEARNING_WEEKS = 26              # les six premiers mois après l'embauche
DRIFT_DAYS = 14                  # M07 dérive dans les deux semaines avant une casse de broche


@st.cache_data(show_spinner="Rebut par équipe…")
def workshop_tables() -> dict:
    """Les deux jeux de points du bloc 4 : usure d'outil (par équipe) et apprentissage (semaine)."""
    t = load_tables()
    reports, defects, posts = t["shift_reports"], t["defect_counts"], t["workstations"]
    by_report = reports.set_index("report_id")
    # A. Usure : chaque équipe des machines à outil, x = équipes depuis le changement d'outil
    machines = posts.loc[posts["ws_type"] == "machine", "workstation_id"]
    tooled = [m for m in machines if m not in WEAR_EXCLUDED]
    since = shifts_since_tool_change(reports, t["operator_interventions"], tooled)
    per_shift = scrap_by_group(reports, defects, pd.Series(since.index, index=since.index))
    per_shift = per_shift[per_shift["produced"] > 0]          # équipe sans production : pas de taux
    wear = pd.DataFrame({"since": since.loc[per_shift.index].astype(float),
                         "pct": per_shift["pct"],
                         "post": by_report.loc[per_shift.index, "workstation_id"]})
    by_since = scrap_by_group(reports, defects, since).join(since.value_counts().rename("shifts"))
    # B. Apprentissage : semaines du nouvel opérateur, sans les jours de dérive de M07
    events = t["maintenance_events"]
    spindle = events.loc[(events["workstation_id"] == NEW_OPERATOR_POST)
                         & (events["parts_replaced"] == "broche"), "start_at"]
    post = by_report[by_report["workstation_id"] == NEW_OPERATOR_POST]
    drift = before_events(post["date"], spindle.dt.tz_localize(None).dt.normalize(), DRIFT_DAYS)
    post = post[~drift]
    hire = pd.Timestamp(t["employees"].set_index("employee_id").loc[NEW_OPERATOR, "hire_date"])
    mine = post["employee_id"] == NEW_OPERATOR
    weeks = weeks_since(post.loc[mine, "date"], hire)
    weeks = weeks[(weeks >= 1) & (weeks <= LEARNING_WEEKS)]
    learning = scrap_by_group(reports, defects, weeks)
    others = scrap_by_group(reports, defects, pd.Series("autres", index=post.index[~mine]))
    return {"wear": wear, "by_since": by_since, "learning": learning, "hire": hire,
            "others_pct": float(others["pct"].iloc[0]), "drift_shifts": int(drift.sum())}


def p_text(p: float) -> str:
    """« p = 0,012 » ou « p < 0,001 » (jamais « p = < 0,001 »)."""
    return f"p {fr_p(p)}" if p < 0.001 else f"p = {fr_p(p)}"


page_setup(f"{CHAPTER.number}. {CHAPTER.title}")
chapter_header(CHAPTER)

# --- 1. Question atelier ------------------------------------------------------------------
question_block(
    CHAPTER.question,
    "Le régleur le sait : un outil neuf coupe net, un outil usé fait des bavures et des cotes "
    "limites. Mais **de combien** le rebut monte-t-il à chaque équipe ? La réponse fixe la "
    "fréquence de changement d'outil : trop tôt, on jette des outils encore bons ; trop "
    "tard, on jette des pièces. Le chapitre 5 disait « ça monte ensemble » (r) ; ici, on "
    "veut un **chiffre** : la pente.",
)

# --- 2. Intuition ---------------------------------------------------------------------------
block_header(2)
st.markdown(
    "Chaque point est une **équipe** simulée : en x, le nombre d'équipes travaillées depuis le "
    "dernier changement d'outil ; en y, le taux de rebut de l'équipe. On choisit le **vrai** "
    "effet de l'usure et le **bruit** d'une équipe à l'autre (quelques pièces de plus ou de "
    "moins, par hasard), puis on regarde ce que la droite retrouve."
)
c1, c2 = st.columns(2)
slope_true = c1.slider("Vraie pente : rebut ajouté à chaque équipe (points de %)",
                       0.0, 0.15, 0.07, 0.01)
noise = c2.slider("Bruit d'une équipe à l'autre (σ, points de %)", 0.05, 0.6, 0.3, 0.05)
c3, c4 = st.columns(2)
n = c3.select_slider("Équipes observées", [30, 100, 500], value=100)
shape = c4.radio("Forme du vrai lien", ["droite", "courbe"], horizontal=True,
                 format_func=lambda s: {"droite": "en ligne droite",
                                        "courbe": "courbe : l'effet plafonne"}[s])
seed = simulation_seed("ch10")

# A. Simulation et droite ajustée
x, y = simulate_regression(n, slope_true, noise, NEW_TOOL_SCRAP, X_MAX, shape, seed)
fit = linear_regression(x, y)
ends = [0, X_MAX]
fig = plots.scatter(x, y, X_TITLE, "rebut de l'équipe (%)")
plots.add_trend(fig, ends, [fit["intercept"] + fit["slope"] * e for e in ends],
                "droite ajustée")
grid = [X_MAX * i / 48 for i in range(49)]
plots.add_trend(fig, grid, true_trend(grid, slope_true, NEW_TOOL_SCRAP, X_MAX, shape),
                "vrai lien (simulé)", color=plots.TEXT_SECONDARY, dash=True)
show_chart(fig)
proven = fit["p_value"] < ALPHA
cols = st.columns(3)
cols[0].metric("Pente retrouvée", f"{fr(fit['slope'], 3, sign=True)} pt / équipe",
               help=f"Fourchette à 95 % : {fr(fit['slope_low'], 3)} à "
                    f"{fr(fit['slope_high'], 3)} ; {p_text(fit['p_value'])}")
cols[1].metric("R²", f"{fr(100 * fit['r2'], 0)} %",
               help="Part des écarts de rebut entre équipes expliquée par la droite")
cols[2].metric("Rebut à outil neuf (droite)", f"{fr(fit['intercept'], 2)} %",
               help=f"Vrai : {fr(NEW_TOOL_SCRAP, 2)} %")

# B. Lire la pente, puis le R²
st.markdown(
    f"La droite dit : chaque équipe ajoute **{fr(fit['slope'], 3)} point** de rebut "
    f"(fourchette à 95 % : {fr(fit['slope_low'], 3)} à {fr(fit['slope_high'], 3)}), soit "
    f"**{fr(fit['slope'] * X_MAX, 2, sign=True)} point** après {X_MAX} équipes. "
    + (f"{p_text(fit['p_value'])} : la hausse est **démontrée**." if proven else
       f"{p_text(fit['p_value'])} : **pas de preuve** d'une pente, la fourchette contient 0.")
)
if proven and fit["r2"] < LOW_R2:
    st.info(
        f"R² = {fr(100 * fit['r2'], 0)} % seulement, et pourtant la pente est démontrée. Le R² "
        "ne mesure pas la **force de l'effet**, mais la part du **bruit** qui reste : chaque "
        "équipe a ses aléas, l'usure n'en explique qu'une partie. Avec beaucoup d'équipes, un "
        "effet réel se démontre même noyé dans le bruit."
    )
elif slope_true == 0:
    st.info(
        "Ici l'usure n'a **aucun** effet : la droite trouve quand même une pente, car le "
        "hasard ne tombe jamais exactement à plat. C'est la fourchette (qui contient 0) qui "
        "dit de ne pas y croire. Une fois sur 20, au seuil de 5 %, le hasard seul donnera "
        "une pente « démontrée » (chapitre 7)."
    )
elif not proven:
    st.warning(
        f"La vraie pente vaut pourtant {fr(slope_true, 2)} point par équipe : avec {n} équipes "
        "et ce bruit, la droite ne peut pas la distinguer de 0. Plus d'équipes, ou moins de "
        "bruit (une mesure plus fine), resserrent la fourchette."
    )

# C. Les résidus : ce que la droite n'explique pas
st.markdown("##### Les résidus : ce que la droite n'explique pas")
st.markdown(
    "Un **résidu** est l'écart vertical entre un point et la droite. Si la droite décrit bien "
    "le lien, les résidus sont un nuage sans forme autour de 0, partout. Pour lire leur "
    f"forme malgré le bruit, on fait leur moyenne en {BANDS} tranches d'équipes."
)
residuals = linear_residuals(y, x)
bands = mean_by_band(x, residuals, BANDS)
fig = plots.scatter(x, residuals, X_TITLE, "résidu (points de %)", height=280)
plots.add_center(fig, 0, "0", axis="y")
plots.add_trend(fig, (bands["x_low"] + bands["x_high"]) / 2, bands["mean"],
                "moyenne par tranche")
show_chart(fig)
cols = st.columns(BANDS)
for col, name, (_, band) in zip(cols, BAND_NAMES, bands.iterrows()):
    col.metric(f"Résidu moyen, {name}", fr(band["mean"], 3, sign=True),
               help=f"Équipes {fr(band['x_low'], 1)} à {fr(band['x_high'], 1)} depuis le "
                    f"changement d'outil ({int(band['n'])} points)")
if shape == "courbe":
    st.warning(
        "Le vrai lien est **courbe** : le rebut monte vite sur les premières équipes, puis "
        "plafonne. La droite passe sous les points au milieu et au-dessus aux deux bouts : "
        "les résidus forment un **arc** (− + −). La pente moyenne cache alors l'essentiel : "
        "les premières équipes comptent bien plus que les dernières."
    )
else:
    st.markdown(
        "Ici le vrai lien est une droite : les moyennes par tranche restent proches de 0. "
        "Passez la forme sur « courbe » pour voir ce que la droite manque."
    )
simulation_note()

# --- 3. Formule -----------------------------------------------------------------------------
block_header(3)
st.latex(r"\hat{y} = a + b\,x \qquad "
         r"b = \frac{\sum (x_i - \bar{x})(y_i - \bar{y})}{\sum (x_i - \bar{x})^2} \qquad "
         r"a = \bar{y} - b\,\bar{x}")
st.markdown(
    "- **b, la pente** : de combien y change quand x augmente de 1 (ici : rebut ajouté par "
    "équipe). Même numérateur que le r du chapitre 5, mais divisé par la dispersion de x "
    "seulement : b garde les **unités** (points de % par équipe), r n'en a pas.\n"
    "- **a, l'ordonnée à l'origine** : la valeur de la droite en x = 0 (outil neuf).\n"
    "- **Moindres carrés** : parmi toutes les droites possibles, celle qui rend la somme des "
    "résidus² la plus petite."
)
st.latex(r"R^2 = 1 - \frac{\sum (y_i - \hat{y}_i)^2}{\sum (y_i - \bar{y})^2} = r^2"
         r"\qquad\qquad b \pm t_{n-2}\,\frac{s}{\sqrt{\sum (x_i - \bar{x})^2}}")
st.markdown(
    "- **R²** : la part de la variation de y que la droite explique (0 à 100 %). C'est le r "
    "du chapitre 5 au carré. Il dit combien il reste de bruit, **pas** si l'effet est grand "
    "ni s'il est démontré.\n"
    "- **Fourchette de la pente** : s est l'écart-type des résidus ; t vient de la loi de "
    "Student (chapitre 6) avec n − 2 degrés de liberté (on a estimé a et b). Plus il y a de "
    "points et plus les x sont étalés, plus la fourchette est étroite.\n"
    "- **Trois vérifications avant de croire une droite** : regarder le nuage ; regarder les "
    "résidus (pas d'arc, pas d'entonnoir qui s'ouvre) ; ne pas prolonger la droite au-delà "
    "des x observés (rien ne dit que le rebut continue de monter après 12 équipes)."
)

# --- 4. Application aux données de l'atelier ----------------------------------------------
block_header(4)
data = workshop_tables()
wear, by_since, learning = data["wear"], data["by_since"], data["learning"]

# A. Usure d'outil : la pente sur toutes les équipes
st.markdown("##### Usure d'outil : combien de rebut en plus à chaque équipe ?")
st.markdown(
    f"Chaque point est une **vraie équipe** d'un tour ou d'une fraiseuse (sauf "
    f"{' et '.join(WEAR_EXCLUDED)}, dont le rebut a d'autres causes : chapitres 4 et 5), soit "
    f"{fr(len(wear), 0)} équipes en deux ans. En x, les équipes écoulées depuis le dernier "
    "changement d'outil ; en y, le rebut déclaré pendant l'équipe."
)
fit = linear_regression(wear["since"], wear["pct"])
x_max = wear["since"].max()
fig = plots.scatter(wear["since"], wear["pct"], X_TITLE, "rebut de l'équipe (%)")
plots.add_trend(fig, [0, x_max], [fit["intercept"], fit["intercept"] + fit["slope"] * x_max],
                "droite ajustée")
dense = by_since[by_since["shifts"] >= MIN_SHIFTS]
plots.add_trend(fig, dense.index, dense["pct"], "rebut moyen par nombre d'équipes",
                color=plots.SERIES[2])
show_chart(fig)
relative = 100 * fit["slope"] / fit["intercept"]
after_ref = fit["intercept"] + fit["slope"] * X_REF
cols = st.columns(3)
cols[0].metric("Pente", f"{fr(fit['slope'], 3, sign=True)} pt / équipe",
               help=f"Fourchette à 95 % : {fr(fit['slope_low'], 3)} à "
                    f"{fr(fit['slope_high'], 3)} ; {p_text(fit['p_value'])}")
cols[1].metric("Par rapport à un outil neuf", f"{fr(relative, 0, sign=True)} % / équipe",
               help=f"Rebut à outil neuf (droite) : {fr(fit['intercept'], 2)} %")
cols[2].metric("R² (usure)", f"{fr(100 * fit['r2'], 0)} %")
bands = mean_by_band(wear["since"], linear_residuals(wear["pct"], wear["since"]), BANDS)
st.markdown(
    f"**Réponse à la question.** Chaque équipe ajoute **{fr(fit['slope'], 3)} point** de rebut "
    f"(de {fr(fit['slope_low'], 3)} à {fr(fit['slope_high'], 3)}), soit "
    f"**{fr(relative, 0, sign=True)} %** du rebut d'un outil neuf. Après {X_REF} équipes "
    f"(trois jours en 2 × 8), le rebut passe de {fr(fit['intercept'], 2)} % à "
    f"**{fr(after_ref, 2)} %**.\n\n"
    f"Le R² ne vaut que {fr(100 * fit['r2'], 0)} % : d'une équipe à l'autre, le rebut varie "
    f"beaucoup pour d'autres raisons (hasard des pièces, fin de mois, opérateur), l'usure n'en "
    f"explique qu'une petite part. Mais avec {fr(len(wear), 0)} équipes, la pente est connue "
    "à quelques millièmes près : **R² faible, effet démontré**, comme dans la simulation. "
    "Les résidus moyens par tranche restent proches de 0 ("
    + " ; ".join(f"{name} {fr(m, 3, sign=True)}" for name, m in zip(BAND_NAMES, bands["mean"]))
    + ") : la ligne droite convient, sur les équipes observées."
)

# B. La même pente sur chaque machine ?
slopes = (wear.groupby("post")[["since", "pct"]]
          .apply(lambda g: pd.Series(linear_regression(g["since"], g["pct"]))))
show_chart(plots.ci_ranking(
    slopes.index, slopes["slope"], slopes["slope_low"], slopes["slope_high"],
    "pente : points de rebut en plus par équipe (fourchette à 95 %)"))
common_range = slopes["slope_low"].max() < slopes["slope_high"].min()  # une valeur commune
st.markdown(
    f"Machine par machine, les pentes vont de {fr(slopes['slope'].min(), 3)} à "
    f"{fr(slopes['slope'].max(), 3)}. "
    + ("Toutes les fourchettes ont une partie commune : l'outil s'use **au même rythme** "
       "partout. Une même règle de changement d'outil (en nombre d'équipes) peut donc servir "
       "à toutes ces machines ; le bon nombre dépend du coût d'un outil face au coût du rebut "
       "(chapitre « coût »)." if common_range else
       "Certaines fourchettes ne se recouvrent pas : l'usure n'a pas le même rythme partout, "
       "la règle de changement d'outil est à fixer machine par machine.")
)

# C. Nouvel opérateur : une courbe, pas une droite
st.markdown(f"##### Nouvel opérateur : {NEW_OPERATOR}, une droite pour une courbe ?")
st.markdown(
    f"{NEW_OPERATOR} est embauché le {data['hire'].strftime('%d/%m/%Y')} sur "
    f"{NEW_OPERATOR_POST} (chapitre 8 : rebut bien plus élevé les premières semaines). "
    f"Chaque point est une **semaine** de ses {LEARNING_WEEKS} premières semaines. "
    f"Les deux semaines avant chaque casse de broche de {NEW_OPERATOR_POST} sont retirées "
    f"({data['drift_shifts']} équipes) : la dérive de la machine (chapitre 4) n'est pas la "
    "faute de l'opérateur."
)
lfit = linear_regression(learning.index, learning["pct"])
fig = plots.scatter(learning.index, learning["pct"], "semaines depuis l'embauche",
                    "rebut de la semaine (%)")
ends = [1, LEARNING_WEEKS]
plots.add_trend(fig, ends, [lfit["intercept"] + lfit["slope"] * e for e in ends],
                "droite ajustée")
plots.add_center(fig, data["others_pct"],
                 f"autres opérateurs de {NEW_OPERATOR_POST} ({fr(data['others_pct'], 2)} %)",
                 axis="y")
show_chart(fig)
l_res = linear_residuals(learning["pct"], learning.index)
l_bands = mean_by_band(learning.index, l_res, BANDS)
fig = plots.scatter(learning.index, l_res, "semaines depuis l'embauche", "résidu (points de %)",
                    height=260)
plots.add_center(fig, 0, "0", axis="y")
plots.add_trend(fig, (l_bands["x_low"] + l_bands["x_high"]) / 2, l_bands["mean"],
                "moyenne par tranche")
show_chart(fig)
zero_week = x_at(lfit, 0)
late = mean_by_band(learning.index, learning["pct"], BANDS).iloc[-1]
cols = st.columns(3)
cols[0].metric("Pente (apprentissage)", f"{fr(lfit['slope'], 3, sign=True)} pt / semaine",
               help=f"{p_text(lfit['p_value'])}")
cols[1].metric("R² (apprentissage)", f"{fr(100 * lfit['r2'], 0)} %")
cols[2].metric("La droite atteint 0 % de rebut", f"semaine {fr(zero_week, 0)}")
st.markdown(
    f"La droite semble excellente : pente démontrée, R² de {fr(100 * lfit['r2'], 0)} %. Mais "
    "ses résidus forment un **arc** ("
    + " ; ".join(f"{name} {fr(m, 2, sign=True)}" for name, m in zip(BAND_NAMES, l_bands["mean"]))
    + f") : le rebut baisse vite les premières semaines, puis **plafonne**. Sur les semaines "
    f"{fr(late['x_low'], 0)} à {fr(late['x_high'], 0)}, {NEW_OPERATOR} fait "
    f"{fr(late['mean'], 2)} % de rebut en moyenne, presque autant que les autres opérateurs "
    f"({fr(data['others_pct'], 2)} %) : l'apprentissage est **terminé**, alors que la droite, "
    "elle, continue de descendre. Une courbe d'apprentissage se décrit par son niveau de "
    "départ, sa vitesse et son plateau, pas par une pente."
)
data_note()
common_mistake(
    f"Prolonger une droite au-delà des données. Celle de {NEW_OPERATOR} prédit 0 % de rebut "
    f"à la semaine {fr(zero_week, 0)}, puis un rebut **négatif** : absurde. Un R² élevé ne "
    "prouve pas que la ligne droite est la bonne forme ; ce sont les **résidus** qui le "
    f"disent. De même, la pente d'usure est mesurée sur des outils gardés jusqu'à "
    f"{int(dense.index.max())} équipes environ : rien ne dit qu'un outil gardé deux fois plus "
    "longtemps continue sur la même droite (il peut casser)."
)

footer(CHAPTER)
