"""Scénarios cachés : les « anomalies » que l'analyse (les chapitres du guide) doit retrouver.

Principe : un scénario ne modifie PAS une table déjà produite. Il calcule un
« modificateur » que le générateur concerné applique pendant la génération ; ainsi toutes
les tables restent cohérentes entre elles (un rebut plus élevé donne aussi plus de défauts
au contrôle et chez le client, une panne de plus donne aussi un arrêt dans shift_reports…).

Modificateurs :
    scrap_factors   [report_id, defect_code, factor]       -> quality.build_defect_counts
    escape_factor   {workstation_id: facteur}              -> quality.build_defect_counts
    d1_shift        [workstation_id, date, shift_frac]     -> quality.build_measurements
    measurement_bias {employee_id: mm}                     -> quality.build_measurements
    mtbf_factor     {workstation_id: facteur}              -> maintenance.build_maintenance_events
    extra events    lignes de maintenance_events           -> maintenance.add_maintenance_events
    extra_exposure  [occurred_at, shift, workstation_id, person_id, source, kind_pool]
                                                           -> safety.build_safety_events

Scénarios de ce module (numéros de docs/PLAN.md) :
    1  M07 : usure, Ø1 dérive vers le haut, rebut ↑ avant la casse.
    2  M12 : machine ancienne, pannes 2 × plus fréquentes, rebut × 2.
    3  Fatigue : micro-blessures et presqu'accidents × 1,8 dans les 2 dernières heures.
    4  Maintenance corrective : blessures × 3 pendant une panne et 24 h après.
    10 Usure d'outil : rebut × (1 + k × équipes depuis le changement / durée de vie de l'outil).
    5  Nouvel opérateur : rebut × 3 pendant 4 semaines, puis courbe d'apprentissage.
    6  Fin de mois : rebut + 30 % les 3 derniers jours ouvrés.
    7  Nouveau fournisseur : bavures × 4 à l'ébavurage pendant 8 semaines (mois 14).
    8  Contrôleur C : mesures trop hautes de 0,003 mm.
    9  Leurre : le jour de la semaine n'a aucun effet sur les accidents (rien à générer).
    11 Sans consignation : événements HSE du technicien × 4.
    12 Postes sans autocontrôle : défauts échappés (contrôle final, client) × 3.
Paramètres : bloc `scenarios` de config/plant.yaml.
"""

import numpy as np
import pandas as pd

from qhse.generate.maintenance import MAINTENANCE_COLUMNS, workstation_slots

# Colonnes des modificateurs
SCRAP_FACTOR_COLUMNS = ["report_id", "defect_code", "factor"]
D1_SHIFT_COLUMNS = ["workstation_id", "date", "shift_frac"]
EXPOSURE_COLUMNS = ["occurred_at", "shift", "workstation_id", "person_id", "source", "kind_pool"]


def _uniform_times(start: pd.Series, end: pd.Series, rng: np.random.Generator) -> pd.Series:
    """Un instant au hasard (uniforme) entre start et end, ligne par ligne, à la minute."""
    return (start + (end - start) * rng.random(len(start))).dt.floor("min")


# --- Scénario 1 : M07, usure puis casse ---------------------------------------


def m07_breakdowns(
    cfg: dict,
    shift_reports: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Les casses de M07 (une par date de breakdown_dates), à ajouter à maintenance_events.

    Règles :
        - Créneau : la première équipe de M07 à partir de la date prévue
          (si M07 ne travaille pas ce jour-là, la suivante).
        - Début : 1 h à 5 h après le début de l'équipe ; durée breakdown_duration_h.
        - Panne : symptôme casse, action remplacement_piece (part_replaced), machine arrêtée,
          consignation faite, contrôle de la 1re pièce exigé ; signalée par l'opérateur du
          créneau ; technicien de l'équipe de maintenance de cette équipe.

    Entrée :
        cfg : configuration ; shift_reports : rapports ; rng : générateur numpy.

    Sortie :
        DataFrame avec les colonnes MAINTENANCE_COLUMNS sauf event_id (une ligne par casse).
    """
    sc = cfg["scenarios"]["m07_tool_wear"]
    ws_id = sc["workstation_id"]
    slots = workstation_slots(cfg, shift_reports)
    slots = slots[slots["workstation_id"] == ws_id].reset_index(drop=True)
    technicians = {}
    for e in cfg["employees"]:
        if e["role"] == "maintenance":
            technicians.setdefault(e["team"], []).append(e["employee_id"])

    rows = []
    for planned in sc["breakdown_dates"]:
        later = slots[pd.to_datetime(slots["date"]) >= pd.Timestamp(planned)]
        if later.empty:
            continue
        slot = later.iloc[0]
        start = (slot["slot_start"] + pd.Timedelta(hours=rng.uniform(1, 5))).floor("min")
        team = "matin" if start.hour < 13 else "apres_midi"
        rows.append({
            "workstation_id": ws_id,
            "kind": "panne",
            "status": "termine",
            "reported_by": slot["employee_id"],
            "start_at": start,
            "end_at": start + pd.Timedelta(hours=sc["breakdown_duration_h"]),
            "machine_stopped": True,
            "symptom": "casse",
            "actions": "remplacement_piece",
            "parts_replaced": sc["part_replaced"],
            "technician_id": str(rng.choice(technicians[team])),
            "operator_id": slot["employee_id"],
            "lockout_done": True,
            "first_piece_check_required": True,
        })
    return pd.DataFrame(rows, columns=[c for c in MAINTENANCE_COLUMNS if c != "event_id"])


def m07_drift(
    cfg: dict,
    shift_reports: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Dérive de Ø1 et rebut DIAM1 croissants sur M07 pendant les jours avant chaque casse.

    Règles :
        - Jours de dérive : les drift_days derniers jours travaillés sur M07 jusqu'à la
          date de casse incluse.
        - Progression p = 1/drift_days, 2/drift_days, …, 1 (linéaire, du plus ancien au jour
          de la casse) ; après la casse (pièce changée) tout revient à la normale.
        - Ø1 : décalage = d1_shift_max × p (en demi-tolérance) ;
          DIAM1 : facteur = 1 + (diam1_factor_max - 1) × p, sur chaque rapport de M07.

    Entrée :
        cfg : configuration ; shift_reports : rapports.

    Sortie :
        (scrap_factors, d1_shift) : DataFrames aux colonnes SCRAP_FACTOR_COLUMNS
        et D1_SHIFT_COLUMNS.

    Exemple :
        drift_days = 10 : 1er jour décalage 0,08 et DIAM1 × 1,5 ; jour de la casse 0,8 et × 6.
    """
    sc = cfg["scenarios"]["m07_tool_wear"]
    ws_id = sc["workstation_id"]
    m07 = shift_reports[shift_reports["workstation_id"] == ws_id]
    m07_dates = pd.Series(sorted(pd.to_datetime(m07["date"]).unique()))

    shifts, factors = [], []
    for planned in sc["breakdown_dates"]:
        # Casse après la fin des données : m07_breakdowns ne la crée pas, donc pas de dérive
        # non plus (sinon les derniers jours dériveraient sans casse ni réparation)
        if (m07_dates < pd.Timestamp(planned)).all():
            continue
        days = m07_dates[m07_dates <= pd.Timestamp(planned)].iloc[-sc["drift_days"]:]
        # Le dernier jour (la casse) a toujours p = 1, même s'il y a moins de drift_days jours
        progress = (np.arange(len(days)) + 1 + sc["drift_days"] - len(days)) / sc["drift_days"]
        for day, p in zip(days, progress):
            shifts.append(
                {"workstation_id": ws_id, "date": day, "shift_frac": sc["d1_shift_max"] * p}
            )
            day_reports = m07.loc[pd.to_datetime(m07["date"]) == day, "report_id"]
            factor = 1 + (sc["diam1_factor_max"] - 1) * p
            factors += [{"report_id": r, "defect_code": "DIAM1", "factor": factor}
                        for r in day_reports]
    return (
        pd.DataFrame(factors, columns=SCRAP_FACTOR_COLUMNS),
        pd.DataFrame(shifts, columns=D1_SHIFT_COLUMNS),
    )


# --- Scénario 2 : M12, machine ancienne ---------------------------------------


def m12_mtbf_factor(cfg: dict) -> dict[str, float]:
    """{M12: 0,5} : temps entre pannes divisé par deux (pannes deux fois plus fréquentes)."""
    sc = cfg["scenarios"]["m12_old_machine"]
    return {sc["workstation_id"]: sc["mtbf_factor"]}


def m12_scrap_factors(cfg: dict, shift_reports: pd.DataFrame) -> pd.DataFrame:
    """Rebut × scrap_factor (tous codes) sur chaque rapport de M12."""
    sc = cfg["scenarios"]["m12_old_machine"]
    ids = shift_reports.loc[shift_reports["workstation_id"] == sc["workstation_id"], "report_id"]
    return pd.DataFrame({"report_id": ids.to_numpy(), "defect_code": "*",
                         "factor": sc["scrap_factor"]})


# --- Scénario 10 : usure d'outil ----------------------------------------------


def shifts_since_tool_change(
    shift_reports: pd.DataFrame,
    interventions: pd.DataFrame,
    workstation_ids: list[str],
) -> pd.Series:
    """Nombre d'équipes travaillées depuis le dernier changement d'outil, par rapport.

    Règles :
        - Poste par poste, dans l'ordre chronologique (report_id).
        - Rapport avec changement_outil -> 0 (outil neuf pendant l'équipe), puis 1, 2, 3…
        - Avant le premier changement connu : on compte depuis le début des données.

    Entrée :
        shift_reports ; interventions : table operator_interventions ;
        workstation_ids : postes concernés (ceux qui ont des outils).

    Sortie :
        Series indexée par report_id (seulement les rapports des postes demandés).

    Exemple :
        équipes 1 2 3 4 5 avec changement en 3 -> 0 1 0 1 2
        (avant le 1er changement : 0, 1… depuis le début).
    """
    changed = set(interventions.loc[interventions["kind"] == "changement_outil", "report_id"])
    reports = shift_reports[shift_reports["workstation_id"].isin(workstation_ids)]
    reports = reports.sort_values("report_id")
    counts = {}
    for _, group in reports.groupby("workstation_id"):
        since = 0
        for i, report_id in enumerate(group["report_id"]):
            if report_id in changed:
                since = 0
            elif i > 0:
                since += 1
            counts[report_id] = since
    return pd.Series(counts, name="shifts_since_tool_change", dtype=int)


def tool_wear_factors(
    cfg: dict,
    shift_reports: pd.DataFrame,
    interventions: pd.DataFrame,
) -> pd.DataFrame:
    """Rebut × (1 + k × équipes depuis le changement d'outil / durée de vie moyenne de l'outil).

    k = scrap_increase_at_mean_life : hausse du rebut quand l'outil atteint sa durée de vie
    moyenne. Diviser par la durée de vie rend l'usure comparable entre postes : un outil
    de graveur (40 équipes) s'use 7 fois plus lentement qu'une plaquette de tour (6 équipes).

    Postes concernés : ceux dont le ws_type a une durée de vie d'outil (interventions).
    Sortie : DataFrame SCRAP_FACTOR_COLUMNS, defect_code = "*".

    Exemple : k = 0,72, tour (6 équipes), 3 équipes après le changement -> × 1,36.
    """
    k = cfg["scenarios"]["tool_wear"]["scrap_increase_at_mean_life"]
    life = cfg["interventions"]["tool_life_shifts"]
    ws_type = {w["workstation_id"]: w["ws_type"] for w in cfg["workstations"]}
    ws_ids = [ws for ws, t in ws_type.items() if t in life]
    since = shifts_since_tool_change(shift_reports, interventions, ws_ids)
    mean_life = shift_reports.set_index("report_id").loc[since.index, "workstation_id"].map(
        lambda ws: life[ws_type[ws]]
    )
    return pd.DataFrame({"report_id": since.index, "defect_code": "*",
                         "factor": 1 + k * since.to_numpy() / mean_life.to_numpy()})


# --- Scénario 3 : fatigue en fin d'équipe -------------------------------------


def fatigue_exposure(
    cfg: dict,
    shift_reports: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Micro-blessures supplémentaires dans les dernières heures de chaque équipe.

    Règles :
        - Taux de base des micro-blessures par heure =
          base_rate_per_shift × risque du poste × part des types `kinds` / durée de l'équipe.
        - Dans les last_hours dernières heures, ce taux est × factor : on ajoute
          (factor - 1) × ce taux × last_hours événements (Poisson), restreints aux `kinds`.

    Entrée :
        cfg : configuration ; shift_reports : rapports ; rng : générateur numpy.

    Sortie :
        DataFrame EXPOSURE_COLUMNS (source = "fatigue").

    Exemple :
        factor 1,8 sur 2 h d'une équipe de 8 h : +0,8 × 2/8 = +20 % de micro-blessures
        au total, toutes dans les 2 dernières heures.
    """
    sc = cfg["scenarios"]["end_of_shift_fatigue"]
    safety = cfg["safety"]
    share = sum(safety["kind_weights"][k] for k in sc["kinds"])
    slots = _all_slots(cfg, shift_reports)
    risk = slots["ws_type"].map(safety["risk_by_ws_type"]).to_numpy()
    rate = (sc["factor"] - 1) * safety["base_rate_per_shift"] * risk * share
    counts = rng.poisson(rate * sc["last_hours"] / slots["slot_hours"].to_numpy())

    hit = slots.loc[slots.index.repeat(counts)].reset_index(drop=True)
    start = hit["slot_end"] - pd.Timedelta(hours=sc["last_hours"])
    return pd.DataFrame({
        "occurred_at": _uniform_times(start, hit["slot_end"], rng),
        "shift": hit["shift"],
        "workstation_id": hit["workstation_id"],
        "person_id": hit["employee_id"],
        "source": "fatigue",
        "kind_pool": [list(sc["kinds"])] * len(hit),
    }, columns=EXPOSURE_COLUMNS)


def _all_slots(cfg: dict, shift_reports: pd.DataFrame) -> pd.DataFrame:
    """Créneaux (équipe × poste × personne) de TOUS les rapports, contrôle compris."""
    return workstation_slots(cfg, shift_reports, all_workstations=True)


# --- Scénario 4 : risque pendant et après une panne ---------------------------


def corrective_maintenance_exposure(
    cfg: dict,
    shift_reports: pd.DataFrame,
    maintenance_events: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Blessures supplémentaires autour des pannes (maintenance corrective).

    Règles :
        - Fenêtre de risque d'une panne : de start_at à end_at + after_hours.
        - Opérateurs : chaque équipe du poste qui chevauche la fenêtre reçoit
          (factor - 1) × taux de blessure de base × heures de chevauchement / durée de l'équipe
          événements en plus (Poisson), au hasard dans le chevauchement.
        - Technicien : (factor - 1) × technician_rate_per_intervention × part des blessures
          événement(s) en plus (Poisson), pendant l'intervention.
        - Types restreints aux blessures (safety.injury_kinds) ; le préventif n'a pas d'effet.

    Entrée :
        cfg ; shift_reports ; maintenance_events (pannes terminées) ; rng.

    Sortie :
        DataFrame EXPOSURE_COLUMNS (source = "panne").
    """
    sc = cfg["scenarios"]["corrective_maintenance_risk"]
    safety = cfg["safety"]
    injury_kinds = list(safety["injury_kinds"])
    share = sum(safety["kind_weights"][k] for k in injury_kinds)
    team = {e["employee_id"]: e["team"] for e in cfg["employees"]}
    slots = _all_slots(cfg, shift_reports)
    slots_by_ws = dict(tuple(slots.groupby("workstation_id")))
    pannes = maintenance_events[
        (maintenance_events["kind"] == "panne") & (maintenance_events["status"] == "termine")
    ]

    rows = []
    for _, panne in pannes.iterrows():
        # A. Opérateurs du poste pendant la fenêtre de risque
        window_end = panne["end_at"] + pd.Timedelta(hours=sc["after_hours"])
        ws_slots = slots_by_ws[panne["workstation_id"]]
        o_start = ws_slots["slot_start"].where(ws_slots["slot_start"] > panne["start_at"],
                                               panne["start_at"])
        o_end = ws_slots["slot_end"].where(ws_slots["slot_end"] < window_end, window_end)
        hours = (o_end - o_start).dt.total_seconds() / 3600
        overlap = hours > 0
        risk = ws_slots["ws_type"].map(safety["risk_by_ws_type"])
        rate = ((sc["factor"] - 1) * safety["base_rate_per_shift"] * risk * share
                * hours / ws_slots["slot_hours"])
        counts = rng.poisson(rate[overlap].to_numpy())
        for (idx, slot), n in zip(ws_slots[overlap].iterrows(), counts):
            for _ in range(n):
                t = o_start[idx] + (o_end[idx] - o_start[idx]) * rng.random()
                rows.append({"occurred_at": t.floor("min"), "shift": slot["shift"],
                             "workstation_id": slot["workstation_id"],
                             "person_id": slot["employee_id"]})
        # B. Technicien pendant l'intervention
        n_tech = rng.poisson((sc["factor"] - 1) * safety["technician_rate_per_intervention"]
                             * share)
        for _ in range(n_tech):
            t = panne["start_at"] + (panne["end_at"] - panne["start_at"]) * rng.random()
            rows.append({"occurred_at": t.floor("min"), "shift": team[panne["technician_id"]],
                         "workstation_id": panne["workstation_id"],
                         "person_id": panne["technician_id"]})

    df = pd.DataFrame(rows, columns=["occurred_at", "shift", "workstation_id", "person_id"])
    df["occurred_at"] = pd.to_datetime(df["occurred_at"])
    df["source"] = "panne"
    df["kind_pool"] = [injury_kinds] * len(df)
    return df[EXPOSURE_COLUMNS]


# --- Scénario 5 : nouvel opérateur --------------------------------------------


def learning_factor(
    weeks: np.ndarray,
    initial_factor: float,
    plateau_weeks: float,
    half_life_weeks: float,
) -> np.ndarray:
    """Facteur de rebut d'un débutant selon son ancienneté (courbe d'apprentissage).

    Règles :
        - Semaines 0 à plateau_weeks : facteur = initial_factor.
        - Ensuite l'excès (facteur - 1) est divisé par 2 toutes les half_life_weeks :
          facteur = 1 + (initial_factor - 1) × 0,5 ^ ((semaines - plateau) / half_life).

    Entrée : weeks = ancienneté en semaines (tableau) ; paramètres du scénario.
    Sortie : tableau de facteurs (≥ 1).

    Exemple (3 ; 4 ; 4) : semaine 2 -> 3 ; semaine 8 -> 2 ; semaine 12 -> 1,5 ; semaine 40 -> ≈ 1.
    """
    excess = (initial_factor - 1) * 0.5 ** (np.maximum(weeks - plateau_weeks, 0) / half_life_weeks)
    return 1 + excess


def new_operator_factors(cfg: dict, shift_reports: pd.DataFrame) -> pd.DataFrame:
    """Rebut du nouvel opérateur (tous codes) selon learning_factor, rapport par rapport."""
    sc = cfg["scenarios"]["new_operator"]
    hire_dates = {e["employee_id"]: pd.Timestamp(e["hire_date"]) for e in cfg["employees"]}
    hire = hire_dates[sc["employee_id"]]
    mine = shift_reports[shift_reports["employee_id"] == sc["employee_id"]]
    weeks = (pd.to_datetime(mine["date"]) - hire).dt.days.to_numpy() / 7
    factor = learning_factor(
        weeks, sc["initial_factor"], sc["plateau_weeks"], sc["half_life_weeks"]
    )
    return pd.DataFrame({"report_id": mine["report_id"].to_numpy(), "defect_code": "*",
                         "factor": factor})


# --- Scénario 6 : rush de fin de mois -----------------------------------------


def month_end_days(dates: pd.Series, n_days: int) -> set[pd.Timestamp]:
    """Les n_days derniers jours ouvrés de chaque mois, parmi les dates données.

    Exemple : mars 2024 (vendredi 29 = dernier jour ouvré) -> 27, 28 et 29 mars.
    """
    days = pd.Series(sorted(pd.to_datetime(dates).unique()))
    last = days.groupby(days.dt.to_period("M")).tail(n_days)
    return set(last)


def month_end_factors(cfg: dict, shift_reports: pd.DataFrame) -> pd.DataFrame:
    """Rebut × factor (tous codes) sur tous les rapports des derniers jours ouvrés du mois."""
    sc = cfg["scenarios"]["month_end_rush"]
    rush = month_end_days(shift_reports["date"], sc["last_working_days"])
    ids = shift_reports.loc[pd.to_datetime(shift_reports["date"]).isin(rush), "report_id"]
    return pd.DataFrame({"report_id": ids.to_numpy(), "defect_code": "*", "factor": sc["factor"]})


# --- Scénario 7 : changement de fournisseur -----------------------------------


def supplier_change_factors(cfg: dict, shift_reports: pd.DataFrame) -> pd.DataFrame:
    """Défaut `defect_code` × factor sur les postes `ws_type`, pendant `weeks` semaines."""
    sc = cfg["scenarios"]["supplier_change"]
    ws_type = pd.DataFrame(cfg["workstations"]).set_index("workstation_id")["ws_type"]
    start = pd.Timestamp(sc["start"])
    end = start + pd.Timedelta(weeks=sc["weeks"])
    dates = pd.to_datetime(shift_reports["date"])
    hit = (shift_reports["workstation_id"].map(ws_type) == sc["ws_type"]) & dates.between(
        start, end, inclusive="left"
    )
    return pd.DataFrame({"report_id": shift_reports.loc[hit, "report_id"].to_numpy(),
                         "defect_code": sc["defect_code"], "factor": sc["factor"]})


# --- Scénario 8 : biais d'un contrôleur ---------------------------------------


def controller_bias(cfg: dict) -> dict[str, float]:
    """{employee_id: biais en mm} : toutes les mesures du contrôleur C sont trop hautes."""
    sc = cfg["scenarios"]["controller_bias"]
    return {sc["employee_id"]: sc["bias_mm"]}


# --- Scénario 11 : intervention sans consignation -----------------------------


def no_lockout_exposure(
    cfg: dict,
    maintenance_events: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Événements HSE supplémentaires pour le technicien quand la consignation n'est pas faite.

    Règles :
        - Interventions terminées avec lockout_done = False (tous types).
        - (factor - 1) × technician_rate_per_intervention événements en plus (Poisson),
          pendant l'intervention, tous types d'événements (presqu'accidents compris :
          « machine redémarrée pendant l'intervention »).
        - Ainsi le taux d'événements par intervention est × factor sans consignation.

    Sortie : DataFrame EXPOSURE_COLUMNS (source = "sans_consignation", kind_pool = None).
    """
    sc = cfg["scenarios"]["no_lockout_risk"]
    rate = (sc["factor"] - 1) * cfg["safety"]["technician_rate_per_intervention"]
    team = {e["employee_id"]: e["team"] for e in cfg["employees"]}
    risky = maintenance_events[
        ~maintenance_events["lockout_done"] & (maintenance_events["status"] == "termine")
    ]
    hit = risky.loc[risky.index.repeat(rng.poisson(rate, len(risky)))]
    return pd.DataFrame({
        "occurred_at": _uniform_times(hit["start_at"], hit["end_at"], rng).to_numpy(),
        "shift": hit["technician_id"].map(team).to_numpy(),
        "workstation_id": hit["workstation_id"].to_numpy(),
        "person_id": hit["technician_id"].to_numpy(),
        "source": "sans_consignation",
        "kind_pool": None,
    }, columns=EXPOSURE_COLUMNS).astype({"occurred_at": "datetime64[ns, Europe/Paris]"})


# --- Scénario 12 : détection tardive sans autocontrôle ------------------------


def unmeasured_escape_factor(cfg: dict) -> dict[str, float]:
    """{poste: facteur} : les défauts des postes sans autocontrôle s'échappent plus souvent."""
    sc = cfg["scenarios"]["late_detection_unmeasured"]
    return dict.fromkeys(sc["workstation_ids"], sc["escape_factor"])
