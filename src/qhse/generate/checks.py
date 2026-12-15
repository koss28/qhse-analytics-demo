"""Contrôles des données générées : intégrité des tables et clé des réponses (scénarios).

Deux usages :
    1. integrity_errors(tables, cfg) : les tables sont-elles cohérentes ? (clés, valeurs,
       dates…) — liste vide = tout va bien. Comme un contrôle de réception.
    2. scenario_indicators(tables, cfg) : chaque scénario de docs/scenarios.md est-il visible
       dans les données ? Un indicateur, une valeur « scénario », une valeur de référence et
       la p-value d'un test simple. Le leurre (9) doit avoir une p-value ≥ 0,05.

Ces tests statistiques sont volontairement simples : ce ne sont pas les analyses du guide,
seulement la preuve que l'effet est présent dans l'échantillon publié.
"""

import numpy as np
import pandas as pd
from scipy import stats

from qhse.generate.maintenance import workstation_slots
from qhse.generate.scenarios import month_end_days
from qhse.metrics import shifts_since_tool_change

ALPHA = 0.05

# Valeurs permises des colonnes « enum » (docs/data_model.md)
ENUMS = {
    ("defect_counts", "detection_stage"): {"au_poste", "ebavurage", "controle_final", "client"},
    ("operator_interventions", "kind"): {
        "changement_outil", "reglage", "changement_serie", "nettoyage", "autre",
    },
    ("maintenance_events", "kind"): {"panne", "preventif", "amelioration"},
    ("maintenance_events", "status"): {"signale", "en_cours", "termine"},
    ("safety_events", "kind"): {
        "accident_arret", "accident_sans_arret", "soins", "presqu_accident",
        "situation_dangereuse",
    },
    ("employees", "contract"): {"cdi", "cdd", "interim"},
    ("control_checks", "check_type"): {
        "premiere_piece", "recontrole", "audit_poste", "avant_operation_irreversible", "sondage",
    },
    ("control_checks", "control_plan_status"): {
        "ok", "caracteristique_absente", "frequence_insuffisante",
    },
    ("control_checks", "instrument_status"): {"ok", "absent", "inadapte", "defectueux"},
    ("control_checks", "operator_records"): {
        "conformes", "ecart_remesure", "frequence_non_respectee", "non_renseignes",
    },
    ("hold_decisions", "decision"): {"conforme", "rebut", "retouche", "derogation"},
    ("corrective_actions", "status"): {"a_faire", "en_cours", "fait", "verifie"},
}

# Clés étrangères : (table, colonne) -> (table de référence, clé)
FOREIGN_KEYS = {
    ("shift_reports", "employee_id"): ("employees", "employee_id"),
    ("shift_reports", "workstation_id"): ("workstations", "workstation_id"),
    ("shift_reports", "part_ref"): ("parts", "part_ref"),
    ("defect_counts", "report_id"): ("shift_reports", "report_id"),
    ("defect_counts", "defect_code"): ("defect_types", "code"),
    ("defect_counts", "origin_workstation_id"): ("workstations", "workstation_id"),
    ("operator_interventions", "report_id"): ("shift_reports", "report_id"),
    ("measurements", "report_id"): ("shift_reports", "report_id"),
    ("measurements", "origin_workstation_id"): ("workstations", "workstation_id"),
    ("maintenance_events", "workstation_id"): ("workstations", "workstation_id"),
    ("maintenance_events", "technician_id"): ("employees", "employee_id"),
    ("maintenance_events", "operator_id"): ("employees", "employee_id"),
    ("maintenance_events", "reported_by"): ("employees", "employee_id"),
    ("safety_events", "workstation_id"): ("workstations", "workstation_id"),
    ("safety_events", "reported_by"): ("employees", "employee_id"),
    ("safety_events", "victim_id"): ("employees", "employee_id"),
    ("safety_events", "linked_maintenance_id"): ("maintenance_events", "event_id"),
    ("red_list", "part_ref"): ("parts", "part_ref"),
    ("control_checks", "controller_id"): ("employees", "employee_id"),
    ("control_checks", "workstation_id"): ("workstations", "workstation_id"),
    ("control_checks", "operator_id"): ("employees", "employee_id"),
    ("control_checks", "part_ref"): ("parts", "part_ref"),
    ("control_checks", "linked_maintenance_id"): ("maintenance_events", "event_id"),
    ("audit_remeasures", "check_id"): ("control_checks", "check_id"),
    ("hold_decisions", "check_id"): ("control_checks", "check_id"),
    ("hold_decisions", "decided_by"): ("employees", "employee_id"),
    ("corrective_actions", "owner_id"): ("employees", "employee_id"),
}

PRIMARY_KEYS = {
    "zones": "zone_id", "workstations": "workstation_id", "employees": "employee_id",
    "parts": "part_ref", "defect_types": "code", "shift_reports": "report_id",
    "maintenance_events": "event_id", "safety_events": "event_id",
    "control_checks": "check_id", "corrective_actions": "action_id",
}


# --- 1. Intégrité ---------------------------------------------------------------


def integrity_errors(tables: dict[str, pd.DataFrame], cfg: dict) -> list[str]:
    """Liste des problèmes d'intégrité (vide = données cohérentes).

    Contrôles :
        - clés primaires uniques ; clés étrangères existantes (valeurs vides permises) ;
        - valeurs « enum » permises ;
        - quantités ≥ 0, défauts > 0, arrêt ≤ durée nette, gravité 1–4 ;
        - dates dans la période ; équipes actives ; personne ne travaille avant son embauche ;
        - défauts trouvés par l'opérateur ≤ pièces produites dans le rapport.

    Entrée : tables (sortie de generate_all), cfg.
    Sortie : liste de messages, un par problème trouvé.
    """
    errors = []
    for table, key in PRIMARY_KEYS.items():
        if tables[table][key].duplicated().any():
            errors.append(f"{table}.{key} : doublons")

    for (table, column), (ref, ref_key) in FOREIGN_KEYS.items():
        values = tables[table][column].dropna()
        if values.empty:
            continue
        # Comparaison en texte : 12 (Int64) et 12 (int) doivent correspondre
        missing = set(values.astype(str)) - set(tables[ref][ref_key].astype(str))
        if missing:
            errors.append(f"{table}.{column} : {len(missing)} valeur(s) absente(s) de {ref}")

    for (table, column), allowed in ENUMS.items():
        bad = set(tables[table][column].dropna()) - allowed
        if bad:
            errors.append(f"{table}.{column} : valeurs inconnues {sorted(bad)}")

    reports = tables["shift_reports"]
    net_min = cfg["production"]["net_hours_per_shift"] * 60
    if (reports["qty_produced"] < 0).any():
        errors.append("shift_reports.qty_produced négatif")
    if not reports["downtime_min"].between(0, net_min).all():
        errors.append("shift_reports.downtime_min hors de [0, durée nette]")
    if (tables["defect_counts"]["qty"] <= 0).any():
        errors.append("defect_counts.qty ≤ 0")
    if not tables["safety_events"]["severity"].between(1, 4).all():
        errors.append("safety_events.severity hors de 1–4")
    if not set(reports["shift"]) <= set(cfg["shifts"]["active"]):
        errors.append("shift_reports.shift : équipe non active")

    start = pd.Timestamp(cfg["period"]["start"])
    end = start + pd.DateOffset(years=cfg["period"]["years"])
    dates = pd.to_datetime(reports["date"])
    if dates.min() < start or dates.max() >= end:
        errors.append("shift_reports.date hors de la période")

    hired = reports["employee_id"].map(
        {e["employee_id"]: pd.Timestamp(e["hire_date"]) for e in cfg["employees"]}
    )
    if (dates < hired).any():
        errors.append("shift_reports : rapport avant la date d'embauche")

    own = tables["defect_counts"].query("detection_stage in ['au_poste', 'ebavurage']")
    found = own.groupby("report_id")["qty"].sum()
    produced = reports.set_index("report_id")["qty_produced"].reindex(found.index)
    if (found > produced).any():
        errors.append("defect_counts : plus de défauts que de pièces produites")

    # Journal du contrôleur
    checks = tables["control_checks"]
    if (checks["nonconforming_qty"] > checks["pieces_checked"]).any():
        errors.append("control_checks : plus de NOK que de pièces contrôlées")
    if (checks["quarantined_qty"] < checks["nonconforming_qty"]).any():
        errors.append("control_checks : pièces NOK non isolées")
    held = set(tables["hold_decisions"]["check_id"])
    if held != set(checks.loc[checks["quarantined_qty"] > 0, "check_id"]):
        errors.append("hold_decisions : une décision par contrôle avec pièces isolées")
    actions = tables["corrective_actions"]
    on_checks = actions.loc[actions["source_type"] == "control_check", "source_id"]
    if not set(on_checks) <= set(checks["check_id"]):
        errors.append("corrective_actions.source_id : contrôle inconnu")
    done = actions["done_at"].notna()
    if (actions["status"].isin(["fait", "verifie"]) != done).any():
        errors.append("corrective_actions : statut fait/vérifié <=> done_at renseigné")
    return errors


# --- 2. Clé des réponses --------------------------------------------------------


def _scrap_rate(own: pd.DataFrame, reports: pd.DataFrame, ids, code=None) -> tuple[int, int]:
    """(pièces défectueuses, pièces produites) pour un ensemble de rapports."""
    d = own[own["report_id"].isin(ids)]
    if code is not None:
        d = d[d["defect_code"] == code]
    produced = reports.loc[reports["report_id"].isin(ids), "qty_produced"].sum()
    return int(d["qty"].sum()), int(produced)


def _compare_rates(a: tuple[int, int], b: tuple[int, int]) -> tuple[float, float, float]:
    """Deux taux (défauts / pièces) en % et p-value du χ² sur le tableau 2 × 2."""
    table = np.array([[a[0], a[1] - a[0]], [b[0], b[1] - b[0]]])
    p = stats.chi2_contingency(table)[1]
    return 100 * a[0] / a[1], 100 * b[0] / b[1], p


def _row(number, indicator, value, reference, p, unit="%", decoy=False) -> dict:
    """Une ligne du tableau des indicateurs."""
    detected = p < ALPHA
    return {
        "scenario": number, "indicator": indicator, "value": round(value, 3),
        "reference": round(reference, 3), "unit": unit, "p_value": p,
        "detected": detected, "as_expected": (not detected) if decoy else detected,
    }


def scenario_indicators(tables: dict[str, pd.DataFrame], cfg: dict) -> pd.DataFrame:
    """Un indicateur et un test par scénario (1 à 13) : l'effet est-il visible ?

    Entrée : tables (sortie de generate_all avec scénarios), cfg.

    Sortie :
        DataFrame [scenario, indicator, value, reference, unit, p_value, detected, as_expected] ;
        as_expected = détecté (p < 0,05) pour 1–8, 10–13, NON détecté pour le leurre 9.
    """
    sc = cfg["scenarios"]
    reports = tables["shift_reports"].assign(date=lambda d: pd.to_datetime(d["date"]))
    defects, maint = tables["defect_counts"], tables["maintenance_events"]
    safety, measures = tables["safety_events"], tables["measurements"]
    own = defects[defects["detection_stage"].isin(["au_poste", "ebavurage"])]
    machines = [w["workstation_id"] for w in cfg["workstations"] if w["ws_type"] == "machine"]
    rows = []

    # 1. M07 : DIAM1 dans les 14 jours avant une casse vs le reste
    m07 = reports[reports["workstation_id"] == sc["m07_tool_wear"]["workstation_id"]]
    casses = [pd.Timestamp(d) for d in sc["m07_tool_wear"]["breakdown_dates"]]
    near = m07["date"].apply(lambda x: any(0 <= (c - x).days <= 14 for c in casses))
    a, b, p = _compare_rates(_scrap_rate(own, reports, m07.loc[near, "report_id"], "DIAM1"),
                             _scrap_rate(own, reports, m07.loc[~near, "report_id"], "DIAM1"))
    rows.append(_row(1, "M07 : % DIAM1, 14 jours avant casse vs reste", a, b, p))

    # 2. M12 : rebut vs autres machines
    m12 = sc["m12_old_machine"]["workstation_id"]
    others = reports["workstation_id"].isin(machines) & (reports["workstation_id"] != m12)
    a, b, p = _compare_rates(
        _scrap_rate(own, reports, reports.loc[reports["workstation_id"] == m12, "report_id"]),
        _scrap_rate(own, reports, reports.loc[others, "report_id"]),
    )
    rows.append(_row(2, "M12 : % rebut vs autres machines", a, b, p))
    pannes = maint[maint["kind"] == "panne"]["workstation_id"].value_counts()
    other_median = pannes.reindex([m for m in machines if m != m12]).median()
    p = stats.poisson_means_test(int(pannes[m12]), 1, int(round(other_median)), 1).pvalue
    rows.append(_row(2, "M12 : pannes vs médiane des autres machines", pannes[m12], other_median,
                     p, unit="pannes"))

    # 3. Fatigue : part des événements dans les dernières heures
    fat = sc["end_of_shift_fatigue"]
    ev = safety[safety["kind"].isin(fat["kinds"])]
    hours = cfg["shifts"]["hours"]
    end_h = ev["shift"].map(lambda s: int(hours[s]["end"][:2]) + int(hours[s]["end"][3:]) / 60)
    shift_len = ev["shift"].map(
        lambda s: (pd.Timestamp(hours[s]["end"]) - pd.Timestamp(hours[s]["start"])).seconds / 3600
    )
    h = ev["occurred_at"].dt.hour + ev["occurred_at"].dt.minute / 60
    last = int(((h >= end_h - fat["last_hours"]) & (h < end_h)).sum())
    expected = float((fat["last_hours"] / shift_len).mean())
    p = stats.binomtest(last, len(ev), expected, alternative="greater").pvalue
    rows.append(_row(3, "Fatigue : % des événements dans les 2 dernières heures",
                     100 * last / len(ev), 100 * expected, p))

    # 4. Blessures par 1000 h d'exposition : fenêtre « panne » vs fenêtre « préventif »
    slots = workstation_slots(cfg, tables["shift_reports"], all_workstations=True)
    slots_by_ws = dict(tuple(slots.groupby("workstation_id")))
    injuries = safety[safety["victim_id"].notna()]
    after = pd.Timedelta(hours=sc["corrective_maintenance_risk"]["after_hours"])
    counts = {}
    for kind in ("panne", "preventif"):
        hours_exposed, hit = 0.0, set()
        for ws_id, start, end in maint.loc[
            (maint["kind"] == kind) & (maint["status"] == "termine"),
            ["workstation_id", "start_at", "end_at"],
        ].itertuples(index=False):
            s = slots_by_ws[ws_id]
            o_start = s["slot_start"].where(s["slot_start"] > start, start)
            o_end = s["slot_end"].where(s["slot_end"] < end + after, end + after)
            overlap = (o_end - o_start).dt.total_seconds() / 3600
            hours_exposed += overlap[overlap > 0].sum()
            on_ws = injuries[(injuries["workstation_id"] == ws_id)
                             & injuries["occurred_at"].between(start, end + after)]
            hit |= set(on_ws["event_id"])
        counts[kind] = (len(hit), hours_exposed)
    p = stats.poisson_means_test(counts["panne"][0], counts["panne"][1],
                                 counts["preventif"][0], counts["preventif"][1],
                                 alternative="greater").pvalue
    rows.append(_row(4, "Blessures / 1000 h : fenêtre panne (+24 h) vs préventif",
                     1000 * counts["panne"][0] / counts["panne"][1],
                     1000 * counts["preventif"][0] / counts["preventif"][1], p, unit="/1000 h"))

    # 5. Nouvel opérateur : rebut des 4 premières semaines vs autres opérateurs du poste
    new = sc["new_operator"]
    hire = {e["employee_id"]: pd.Timestamp(e["hire_date"]) for e in cfg["employees"]}
    mine = reports[reports["employee_id"] == new["employee_id"]]
    first = mine[(mine["date"] - hire[new["employee_id"]]).dt.days < 7 * new["plateau_weeks"]]
    ws_new = mine["workstation_id"].mode().iloc[0]
    rest = reports[(reports["workstation_id"] == ws_new)
                   & (reports["employee_id"] != new["employee_id"])]
    a, b, p = _compare_rates(_scrap_rate(own, reports, first["report_id"]),
                             _scrap_rate(own, reports, rest["report_id"]))
    rows.append(_row(5, f"{new['employee_id']} : % rebut, 4 premières semaines vs autres sur "
                        f"{ws_new}", a, b, p))

    # 6. Fin de mois
    rush = reports["date"].isin(month_end_days(reports["date"],
                                               sc["month_end_rush"]["last_working_days"]))
    production = reports[reports["workstation_id"].isin(set(own["origin_workstation_id"]))]
    a, b, p = _compare_rates(
        _scrap_rate(own, reports, production.loc[rush, "report_id"]),
        _scrap_rate(own, reports, production.loc[~rush, "report_id"]),
    )
    rows.append(_row(6, "% rebut : 3 derniers jours ouvrés vs autres jours", a, b, p))

    # 7. Fournisseur : BAV à l'ébavurage, pendant vs les 8 semaines avant
    sup = sc["supplier_change"]
    ws_type = pd.DataFrame(cfg["workstations"]).set_index("workstation_id")["ws_type"]
    eb = reports[reports["workstation_id"].map(ws_type) == sup["ws_type"]]
    s0 = pd.Timestamp(sup["start"])
    s1 = s0 + pd.Timedelta(weeks=sup["weeks"])
    during = eb["date"].between(s0, s1, inclusive="left")
    before = eb["date"].between(s0 - pd.Timedelta(weeks=sup["weeks"]), s0, inclusive="left")
    a, b, p = _compare_rates(
        _scrap_rate(own, reports, eb.loc[during, "report_id"], sup["defect_code"]),
        _scrap_rate(own, reports, eb.loc[before, "report_id"], sup["defect_code"]),
    )
    rows.append(_row(7, f"% {sup['defect_code']} à l'ébavurage : nouveau fournisseur vs avant",
                     a, b, p))

    # 8. Contrôleur C : écart de Ø1 au nominal, contrôleur C vs autre contrôleur du même poste
    biased = sc["controller_bias"]["employee_id"]
    authors = reports.set_index("report_id")
    m = measures.assign(
        author=measures["report_id"].map(authors["employee_id"]),
        post=measures["report_id"].map(authors["workstation_id"]),
        date=measures["report_id"].map(authors["date"]),
        shift=measures["report_id"].map(authors["shift"]),
    )
    ctrl_post = m.loc[m["author"] == biased, "post"].iloc[0]
    ctrl = m[m["post"] == ctrl_post]
    # Pièce faite par la machine d'origine dans cette équipe (une seule ligne par machine)
    on_machine = reports[reports["workstation_id"].isin(set(m["origin_workstation_id"]))]
    part_of = on_machine.set_index(["workstation_id", "date", "shift"])["part_ref"]
    part = part_of.reindex(pd.MultiIndex.from_frame(
        ctrl[["origin_workstation_id", "date", "shift"]])).to_numpy()
    nominal = pd.DataFrame(cfg["parts"]).set_index("part_ref")["d1_nominal"]
    dev_um = 1000 * (ctrl["d1"].to_numpy() - nominal.reindex(part).to_numpy())
    is_c = (ctrl["author"] == biased).to_numpy()
    p = stats.ttest_ind(dev_um[is_c], dev_um[~is_c], equal_var=False).pvalue
    rows.append(_row(8, f"Écart Ø1 au nominal ({ctrl_post}) : {biased} vs autre contrôleur",
                     float(np.nanmean(dev_um[is_c])), float(np.nanmean(dev_um[~is_c])), p,
                     unit="µm"))

    # 9. Leurre : blessures par jour de la semaine (χ², attendu : rien)
    wd = injuries["occurred_at"].dt.day_of_week.value_counts().reindex(range(5), fill_value=0)
    days = reports.drop_duplicates("date")["date"].dt.day_of_week.value_counts().sort_index()
    p = stats.chisquare(wd, days / days.sum() * wd.sum()).pvalue
    rows.append(_row(9, "Leurre : blessures par jour de la semaine (max / min par jour ouvré)",
                     float((wd / days).max()), float((wd / days).min()), p, unit="/jour",
                     decoy=True))

    # 10. Usure d'outil : rebut selon les équipes depuis le changement d'outil (pente)
    tooled = [m for m in machines if m not in (m12, sc["m07_tool_wear"]["workstation_id"])]
    since = shifts_since_tool_change(tables["shift_reports"], tables["operator_interventions"],
                                     tooled).clip(upper=8)
    rates = []
    for s, ids in since.groupby(since).groups.items():
        found, made = _scrap_rate(own, reports, ids)
        rates.append((s, 100 * found / made))
    x, y = np.array(rates).T
    fit = stats.linregress(x, y)
    rows.append(_row(10, "% rebut : 0 vs 8 équipes depuis le changement d'outil (pente > 0)",
                     float(y[-1]), float(y[0]), fit.pvalue))

    # 11. Événements HSE pendant les interventions : sans vs avec consignation
    done = maint[maint["status"] == "termine"]
    during_event = []
    for ws_id, t in safety[["workstation_id", "occurred_at"]].itertuples(index=False):
        on_ws = done[done["workstation_id"] == ws_id]
        hit = on_ws[(on_ws["start_at"] <= t) & (on_ws["end_at"] >= t)]
        during_event.append(hit["lockout_done"].iloc[0] if len(hit) else None)
    during_event = pd.Series(during_event, dtype=object)
    n_no, n_yes = int((~done["lockout_done"]).sum()), int(done["lockout_done"].sum())
    e_no, e_yes = int((during_event == False).sum()), int((during_event == True).sum())  # noqa: E712
    p = stats.fisher_exact([[e_no, n_no - e_no], [e_yes, n_yes - e_yes]],
                           alternative="greater")[1]
    rows.append(_row(11, "Événements HSE par intervention : sans vs avec consignation",
                     e_no / n_no, e_yes / n_yes, p, unit="/intervention"))

    # 12. Détection tardive : postes sans autocontrôle vs autres machines
    unmeasured = sc["late_detection_unmeasured"]["workstation_ids"]
    on_machines = defects[defects["origin_workstation_id"].isin(machines)]
    late = on_machines["detection_stage"].isin(["controle_final", "client"])
    group = on_machines["origin_workstation_id"].isin(unmeasured)
    qty = on_machines["qty"]
    a, b, p = _compare_rates((int(qty[group & late].sum()), int(qty[group].sum())),
                             (int(qty[~group & late].sum()), int(qty[~group].sum())))
    rows.append(_row(12, f"% des défauts détectés tard : {'/'.join(unmeasured)} vs autres machines",
                     a, b, p))

    # 13. Première pièce NOK : après réglage ou réparation vs première pièce ordinaire
    first = tables["control_checks"].query("check_type == 'premiere_piece'")
    after = first["after_setup"] | first["after_repair"]
    nok = first["nonconforming_qty"] > 0
    a, b, p = _compare_rates((int((nok & after).sum()), int(after.sum())),
                             (int((nok & ~after).sum()), int((~after).sum())))
    rows.append(_row(13, "% de premières pièces NOK : après réglage/réparation vs autres",
                     a, b, p))

    return pd.DataFrame(rows)
