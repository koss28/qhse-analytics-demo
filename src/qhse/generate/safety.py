"""Santé-sécurité (safety_events) : situations dangereuses, presqu'accidents, accidents.

Une ligne = un événement HSE (docs/data_model.md).

Comment les événements sont produits :
    1. Exposition des opérateurs et contrôleurs : chaque rapport « Fin de poste »
       (une personne, une équipe, un poste) peut donner des événements :
       nombre ~ Poisson(base_rate_per_shift × risque du type de poste).
    2. Exposition des techniciens : chaque intervention de maintenance peut donner un
       événement (probabilité technician_rate_per_intervention), pendant l'intervention.
    3. Type : pyramide de Bird (kind_weights) ; blessure (partie du corps, nature),
       gravité, jours perdus selon le type.
    4. Saisie : l'opérateur ne déclare lui-même que les situations dangereuses,
       le reste est saisi par le service HSE.
    5. linked_maintenance_id : intervention sur le même poste à ± link_window_hours.

Situation « normale » : l'heure dans l'équipe et le jour de la semaine n'ont pas d'effet ;
les scénarios agissent via extra_exposure (voir scenarios.py, pipeline.py).
Paramètres : bloc `safety` de config/plant.yaml.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from qhse.generate.calendar import shift_window
from qhse.generate.reference import DEFAULT_OUTPUT_DIR

# Colonnes dans l'ordre de docs/data_model.md
SAFETY_COLUMNS = [
    "event_id", "occurred_at", "shift", "reported_by", "workstation_id", "kind",
    "description", "victim_id", "body_part", "injury_nature", "severity", "days_lost",
    "linked_maintenance_id", "immediate_actions", "witnesses", "root_cause_analysis",
]

# Flux aléatoire propre à ce module (voir quality.py)
SAFETY_STREAM = 5

# Textes (français) : descriptions des événements sans blessure, libellés, actions immédiates
NO_INJURY_DESCRIPTIONS = {
    "situation_dangereuse": [
        "Carter de protection mal fixé",
        "Huile au sol près du poste",
        "Bac à copeaux débordant",
        "Arrêt d'urgence difficile d'accès",
        "Éclairage insuffisant sur le poste",
        "Câble au sol dans une zone de passage",
    ],
    "presqu_accident": [
        "Pièce éjectée de la machine, personne touchée",
        "Chute d'un outil évitée de justesse",
        "Glissade sans chute sur une flaque d'huile",
        "Barre ripée au chargement, main retirée à temps",
    ],
}
BODY_PART_LABELS = {
    "main_doigt": "main / doigt", "oeil": "œil", "bras": "bras", "dos": "dos",
    "pied": "pied", "jambe": "jambe", "tete": "tête", "autre": "autre partie du corps",
}
INJURY_LABELS = {
    "coupure": "Coupure", "contusion": "Contusion",
    "pincement_ecrasement": "Pincement / écrasement", "lombalgie_tms": "Douleur (lombalgie, TMS)",
    "brulure": "Brûlure", "corps_etranger": "Corps étranger", "autre": "Blessure",
}
IMMEDIATE_ACTIONS = {
    "situation_dangereuse": "Zone balisée, chef d'atelier prévenu",
    "presqu_accident": "Analyse flash avec l'équipe",
    "soins": "Soins à l'infirmerie",
    "accident_sans_arret": "Soins, retour au poste",
    "accident_arret": "Évacuation, déclaration d'accident du travail",
}


# --- Exposition ---------------------------------------------------------------


def operator_exposure_events(
    cfg: dict,
    shift_reports: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Événements pendant les équipes des opérateurs et contrôleurs (sans le type).

    Règles :
        - Nombre par rapport ~ Poisson(base_rate_per_shift × risk_by_ws_type[type du poste]).
        - Moment : uniforme dans l'équipe (pas d'effet fin d'équipe dans la situation normale).
        - Personne exposée = employee_id du rapport ; shift = shift du rapport.

    Entrée :
        cfg : configuration ; shift_reports : table de build_shift_reports() ; rng.

    Sortie :
        DataFrame [occurred_at, shift, workstation_id, person_id, source = "poste"].
    """
    params = cfg["safety"]
    ws_type = pd.DataFrame(cfg["workstations"]).set_index("workstation_id")["ws_type"]
    risk = shift_reports["workstation_id"].map(ws_type).map(params["risk_by_ws_type"])
    counts = rng.poisson(params["base_rate_per_shift"] * risk.to_numpy())

    hit = shift_reports.loc[shift_reports.index.repeat(counts)].reset_index(drop=True)
    windows = {
        (d, s): shift_window(pd.Timestamp(d), s, cfg["shifts"]["hours"])
        for d, s in hit[["date", "shift"]].drop_duplicates().itertuples(index=False)
    }
    occurred = []
    for d, s in zip(hit["date"], hit["shift"]):
        start, end = windows[(d, s)]
        occurred.append(start + (end - start) * rng.random())
    return pd.DataFrame({
        "occurred_at": pd.Series(occurred, dtype="datetime64[ns, Europe/Paris]").dt.floor("min"),
        "shift": hit["shift"],
        "workstation_id": hit["workstation_id"],
        "person_id": hit["employee_id"],
        "source": "poste",
    })


def technician_exposure_events(
    cfg: dict,
    maintenance_events: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Événements pendant les interventions de maintenance (victime possible = technicien).

    Règles :
        - Chaque intervention terminée : un événement avec la probabilité
          technician_rate_per_intervention, à un moment uniforme entre start_at et end_at.
        - shift = équipe du technicien (team) ; poste = poste de l'intervention.

    Sortie : mêmes colonnes que operator_exposure_events, source = "maintenance".
    """
    params = cfg["safety"]
    team = {e["employee_id"]: e["team"] for e in cfg["employees"]}
    done = maintenance_events[maintenance_events["status"] == "termine"]
    hit = done[rng.random(len(done)) < params["technician_rate_per_intervention"]]
    occurred = hit["start_at"] + (hit["end_at"] - hit["start_at"]) * rng.random(len(hit))
    return pd.DataFrame({
        "occurred_at": occurred.dt.floor("min").to_numpy(),
        "shift": hit["technician_id"].map(team).to_numpy(),
        "workstation_id": hit["workstation_id"].to_numpy(),
        "person_id": hit["technician_id"].to_numpy(),
        "source": "maintenance",
    }).astype({"occurred_at": "datetime64[ns, Europe/Paris]"})


# --- Lien avec la maintenance -------------------------------------------------


def link_maintenance(
    incidents: pd.DataFrame,
    maintenance_events: pd.DataFrame,
    window_hours: float,
) -> pd.Series:
    """linked_maintenance_id : intervention sur le même poste autour de l'événement.

    Règles :
        - Candidates : interventions du même poste avec
          start_at - window ≤ occurred_at ≤ end_at + window
          (end_at absent = intervention en cours -> start_at + window).
        - S'il y en a plusieurs : celle dont le début est le plus proche de l'événement.
        - Aucune : valeur manquante (<NA>).

    Entrée :
        incidents : DataFrame avec workstation_id et occurred_at.
        maintenance_events : table de build_maintenance_events().
        window_hours : demi-largeur de la fenêtre, en heures.

    Sortie :
        Series d'entiers nullable (Int64), alignée sur l'index de `incidents`.

    Exemple :
        Panne sur M07 de 10:00 à 11:30, coupure sur M07 le lendemain à 09:00
        -> liée (moins de 24 h après la fin de l'intervention).
    """
    window = pd.Timedelta(hours=window_hours)
    end = maintenance_events["end_at"].fillna(maintenance_events["start_at"])
    by_ws = dict(tuple(maintenance_events.assign(_end=end).groupby("workstation_id")))
    linked = pd.Series(pd.NA, index=incidents.index, dtype="Int64")
    keys = zip(incidents.index, incidents["workstation_id"], incidents["occurred_at"])
    for idx, ws_id, t in keys:
        candidates = by_ws.get(ws_id)
        if candidates is None:
            continue
        in_window = (candidates["start_at"] - window <= t) & (t <= candidates["_end"] + window)
        near = candidates[in_window]
        if not near.empty:
            closest = (near["start_at"] - t).abs().idxmin()
            linked[idx] = int(near.loc[closest, "event_id"])
    return linked


# --- Construction de la table -------------------------------------------------


def _weighted_choice(weights: dict, size: int, rng: np.random.Generator) -> np.ndarray:
    """size tirages dans les clés de `weights`, au prorata des poids."""
    keys = list(weights)
    p = np.array([weights[k] for k in keys], dtype=float)
    return np.array(keys, dtype=object)[rng.choice(len(keys), size=size, p=p / p.sum())]


def describe_incidents(cfg: dict, exposure: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Complète des événements d'exposition : type, victime, blessure, gravité, textes.

    Règles :
        - kind ~ kind_weights (pyramide de Bird).
        - Types avec blessure (injury_kinds) : victim_id = personne exposée,
          body_part ~ body_part_weights, injury_nature ~ injury_nature_weights
          (« oeil » -> corps_etranger). Sinon : pas de victime ni de blessure.
        - reported_by : la personne elle-même pour self_reported_kinds, sinon le service HSE.
        - severity ~ severity_weights[kind].
        - days_lost : accident_arret -> log-normale(median, sigma), au moins 1 ;
          accident_sans_arret et soins -> 0 ; autres -> vide.
        - Textes : description, immediate_actions ; root_cause_analysis pour accident_arret
          (arbre des causes) ; witnesses vide.

    Entrée :
        cfg : configuration ; exposure : sortie des fonctions *_exposure_events ; rng.
            Colonne facultative kind_pool : liste des types permis pour la ligne
            (tirage restreint, au prorata de kind_weights) ou None.

    Sortie :
        DataFrame avec toutes les colonnes de SAFETY_COLUMNS sauf event_id
        et linked_maintenance_id, même ordre de lignes que `exposure`.
    """
    params = cfg["safety"]
    n = len(exposure)
    hse = next(e["employee_id"] for e in cfg["employees"] if e["role"] == "hse")

    kind = _weighted_choice(params["kind_weights"], n, rng)
    # Scénarios : certaines expositions ne donnent que certains types (kind_pool)
    if "kind_pool" in exposure.columns:
        # Après concat, les lignes sans restriction ont NaN : on ne garde que les listes
        pools = [tuple(p) if isinstance(p, (list, tuple)) else None for p in exposure["kind_pool"]]
        # dict.fromkeys et pas set() : un set de textes change d'ordre à chaque lancement de
        # Python (hachage aléatoire), donc le tirage aussi -> ordre d'apparition, reproductible
        for pool in dict.fromkeys(p for p in pools if p is not None):
            mask = np.array([p == pool for p in pools])
            restricted = {k: params["kind_weights"][k] for k in pool}
            kind[mask] = _weighted_choice(restricted, mask.sum(), rng)
    injured = np.isin(kind, params["injury_kinds"])
    body = np.where(injured, _weighted_choice(params["body_part_weights"], n, rng), None)
    nature = np.where(injured, _weighted_choice(params["injury_nature_weights"], n, rng), None)
    nature = np.where(body == "oeil", "corps_etranger", nature)

    severity = np.zeros(n, dtype=int)
    for k, weights in params["severity_weights"].items():
        mask = kind == k
        severity[mask] = _weighted_choice(weights, mask.sum(), rng).astype(int)

    days = params["days_lost"]
    lost = np.maximum(1, np.round(days["median"] * np.exp(rng.normal(0, days["sigma"], n))))
    days_lost = pd.Series(pd.NA, index=range(n), dtype="Int64")
    days_lost[kind == "accident_arret"] = lost[kind == "accident_arret"].astype(int)
    days_lost[np.isin(kind, ["accident_sans_arret", "soins"])] = 0

    description = []
    for k, b, nat in zip(kind, body, nature):
        if k in NO_INJURY_DESCRIPTIONS:
            description.append(str(rng.choice(NO_INJURY_DESCRIPTIONS[k])))
        else:
            description.append(f"{INJURY_LABELS[nat]} ({BODY_PART_LABELS[b]})")

    self_reported = np.isin(kind, params["self_reported_kinds"])
    person = exposure["person_id"].to_numpy()
    return pd.DataFrame({
        "occurred_at": exposure["occurred_at"].to_numpy(),
        "shift": exposure["shift"].to_numpy(),
        "reported_by": np.where(self_reported, person, hse),
        "workstation_id": exposure["workstation_id"].to_numpy(),
        "kind": kind.astype(str),
        "description": description,
        "victim_id": np.where(injured, person, None),
        "body_part": body,
        "injury_nature": nature,
        "severity": severity,
        "days_lost": days_lost,
        "immediate_actions": [IMMEDIATE_ACTIONS[k] for k in kind],
        "witnesses": "",
        "root_cause_analysis": np.where(kind == "accident_arret", "Arbre des causes réalisé", ""),
    }).astype({"occurred_at": "datetime64[ns, Europe/Paris]"})


def build_safety_events(
    cfg: dict,
    shift_reports: pd.DataFrame,
    maintenance_events: pd.DataFrame,
    seed: int = 42,
    extra_exposure: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Assemble la table safety_events.

    Entrée :
        cfg : configuration (load_plant_config()).
        shift_reports : table de build_shift_reports().
        maintenance_events : table de build_maintenance_events().
        seed : graine.
        extra_exposure : expositions supplémentaires des scénarios, mêmes colonnes que
            operator_exposure_events (+ kind_pool facultatif) ; None = usine « normale ».

    Sortie :
        DataFrame avec exactement les colonnes SAFETY_COLUMNS,
        event_id = 1, 2, 3… dans l'ordre de occurred_at.
    """
    rng = np.random.default_rng([seed, SAFETY_STREAM])
    exposure = pd.concat(
        [
            operator_exposure_events(cfg, shift_reports, rng),
            technician_exposure_events(cfg, maintenance_events, rng),
            extra_exposure,
        ],
        ignore_index=True,
    )
    df = describe_incidents(cfg, exposure, rng)
    df["linked_maintenance_id"] = link_maintenance(
        df, maintenance_events, cfg["safety"]["link_window_hours"]
    )
    df = df.sort_values(["occurred_at", "workstation_id"], ignore_index=True)
    df["event_id"] = np.arange(1, len(df) + 1)
    return df[SAFETY_COLUMNS]


def write_safety_csv(
    df: pd.DataFrame,
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
) -> Path:
    """Écrit <output_dir>/safety_events.csv (UTF-8, sans index) et renvoie le chemin."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "safety_events.csv"
    df.to_csv(path, index=False, encoding="utf-8")
    return path
