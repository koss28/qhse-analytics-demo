"""Contrôleur qualité production : où aller en premier ce matin ?

Le contrôleur qualité production ne reste pas au contrôle final : chaque matin, il repère les
machines où les facteurs de risque se cumulent et les contrôle dans les premières heures
(première pièce, recontrôle, audit des enregistrements de l'opérateur). Ce module calcule ce
qu'il regarde, à partir des tables de l'usine :

    risk_factors(tables, cfg)     les 8 facteurs de risque de chaque poste, chaque jour ;
    often_rejected_by_month(…)    les pièces « souvent rejetées » au contrôle final, mois par mois ;
    red_list(tables, cfg)         la liste rouge des pièces (avec son historique).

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

Les tables peuvent venir du générateur (dates = datetime.date) ou de data/app (datetime64) :
les dates sont ramenées à des jours sans heure (Timestamp à minuit, heure de Paris).
Tous les seuils sont dans config/plant.yaml, bloc « control ».
"""

import pandas as pd

TIMEZONE = "Europe/Paris"

FACTORS = [
    "tight_tolerance", "client_critical", "often_rejected", "after_setup",
    "after_repair", "new_operator", "first_run", "expensive_part",
]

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
        D. n_factors = nombre de facteurs présents ; on_red_list = pièce sur la liste rouge.

    Entrée : tables (shift_reports, operator_interventions, maintenance_events, defect_counts,
             parts, employees, workstations), cfg.
    Sortie : DataFrame, une ligne par (date, workstation_id) : part_ref, order_ref, les 8
             colonnes de FACTORS (bool), n_factors, on_red_list, linked_maintenance_id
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

    # D. synthèse
    out["n_factors"] = out[FACTORS].sum(axis=1).astype(int)
    out["on_red_list"] = on_red_list(red_list(tables, cfg), out["part_ref"], out["day"])
    out = out.rename(columns={"day": "date"})
    return out[["date", "workstation_id", "part_ref", "order_ref", *FACTORS, "n_factors",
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
