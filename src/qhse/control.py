"""Contrôleur qualité production : où aller en premier ce matin ?

Le contrôleur qualité production ne reste pas au contrôle final : chaque matin, il repère les
machines où les facteurs de risque se cumulent et les contrôle dans les premières heures
(première pièce, recontrôle, audit des enregistrements de l'opérateur). Ce module calcule ce
qu'il regarde, à partir des tables de l'usine :

    risk_factors(tables, cfg)     les facteurs de risque de chaque poste, chaque jour ;
    often_rejected_by_month(…)    les pièces « souvent rejetées » au contrôle final, mois par mois ;
    red_list(tables, cfg)         la liste rouge des pièces (avec son historique) ;
    factor_effects(…)             de combien chaque facteur augmente le rebut (régression de
                                  Poisson), d'où un POIDS par facteur ;
    risk_of_the_day(…)            les 5 machines du jour, par score pondéré ;
    compare_rules(…)              la règle « nombre de facteurs » contre la règle pondérée ;
    scrap_kpi_monthly(…), lot_quality(…), rejected_lots_monthly(…), checks_weekly(…),
    after_intervention_nok(…), actions_on_time(…)
                                  les 6 indicateurs du plan de travail (S51).

Les facteurs (section 1 du plan de travail du contrôleur,
docs/proposition_controleur_production.md) :

    tight_tolerance   tolérance serrée (Ø1, seuil control.tight_tolerance_mm)
    client_critical   caractéristique critique pour le client (parts.client_critical)
    often_rejected    pièce souvent rejetée au contrôle final ou par le client
    after_setup       réglage ou changement de série dans la journée
    after_repair      machine réparée ou entretenue la veille ou le jour même
    new_operator      nouvel opérateur, intérimaire récent ou remplaçant
    first_run         pièce relancée peu après une révision de plan
    expensive_part    pièce chère (seuil control.expensive_part_eur)

Deux facteurs en plus, trouvés dans les données (S50), absents du plan de travail :

    worn_tool         outil en fin de vie (équipes depuis le changement d'outil)
    recent_scrap      rebut du poste en hausse sur les 10 derniers jours

Probabilité et gravité : certains facteurs rendent le défaut plus PROBABLE (réglage, outil
usé…), d'autres le rendent plus COÛTEUX s'il arrive (pièce chère, critique client). Les
poids appris sur le rebut ne mesurent que la probabilité : c'est voulu, la gravité se juge à
part (comme en AMDEC : occurrence × gravité).

Les tables peuvent venir du générateur (dates = datetime.date) ou de data/app (datetime64) :
les dates sont ramenées à des jours sans heure (Timestamp à minuit, heure de Paris).
Tous les seuils sont dans config/plant.yaml, bloc « control ».
"""

import numpy as np
import pandas as pd
from scipy import stats

from qhse.costs import defect_costs
from qhse.metrics import proportion_ci, shifts_since_tool_change

TIMEZONE = "Europe/Paris"

FACTORS = [
    "tight_tolerance", "client_critical", "often_rejected", "after_setup",
    "after_repair", "new_operator", "first_run", "expensive_part",
]

DATA_FACTORS = ["worn_tool", "recent_scrap"]       # trouvés dans les données (S50)
ALL_FACTORS = FACTORS + DATA_FACTORS
# Facteurs de GRAVITÉ (coût d'un défaut), pas de probabilité
SEVERITY_FACTORS = ["client_critical", "expensive_part"]

# Libellés français, pour les pages
FACTOR_LABELS = {
    "tight_tolerance": "Tolérance serrée",
    "client_critical": "Critique client",
    "often_rejected": "Souvent rejetée au contrôle final",
    "after_setup": "Réglage ou changement de série",
    "after_repair": "Après réparation ou maintenance",
    "new_operator": "Nouvel opérateur, intérimaire, remplaçant",
    "first_run": "Relance après modification de plan",
    "expensive_part": "Pièce chère",
    "worn_tool": "Outil en fin de vie",
    "recent_scrap": "Rebut du poste en hausse (10 jours)",
}

LATE_STAGES = ["controle_final", "client"]        # défauts trouvés APRÈS le poste
SETUP_KINDS = ["reglage", "changement_serie"]
REPAIR_KINDS = ["panne", "preventif"]


def to_day(values) -> pd.Series:
    """Ramène des dates ou des dates-heures à un jour, sans heure ni fuseau (minuit, Paris).

    Règles : une date-heure avec fuseau est d'abord mise à l'heure de Paris (un événement à
    00:30 heure de Paris le 3 est bien « le 3 », même s'il est le 2 en UTC) ; les cases vides
    restent vides (NaT).
    Entrée : Series de datetime.date, de Timestamp (avec ou sans fuseau) ou de texte ISO.
    Sortie : Series datetime64 (minuit), même index.
    Exemple : Timestamp("2024-03-05 00:30+01:00") -> Timestamp("2024-03-05")
    """
    s = pd.Series(values)
    if isinstance(s.dtype, pd.DatetimeTZDtype):
        s = s.dt.tz_convert(TIMEZONE).dt.tz_localize(None)
    else:
        s = pd.to_datetime(s)
    return s.dt.normalize()


def late_defects_by_part(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Défauts trouvés tard (contrôle final, client), rattachés à la pièce qui les a causés.

    Règles :
        A. un défaut tardif est saisi par le contrôle (C02) avec son poste d'origine ;
        B. la pièce = celle que le poste d'origine fabriquait ce jour-là, ou le dernier jour
           travaillé avant (le contrôle passe après la fabrication).
    Entrée : tables (shift_reports, defect_counts).
    Sortie : DataFrame [date, origin_workstation_id, part_ref, qty], une ligne par défaut.
    Exemple : 3 bavures vues au contrôle final le 12/03 sur des pièces de M04, qui faisait
              AX-1042 -> (2024-03-12, M04, AX-1042, 3).
    """
    reports = tables["shift_reports"].assign(day=lambda r: to_day(r["date"]))
    late = tables["defect_counts"]
    late = late[late["detection_stage"].isin(LATE_STAGES)]
    late = late.merge(reports[["report_id", "day"]], on="report_id")          # A. jour de saisie
    made = (reports[["day", "workstation_id", "part_ref"]]
            .drop_duplicates(["day", "workstation_id"])
            .rename(columns={"workstation_id": "origin_workstation_id"})
            .sort_values("day"))
    late = pd.merge_asof(late.sort_values("day"), made, on="day",               # B.
                         by="origin_workstation_id", direction="backward")
    late = late.dropna(subset=["part_ref"]).rename(columns={"day": "date"})
    return late[["date", "origin_workstation_id", "part_ref", "qty"]].reset_index(drop=True)


def often_rejected_by_month(tables: dict[str, pd.DataFrame], cfg: dict) -> pd.DataFrame:
    """Pièces « souvent rejetées » au contrôle final, réévaluées le 1er de chaque mois.

    Règles :
        A. fenêtre : les control.often_rejected_window_days jours AVANT le 1er du mois ;
        B. taux = défauts tardifs / pièces produites de cette référence (en ppm), pour
           comparer une pièce rare et une pièce fréquente ;
        C. les control.often_rejected_top pièces au plus fort taux (au moins 1 défaut) ;
           premier mois sans historique : aucune.
    Entrée : tables, cfg.
    Sortie : DataFrame [month (1er du mois), part_ref, late_ppm].
    Exemple : month 2024-04-01 -> les 3 pièces au plus fort taux du 2/01 au 31/03.
    """
    params = cfg["control"]
    reports = tables["shift_reports"].assign(day=lambda r: to_day(r["date"]))
    late = late_defects_by_part(tables)
    start = reports["day"].min().to_period("M").to_timestamp()
    months = pd.date_range(start, reports["day"].max(), freq="MS")
    window = pd.Timedelta(days=params["often_rejected_window_days"])
    rows = []
    for month in months:
        in_win = lambda d: (d < month) & (d >= month - window)                 # noqa: E731
        qty = late[in_win(late["date"])].groupby("part_ref")["qty"].sum()
        produced = reports[in_win(reports["day"])].groupby("part_ref")["qty_produced"].sum()
        ppm = (qty / produced.reindex(qty.index) * 1e6).dropna()               # B.
        for part, value in ppm[ppm > 0].nlargest(params["often_rejected_top"]).items():  # C.
            rows.append({"month": month, "part_ref": part, "late_ppm": float(value)})
    return pd.DataFrame(rows, columns=["month", "part_ref", "late_ppm"])


def _static_part_flags(parts: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Facteurs liés à la pièce seule : tolérance serrée, critique client, pièce chère."""
    params = cfg["control"]
    width = parts["d1_tol_high"] - parts["d1_tol_low"]
    return pd.DataFrame({
        "tight_tolerance": width <= params["tight_tolerance_mm"] + 1e-9,  # 1e-9 : arrondis
        "client_critical": parts["client_critical"].astype(bool),
        "expensive_part": parts["unit_cost_eur"] >= params["expensive_part_eur"],
    }).set_index(parts["part_ref"])


def red_list(tables: dict[str, pd.DataFrame], cfg: dict) -> pd.DataFrame:
    """Liste rouge des pièces, avec ses entrées et sorties (réévaluée chaque mois).

    Règle (section 4 du plan de travail) : une pièce est sur la liste rouge si elle cumule
    AU MOINS DEUX des trois critères « tolérance serrée », « critique client », « souvent
    rejetée au contrôle final » (often_rejected_by_month). Le 1er de chaque mois, le
    contrôleur ajoute ou retire des pièces ; une période sur la liste = une ligne.

    Entrée : tables (shift_reports, defect_counts, parts), cfg.
    Sortie : DataFrame [part_ref, added_on, removed_on (NaT = toujours sur la liste),
             reason, added_by] ; reason = critères remplis à l'entrée.
    Exemple : GO-2010 (±5 µm, critique client) : sur la liste dès janvier 2024.
    """
    flags = _static_part_flags(tables["parts"], cfg)
    rejected = often_rejected_by_month(tables, cfg)
    reports_days = to_day(tables["shift_reports"]["date"])
    months = pd.date_range(reports_days.min().to_period("M").to_timestamp(),
                           reports_days.max(), freq="MS")
    labels = {"tight_tolerance": "tolérance serrée", "client_critical": "critique client",
              "often_rejected": "souvent rejetée au contrôle final"}
    rows, open_rows = [], {}
    for month in months:
        bad = set(rejected.loc[rejected["month"] == month, "part_ref"])
        for part in flags.index:
            met = [k for k in ("tight_tolerance", "client_critical") if flags.loc[part, k]]
            if part in bad:
                met.append("often_rejected")
            on_list = len(met) >= 2
            if on_list and part not in open_rows:                  # entrée sur la liste
                open_rows[part] = len(rows)
                rows.append({"part_ref": part, "added_on": month, "removed_on": pd.NaT,
                             "reason": ", ".join(labels[k] for k in met),
                             "added_by": cfg["control"]["controller_id"]})
            elif not on_list and part in open_rows:                # sortie de la liste
                rows[open_rows.pop(part)]["removed_on"] = month
    return pd.DataFrame(rows, columns=["part_ref", "added_on", "removed_on", "reason",
                                       "added_by"])


def on_red_list(red: pd.DataFrame, part_refs: pd.Series, days: pd.Series) -> pd.Series:
    """True si la pièce était sur la liste rouge ce jour-là (added_on ≤ jour < removed_on).

    Entrée : liste rouge (red_list), pièces et jours (mêmes index).
    Sortie : Series booléenne, même index.
    """
    days = to_day(days)
    out = pd.Series(False, index=part_refs.index)
    for _, row in red.iterrows():
        end = row["removed_on"] if pd.notna(row["removed_on"]) else pd.Timestamp.max
        out |= (part_refs == row["part_ref"]) & (days >= to_day(pd.Series([row["added_on"]]))[0]) \
            & (days < end)
    return out


def _new_operator_flags(reports: pd.DataFrame, employees: pd.DataFrame, cfg: dict) -> pd.Series:
    """Rapport tenu par un nouvel opérateur, un intérimaire récent ou un remplaçant.

    Remplaçant = personne qui n'est pas sur son poste habituel, sur un poste qui a, dans
    cette équipe, un titulaire DÉJÀ EMBAUCHÉ (le titulaire est absent). En décolletage, un
    opérateur conduit deux tours : le second tour n'a pas de titulaire, ce n'est pas un
    remplacement ; avant l'embauche d'un titulaire, le poste n'en a pas non plus.
    """
    params = cfg["control"]
    emp = employees.set_index("employee_id")
    hire = to_day(emp["hire_date"])
    seniority = (reports["day"] - reports["employee_id"].map(hire)).dt.days
    contract = reports["employee_id"].map(emp["contract"])
    new = seniority < params["new_operator_days"]
    interim = (contract == "interim") & (seniority < params["interim_days"])
    # date d'embauche du premier titulaire de (équipe, poste)
    titulars = emp.dropna(subset=["default_workstation_id"]).assign(hire=hire)
    first_hire = titulars.groupby(["team", "default_workstation_id"])["hire"].min()
    titular_since = pd.Series(
        [first_hire.get((s, w), pd.NaT)
         for s, w in zip(reports["shift"], reports["workstation_id"])],
        index=reports.index, dtype="datetime64[ns]")
    own_post = reports["employee_id"].map(emp["default_workstation_id"])
    replacing = (own_post != reports["workstation_id"]) & (titular_since <= reports["day"])
    return new | interim | replacing


def risk_factors(tables: dict[str, pd.DataFrame], cfg: dict) -> pd.DataFrame:
    """Les 8 facteurs de risque de chaque poste suivi, chaque jour où il a travaillé.

    Étapes :
        A. postes suivis (control.workstation_types) et leurs rapports du jour ; pièce et lot
           = ceux de la première équipe du jour (celle que le contrôleur voit le matin) ;
        B. facteurs de la pièce : tolérance serrée, critique client, pièce chère, souvent
           rejetée (classement du mois), relance après révision de plan ;
        C. facteurs du jour : réglage / changement de série dans l'une des équipes ; réparation
           ou préventif terminés la veille ou le jour même ; nouvel opérateur, intérimaire
           récent ou remplaçant dans l'une des équipes ;
        D. facteurs des données : outil en fin de vie au début de la journée ; rebut du poste
           des 10 derniers jours nettement au-dessus des autres postes ;
        E. n_factors = nombre des 8 facteurs du plan ; on_red_list = pièce sur la liste rouge.

    Entrée : tables (shift_reports, operator_interventions, maintenance_events, defect_counts,
             parts, employees, workstations), cfg.
    Sortie : DataFrame, une ligne par (date, workstation_id) : part_ref, order_ref, les 10
             colonnes de ALL_FACTORS (bool), n_factors, on_red_list, linked_maintenance_id
             (dernière intervention prise en compte, sinon vide).
    Exemple : M07 le 2024-05-16 (casse de broche réparée la veille) -> after_repair True,
              linked_maintenance_id = numéro de cette réparation.
    """
    params = cfg["control"]
    ws = tables["workstations"].set_index("workstation_id")
    followed = ws.index[ws["ws_type"].isin(params["workstation_types"])]

    # A. rapports des postes suivis ; ordre des équipes : celui de la configuration
    reports = tables["shift_reports"]
    reports = reports[reports["workstation_id"].isin(followed)].copy()
    reports["day"] = to_day(reports["date"])
    order = {s: i for i, s in enumerate(cfg["shifts"]["active"])}
    reports = reports.assign(_o=reports["shift"].map(order)).sort_values(
        ["day", "workstation_id", "_o"])
    reports["new_operator"] = _new_operator_flags(reports, tables["employees"], cfg)
    setup_ids = set(tables["operator_interventions"].query("kind in @SETUP_KINDS")["report_id"])
    reports["after_setup"] = reports["report_id"].isin(setup_ids)
    keys = ["day", "workstation_id"]
    out = reports.groupby(keys, sort=True).agg(
        part_ref=("part_ref", "first"), order_ref=("order_ref", "first"),
        after_setup=("after_setup", "any"), new_operator=("new_operator", "any"),
    ).reset_index()

    # B. facteurs de la pièce
    parts = tables["parts"].set_index("part_ref")
    flags = _static_part_flags(tables["parts"], cfg)
    for col in flags.columns:
        out[col] = out["part_ref"].map(flags[col]).astype(bool)
    rejected = often_rejected_by_month(tables, cfg)
    rejected_keys = set(zip(rejected["month"], rejected["part_ref"]))
    month = out["day"].dt.to_period("M").dt.to_timestamp()
    out["often_rejected"] = [(m, p) in rejected_keys for m, p in zip(month, out["part_ref"])]
    revision = to_day(out["part_ref"].map(parts["drawing_rev_date"]))
    since = (out["day"] - revision).dt.days
    out["first_run"] = since.between(0, params["first_run_days"] - 1).fillna(False).astype(bool)

    # C. réparation ou préventif terminés la veille ou le jour même
    maint = tables["maintenance_events"]
    maint = maint[maint["kind"].isin(REPAIR_KINDS) & maint["end_at"].notna()]
    maint = maint.assign(day=to_day(maint["end_at"]))[["workstation_id", "day", "event_id"]]
    linked = pd.Series(pd.NA, index=out.index, dtype="Int64")
    for lag in range(params["after_repair_days"], -1, -1):      # le plus récent gagne
        hit = out[keys].assign(day=out["day"] - pd.Timedelta(days=lag)).merge(
            maint.sort_values("event_id").drop_duplicates(keys, keep="last"),
            on=keys, how="left")["event_id"]
        linked = linked.mask(hit.notna().to_numpy(), hit.astype("Int64").to_numpy())
    out["after_repair"] = linked.notna().to_numpy()
    out["linked_maintenance_id"] = linked.to_numpy()

    # D. facteurs trouvés dans les données (outil usé, rebut récent)
    out["worn_tool"] = _worn_tool(tables, cfg, reports, out)
    out["recent_scrap"] = _recent_scrap(tables, cfg, out)

    # E. synthèse : le contrôleur compte les 8 facteurs de son plan
    out["n_factors"] = out[FACTORS].sum(axis=1).astype(int)
    out["on_red_list"] = on_red_list(red_list(tables, cfg), out["part_ref"], out["day"])
    out = out.rename(columns={"day": "date"})
    return out[["date", "workstation_id", "part_ref", "order_ref", *ALL_FACTORS, "n_factors",
                "on_red_list", "linked_maintenance_id"]].reset_index(drop=True)


def factor_shares(risk: pd.DataFrame) -> pd.Series:
    """Part des postes-jours où chaque facteur est présent (0 à 1), dans l'ordre de FACTORS.

    Exemple : after_setup 0,32 -> un réglage ou changement de série un jour sur trois.
    """
    return risk[FACTORS].mean().astype(float)


def daily_counts(risk: pd.DataFrame, min_factors: int = 2) -> pd.Series:
    """Nombre de postes avec au moins `min_factors` facteurs, chaque jour.

    Sert à confronter la règle « deux facteurs ou plus -> dans les premières heures » au temps
    disponible (3 à 5 machines par matinée).
    """
    hit = risk["n_factors"] >= min_factors
    return hit.groupby(risk["date"]).sum().astype(int)


# --- Facteurs trouvés dans les données -------------------------------------------------


def _worn_tool(tables: dict[str, pd.DataFrame], cfg: dict, reports: pd.DataFrame,
               out: pd.DataFrame) -> pd.Series:
    """Outil en fin de vie au début de la journée.

    Règle : équipes depuis le dernier changement d'outil (première équipe du jour) ≥
    control.worn_tool_fraction × durée de vie moyenne de l'outil du type de poste
    (interventions.tool_life_shifts). Ex. machine : 0,8 × 6 = 4,8 -> à partir de 5 équipes.
    """
    life = cfg["interventions"]["tool_life_shifts"]
    ws_type = tables["workstations"].set_index("workstation_id")["ws_type"]
    since = shifts_since_tool_change(reports, tables["operator_interventions"],
                                     list(out["workstation_id"].unique()))
    first = reports.drop_duplicates(["day", "workstation_id"])        # 1re équipe du jour
    first = first.assign(since=first["report_id"].map(since))
    key = first.set_index(["day", "workstation_id"])["since"]
    value = pd.Series(key.reindex(pd.MultiIndex.from_frame(out[["day", "workstation_id"]]))
                      .to_numpy(), index=out.index)
    limit = out["workstation_id"].map(ws_type).map(life) * cfg["control"]["worn_tool_fraction"]
    return (value >= limit).fillna(False).astype(bool)


def post_day_scrap(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Rebut trouvé au poste et pièces produites, par (jour, poste).

    Sortie : DataFrame [date, workstation_id, found, qty_produced] ; found = défauts « au
    poste » ou « ébavurage » déclarés par l'opérateur du poste.
    """
    reports = tables["shift_reports"].assign(date=lambda r: to_day(r["date"]))
    own = tables["defect_counts"]
    own = own[own["detection_stage"].isin(["au_poste", "ebavurage"])]
    found = own.groupby("report_id")["qty"].sum()
    reports = reports.assign(found=reports["report_id"].map(found).fillna(0))
    return (reports.groupby(["date", "workstation_id"])[["found", "qty_produced"]].sum()
            .reset_index())


def _recent_scrap(tables: dict[str, pd.DataFrame], cfg: dict, out: pd.DataFrame) -> pd.Series:
    """Rebut du poste en hausse : les N jours précédents, nettement au-dessus des autres.

    Règle : taux de rebut du poste sur les control.recent_scrap_days jours AVANT ce jour
    (le matin, on ne connaît que le passé) ≥ control.recent_scrap_ratio × médiane des taux
    des postes suivis sur la même fenêtre.
    """
    params = cfg["control"]
    daily = post_day_scrap(tables)
    daily = daily[daily["workstation_id"].isin(out["workstation_id"].unique())]
    window = f"{params['recent_scrap_days']}D"
    rolled = []
    for ws, g in daily.groupby("workstation_id"):
        g = g.set_index("date").sort_index()
        r = g[["found", "qty_produced"]].rolling(window, closed="left").sum()
        rolled.append(r.assign(workstation_id=ws).reset_index())
    rolled = pd.concat(rolled, ignore_index=True)
    rolled["rate"] = rolled["found"] / rolled["qty_produced"].where(rolled["qty_produced"] > 0)
    rolled["median"] = rolled.groupby("date")["rate"].transform("median")
    rolled["flag"] = rolled["rate"] >= params["recent_scrap_ratio"] * rolled["median"]
    flag = rolled.set_index(["date", "workstation_id"])["flag"]
    keys = pd.MultiIndex.from_frame(out[["day", "workstation_id"]])
    return pd.Series(flag.reindex(keys).fillna(False).to_numpy(dtype=bool), index=out.index)


# --- S50 : poids des facteurs, machines du jour ----------------------------------------


def poisson_rate_ratios(x: pd.DataFrame, found: pd.Series, exposure: pd.Series,
                        iterations: int = 50) -> pd.DataFrame:
    """Régression de Poisson : de combien chaque facteur multiplie le taux de rebut.

    Pourquoi pas une simple comparaison « avec / sans » ? Les facteurs vont ensemble (une
    machine réparée a souvent été réglée) : comparer un facteur seul lui attribue l'effet des
    autres (chapitre 5, facteur commun). La régression estime l'effet de chaque facteur
    À AUTRES FACTEURS ÉGAUX.

    Modèle : défauts ~ Poisson(pièces × taux), log(taux) = b0 + b1·x1 + … + bk·xk.
    Rapport de taux (rate ratio) d'un facteur = exp(b) : 1,5 -> + 50 % de rebut quand il est
    présent. Estimation par moindres carrés repondérés (IRLS), la méthode classique ;
    intervalle à 95 % = exp(b ± 1,96 × erreur type).

    Entrée : x (colonnes 0/1, une par facteur), found (défauts), exposure (pièces > 0).
    Sortie : DataFrame indexé par facteur : coef, se, rate_ratio, ci_low, ci_high, p_value.
    Exemple : un facteur qui double le rebut -> rate_ratio ≈ 2, ci_low > 1, p_value petite.
    """
    # A. matrice : constante + facteurs (0/1) ; décalage log(pièces)
    X = np.column_stack([np.ones(len(x)), x.to_numpy(dtype=float)])
    y = found.to_numpy(dtype=float)
    offset = np.log(exposure.to_numpy(dtype=float))
    beta = np.zeros(X.shape[1])
    beta[0] = np.log(y.sum() / exposure.sum())                    # départ : taux moyen
    # B. IRLS : à chaque tour, une régression linéaire pondérée sur une réponse « travaillée »
    for _ in range(iterations):
        mu = np.exp(offset + X @ beta)                            # défauts attendus
        z = X @ beta + (y - mu) / mu                              # réponse travaillée
        w = mu                                                    # poids de Poisson
        xtw = X.T * w
        new = np.linalg.solve(xtw @ X, xtw @ z)
        if np.max(np.abs(new - beta)) < 1e-10:
            beta = new
            break
        beta = new
    # C. erreurs types : racine de la diagonale de (X' W X)^-1
    mu = np.exp(offset + X @ beta)
    cov = np.linalg.inv((X.T * mu) @ X)
    se = np.sqrt(np.diag(cov))
    coef, se = beta[1:], se[1:]
    z_stat = coef / se
    return pd.DataFrame({
        "coef": coef, "se": se, "rate_ratio": np.exp(coef),
        "ci_low": np.exp(coef - 1.96 * se), "ci_high": np.exp(coef + 1.96 * se),
        "p_value": 2 * stats.norm.sf(np.abs(z_stat)),
    }, index=list(x.columns))


def factor_effects(risk: pd.DataFrame, scrap: pd.DataFrame, until=None,
                   factors: list[str] = ALL_FACTORS) -> pd.DataFrame:
    """Effet de chaque facteur sur le rebut du poste ce jour-là, et le poids qui en découle.

    Règles :
        A. données : les postes-jours avant `until` (apprentissage), avec production > 0 ;
           les facteurs absents de cette période sont ignorés (effet inconnu) ;
        B. régression de Poisson (poisson_rate_ratios) ;
        C. poids = log(rapport de taux) si l'intervalle à 95 % est entièrement au-dessus de 1
           (le facteur augmente le rebut, preuve à l'appui), sinon 0 : on ne pèse pas un effet
           qui pourrait être du hasard ;
        D. facteurs de gravité (SEVERITY_FACTORS : pièce chère, critique client) : poids 0.
           Leur effet est affiché mais pas pesé : ils disent ce que coûte un défaut, pas s'il
           arrivera ; un lien avec le rebut viendrait des machines qui les fabriquent
           (facteur commun, chapitre 5).
    Entrée : risk (risk_factors), scrap (post_day_scrap), until (date de fin, exclue).
    Sortie : DataFrame indexé par facteur : rate_ratio, ci_low, ci_high, p_value, weight,
             share (part des postes-jours où il est présent), severity (facteur de gravité).
    Exemple : new_operator rate_ratio 2,6 [2,3 ; 3,0] -> poids log(2,6) = 0,96.
    """
    data = risk.merge(scrap, on=["date", "workstation_id"])
    if until is not None:
        data = data[data["date"] < pd.Timestamp(until)]
    data = data[data["qty_produced"] > 0]
    present = [f for f in factors if data[f].any()]                       # A.
    fit = poisson_rate_ratios(data[present].astype(int), data["found"],   # B.
                              data["qty_produced"])
    fit["weight"] = np.where(fit["ci_low"] > 1, fit["coef"], 0.0)          # C.
    fit.loc[fit.index.isin(SEVERITY_FACTORS), "weight"] = 0.0             # D.
    fit = fit.reindex(factors)
    fit["weight"] = fit["weight"].fillna(0.0)
    fit["share"] = data[factors].mean().astype(float)
    fit["severity"] = [f in SEVERITY_FACTORS for f in factors]
    return fit[["rate_ratio", "ci_low", "ci_high", "p_value", "weight", "share", "severity"]]


def risk_score(risk: pd.DataFrame, weights: pd.Series) -> pd.Series:
    """Score pondéré de chaque poste-jour : somme des poids des facteurs présents.

    exp(score) = rebut attendu par rapport à un poste sans facteur (× 1,8 si score 0,6).
    """
    w = weights.reindex(ALL_FACTORS).fillna(0.0)
    return (risk[ALL_FACTORS].astype(float) @ w.to_numpy()).rename("score")


def risk_of_the_day(day_risk: pd.DataFrame, weights: pd.Series, n: int = 5) -> pd.DataFrame:
    """Les `n` machines à contrôler en premier ce jour-là, par score pondéré décroissant.

    Ex-aequo : d'abord le plus de facteurs du plan, puis l'ordre des postes (résultat stable,
    même liste pour la même journée).
    Entrée : lignes de risk_factors pour UN jour ; poids (factor_effects()["weight"]).
    Sortie : ces lignes + colonne score, les n premières.
    """
    out = day_risk.assign(score=risk_score(day_risk, weights))
    out = out.sort_values(["score", "n_factors", "workstation_id"],
                          ascending=[False, False, True], kind="stable")
    return out.head(n)


def compare_rules(risk: pd.DataFrame, scrap: pd.DataFrame, weights: pd.Series, since,
                  n: int = 5, seed: int = 42) -> pd.DataFrame:
    """Quelle règle envoie le contrôleur là où le rebut se produit ? (évaluation sur `since`…)

    Trois règles, chaque jour, n machines :
        - « nombre de facteurs » : la règle du plan (les plus de facteurs, ex-aequo au hasard) ;
        - « score pondéré » : risk_of_the_day avec les poids appris AVANT `since` ;
        - « au hasard » : n machines tirées au sort (le point de comparaison).
    Mesures : rebut moyen des machines choisies (ppm) et part du rebut de la journée qui a
    lieu sur ces machines (« capturé »).
    Entrée : risk, scrap (post_day_scrap), poids, date de début de l'évaluation, n, graine.
    Sortie : DataFrame indexé par règle : ppm, captured (0–1), days.
    """
    rng = np.random.default_rng(seed)
    data = risk.merge(scrap, on=["date", "workstation_id"])
    data = data[data["date"] >= pd.Timestamp(since)]
    data = data.assign(score=risk_score(data, weights))
    totals = {"nombre de facteurs": [0.0, 0.0], "score pondéré": [0.0, 0.0],
              "au hasard": [0.0, 0.0]}
    day_found_total = 0.0
    days = 0
    for _, day in data.groupby("date"):
        days += 1
        day_found_total += day["found"].sum()
        key = rng.random(len(day))
        by_count = day.iloc[np.lexsort((key, -day["n_factors"].to_numpy()))[:n]]
        by_score = risk_of_the_day(day, weights, n)
        at_random = day.iloc[rng.permutation(len(day))[:n]]
        for name, chosen in (("nombre de facteurs", by_count), ("score pondéré", by_score),
                             ("au hasard", at_random)):
            totals[name][0] += chosen["found"].sum()
            totals[name][1] += chosen["qty_produced"].sum()
    rows = {name: {"ppm": 1e6 * f / q if q else np.nan,
                   "captured": f / day_found_total if day_found_total else np.nan,
                   "days": days}
            for name, (f, q) in totals.items()}
    return pd.DataFrame(rows).T


# --- S51 : indicateurs du plan de travail -----------------------------------------------
# Indicateur                                    Objectif                       Fréquence
# 1. Rebuts en € et PPM                         − 20 % / base, glissant 3 mois  mois
# 2. Lots rejetés au contrôle final             moins de lots > 10 % NC        mois
# 3. NOK détectés à la machine, pièces arrêtées visibilité                     semaine
# 4. Contrôles après réglage/réparation avec NOK visibilité, base des règles   semaine
# 5. Audits de poste : réalisés, % avec écarts  5 par semaine                  semaine
# 6. Suivi des actions                          > 80 % dans les délais         mois


def _production_posts(tables: dict[str, pd.DataFrame]) -> set:
    """Postes qui fabriquent (tous sauf le contrôle)."""
    ws = tables["workstations"]
    return set(ws.loc[ws["ws_type"] != "controle", "workstation_id"])


def scrap_kpi_monthly(tables: dict[str, pd.DataFrame], cfg: dict) -> pd.DataFrame:
    """Indicateur 1 : rebuts en euros et en PPM, par mois, contre la base.

    Règles :
        A. euros : coût de tous les défauts (costs.defect_costs : prix × facteur de l'étape
           de détection), au mois du rapport où ils sont déclarés ;
        B. PPM : défauts / pièces produites par les postes de fabrication × 1 000 000 ;
        C. moyenne glissante sur 3 mois (le plan : « moyenne glissante sur 3 mois ») ;
        D. base = moyenne des control.kpi.base_months premiers mois ; écart en % ;
           objectif atteint si l'écart ≤ control.kpi.scrap_target_pct (− 20 %).
    Entrée : tables, cfg. Sortie : DataFrame indexé par mois (1er du mois) : eur, ppm,
             eur_3m, ppm_3m, eur_vs_base_pct, ppm_vs_base_pct, target_met.
    Exemple : base 9 000 €/mois, glissant 7 000 € -> − 22 % -> objectif atteint.
    """
    kpi = cfg["control"]["kpi"]
    reports = tables["shift_reports"]
    costs = defect_costs(tables["defect_counts"], reports, tables["parts"],
                         cfg["costs"]["detection_stage_factor"])
    month = lambda d: to_day(d).dt.to_period("M").dt.to_timestamp()     # noqa: E731
    eur = costs.groupby(month(costs["date"]))["cost_eur"].sum()              # A.
    qty_defects = costs.groupby(month(costs["date"]))["qty"].sum()
    made = reports[reports["workstation_id"].isin(_production_posts(tables))]
    produced = made.groupby(month(made["date"]))["qty_produced"].sum()
    out = pd.DataFrame({"eur": eur, "ppm": qty_defects / produced * 1e6})   # B.
    out["eur_3m"] = out["eur"].rolling(3).mean()                              # C.
    out["ppm_3m"] = out["ppm"].rolling(3).mean()
    base = out.iloc[:kpi["base_months"]][["eur", "ppm"]].mean()               # D.
    out["eur_vs_base_pct"] = (out["eur_3m"] / base["eur"] - 1) * 100
    out["ppm_vs_base_pct"] = (out["ppm_3m"] / base["ppm"] - 1) * 100
    out["target_met"] = ((out["eur_vs_base_pct"] <= kpi["scrap_target_pct"])
                         & (out["ppm_vs_base_pct"] <= kpi["scrap_target_pct"]))
    out.index.name = "month"
    return out


def lot_quality(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Qualité de chaque lot (ordre de fabrication) : pièces, défauts, taux de non-conformes.

    Règles :
        A. pièces du lot = somme des qty_produced de ses rapports ;
        B. défauts du lot = défauts trouvés au poste dans ses rapports + défauts tardifs
           (contrôle final, client) rattachés au lot que le poste d'origine fabriquait ce
           jour-là ou le dernier jour travaillé avant ;
        C. taux = défauts / pièces ; mois du lot = mois de son dernier rapport (lot terminé).
    Entrée : tables. Sortie : DataFrame indexé par order_ref : workstation_id, part_ref,
             start, end, month, qty, defects, nc_rate.
    """
    reports = tables["shift_reports"].dropna(subset=["order_ref"])
    reports = reports.assign(day=to_day(reports["date"]))
    lots = reports.groupby("order_ref").agg(                                  # A.
        workstation_id=("workstation_id", "first"), part_ref=("part_ref", "first"),
        start=("day", "min"), end=("day", "max"), qty=("qty_produced", "sum"))
    defects = tables["defect_counts"]
    own = defects[defects["detection_stage"].isin(["au_poste", "ebavurage"])]
    own = own.merge(reports[["report_id", "order_ref"]], on="report_id")
    late = late_defects_by_part(tables)                                       # B.
    made = (reports[["day", "workstation_id", "order_ref"]]
            .drop_duplicates(["day", "workstation_id"])
            .rename(columns={"workstation_id": "origin_workstation_id", "day": "date"})
            .sort_values("date"))
    late = pd.merge_asof(late.sort_values("date"), made, on="date",
                         by="origin_workstation_id", direction="backward")
    found = pd.concat([own[["order_ref", "qty"]], late[["order_ref", "qty"]]])
    lots["defects"] = found.groupby("order_ref")["qty"].sum().reindex(lots.index).fillna(0)
    lots["nc_rate"] = lots["defects"] / lots["qty"].where(lots["qty"] > 0)    # C.
    lots["month"] = lots["end"].dt.to_period("M").dt.to_timestamp()
    return lots


def rejected_lots_monthly(lots: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Indicateur 2 : lots terminés dans le mois, et ceux au-dessus du seuil de non-conformes.

    Entrée : lot_quality(), seuil (control.kpi.rejected_lot_threshold, 0,10).
    Sortie : DataFrame indexé par mois : lots, rejected, worst_rate (taux du pire lot).
    """
    g = lots.groupby("month")
    return pd.DataFrame({
        "lots": g.size(),
        "rejected": g["nc_rate"].apply(lambda r: int((r > threshold).sum())),
        "worst_rate": g["nc_rate"].max(),
    })


def checks_weekly(checks: pd.DataFrame) -> pd.DataFrame:
    """Indicateurs 3 et 5, par semaine (lundi) : contrôles, NOK, pièces arrêtées, audits.

    Règles :
        - NOK : contrôle avec au moins une pièce non conforme ; pièces arrêtées = isolées ;
        - audit avec écart : enregistrements non conformes, gamme ou instrument pas « ok » ;
          dont « remesure ≠ enregistrement » et « fréquence non respectée ».
    Entrée : control_checks. Sortie : DataFrame indexé par semaine (lundi) : checks,
             nok_checks, nok_pieces, quarantined, audits, audits_gap, audits_remeasure_gap,
             audits_frequency_gap.
    """
    c = checks.assign(week=to_day(checks["checked_at"]).dt.to_period("W").dt.start_time)
    audit = c["check_type"] == "audit_poste"
    gap = audit & ((c["operator_records"] != "conformes")
                   | (c["control_plan_status"] != "ok") | (c["instrument_status"] != "ok"))
    c = c.assign(nok=c["nonconforming_qty"] > 0, audit=audit, gap=gap,
                 remeasure=c["operator_records"] == "ecart_remesure",
                 frequency=c["operator_records"] == "frequence_non_respectee")
    g = c.groupby("week")
    return pd.DataFrame({
        "checks": g.size(), "nok_checks": g["nok"].sum(),
        "nok_pieces": g["nonconforming_qty"].sum(), "quarantined": g["quarantined_qty"].sum(),
        "audits": g["audit"].sum(), "audits_gap": g["gap"].sum(),
        "audits_remeasure_gap": g["remeasure"].sum(),
        "audits_frequency_gap": g["frequency"].sum(),
    }).astype(int)


def after_intervention_nok(checks: pd.DataFrame, check_type: str = "premiere_piece",
                           level: float = 0.95) -> pd.DataFrame:
    """Indicateur 4 : part des contrôles NOK après réglage, après réparation, et ordinaires.

    Le plan : « au bout de 4–6 semaines, un simple comptage fera apparaître les tendances
    (combien de contrôles après réparation ont donné un NOK par rapport aux contrôles
    ordinaires) ». Ici, avec la fourchette de Wilson (chapitre 6) pour juger l'écart.

    Entrée : control_checks, type de contrôle (première pièce par défaut), niveau.
    Sortie : DataFrame indexé par situation (après réparation, après réglage, ordinaire) :
             checks, nok, rate, low, high.
    """
    c = checks[checks["check_type"] == check_type]
    nok = c["nonconforming_qty"] > 0
    groups = {"après réparation": c["after_repair"],
              "après réglage (sans réparation)": c["after_setup"] & ~c["after_repair"],
              "ordinaire": ~c["after_setup"] & ~c["after_repair"]}
    rows = {}
    for name, mask in groups.items():
        ci = proportion_ci(int(nok[mask].sum()), int(mask.sum()), level)
        rows[name] = {"checks": int(mask.sum()), "nok": int(nok[mask].sum()),
                      "rate": ci["p"], "low": ci["low"], "high": ci["high"]}
    return pd.DataFrame(rows).T


def actions_on_time(actions: pd.DataFrame, as_of) -> pd.DataFrame:
    """Indicateur 6 : part des actions réalisées dans les délais, par mois d'échéance.

    Règles : seules les actions dont l'échéance est passée à la date `as_of` comptent (une
    action pas encore due n'est ni en retard ni à l'heure) ; « dans les délais » = réalisée
    au plus tard le jour de l'échéance.
    Entrée : corrective_actions, date du calcul (fin de la période).
    Sortie : DataFrame indexé par mois d'échéance : due, on_time, share.
    """
    due = to_day(actions["due_date"])
    done = to_day(actions["done_at"])
    a = actions.assign(due=due, on_time=done.notna() & (done <= due))
    a = a[a["due"] < pd.Timestamp(as_of)]
    month = a["due"].dt.to_period("M").dt.to_timestamp()
    g = a.groupby(month)
    out = pd.DataFrame({"due": g.size(), "on_time": g["on_time"].sum().astype(int)})
    out["share"] = out["on_time"] / out["due"]
    out.index.name = "month"
    return out

