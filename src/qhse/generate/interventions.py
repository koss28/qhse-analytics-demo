"""Interventions de l'opérateur pendant l'équipe (operator_interventions) : cases à cocher.

Une ligne = un rapport « Fin de poste » × un type d'intervention (docs/data_model.md).
Types : changement_outil, reglage, changement_serie, nettoyage, autre.

D'où vient chaque type :
    - changement_serie : DÉDUIT de shift_reports — la pièce du poste change par rapport à
      l'équipe précédente sur ce poste. Pas de tirage : les deux tables restent cohérentes.
    - changement_outil : chaque outil a une durée de vie (en équipes travaillées sur le poste) ;
      quand elle est atteinte, l'opérateur change l'outil et un nouvel outil commence.
      Ce compteur « équipes depuis le dernier changement » sert au scénario 10.
    - reglage, nettoyage, autre : tirages au hasard, probabilités dans config (bloc interventions).

Seuls les postes de production ont des interventions (pas le contrôle).
"""

from pathlib import Path

import numpy as np
import pandas as pd

from qhse.generate.reference import DEFAULT_OUTPUT_DIR

# Colonnes dans l'ordre de docs/data_model.md
INTERVENTION_COLUMNS = ["report_id", "kind", "detail"]

# Ordre d'affichage des types dans une même équipe
KIND_ORDER = ["changement_serie", "changement_outil", "reglage", "nettoyage", "autre"]

# Flux aléatoire propre à ce module (voir quality.py)
INTERVENTION_STREAM = 3


def tool_change_flags(
    n_shifts: int,
    mean_life: float,
    cv: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """Équipes où l'outil est changé, sur UN poste, équipe après équipe.

    Règles :
        - Durée de vie d'un outil ~ Gamma(moyenne = mean_life, CV = cv), arrondie, au moins 1.
          (Gamma : forme = 1/cv², échelle = mean_life × cv² ; toujours positive.)
        - Au départ, l'outil en place a déjà servi : il lui reste entre 1 et sa durée de vie
          (sinon tous les postes changeraient l'outil le même jour).
        - L'équipe où la vie restante tombe à 0 : changement (True), nouvel outil tiré.

    Entrée :
        n_shifts : nombre d'équipes travaillées sur le poste, dans l'ordre chronologique.
        mean_life : durée de vie moyenne, en équipes.
        cv : coefficient de variation de la durée de vie.
        rng : générateur numpy.

    Sortie :
        tableau booléen de longueur n_shifts.

    Exemple :
        mean_life = 6, cv = 0 -> un changement toutes les 6 équipes exactement
        (le premier entre la 1re et la 6e équipe).
    """
    def draw_life() -> int:
        if cv == 0:
            return max(1, round(mean_life))
        shape = 1 / cv**2
        return max(1, round(rng.gamma(shape, mean_life / shape)))

    flags = np.zeros(n_shifts, dtype=bool)
    remaining = int(rng.integers(1, draw_life() + 1))  # outil déjà entamé au départ
    for i in range(n_shifts):
        remaining -= 1
        if remaining == 0:
            flags[i] = True
            remaining = draw_life()
    return flags


def last_day_of_week(dates: pd.Series) -> pd.Series:
    """True si la date est le dernier jour ouvré de sa semaine (souvent le vendredi).

    Entrée : dates de travail (datetime.date, texte ou Timestamp), avec répétitions possibles.
    Sortie : Series booléenne alignée sur `dates`.

    Exemple : semaine avec vendredi férié -> le jeudi est le dernier jour ouvré.
    """
    ts = pd.to_datetime(dates)
    days = pd.Series(sorted(ts.unique()))
    week = days.dt.isocalendar().week.astype(int) + 100 * days.dt.isocalendar().year.astype(int)
    is_last = week != week.shift(-1)  # la journée suivante est dans une autre semaine
    return ts.map(dict(zip(days, is_last))).astype(bool)


def build_operator_interventions(
    cfg: dict,
    shift_reports: pd.DataFrame,
    seed: int = 42,
) -> pd.DataFrame:
    """Assemble la table operator_interventions.

    Entrée :
        cfg : configuration (load_plant_config()).
        shift_reports : table produite par build_shift_reports().
        seed : graine.

    Sortie :
        DataFrame avec exactement les colonnes INTERVENTION_COLUMNS,
        triée par report_id puis type (ordre KIND_ORDER).
        detail : « AX-1042 -> GO-2010 » pour un changement de série, vide sinon.
    """
    rng = np.random.default_rng([seed, INTERVENTION_STREAM])
    params = cfg["interventions"]
    ws_type = pd.DataFrame(cfg["workstations"]).set_index("workstation_id")["ws_type"]

    # A. Rapports des postes de production, dans l'ordre chronologique (report_id croissant)
    reports = shift_reports.assign(ws_type=shift_reports["workstation_id"].map(ws_type))
    reports = reports[reports["ws_type"] != "controle"].sort_values("report_id")
    rows = []

    # B. Par poste : changement de série (pièce différente de l'équipe précédente) et d'outil
    for ws_id, group in reports.groupby("workstation_id", sort=True):
        previous_part = group["part_ref"].shift(1)
        changed = previous_part.notna() & (group["part_ref"] != previous_part)
        for report_id, old, new in zip(
            group.loc[changed, "report_id"], previous_part[changed], group.loc[changed, "part_ref"]
        ):
            rows.append({"report_id": report_id, "kind": "changement_serie",
                         "detail": f"{old} -> {new}"})

        mean_life = params["tool_life_shifts"].get(ws_type[ws_id])
        if mean_life:
            flags = tool_change_flags(len(group), mean_life, params["tool_life_cv"], rng)
            for report_id in group["report_id"].to_numpy()[flags]:
                rows.append({"report_id": report_id, "kind": "changement_outil", "detail": ""})

    # C. Réglage, nettoyage, autre : un tirage par rapport
    n = len(reports)
    reglage = rng.random(n) < reports["ws_type"].map(params["reglage_prob"]).to_numpy()
    p_clean = np.where(
        last_day_of_week(reports["date"]).to_numpy(),
        params["nettoyage_end_of_week_prob"],
        params["nettoyage_prob"],
    )
    nettoyage = rng.random(n) < p_clean
    autre = rng.random(n) < params["autre_prob"]
    for kind, mask in (("reglage", reglage), ("nettoyage", nettoyage), ("autre", autre)):
        for report_id in reports["report_id"].to_numpy()[mask]:
            rows.append({"report_id": report_id, "kind": kind, "detail": ""})

    # D. Tri : par rapport, puis dans l'ordre logique des types
    df = pd.DataFrame(rows, columns=INTERVENTION_COLUMNS)
    df["kind"] = pd.Categorical(df["kind"], categories=KIND_ORDER, ordered=True)
    df = df.sort_values(["report_id", "kind"], ignore_index=True)
    df["kind"] = df["kind"].astype(str)
    return df


def write_interventions_csv(
    df: pd.DataFrame,
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
) -> Path:
    """Écrit <output_dir>/operator_interventions.csv (UTF-8, sans index) et renvoie le chemin."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "operator_interventions.csv"
    df.to_csv(path, index=False, encoding="utf-8")
    return path
