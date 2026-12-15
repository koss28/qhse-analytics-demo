"""Journal du contrôleur qualité production : control_checks et tables liées.

Une journée du contrôleur (E042, équipe journée), telle que son plan de travail la décrit :
    A. 08:00 : évaluation du risque de chaque machine suivie (qhse.control.risk_factors) ;
       il retient les control.daily_machines postes qui cumulent le PLUS de facteurs
       (ex-aequo départagés au hasard) ;
    B. 08:20–11:30 : sur chacun, contrôle de la première pièce, puis recontrôle 1 à 2 h plus
       tard (la dérive vient souvent après la mise en température et l'usure de l'outil) ;
    C. après-midi : un audit de poste (remesure de 2–3 pièces déjà notées OK par l'opérateur),
       un contrôle par sondage sur un poste hors liste ; parfois, un lot de pièce critique
       contrôlé avant un traitement irréversible (sous-traitance) ;
    D. un NOK : pièces isolées « en attente de décision » (hold_decisions), et une action
       corrective (corrective_actions), comme un écart d'audit.

D'où vient un NOK : chaque pièce contrôlée est NOK avec la probabilité
    taux de rebut du poste ce jour-là (defect_counts) × control.nok_factor,
× scenarios.after_intervention_nok.factor pour la première pièce après un réglage ou une
réparation (scénario 13). Ce NOK de première pièce est corrigé par le régleur avant la série :
il n'apparaît que dans ce journal, pas dans le rebut des opérateurs. Ainsi, les tables déjà
publiées ne changent pas.

Paramètres : blocs `control` et `scenarios.after_intervention_nok` de config/plant.yaml.
Sortie : 5 tables, colonnes dans l'ordre de docs/data_model.md.
"""

import numpy as np
import pandas as pd

from qhse.control import red_list, risk_factors, to_day

TIMEZONE = "Europe/Paris"

CHECK_COLUMNS = [
    "check_id", "checked_at", "shift", "controller_id", "check_type", "workstation_id",
    "operator_id", "part_ref", "order_ref", "after_setup", "after_repair", "new_operator",
    "red_list", "pieces_checked", "measures_count", "nonconforming_qty", "quarantined_qty",
    "control_plan_status", "instrument_status", "operator_records", "finding",
    "linked_maintenance_id",
]
REMEASURE_COLUMNS = ["check_id", "characteristic", "operator_value", "controller_value"]
HOLD_COLUMNS = ["check_id", "qty", "decision", "decided_at", "decided_by"]
ACTION_COLUMNS = [
    "action_id", "source_type", "source_id", "description", "owner_id", "due_date",
    "status", "done_at",
]


def _minutes(hhmm: str) -> int:
    """'08:20' -> 500 (minutes depuis minuit)."""
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _at(day: pd.Timestamp, minutes: float) -> pd.Timestamp:
    """Date-heure de Paris : `day` (minuit) + `minutes` (arrondi à la minute)."""
    return (day + pd.Timedelta(minutes=round(minutes))).tz_localize(TIMEZONE)


def daily_scrap_rate(tables: dict[str, pd.DataFrame]) -> pd.Series:
    """Taux de rebut trouvé au poste, par (jour, poste) : défauts / pièces produites.

    Entrée : tables (shift_reports, defect_counts).
    Sortie : Series indexée par (date, workstation_id), valeurs entre 0 et 1.
    Exemple : M12 un jour ordinaire ≈ 0,012 ; M07 juste avant une casse : bien plus.
    """
    reports = tables["shift_reports"].assign(date=lambda r: to_day(r["date"]))
    own = tables["defect_counts"]
    own = own[own["detection_stage"].isin(["au_poste", "ebavurage"])]
    found = own.groupby("report_id")["qty"].sum()
    reports = reports.assign(found=reports["report_id"].map(found).fillna(0))
    day = reports.groupby(["date", "workstation_id"])[["found", "qty_produced"]].sum()
    return (day["found"] / day["qty_produced"].where(day["qty_produced"] > 0)).fillna(0.0)


def choose_machines(day_risk: pd.DataFrame, n: int, rng: np.random.Generator) -> pd.DataFrame:
    """Les `n` postes du jour qui cumulent le plus de facteurs (règle du contrôleur).

    Règles : tri par nombre de facteurs décroissant ; ex-aequo départagés au hasard
    (le contrôleur n'a pas d'autre critère) ; moins de n postes ce jour-là -> tous.
    Entrée : lignes de risk_factors pour UN jour ; n ; générateur.
    Sortie : les lignes retenues, dans l'ordre de passage (la plus risquée d'abord).
    """
    key = rng.random(len(day_risk))
    order = np.lexsort((key, -day_risk["n_factors"].to_numpy()))
    return day_risk.iloc[order[:n]]


def _operator_report(rows: list[dict] | None, when_min: float,
                     afternoon_start: int) -> dict | None:
    """Rapport « Fin de poste » de l'opérateur présent sur le poste à l'heure du contrôle.

    Entrée : rapports de CE poste CE jour (liste de dicts), heure en minutes.
    Règle : avant le début de l'équipe d'après-midi, l'équipe du matin ; après, l'après-midi ;
    s'il n'y a que l'autre équipe ce jour-là, celle-ci. Aucun rapport : None.
    """
    if not rows:
        return None
    wanted = "apres_midi" if when_min >= afternoon_start else "matin"
    match = [r for r in rows if r["shift"] == wanted]
    return (match or rows)[0]


def build_control_journal(
    cfg: dict,
    tables: dict[str, pd.DataFrame],
    rng: np.random.Generator,
    after_intervention_factor: float = 1.0,
) -> dict[str, pd.DataFrame]:
    """Génère le journal du contrôleur sur toute la période, et les tables liées.

    Entrée :
        cfg : configuration ; tables : toutes les tables déjà générées (generate_all) ;
        rng : générateur dédié (flux séparé : les autres tables ne changent pas) ;
        after_intervention_factor : scénario 13 (1.0 = pas d'effet).
    Sortie :
        {"red_list", "control_checks", "audit_remeasures", "hold_decisions",
         "corrective_actions"} : DataFrames aux colonnes de docs/data_model.md.
    Exemple : ~ 12 contrôles par jour de présence, ~ 6 000 lignes sur 2 ans.
    """
    params = cfg["control"]
    hours = params["hours"]
    controller = params["controller_id"]
    ws_info = tables["workstations"].set_index("workstation_id")
    rate = ws_info["ws_type"].map(cfg["production"]["rate_per_hour"])
    zone_owner = tables["zones"].set_index("zone_id")["responsible_id"]
    measured_posts = set(cfg["quality"]["capability"])    # postes avec autocontrôle Ø1/Ø2
    tech_of = tables["maintenance_events"].set_index("event_id")["technician_id"]
    afternoon_start = _minutes(cfg["shifts"]["hours"]["apres_midi"]["start"])

    risk = risk_factors(tables, cfg)
    red = red_list(tables, cfg)
    scrap = daily_scrap_rate(tables)
    reports = tables["shift_reports"].assign(day=lambda r: to_day(r["date"]))
    reports_by_post: dict[tuple, list[dict]] = {}          # (jour, poste) -> rapports
    for rec in reports.to_dict("records"):                   # une conversion, pas 11 000
        reports_by_post.setdefault((rec["day"], rec["workstation_id"]), []).append(rec)
    scrap = scrap.to_dict()
    m = tables["measurements"]
    own_measures = m.merge(reports[["report_id", "workstation_id"]], on="report_id")
    own_measures = own_measures[own_measures["origin_workstation_id"]
                                == own_measures["workstation_id"]]
    measures_by_report = dict(tuple(own_measures.groupby("report_id")))
    parts = tables["parts"].set_index("part_ref")

    checks, remeasures = [], []
    start, lunch = _minutes(hours["start"]), _minutes(hours["lunch"])
    lunch_end = lunch + hours["lunch_min"]

    def add_check(row: pd.Series, check_type: str, when: float, day: pd.Timestamp) -> None:
        """Un contrôle : opérateur, pièces, NOK, isolement, gamme, instrument, audit."""
        rep = _operator_report(reports_by_post.get((day, row["workstation_id"])), when,
                               afternoon_start)
        if rep is None:
            return
        low, high = params["pieces_checked"][check_type]
        pieces = int(rng.integers(low, high + 1))
        p = scrap.get((day, row["workstation_id"]), 0.0) * params["nok_factor"]
        if check_type == "premiere_piece" and (row["after_setup"] or row["after_repair"]):
            p *= after_intervention_factor                                   # scénario 13
        nonconforming = int(rng.binomial(pieces, min(p, 0.5)))
        quarantined = 0
        if nonconforming:
            span = params["hold_hours"]["premiere_piece" if check_type == "premiere_piece"
                                        else "other"]
            made = rate[row["workstation_id"]] * rng.uniform(*span)
            quarantined = max(nonconforming, int(round(made)))
        # Audit de poste seulement : gamme de contrôle, instrument, enregistrements
        # (pas d'autocontrôle des cotes sur le poste = caractéristique absente de la gamme)
        plan = instrument = records = None
        gap = 0.0
        check_id = len(checks) + 1
        if check_type == "audit_poste":
            if row["workstation_id"] not in measured_posts:
                plan = "caracteristique_absente"
            else:
                plan = ("frequence_insuffisante"
                        if rng.random() < params["control_plan_gap_prob"] else "ok")
            kinds, weights = zip(*params["instrument_weights"].items())
            instrument = str(rng.choice(kinds, p=np.array(weights) / sum(weights)))
            records, gap = _audit(rep, check_id)
        finding = _finding(nonconforming, pieces, records, gap, plan, instrument)
        checks.append({
            "check_id": check_id, "checked_at": _at(day, when), "shift": "journee",
            "controller_id": controller, "check_type": check_type,
            "workstation_id": row["workstation_id"], "operator_id": rep["employee_id"],
            "part_ref": rep["part_ref"], "order_ref": rep["order_ref"],
            "after_setup": bool(row["after_setup"]), "after_repair": bool(row["after_repair"]),
            "new_operator": bool(row["new_operator"]), "red_list": bool(row["on_red_list"]),
            "pieces_checked": pieces,
            "measures_count": pieces * params["characteristics_per_piece"],
            "nonconforming_qty": nonconforming, "quarantined_qty": quarantined,
            "control_plan_status": plan, "instrument_status": instrument,
            "operator_records": records, "finding": finding,
            "linked_maintenance_id": row["linked_maintenance_id"],
        })

    def _audit(rep: dict, check_id: int) -> tuple[str, float]:
        """Remesure de pièces déjà notées OK par l'opérateur ; verdict et plus grand écart."""
        measures = measures_by_report.get(rep["report_id"])
        if measures is None or measures.empty:
            return "non_renseignes", 0.0
        k = int(rng.integers(params["remeasure_pieces"][0], params["remeasure_pieces"][1] + 1))
        picked = measures.iloc[rng.choice(len(measures), size=min(k, len(measures)),
                                          replace=False)]
        gaps = []
        for _, mrow in picked.iterrows():
            char = "d1" if rng.random() < 0.5 else "d2"
            true = float(mrow[char])
            operator = true
            if rng.random() < params["operator_error_prob"]:              # valeur mal recopiée
                operator += rng.choice([-1, 1]) * rng.uniform(*params["operator_error_mm"])
            controller_value = true + rng.normal(0, params["controller_sigma_mm"])
            remeasures.append({"check_id": check_id, "characteristic": char,
                               "operator_value": round(operator, 4),
                               "controller_value": round(controller_value, 4)})
            gaps.append(abs(round(operator, 4) - round(controller_value, 4)))
        gap = max(gaps)
        if gap > params["remeasure_gap_mm"]:
            return "ecart_remesure", gap
        if rng.random() < params["frequency_skip_prob"]:
            return "frequence_non_respectee", gap
        return "conformes", gap

    # --- Les journées --------------------------------------------------------------------
    for day, day_risk in risk.groupby("date"):
        if rng.random() < params["absence_rate"]:                          # contrôleur absent
            continue
        day_risk = day_risk.reset_index(drop=True)
        chosen = choose_machines(day_risk, params["daily_machines"], rng)      # A.
        for rank, (_, row) in enumerate(chosen.iterrows()):                    # B.
            first = start + 20 + 25 * rank + rng.uniform(0, 10)
            add_check(row, "premiere_piece", first, day)
            again = first + rng.uniform(60, 120)
            if lunch <= again < lunch_end:
                again += hours["lunch_min"]
            add_check(row, "recontrole", again, day)
        for _ in range(params["audits_per_day"]):                              # C.
            row = day_risk.iloc[int(rng.integers(len(day_risk)))]
            add_check(row, "audit_poste", lunch_end + 15 + rng.uniform(0, 90), day)
        others = day_risk[~day_risk["workstation_id"].isin(chosen["workstation_id"])]
        for _ in range(params["sondages_per_day"]):
            if len(others):
                row = others.iloc[int(rng.integers(len(others)))]
                add_check(row, "sondage", lunch_end + 75 + rng.uniform(0, 45), day)
        critical = day_risk[day_risk["part_ref"].map(parts["client_critical"]).astype(bool)]
        if len(critical) and rng.random() < params["irreversible_prob"]:
            row = critical.iloc[int(rng.integers(len(critical)))]
            add_check(row, "avant_operation_irreversible",
                      _minutes(hours["end"]) - 75 + rng.uniform(0, 20), day)

    # Numéros dans l'ordre chronologique (les recontrôles se glissent entre les premières pièces)
    control_checks = pd.DataFrame(checks, columns=CHECK_COLUMNS)
    control_checks = control_checks.sort_values(["checked_at", "check_id"], kind="stable")
    renumber = dict(zip(control_checks["check_id"], range(1, len(control_checks) + 1)))
    control_checks["check_id"] = control_checks["check_id"].map(renumber)
    control_checks = control_checks.reset_index(drop=True)
    audit = pd.DataFrame(remeasures, columns=REMEASURE_COLUMNS)
    audit["check_id"] = audit["check_id"].map(renumber)
    audit = audit.sort_values("check_id", kind="stable").reset_index(drop=True)
    control_checks["linked_maintenance_id"] = control_checks["linked_maintenance_id"].astype(
        "Int64")
    holds = _hold_decisions(control_checks, params, controller, rng)            # D.
    actions = _corrective_actions(control_checks, cfg, zone_owner, ws_info, tech_of, rng)
    for df, cols in ((red, ["added_on", "removed_on"]), (actions, ["due_date", "done_at"])):
        for col in cols:  # même forme que shift_reports.date : datetime.date, vide = None
            df[col] = pd.Series([d.date() if pd.notna(d) else None for d in df[col]],
                                index=df.index, dtype=object)
    return {
        "red_list": red,
        "control_checks": control_checks,
        "audit_remeasures": audit,
        "hold_decisions": holds,
        "corrective_actions": actions,
    }


def _finding(nonconforming: int, pieces: int, records: str | None, gap: float,
             plan: str | None, instrument: str | None) -> str:
    """Constat en une phrase (vide si rien à signaler)."""
    notes = []
    if nonconforming:
        notes.append(f"{nonconforming} pièce(s) NOK sur {pieces}, lot isolé")
    if records == "ecart_remesure":
        notes.append(f"remesure ≠ enregistrement de l'opérateur ({gap * 1000:.1f} µm)")
    elif records == "frequence_non_respectee":
        notes.append("autocontrôle pas fait à la fréquence prévue")
    elif records == "non_renseignes":
        notes.append("aucun enregistrement de l'opérateur")
    if plan == "caracteristique_absente":
        notes.append("cote absente de la gamme de contrôle")
    elif plan == "frequence_insuffisante":
        notes.append("fréquence de la gamme insuffisante")
    if instrument not in (None, "ok"):
        notes.append(f"instrument : {instrument.replace('_', ' ')}")
    return " ; ".join(notes).capitalize()


def _hold_decisions(checks: pd.DataFrame, params: dict, controller: str,
                    rng: np.random.Generator) -> pd.DataFrame:
    """Décision sur les pièces isolées : le jour même au créneau 14:45–15:15, sinon le lendemain.

    Dérogation : décidée par le responsable qualité (control.derogation_by).
    """
    held = checks[checks["quarantined_qty"] > 0]
    kinds, weights = zip(*params["hold_decision_weights"].items())
    rows = []
    for _, c in held.iterrows():
        decision = str(rng.choice(kinds, p=np.array(weights) / sum(weights)))
        day = c["checked_at"].tz_localize(None).normalize()
        slot = _minutes("14:45") + rng.uniform(0, 30)
        if c["checked_at"].hour * 60 + c["checked_at"].minute >= _minutes("14:45"):
            day += pd.Timedelta(days=1)
        rows.append({"check_id": c["check_id"], "qty": int(c["quarantined_qty"]),
                     "decision": decision, "decided_at": _at(day, slot),
                     "decided_by": params["derogation_by"] if decision == "derogation"
                     else controller})
    return pd.DataFrame(rows, columns=HOLD_COLUMNS)


def _corrective_actions(checks: pd.DataFrame, cfg: dict, zone_owner: pd.Series,
                        ws_info: pd.DataFrame, tech_of: pd.Series,
                        rng: np.random.Generator) -> pd.DataFrame:
    """Une action par contrôle à suivre (NOK, écart d'audit, gamme, instrument).

    Règles :
        - responsable : le technicien de la réparation si NOK après réparation, sinon le
          responsable de la zone du poste ;
        - échéance : control.action_due_days après le contrôle ; réalisation après un délai
          log-normal (control.action_delay_days) ; vérifiée control.action_verify_days plus tard ;
        - statut à la fin de la période : verifie, fait, ou en_cours / a_faire si pas encore
          réalisée (done_at vide).
    """
    params = cfg["control"]
    end = pd.Timestamp(cfg["period"]["start"]) + pd.DateOffset(years=cfg["period"]["years"])
    to_follow = checks[(checks["nonconforming_qty"] > 0)
                       | checks["operator_records"].isin(["ecart_remesure",
                                                          "frequence_non_respectee"])
                       | checks["control_plan_status"].isin(["caracteristique_absente",
                                                             "frequence_insuffisante"])
                       | checks["instrument_status"].isin(["absent", "inadapte", "defectueux"])]
    rows = []
    for _, c in to_follow.iterrows():
        day = c["checked_at"].tz_localize(None).normalize()
        if c["nonconforming_qty"] > 0 and c["after_repair"] and pd.notna(
                c["linked_maintenance_id"]):
            owner = tech_of[int(c["linked_maintenance_id"])]
            what = "Revoir le réglage après réparation et la première pièce"
        elif c["nonconforming_qty"] > 0:
            owner = zone_owner[ws_info.loc[c["workstation_id"], "zone_id"]]
            what = "Analyser la cause du NOK et corriger le réglage"
        elif c["control_plan_status"] in ("caracteristique_absente", "frequence_insuffisante"):
            owner = zone_owner[ws_info.loc[c["workstation_id"], "zone_id"]]
            what = "Mettre à jour la gamme de contrôle du poste"
        elif c["instrument_status"] in ("absent", "inadapte", "defectueux"):
            owner = zone_owner[ws_info.loc[c["workstation_id"], "zone_id"]]
            what = "Fournir ou réparer l'instrument de mesure du poste"
        else:
            owner = zone_owner[ws_info.loc[c["workstation_id"], "zone_id"]]
            what = "Reformer l'opérateur à l'autocontrôle et à l'enregistrement"
        due = day + pd.Timedelta(days=params["action_due_days"])
        delay = rng.lognormal(np.log(params["action_delay_days"]["median"]),
                              params["action_delay_days"]["sigma"])
        done = day + pd.Timedelta(days=max(1, round(delay)))
        if done >= end:
            status, done = ("en_cours" if rng.random() < 0.5 else "a_faire"), pd.NaT
        elif done + pd.Timedelta(days=params["action_verify_days"]) < end:
            status = "verifie"
        else:
            status = "fait"
        rows.append({"source_type": "control_check", "source_id": int(c["check_id"]),
                     "description": f"{c['workstation_id']} : {what}", "owner_id": owner,
                     "due_date": due, "status": status, "done_at": done})
    actions = pd.DataFrame(rows, columns=ACTION_COLUMNS[1:])
    actions.insert(0, "action_id", np.arange(1, len(actions) + 1))
    return actions
