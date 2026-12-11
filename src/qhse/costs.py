"""Coût de la non-qualité : rebut (selon l'étape où le défaut est trouvé) et arrêts machine.

Modèle de coût (paramètres dans config/plant.yaml, section costs) :
  - une pièce défectueuse coûte son prix (parts.unit_cost_eur) × un facteur qui dépend de
    l'ÉTAPE où on la trouve : au poste × 1, à l'ébavurage × 1,5, au contrôle final × 3,
    chez le client × 10 (tri, retour, réclamation) — la « règle du 1-10-100 » de l'atelier ;
  - une heure d'arrêt coûte downtime_eur_per_hour (production perdue).
Même règle que la requête SQL sql/queries/07_cout_non_qualite.sql : la pièce d'un défaut est
celle du rapport où le défaut est DÉCLARÉ.

Utilisé par la page 12 du guide, et plus tard par le projet 2 (application QHSE).
"""

from collections.abc import Mapping

import numpy as np
import pandas as pd

STAGES = ("au_poste", "ebavurage", "controle_final", "client")  # de la plus tôt à la plus tard


def defect_costs(defect_counts: pd.DataFrame, shift_reports: pd.DataFrame, parts: pd.DataFrame,
                 stage_factor: Mapping[str, float]) -> pd.DataFrame:
    """Coût en euros de chaque ligne de défauts.

    Règles :
      A. pièce = part_ref du rapport où le défaut est déclaré ; date = date de ce rapport ;
      B. coût = quantité × prix de la pièce × facteur de l'étape de détection ;
      C. surcoût de la détection tardive = quantité × prix × (facteur − 1) : ce qu'on aurait
         économisé si le défaut avait été trouvé au poste (facteur 1).
    Étape inconnue de stage_factor -> ValueError (un coût oublié fausserait tout le total).

    Entrée : defect_counts, shift_reports, parts, {étape: facteur} (costs.detection_stage_factor).
    Sortie : defect_counts + date, part_ref, unit_cost_eur, factor, cost_eur, overcost_eur.
    Exemple : 2 pièces AX-1042 (1,80 €) trouvées au contrôle final (× 3) -> 10,80 €,
              dont 7,20 € de surcoût.
    """
    unknown = set(defect_counts["detection_stage"]) - set(stage_factor)
    if unknown:
        raise ValueError(f"étape(s) sans facteur de coût : {sorted(unknown)}")
    # A. Pièce et date du rapport de déclaration
    reports = shift_reports.set_index("report_id")
    out = defect_counts.assign(
        date=defect_counts["report_id"].map(reports["date"]),
        part_ref=defect_counts["report_id"].map(reports["part_ref"]),
    )
    out["unit_cost_eur"] = out["part_ref"].map(parts.set_index("part_ref")["unit_cost_eur"])
    # B. Coût selon l'étape
    out["factor"] = out["detection_stage"].map(stage_factor).astype(float)
    out["cost_eur"] = out["qty"] * out["unit_cost_eur"] * out["factor"]
    # C. Ce que coûte le fait de l'avoir trouvé tard
    out["overcost_eur"] = out["qty"] * out["unit_cost_eur"] * (out["factor"] - 1)
    return out


def downtime_costs(shift_reports: pd.DataFrame, eur_per_hour: float) -> pd.DataFrame:
    """Coût des arrêts déclarés dans chaque rapport « Fin de poste » (toutes causes).

    Règle : coût = downtime_min / 60 × eur_per_hour.
    Entrée : shift_reports, coût d'une heure d'arrêt (costs.downtime_eur_per_hour).
    Sortie : DataFrame report_id, date, workstation_id, hours, cost_eur.
    Exemple : 90 min d'arrêt à 90 €/h -> 1,5 h, 135 €.
    """
    hours = shift_reports["downtime_min"] / 60
    return pd.DataFrame({"report_id": shift_reports["report_id"],
                         "date": shift_reports["date"],
                         "workstation_id": shift_reports["workstation_id"],
                         "hours": hours, "cost_eur": hours * eur_per_hour})


def monthly_costs(defects: pd.DataFrame, downtime: pd.DataFrame) -> pd.DataFrame:
    """Euros par mois : rebut, arrêts, total.

    Entrée : sorties de defect_costs et downtime_costs.
    Sortie : DataFrame indexé par mois (Period) : scrap_eur, downtime_eur, total_eur ;
             un mois sans coût -> 0.
    """
    scrap = defects.groupby(pd.to_datetime(defects["date"]).dt.to_period("M"))["cost_eur"].sum()
    stops = downtime.groupby(pd.to_datetime(downtime["date"]).dt.to_period("M"))["cost_eur"].sum()
    table = pd.DataFrame({"scrap_eur": scrap, "downtime_eur": stops}).fillna(0.0).sort_index()
    table["total_eur"] = table["scrap_eur"] + table["downtime_eur"]
    return table


def stage_summary(defects: pd.DataFrame) -> pd.DataFrame:
    """Par étape de détection : pièces, euros, et leur part du total.

    Lecture : comparer qty_pct et cost_pct ; une étape tardive pèse bien plus en euros
    qu'en pièces.
    Entrée : sortie de defect_costs.
    Sortie : DataFrame indexé par étape (ordre STAGES, étapes absentes ignorées) :
             qty, cost_eur, overcost_eur, qty_pct, cost_pct.
    """
    table = defects.groupby("detection_stage")[["qty", "cost_eur", "overcost_eur"]].sum()
    table = table.reindex([s for s in STAGES if s in table.index])
    table["qty_pct"] = 100 * table["qty"] / table["qty"].sum()
    table["cost_pct"] = 100 * table["cost_eur"] / table["cost_eur"].sum()
    return table


def post_costs(defects: pd.DataFrame, downtime: pd.DataFrame) -> pd.DataFrame:
    """Par poste : rebut (au poste d'ORIGINE du défaut) + arrêts, trié du plus cher (Pareto).

    Règles : rebut attribué au poste qui a fait la pièce (origin_workstation_id), même si le
    défaut est trouvé plus loin ; arrêts au poste du rapport ; cum_pct = part cumulée du
    coût total en descendant le classement (lecture « 80/20 »).
    Entrée : sorties de defect_costs et downtime_costs.
    Sortie : DataFrame indexé par poste : scrap_eur, scrap_qty, downtime_eur, total_eur,
             cum_pct ; trié par total_eur décroissant.
    """
    scrap = defects.groupby("origin_workstation_id").agg(scrap_eur=("cost_eur", "sum"),
                                                         scrap_qty=("qty", "sum"))
    stops = downtime.groupby("workstation_id")["cost_eur"].sum().rename("downtime_eur")
    table = scrap.join(stops, how="outer").fillna(0.0)
    table["total_eur"] = table["scrap_eur"] + table["downtime_eur"]
    table = table.sort_values("total_eur", ascending=False)
    table["cum_pct"] = 100 * table["total_eur"].cumsum() / table["total_eur"].sum()
    table.index.name = "workstation_id"
    return table


def stage_costs(counts: Mapping[str, float], unit_cost: float,
                stage_factor: Mapping[str, float]) -> pd.Series:
    """Coût de pièces défectueuses réparties par étape (pour une simulation).

    Entrée : {étape: nombre de pièces}, prix d'une pièce, {étape: facteur}.
    Sortie : Series {étape: euros}, dans l'ordre de `counts`.
    Exemple : stage_costs({"au_poste": 90, "client": 1}, 2.0, {"au_poste": 1, "client": 10})
              -> au_poste 180 €, client 20 €.
    """
    return pd.Series({stage: n * unit_cost * stage_factor[stage] for stage, n in counts.items()},
                     dtype=float)


def share_pct(part: float, total: float) -> float:
    """Part en % (NaN si le total est nul). Exemple : share_pct(1, 4) -> 25.0."""
    return float(100 * part / total) if total else float(np.nan)


def attributable_cost(costs: pd.Series, x: pd.Series, slope: float,
                      intercept: float) -> float:
    """Part d'un coût due à un facteur, d'après une droite de régression (chapitre 10).

    Idée : si le rebut vaut intercept + slope · x (x = équipes depuis le changement d'outil),
    la part due au facteur dans une équipe est slope · x / (intercept + slope · x) : à x = 0
    (outil neuf), rien n'est dû à l'usure. On applique cette part au coût de chaque équipe.
    Règles : part bornée entre 0 et 1 ; index commun à costs et x (équipes absentes de
    costs -> coût 0).
    Entrée : coût par équipe (€), x par équipe, pente et ordonnée de la droite.
    Sortie : euros dus au facteur.
    Exemple : coût 10 € à x = 6, droite 0,6 + 0,075 x -> part 0,43 -> 4,3 €.
    """
    share = (slope * x / (intercept + slope * x)).clip(0, 1)
    return float((costs.reindex(x.index, fill_value=0.0) * share).sum())
