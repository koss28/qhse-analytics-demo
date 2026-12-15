"""Vérification du guide : a-t-il retrouvé les 13 phénomènes cachés dans les données ?

Deux sources, à ne pas confondre :
  - la CLÉ des réponses (docs/scenarios.md, config/plant.yaml : bloc scenarios) : ce que le
    générateur a caché, et le leurre (scénario 9) qui ne doit RIEN donner ;
  - les CONCLUSIONS du guide : chaque fonction _check_* refait ici, avec les mêmes fonctions
    qhse et les mêmes choix que le chapitre cité, le test qui y conduit à la conclusion.
Le croisement des deux donne un verdict par scénario : trouvé, manqué, fausse alerte,
leurre bien écarté, ou non étudié (aucun chapitre ne l'a cherché).

Les choix d'analyse (dates connues, postes exclus, fenêtres) sont ceux des chapitres ; ils sont
répétés ici en constantes, avec le chapitre d'origine.
"""

import numpy as np
import pandas as pd

from qhse.choices import (
    AFTER_REPAIR_H,
    ALPHA,
    ATTENTION_KINDS,
    DRIFT_MACHINE,
    DRIFT_REFERENCE,
    DRIFT_WINDOW_DAYS,
    INSPECTION_POST,
    LAST_HOURS,
    NEW_OPERATOR,
    NEW_OPERATOR_POST,
    OLD_MACHINE,
    SHIFT_LENGTH,
    SUPPLIER_CHANGE,
    SUPPLIER_WINDOW,
    UNMEASURED,
    WEAR_EXCLUDED,
)
from qhse.control import after_intervention_nok
from qhse.data import measurements_with_parts
from qhse.kpi import running_hours
from qhse.metrics import (
    events_per_intervention,
    hourly_counts,
    hours_into_shift,
    late_detection_share,
    linear_regression,
    mean_ci,
    poisson_rate_test,
    scrap_by_group,
    seniority_period,
    share_vs_chance,
    shifts_since_tool_change,
    two_proportion_test,
    two_sample_test,
    week_start,
    weekday_profile,
)
from qhse.spc import alert_lead_times, gap_to_reference, xbar_r
from qhse.text import fr

# Clé des réponses (docs/scenarios.md) :
# (numéro, phénomène caché, effet caché, chapitres où le guide le cherche, leurre ?)
KEY = [
    (1, "M07 : usure, Ø1 dérive avant chaque casse de broche", "3 casses", "4", False),
    (2, "M12 : machine ancienne, pannes et rebut plus fréquents", "pannes × 2", "2, 5, 6, 9",
     False),
    (3, "Fin d'équipe : plus de blessures légères en fin de poste", "× 1,8", "7", False),
    (4, "Après une panne : plus de blessures qu'après un préventif", "× 3", "7", False),
    (5, "Nouvel opérateur E041 : rebut élevé puis apprentissage", "× 3", "8, 10", False),
    (6, "Fin de mois : rebut plus élevé les 3 derniers jours ouvrés", "+ 30 %", "—", False),
    (7, "Nouveau fournisseur de barres : bavures à l'ébavurage", "× 4", "8", False),
    (8, "Contrôleur C (E031) : mesures trop hautes", "+ 3 µm", "11", False),
    (9, "Leurre : le jour de la semaine sans effet sur les blessures", "aucun", "5", True),
    (10, "Usure d'outil : rebut ↑ avec les équipes depuis le changement", "+ 12 %/équipe",
     "8, 10", False),
    (11, "Intervention sans consignation : plus d'événements HSE", "× 4", "7", False),
    (12, "Postes sans autocontrôle (M09, M10) : défauts trouvés tard", "× 3", "8, 12", False),
    (13, "Première pièce après réglage ou réparation : plus souvent NOK", "× 3",
     "15 (contrôleur)", False),
]
VERDICTS = ("trouvé", "manqué", "fausse alerte", "leurre écarté", "non étudié")



def verdict(found: bool | None, decoy: bool) -> str:
    """Verdict d'un scénario : croise la conclusion du guide et la clé des réponses.

    Règles :
      - found None (aucun chapitre ne l'a cherché) -> « non étudié » ;
      - vrai phénomène : trouvé -> « trouvé », sinon « manqué » ;
      - leurre : trouvé -> « fausse alerte », sinon « leurre écarté » (la bonne réponse).
    Exemple : verdict(True, decoy=True) -> 'fausse alerte'
    """
    if found is None:
        return "non étudié"
    if decoy:
        return "fausse alerte" if found else "leurre écarté"
    return "trouvé" if found else "manqué"


# --- Les conclusions du guide, scénario par scénario -------------------------------------------


def _result(method: str, result: str, found: bool | None, p_value: float = np.nan) -> dict:
    return {"method": method, "result": result, "found": found, "p_value": float(p_value)}


def _check_1(t: dict, m: pd.DataFrame, cfg: dict) -> dict:
    """Chapitre 4 : la carte X̄ de M07 annonce-t-elle les casses de broche ?"""
    own = m[(m["measured_by_ws"] == DRIFT_MACHINE) & (m["origin_workstation_id"] == DRIFT_MACHINE)]
    own = own.sort_values("measured_at")
    stats, _ = xbar_r(own["d1_pos"], own["report_id"], reference=DRIFT_REFERENCE)
    stats = stats.join(own.groupby("report_id")["measured_at"].min().rename("time"))
    events = t["maintenance_events"]
    breaks = events.loc[(events["workstation_id"] == DRIFT_MACHINE) & (events["kind"] == "panne")
                        & (events["parts_replaced"] == "broche"), "start_at"]
    lead, _ = alert_lead_times(stats["time"], stats["xbar_out"], list(breaks), DRIFT_WINDOW_DAYS)
    announced = int(lead["days_before"].notna().sum())
    return _result("carte X̄/R, alerte avant la casse",
                   f"{announced} casses sur {len(lead)} annoncées par la carte X̄",
                   announced == len(lead) and len(lead) > 0)


def _check_2(t: dict, m: pd.DataFrame, cfg: dict) -> dict:
    """Chapitre 9 : M12 tombe-t-elle plus souvent en panne que les autres machines ?"""
    hours_cfg = cfg["shifts"]["hours"]["matin"]
    shift_h = (pd.Timestamp(f"2000-01-01 {hours_cfg['end']}")
               - pd.Timestamp(f"2000-01-01 {hours_cfg['start']}")).total_seconds() / 3600
    posts = t["workstations"]
    machines = posts.loc[posts["ws_type"] == "machine", "workstation_id"]
    events = t["maintenance_events"]
    failures = events[events["kind"] == "panne"].groupby("workstation_id").size()
    failures = failures.reindex(machines, fill_value=0)
    hours = running_hours(t["shift_reports"], shift_h).reindex(machines)
    others = [w for w in machines if w != OLD_MACHINE]
    test = poisson_rate_test(int(failures[others].sum()), float(hours[others].sum()),
                             int(failures[OLD_MACHINE]), float(hours[OLD_MACHINE]))
    return _result("MTBF, test exact de deux fréquences",
                   f"pannes × {fr(test['ratio'])} par heure de marche",
                   test["p_value"] < ALPHA and test["ratio"] > 1, test["p_value"])


def _check_3(t: dict, m: pd.DataFrame, cfg: dict) -> dict:
    """Chapitre 7 : plus d'événements d'inattention dans les 2 dernières heures ?"""
    safety = t["safety_events"]
    attention = safety[safety["kind"].isin(ATTENTION_KINDS)]
    hours = hours_into_shift(attention["occurred_at"], attention["shift"],
                             cfg["shifts"]["hours"])
    per_hour = hourly_counts(hours, SHIFT_LENGTH)
    test = share_vs_chance(int(per_hour.iloc[-LAST_HOURS:].sum()), int(per_hour.sum()),
                           LAST_HOURS / SHIFT_LENGTH, seed=42)
    return _result("part dans les 2 dernières heures contre le hasard",
                   f"{fr(100 * test['share'], 0)} % des événements au lieu de "
                   f"{fr(100 * test['expected'], 0)} %",
                   test["p_value"] < ALPHA and test["share"] > test["expected"], test["p_value"])


def _interventions(t: dict) -> pd.DataFrame:
    events = t["maintenance_events"]
    return events[events["status"] == "termine"].reset_index(drop=True)


def _check_4(t: dict, m: pd.DataFrame, cfg: dict) -> dict:
    """Chapitre 7 : plus de blessures autour d'une panne qu'autour d'un préventif ?"""
    done = _interventions(t)
    safety = t["safety_events"]
    around = events_per_intervention(done, safety[safety["victim_id"].notna()], AFTER_REPAIR_H)
    repair, planned = around[done["kind"] == "panne"], around[done["kind"] == "preventif"]
    test = two_sample_test(planned, repair, "mann_whitney")
    ratio = repair.mean() / planned.mean() if planned.mean() > 0 else np.inf
    return _result("blessures par intervention, Mann-Whitney",
                   f"× {fr(ratio)} autour d'une panne",
                   test["p_value"] < ALPHA and ratio > 1, test["p_value"])


def _check_5(t: dict, m: pd.DataFrame, cfg: dict) -> dict:
    """Chapitre 8 : rebut du nouvel opérateur ses 4 premières semaines contre les autres."""
    reports = t["shift_reports"]
    by_report = reports.set_index("report_id")
    hire = pd.Timestamp(t["employees"].set_index("employee_id").loc[NEW_OPERATOR, "hire_date"])
    post = by_report[by_report["workstation_id"] == NEW_OPERATOR_POST]
    mine = post["employee_id"] == NEW_OPERATOR
    first = seniority_period(post.loc[mine, "date"], hire)
    first = first[first == first.cat.categories[0]].astype(str)
    labels = pd.concat([first, pd.Series("autres", index=post.index[~mine])])
    table = scrap_by_group(reports, t["defect_counts"], labels)
    start, others = table.loc[first.iloc[0]], table.loc["autres"]
    test = two_proportion_test(int(others["defects"]), int(others["produced"]),
                               int(start["defects"]), int(start["produced"]))
    return _result("comparaison de deux proportions (4 premières semaines)",
                   f"rebut × {fr(test['ratio'])} au début",
                   test["p_value"] < ALPHA and test["ratio"] > 1, test["p_value"])


def _check_6(t: dict, m: pd.DataFrame, cfg: dict) -> dict:
    """Aucun chapitre n'a étudié la fin de mois."""
    return _result("—", "aucun chapitre ne compare la fin de mois aux autres jours", None)


def _check_7(t: dict, m: pd.DataFrame, cfg: dict) -> dict:
    """Chapitre 8 : bavures à l'ébavurage, 8 semaines avant / après le changement."""
    reports, posts = t["shift_reports"], t["workstations"]
    deburring = posts.loc[posts["ws_type"] == "ebavurage", "workstation_id"]
    eb = reports[reports["workstation_id"].isin(deburring)].set_index("report_id")
    weekly = scrap_by_group(reports, t["defect_counts"], week_start(eb["date"]), "BAV")
    before = weekly[(weekly.index >= SUPPLIER_CHANGE - SUPPLIER_WINDOW)
                    & (weekly.index < SUPPLIER_CHANGE)]
    after = weekly[(weekly.index >= SUPPLIER_CHANGE)
                   & (weekly.index < SUPPLIER_CHANGE + SUPPLIER_WINDOW)]
    test = two_proportion_test(int(before["defects"].sum()), int(before["produced"].sum()),
                               int(after["defects"].sum()), int(after["produced"].sum()))
    return _result("carte p et comparaison de deux proportions",
                   f"bavures × {fr(test['ratio'])} après le changement",
                   test["p_value"] < ALPHA and test["ratio"] > 1, test["p_value"])


def _check_8(t: dict, m: pd.DataFrame, cfg: dict) -> dict:
    """Chapitre 11 : quel contrôleur s'écarte de l'autocontrôle ? Est-ce le bon ?"""
    who = m["report_id"].map(t["shift_reports"].set_index("report_id")["employee_id"])
    middle = m["d1_nominal"] + (m["d1_tol_low"] + m["d1_tol_high"]) / 2
    m = m.assign(employee_id=who, um=1000 * (m["d1"] - middle))
    inspection = m[m["measured_by_ws"] == INSPECTION_POST]
    own = m[(m["measured_by_ws"] == m["origin_workstation_id"])
            & m["origin_workstation_id"].isin(inspection["origin_workstation_id"].unique())]
    gaps = gap_to_reference(inspection, own, ["origin_workstation_id", "date", "shift"], "um")
    bias = {e: mean_ci(g) for e, g in gaps.groupby(inspection["employee_id"])}
    pointed = max(bias, key=lambda e: abs(bias[e]["mean"]))
    ci = bias[pointed]
    expected = cfg["scenarios"]["controller_bias"]["employee_id"]
    return _result("écart à l'autocontrôle, à machine, jour et équipe égaux (ANOVA)",
                   f"{pointed} : {fr(ci['mean'])} µm (de {fr(ci['low'], 2)} à "
                   f"{fr(ci['high'], 2)})",
                   pointed == expected and (ci["low"] > 0 or ci["high"] < 0))


def _check_9(t: dict, m: pd.DataFrame, cfg: dict) -> dict:
    """Chapitre 5 : les blessures dépendent-elles du jour de la semaine ? (χ² d'ajustement)"""
    from scipy.stats import chisquare

    safety = t["safety_events"]
    profile, _ = weekday_profile(safety.loc[safety["victim_id"].notna(), "occurred_at"],
                                 t["shift_reports"]["date"])
    expected = profile["events"].sum() * profile["days"] / profile["days"].sum()
    p = float(chisquare(profile["events"], expected).pvalue)
    worst = profile.loc[profile["per_day"].idxmax()]
    return _result("blessures par jour ouvré, χ² d'ajustement",
                   f"jour le plus chargé : {worst['day']} ; écarts compatibles avec le hasard"
                   if p >= ALPHA else f"le {worst['day']} se détache", p < ALPHA, p)


def _check_10(t: dict, m: pd.DataFrame, cfg: dict) -> dict:
    """Chapitre 10 : pente du rebut selon les équipes depuis le changement d'outil."""
    reports, posts = t["shift_reports"], t["workstations"]
    machines = posts.loc[posts["ws_type"] == "machine", "workstation_id"]
    tooled = [w for w in machines if w not in WEAR_EXCLUDED]
    since = shifts_since_tool_change(reports, t["operator_interventions"], tooled)
    per_shift = scrap_by_group(reports, t["defect_counts"],
                               pd.Series(since.index, index=since.index))
    per_shift = per_shift[per_shift["produced"] > 0]
    fit = linear_regression(since.loc[per_shift.index].astype(float), per_shift["pct"])
    return _result("régression : rebut ~ équipes depuis le changement d'outil",
                   f"{fr(fit['slope'], 3)} point de rebut en plus par équipe "
                   f"(R² {fr(100 * fit['r2'], 0)} %)",
                   fit["p_value"] < ALPHA and fit["slope"] > 0, fit["p_value"])


def _check_11(t: dict, m: pd.DataFrame, cfg: dict) -> dict:
    """Chapitre 7 : événements pendant les interventions sans / avec consignation."""
    done = _interventions(t)
    during = events_per_intervention(done, t["safety_events"], 0)
    locked = done["lockout_done"].astype(bool)
    test = two_sample_test(during[locked], during[~locked], "mann_whitney")
    ratio = during[~locked].mean() / during[locked].mean() if during[locked].mean() else np.inf
    return _result("événements par intervention, Mann-Whitney",
                   f"× {fr(ratio)} sans consignation",
                   test["p_value"] < ALPHA and ratio > 1, test["p_value"])


def _check_12(t: dict, m: pd.DataFrame, cfg: dict) -> dict:
    """Chapitre 8 : part des défauts trouvés tard, M09/M10 contre les autres machines."""
    posts = t["workstations"]
    machines = posts.loc[posts["ws_type"] == "machine", "workstation_id"]
    groups = pd.Series(np.where(machines.isin(UNMEASURED), "sans", "avec"),
                       index=machines.to_numpy())
    late = late_detection_share(t["defect_counts"], groups)
    test = two_proportion_test(int(late.loc["avec", "late"]), int(late.loc["avec", "defects"]),
                               int(late.loc["sans", "late"]), int(late.loc["sans", "defects"]))
    return _result("comparaison de deux proportions (défauts trouvés tard)",
                   f"{fr(100 * test['p_b'])} % trouvés tard contre {fr(100 * test['p_a'])} %",
                   test["p_value"] < ALPHA and test["ratio"] > 1, test["p_value"])


def _check_13(t: dict, m: pd.DataFrame, cfg: dict) -> dict:
    """Page 15 (contrôleur) : premières pièces NOK après réglage / réparation contre les autres.

    Mêmes groupes que la page : after_intervention_nok, puis « après réparation » et « après
    réglage » réunis contre « ordinaire », comparaison de deux proportions (chapitre 8).
    """
    table = after_intervention_nok(t["control_checks"])
    after = table.drop(index="ordinaire")[["nok", "checks"]].sum()
    usual = table.loc["ordinaire"]
    test = two_proportion_test(int(usual["nok"]), int(usual["checks"]),
                               int(after["nok"]), int(after["checks"]))
    return _result("comparaison de deux proportions (premières pièces NOK)",
                   f"{fr(100 * test['p_b'])} % NOK après intervention contre "
                   f"{fr(100 * test['p_a'])} %",
                   test["p_value"] < ALPHA and test["ratio"] > 1, test["p_value"])


CHECKS = {1: _check_1, 2: _check_2, 3: _check_3, 4: _check_4, 5: _check_5, 6: _check_6,
          7: _check_7, 8: _check_8, 9: _check_9, 10: _check_10, 11: _check_11, 12: _check_12,
          13: _check_13}


def guide_findings(tables: dict[str, pd.DataFrame], cfg: dict) -> pd.DataFrame:
    """Table de vérification : pour chaque scénario, la conclusion du guide et le verdict.

    Étapes : A. mesures avec cotes et tolérances (measurements_with_parts) ;
             B. pour chaque scénario de KEY, refaire le test du chapitre (CHECKS) ;
             C. croiser avec la clé : verdict().
    Entrée : tables de l'atelier (parquet ou SQLite), configuration (load_plant_config()).
    Sortie : DataFrame indexé par scénario : title, hidden (effet caché), chapters, decoy,
             method, result, p_value, found, verdict.
    """
    measurements = measurements_with_parts(tables)
    rows = []
    for number, title, hidden, chapters, decoy in KEY:
        found = CHECKS[number](tables, measurements, cfg)
        rows.append({"scenario": number, "title": title, "hidden": hidden,
                     "chapters": chapters, "decoy": decoy,
                     **found, "verdict": verdict(found["found"], decoy)})
    return pd.DataFrame(rows).set_index("scenario")


def verdict_counts(findings: pd.DataFrame) -> pd.Series:
    """Nombre de scénarios par verdict, dans l'ordre VERDICTS (0 si absent)."""
    return findings["verdict"].value_counts().reindex(list(VERDICTS), fill_value=0)
