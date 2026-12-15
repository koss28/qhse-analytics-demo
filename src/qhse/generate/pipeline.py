"""Chaîne complète de génération : toutes les tables, dans le bon ordre, avec les scénarios.

Ordre (chaque étape a besoin des précédentes) :
    1. référentiels (plant.yaml)
    2. shift_reports                       qui travaille où, combien
    3. maintenance_events                  pannes (M12 plus fréquentes), préventif, casses M07
    4. arrêts de maintenance -> shift_reports (downtime_min ↑, qty_produced ↓)
    5. operator_interventions              changements d'outil, de série…
    6. defect_counts, measurements         rebut et cotes (scénarios 1, 2, 5–8, 10, 12)
    7. safety_events                       exposition normale + scénarios 3, 4, 11
    8. journal du contrôleur qualité production : red_list, control_checks, audit_remeasures,
       hold_decisions, corrective_actions (scénario 13) ; flux aléatoire à part, en dernier :
       les tables 1–7 sont les mêmes avec ou sans lui

with_scenarios=False donne l'usine « normale » (utile pour comparer et pour les tests).
"""

from pathlib import Path

import numpy as np
import pandas as pd

from qhse.generate import scenarios as sc
from qhse.generate.control_journal import build_control_journal
from qhse.generate.interventions import build_operator_interventions
from qhse.generate.maintenance import (
    add_maintenance_events,
    apply_maintenance_downtime,
    build_maintenance_events,
)
from qhse.generate.quality import build_defect_counts, build_measurements
from qhse.generate.reference import DEFAULT_OUTPUT_DIR, build_reference_tables
from qhse.generate.safety import build_safety_events
from qhse.generate.shift_reports import build_shift_reports

# Flux aléatoires (voir quality.py) : scénarios, journal du contrôleur
SCENARIO_STREAM = 6
CONTROL_STREAM = 7


def generate_all(cfg: dict, seed: int = 42, with_scenarios: bool = True) -> dict[str, pd.DataFrame]:
    """Génère toutes les tables de l'usine.

    Entrée :
        cfg : configuration (load_plant_config()).
        seed : graine unique pour toute la chaîne (même seed = mêmes données).
        with_scenarios : appliquer les scénarios du bloc cfg["scenarios"] (ceux qui y figurent).

    Sortie :
        dict {nom de table: DataFrame} : référentiels, puis shift_reports, maintenance_events,
        operator_interventions, defect_counts, measurements, safety_events, puis le journal du
        contrôleur (red_list, control_checks, audit_remeasures, hold_decisions,
        corrective_actions).
    """
    rng = np.random.default_rng([seed, SCENARIO_STREAM])
    active = cfg.get("scenarios", {}) if with_scenarios else {}
    tables = build_reference_tables(cfg)

    # 2–4. Production, maintenance, arrêts
    reports = build_shift_reports(cfg, seed)
    mtbf = sc.m12_mtbf_factor(cfg) if "m12_old_machine" in active else None
    maintenance = build_maintenance_events(cfg, reports, seed, mtbf_factor=mtbf)
    if "m07_tool_wear" in active:
        maintenance = add_maintenance_events(maintenance, sc.m07_breakdowns(cfg, reports, rng))
    reports = apply_maintenance_downtime(cfg, reports, maintenance)

    # 5. Interventions de l'opérateur
    interventions = build_operator_interventions(cfg, reports, seed)

    # 6. Qualité
    factors, d1_shift = [], None
    if "m07_tool_wear" in active:
        m07_factors, d1_shift = sc.m07_drift(cfg, reports)
        factors.append(m07_factors)
    if "m12_old_machine" in active:
        factors.append(sc.m12_scrap_factors(cfg, reports))
    if "tool_wear" in active:
        factors.append(sc.tool_wear_factors(cfg, reports, interventions))
    if "new_operator" in active:
        factors.append(sc.new_operator_factors(cfg, reports))
    if "month_end_rush" in active:
        factors.append(sc.month_end_factors(cfg, reports))
    if "supplier_change" in active:
        factors.append(sc.supplier_change_factors(cfg, reports))
    scrap_factors = pd.concat(factors, ignore_index=True) if factors else None
    escape = (
        sc.unmeasured_escape_factor(cfg) if "late_detection_unmeasured" in active else None
    )
    defects = build_defect_counts(
        cfg, reports, seed, scrap_factors=scrap_factors, escape_factor=escape
    )
    bias = sc.controller_bias(cfg) if "controller_bias" in active else None
    measures = build_measurements(cfg, reports, seed, d1_shift=d1_shift, measurement_bias=bias)

    # 7. Santé-sécurité
    exposures = []
    if "end_of_shift_fatigue" in active:
        exposures.append(sc.fatigue_exposure(cfg, reports, rng))
    if "corrective_maintenance_risk" in active:
        exposures.append(sc.corrective_maintenance_exposure(cfg, reports, maintenance, rng))
    if "no_lockout_risk" in active:
        exposures.append(sc.no_lockout_exposure(cfg, maintenance, rng))
    extra = pd.concat(exposures, ignore_index=True) if exposures else None
    safety = build_safety_events(cfg, reports, maintenance, seed, extra_exposure=extra)

    tables.update({
        "shift_reports": reports,
        "maintenance_events": maintenance,
        "operator_interventions": interventions,
        "defect_counts": defects,
        "measurements": measures,
        "safety_events": safety,
    })

    # 8. Journal du contrôleur qualité production
    factor = (cfg["scenarios"]["after_intervention_nok"]["factor"]
              if "after_intervention_nok" in active else 1.0)
    tables.update(build_control_journal(
        cfg, tables, np.random.default_rng([seed, CONTROL_STREAM]), factor))
    return tables


def write_all(
    tables: dict[str, pd.DataFrame],
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
) -> list[Path]:
    """Écrit chaque table dans <output_dir>/<nom>.csv (UTF-8, sans index). Sortie : les chemins."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, df in tables.items():
        path = output_dir / f"{name}.csv"
        df.to_csv(path, index=False, encoding="utf-8")
        paths.append(path)
    return paths
