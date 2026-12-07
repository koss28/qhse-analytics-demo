"""Interventions de maintenance (maintenance_events) : pannes, préventif, améliorations.

Une ligne = une intervention d'un technicien sur un poste (docs/data_model.md).

Comment les événements sont produits :
    1. Les « créneaux » d'un poste = ses équipes travaillées (une par rapport shift_reports).
       Une machine ne tombe en panne que lorsqu'elle tourne : le temps compte en heures d'équipe.
    2. Pannes : temps de fonctionnement entre deux pannes ~ Weibull(shape, scale) ;
       après une réparation la machine repart « comme neuve » (processus de renouvellement).
    3. Préventif : toutes les N semaines, à la première équipe du poste après la date prévue.
    4. Améliorations : quelques-unes par an, à des équipes tirées au hasard.
    5. Pour chaque événement : technicien de l'équipe de maintenance en poste, opérateur
       présent sur le poste, durée log-normale, symptôme, action, LOTO, contrôle 1re pièce.

apply_maintenance_downtime() reporte ensuite les arrêts machine dans shift_reports
(downtime_min augmente, qty_produced baisse) : les deux tables restent cohérentes.

Paramètres : bloc `maintenance` de config/plant.yaml.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from qhse.generate.calendar import shift_window
from qhse.generate.reference import DEFAULT_OUTPUT_DIR

# Colonnes dans l'ordre de docs/data_model.md (« photo » n'est pas générée)
MAINTENANCE_COLUMNS = [
    "event_id", "workstation_id", "kind", "status", "reported_by", "start_at", "end_at",
    "machine_stopped", "symptom", "actions", "parts_replaced", "technician_id", "operator_id",
    "lockout_done", "first_piece_check_required",
]

# Flux aléatoire propre à ce module (voir quality.py)
MAINTENANCE_STREAM = 4


# --- Créneaux de travail des postes -------------------------------------------


def workstation_slots(
    cfg: dict,
    shift_reports: pd.DataFrame,
    all_workstations: bool = False,
) -> pd.DataFrame:
    """Équipes travaillées par les postes qui ont des pannes (ws_type dans failure_weibull).

    Entrée :
        cfg : configuration ; shift_reports : table de build_shift_reports().
        all_workstations : True -> tous les postes, contrôle compris (exposition HSE).

    Sortie :
        DataFrame [workstation_id, ws_type, report_id, employee_id, date, shift,
        slot_start, slot_end, slot_hours], trié par poste puis chronologiquement.
        Un poste de production a un seul rapport par équipe (titulaire OU remplaçant).
    """
    ws_type = pd.DataFrame(cfg["workstations"]).set_index("workstation_id")["ws_type"]
    df = shift_reports.assign(ws_type=shift_reports["workstation_id"].map(ws_type))
    if not all_workstations:
        df = df[df["ws_type"].isin(list(cfg["maintenance"]["failure_weibull"]))]

    windows = {
        (d, s): shift_window(pd.Timestamp(d), s, cfg["shifts"]["hours"])
        for d, s in df[["date", "shift"]].drop_duplicates().itertuples(index=False)
    }
    keys = list(zip(df["date"], df["shift"]))
    df = df.assign(
        slot_start=[windows[k][0] for k in keys],
        slot_end=[windows[k][1] for k in keys],
    )
    df["slot_hours"] = (df["slot_end"] - df["slot_start"]).dt.total_seconds() / 3600
    columns = ["workstation_id", "ws_type", "report_id", "employee_id", "date", "shift",
               "slot_start", "slot_end", "slot_hours"]
    return df.sort_values(["workstation_id", "report_id"], ignore_index=True)[columns]


# --- Moments des événements ---------------------------------------------------


def failure_positions(
    slot_hours: np.ndarray,
    shape: float,
    scale_h: float,
    rng: np.random.Generator,
) -> list[tuple[int, float]]:
    """Moments des pannes d'UN poste, en temps de fonctionnement.

    Règles :
        - Temps entre deux pannes ~ Weibull(shape) × scale_h (en heures de fonctionnement).
        - Les créneaux sont mis bout à bout : le créneau i couvre les heures
          [cumul[i] - h[i], cumul[i]). Une panne au temps t tombe dans le créneau qui contient t.
        - Après une panne, le compteur repart de ce moment (machine réparée = comme neuve).

    Entrée :
        slot_hours : durée de chaque créneau, en heures, dans l'ordre chronologique.
        shape, scale_h : paramètres de Weibull.
        rng : générateur numpy.

    Sortie :
        liste de (indice du créneau, heures écoulées depuis le début du créneau).

    Exemple :
        3 créneaux de 8 h, une panne tirée à t = 10 h -> (1, 2.0) : 2 h après le début du 2e.
    """
    cumulative = np.cumsum(slot_hours)
    total = cumulative[-1] if len(cumulative) else 0.0
    positions = []
    t = scale_h * rng.weibull(shape)
    while t < total:
        i = int(np.searchsorted(cumulative, t, side="right"))  # 1er créneau qui finit après t
        positions.append((i, float(t - (cumulative[i] - slot_hours[i]))))
        t += scale_h * rng.weibull(shape)
    return positions


def preventive_positions(
    slot_dates: pd.Series,
    every_weeks: int,
    rng: np.random.Generator,
) -> list[int]:
    """Créneaux des maintenances préventives d'UN poste.

    Règles :
        - Décalage propre au poste : 0 à every_weeks × 7 jours (sinon tous les postes
          auraient leur préventif le même jour, impossible pour l'équipe de maintenance).
        - Dates prévues : 1er jour + décalage + k × every_weeks semaines + 0 à 4 jours
          (aléas du planning), k = 0, 1, 2…, jusqu'à la fin de la période.
        - Intervention à la première équipe du poste à partir de la date prévue ;
          une seule intervention par créneau.

    Entrée :
        slot_dates : date de chaque créneau (ordre chronologique).
        every_weeks : périodicité en semaines.
        rng : générateur numpy.

    Sortie :
        liste d'indices de créneaux, croissants, sans doublon.
    """
    dates = pd.to_datetime(slot_dates).reset_index(drop=True)
    if dates.empty:
        return []
    first, last = dates.iloc[0], dates.iloc[-1]
    first = first + pd.Timedelta(days=int(rng.integers(0, every_weeks * 7)))
    n_planned = max(0, int((last - first).days // (7 * every_weeks)) + 1)
    positions = []
    for k in range(n_planned):
        planned = first + pd.Timedelta(weeks=k * every_weeks, days=int(rng.integers(0, 5)))
        i = int(np.searchsorted(dates.to_numpy(), planned.to_datetime64(), side="left"))
        if i < len(dates) and (not positions or i > positions[-1]):
            positions.append(i)
    return positions


# --- Construction de la table -------------------------------------------------


def _weighted_choice(weights: dict[str, float], size: int, rng: np.random.Generator) -> np.ndarray:
    """size tirages dans les clés de `weights`, au prorata des poids."""
    keys = list(weights)
    p = np.array([weights[k] for k in keys], dtype=float)
    return rng.choice(keys, size=size, p=p / p.sum())


def _technicians_by_team(cfg: dict) -> dict[str, list[str]]:
    """Techniciens de maintenance par équipe : {"matin": [...], "apres_midi": [...]}."""
    teams: dict[str, list[str]] = {}
    for e in cfg["employees"]:
        if e["role"] == "maintenance":
            teams.setdefault(e["team"], []).append(e["employee_id"])
    return teams


def build_maintenance_events(
    cfg: dict,
    shift_reports: pd.DataFrame,
    seed: int = 42,
    mtbf_factor: dict[str, float] | None = None,
) -> pd.DataFrame:
    """Assemble la table maintenance_events.

    Règles (en plus de celles des fonctions ci-dessus) :
        - Panne : début d'intervention = moment de la panne + Exp(response_mean_min) ;
          reported_by = opérateur du créneau (bouton « Signaler une panne ») ; symptôme tiré.
        - Préventif : début 30 min après le début de l'équipe ; amélioration : moment au hasard
          dans l'équipe. Pas de reported_by, pas de symptôme.
        - operator_id = opérateur du créneau (présent sur le poste).
        - Durée ~ log-normale(médiane, sigma) par type ; end_at = start_at + durée (à la minute).
        - Technicien : équipe de maintenance du matin si l'intervention commence avant 13 h,
          sinon de l'après-midi ; un des deux techniciens au hasard.
        - Action tirée selon le type ; parts_replaced = pièce de rechange si action =
          remplacement_piece. machine_stopped et lockout_done : tirages selon le type.
        - first_piece_check_required si action dans first_piece_check_actions
          ou symptôme = precision.
        - status = termine ; en_cours (sans end_at) si l'intervention dépasse la fin des données.

    Entrée :
        cfg : configuration ; shift_reports : table de build_shift_reports() ; seed : graine.
        mtbf_factor : scénarios, {workstation_id: facteur} appliqué à scale_h
            (0,5 -> pannes deux fois plus fréquentes) ; None = usine « normale ».

    Sortie :
        DataFrame avec exactement les colonnes MAINTENANCE_COLUMNS,
        event_id = 1, 2, 3… dans l'ordre de start_at.
    """
    mtbf_factor = mtbf_factor or {}
    rng = np.random.default_rng([seed, MAINTENANCE_STREAM])
    params = cfg["maintenance"]
    slots = workstation_slots(cfg, shift_reports)
    years = cfg["period"]["years"]

    # A. Moments : (indice de créneau dans `slots`, heures depuis le début, type)
    picks = []
    for ws_id, group in slots.groupby("workstation_id", sort=True):
        ws_type = group["ws_type"].iloc[0]
        index = group.index.to_numpy()
        weibull = params["failure_weibull"][ws_type]
        scale_h = weibull["scale_h"] * mtbf_factor.get(ws_id, 1.0)
        for i, hours in failure_positions(
            group["slot_hours"].to_numpy(), weibull["shape"], scale_h, rng
        ):
            delay_h = rng.exponential(params["response_mean_min"]) / 60
            picks.append((index[i], hours + delay_h, "panne"))
        every_weeks = params["preventive_every_weeks"][ws_type]
        for i in preventive_positions(group["date"], every_weeks, rng):
            picks.append((index[i], 0.5, "preventif"))
        n_improvements = rng.poisson(params["amelioration_per_year"] * years)
        for i in rng.integers(0, len(group), size=n_improvements):
            picks.append((index[i], rng.uniform(0, group["slot_hours"].iloc[i]), "amelioration"))

    picked = slots.loc[[p[0] for p in picks]].reset_index(drop=True)
    kind = np.array([p[2] for p in picks])
    offset_h = np.array([p[1] for p in picks])
    n = len(picked)

    # B. Heures de début et de fin
    start_at = (picked["slot_start"] + pd.to_timedelta(offset_h, unit="h")).dt.floor("min")
    duration_min = np.empty(n)
    for k, d in params["duration_min"].items():
        mask = kind == k
        duration_min[mask] = d["median"] * np.exp(rng.normal(0, d["sigma"], mask.sum()))
    end_at = (start_at + pd.to_timedelta(np.round(duration_min), unit="min")).dt.floor("min")

    # C. Contenu de l'intervention
    symptom = np.where(kind == "panne", _weighted_choice(params["symptom_weights"], n, rng), "")
    actions = np.empty(n, dtype=object)
    for k, weights in params["action_weights"].items():
        mask = kind == k
        actions[mask] = _weighted_choice(weights, mask.sum(), rng)
    parts_replaced = np.where(
        actions == "remplacement_piece", rng.choice(params["spare_parts"], size=n), ""
    )
    stopped = rng.random(n) < pd.Series(kind).map(params["machine_stopped_prob"]).to_numpy()
    lockout = rng.random(n) < pd.Series(kind).map(params["lockout_prob"]).to_numpy()
    first_piece = np.isin(actions, params["first_piece_check_actions"]) | (symptom == "precision")

    # D. Personnes : technicien selon l'heure, opérateur du créneau
    teams = _technicians_by_team(cfg)
    team = np.where(start_at.dt.hour < 13, "matin", "apres_midi")
    technician = [str(rng.choice(teams[t])) for t in team]

    df = pd.DataFrame({
        "workstation_id": picked["workstation_id"],
        "kind": kind,
        "status": "termine",
        "reported_by": np.where(kind == "panne", picked["employee_id"], None),
        "start_at": start_at,
        "end_at": end_at,
        "machine_stopped": stopped,
        "symptom": symptom,
        "actions": actions.astype(str),
        "parts_replaced": parts_replaced,
        "technician_id": technician,
        "operator_id": picked["employee_id"],
        "lockout_done": lockout,
        "first_piece_check_required": first_piece,
    })

    # E. Fin des données : une intervention pas terminée reste « en cours »
    data_end = slots["slot_end"].max()
    df = df[df["start_at"] < data_end].copy()
    open_ = df["end_at"] > data_end
    df.loc[open_, "status"] = "en_cours"
    df.loc[open_, "end_at"] = pd.NaT

    df = df.sort_values(["start_at", "workstation_id"], ignore_index=True)
    df["event_id"] = np.arange(1, len(df) + 1)
    return df[MAINTENANCE_COLUMNS]


def add_maintenance_events(events: pd.DataFrame, extra: pd.DataFrame) -> pd.DataFrame:
    """Ajoute des interventions (scénarios) et renumérote event_id dans l'ordre de start_at.

    Entrée :
        events : table de build_maintenance_events().
        extra : nouvelles interventions, colonnes MAINTENANCE_COLUMNS sauf event_id.

    Sortie :
        DataFrame avec exactement les colonnes MAINTENANCE_COLUMNS, event_id = 1, 2, 3…
    """
    df = pd.concat([events.drop(columns="event_id"), extra], ignore_index=True)
    df = df.sort_values(["start_at", "workstation_id"], ignore_index=True)
    df["event_id"] = np.arange(1, len(df) + 1)
    return df[MAINTENANCE_COLUMNS]


# --- Arrêts reportés dans shift_reports ---------------------------------------


def apply_maintenance_downtime(
    cfg: dict,
    shift_reports: pd.DataFrame,
    events: pd.DataFrame,
) -> pd.DataFrame:
    """Ajoute les arrêts machine des interventions aux rapports « Fin de poste ».

    Règles :
        - Seules les interventions avec machine_stopped = True arrêtent la production.
        - Arrêt compté de start_at à end_at (en_cours : jusqu'à la fin de l'équipe) ;
          simplification : le délai d'arrivée du technicien n'est pas compté.
        - Minutes d'arrêt d'un rapport += chevauchement [start_at, end_at] ∩ son équipe,
          plafonné à la durée nette (net_hours_per_shift).
        - qty_produced est réduite au prorata du temps perdu :
          qty × (temps net - nouvel arrêt) / (temps net - ancien arrêt).

    Entrée :
        cfg : configuration ; shift_reports : table de build_shift_reports() ;
        events : table de build_maintenance_events().

    Sortie :
        copie de shift_reports, mêmes colonnes et mêmes lignes, downtime_min et
        qty_produced mis à jour.
    """
    net_min = cfg["production"]["net_hours_per_shift"] * 60
    slots = workstation_slots(cfg, shift_reports)
    slots_by_ws = dict(tuple(slots.groupby("workstation_id")))
    extra = pd.Series(0.0, index=shift_reports["report_id"].to_numpy())

    stops = events[events["machine_stopped"]]
    for ws_id, start, end in zip(stops["workstation_id"], stops["start_at"], stops["end_at"]):
        ws_slots = slots_by_ws[ws_id]
        if pd.isna(end):
            end = ws_slots["slot_end"].max()
        overlap_start = ws_slots["slot_start"].where(ws_slots["slot_start"] > start, start)
        overlap_end = ws_slots["slot_end"].where(ws_slots["slot_end"] < end, end)
        minutes = (overlap_end - overlap_start).dt.total_seconds() / 60
        hit = minutes > 0
        extra.loc[ws_slots.loc[hit, "report_id"].to_numpy()] += minutes[hit].to_numpy()

    out = shift_reports.copy()
    old_dt = out["downtime_min"].to_numpy(dtype=float)
    added = extra.loc[out["report_id"].to_numpy()].to_numpy()
    new_dt = np.minimum(old_dt + np.round(added), net_min)
    remaining_before = net_min - old_dt
    ratio = np.divide(
        net_min - new_dt, remaining_before, out=np.zeros_like(new_dt), where=remaining_before > 0
    )
    out["qty_produced"] = np.round(out["qty_produced"].to_numpy() * ratio).astype(int)
    out["downtime_min"] = new_dt.astype(int)
    return out


def write_maintenance_csv(
    df: pd.DataFrame,
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
) -> Path:
    """Écrit <output_dir>/maintenance_events.csv (UTF-8, sans index) et renvoie le chemin."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "maintenance_events.csv"
    df.to_csv(path, index=False, encoding="utf-8")
    return path
