"""Indicateurs de l'atelier (KPI) : heures travaillées, TF, TG, fréquences par poste, MTBF.

Utilisé par le chapitre 9 (« Événements rares ») et, plus tard, par l'application QHSE
(projet 2). Ces indicateurs sont des FRÉQUENCES : un nombre d'événements rares rapporté à une
exposition (heures). Chaque taux est donc donné avec sa fourchette exacte de Poisson
(metrics.poisson_ci) : sans elle, on compare du bruit.

Définitions (France, INRS) :
  TF (taux de fréquence) = accidents avec arrêt × 10^6 / heures travaillées ;
  TG (taux de gravité)   = jours perdus × 10^3 / heures travaillées ;
  MTBF (temps moyen entre pannes) = heures de marche / nombre de pannes.
"""

from collections.abc import Sequence

import numpy as np
import pandas as pd

from qhse.metrics import poisson_ci, poisson_rate_test


def report_hours(shift_reports: pd.DataFrame, shift_hours: float = 8.0) -> pd.Series:
    """Heures travaillées portées par chaque rapport d'équipe.

    Règle : une personne travaille `shift_hours` par équipe. Si elle a écrit plusieurs
    rapports dans la même équipe (en décolletage, un opérateur conduit 2 machines), ses
    heures sont partagées à parts égales entre ces rapports : pas de double compte.
    Entrée : shift_reports (employee_id, date, shift, report_id), durée d'une équipe (h).
    Sortie : Series indexée par report_id, en heures.
    Exemple : un opérateur, 2 rapports (M01, M02) le même matin -> 4 h chacun.
    """
    per_shift = shift_reports.groupby(["employee_id", "date", "shift"])["report_id"].transform(
        "size")
    return pd.Series((shift_hours / per_shift).to_numpy(), index=shift_reports["report_id"],
                     name="hours")


def running_hours(shift_reports: pd.DataFrame, shift_hours: float = 8.0) -> pd.Series:
    """Heures de marche de chaque poste : équipes où il a tourné, moins ses arrêts.

    Règles : une équipe (poste, date, équipe) compte `shift_hours` une seule fois, même si
    plusieurs rapports la décrivent ; on retire le plus grand arrêt déclaré (downtime_min)
    de cette équipe. Une panne ne peut arriver que pendant la marche : c'est l'exposition
    du MTBF.
    Entrée : shift_reports, durée d'une équipe (h).
    Sortie : Series indexée par poste, en heures.
    """
    downtime = shift_reports.groupby(["workstation_id", "date", "shift"])["downtime_min"].max()
    return (shift_hours - downtime / 60).groupby(level="workstation_id").sum().rename("hours")


def frequency_rate(count: int, hours: float, per: float = 1e6,
                   level: float = 0.95) -> dict[str, float]:
    """Fréquence d'événements pour `per` heures, avec sa fourchette exacte (Poisson).

    Exemple : 7 accidents avec arrêt en 100 000 h, per = 10^6 (TF) -> 70, de 28 à 144.
    """
    return poisson_ci(count, hours / per, level)


def severity_rate(days_lost: float, hours: float, per: float = 1e3) -> float:
    """Taux de gravité : jours perdus pour `per` heures travaillées (TG : per = 1 000).

    Pas de fourchette de Poisson ici : les jours perdus ne sont pas des événements
    indépendants (un seul accident peut en coûter 60).
    Exemple : 235 jours en 117 000 h -> TG ≈ 2,0.
    """
    if hours <= 0:
        raise ValueError("hours doit être > 0")
    return float(days_lost * per / hours)


def rates_by_group(counts: pd.Series, hours: pd.Series, per: float = 1e5,
                   level: float = 0.95) -> pd.DataFrame:
    """Fréquence de chaque groupe (poste, équipe…) pour `per` heures, fourchette et test.

    Étapes :
      A. événements et heures alignés sur les groupes de `hours` (groupe sans événement : 0) ;
      B. taux et fourchette exacte de Poisson de chaque groupe ;
      C. p_vs_rest : test exact du groupe contre TOUS les autres réunis (poisson_rate_test).
         Avec beaucoup de groupes, penser aux tests multiples (Bonferroni, chapitre 7) ;
      D. tri du plus haut taux au plus bas. À taux égal (souvent : plusieurs groupes à 0),
         la borne haute la plus large d'abord (le groupe le moins connu : le moins d'heures),
         puis le nom du groupe. Pourquoi : un tri sur le seul taux laisse l'ordre des ex-aequo
         au hasard de l'algorithme, qui change avec la version de numpy/pandas ; le chapitre 9
         citait alors un poste différent selon l'ordinateur.

    Entrée : événements par groupe, heures par groupe, base (10^5 h), niveau.
    Sortie : DataFrame indexé par groupe : events, hours, rate, low, high, p_vs_rest ;
             trié comme en D (toujours le même ordre, quelle que soit la version).
    Exemple : 0 événement en 3 000 h et 0 en 8 000 h -> le groupe à 3 000 h passe devant.
    """
    events = counts.reindex(hours.index, fill_value=0).astype(int)
    total_events, total_hours = int(events.sum()), float(hours.sum())
    rows = []
    for group, k in events.items():
        h = float(hours[group])
        ci = poisson_ci(int(k), h / per, level)
        rest = poisson_rate_test(total_events - int(k), total_hours - h, int(k), h)
        rows.append({"group": group, "events": int(k), "hours": h, "rate": ci["rate"],
                     "low": ci["low"], "high": ci["high"], "p_vs_rest": rest["p_value"]})
    # D. ordre fixe : nom du groupe d'abord, puis tri STABLE (garde cet ordre entre ex-aequo)
    table = pd.DataFrame(rows).set_index("group").sort_index()
    return table.sort_values(["rate", "high"], ascending=[False, False], kind="stable")


def mtbf_table(failures: pd.Series, hours: pd.Series, level: float = 0.95) -> pd.DataFrame:
    """MTBF de chaque poste (heures de marche / pannes), avec sa fourchette exacte.

    Règle : la fourchette du MTBF est l'inverse de celle de la fréquence de pannes
    (bas = heures / borne haute du nombre de pannes) ; 0 panne -> MTBF et borne haute
    infinis (on sait seulement que le MTBF est « au moins » la borne basse).
    Entrée : pannes par poste, heures de marche par poste (les postes de `hours` comptent).
    Sortie : DataFrame indexé par poste : failures, hours, mtbf, low, high ; trié par MTBF.
    Exemple : 50 pannes en 7 500 h -> MTBF 150 h, de 115 à 200 h environ.
    """
    rows = []
    for post, h in hours.items():
        k = int(failures.get(post, 0))
        ci = poisson_ci(k, float(h), level)  # pannes par heure
        rows.append({"post": post, "failures": k, "hours": float(h),
                     "mtbf": h / k if k else np.inf,
                     "low": 1 / ci["high"], "high": 1 / ci["low"] if ci["low"] else np.inf})
    return pd.DataFrame(rows).set_index("post").sort_values("mtbf")


def monthly_counts(times: pd.Series, months: Sequence[pd.Period] | pd.PeriodIndex) -> pd.Series:
    """Nombre d'événements par mois, mois sans événement compris (0).

    Entrée : dates-heures des événements (avec ou sans fuseau), liste des mois à couvrir.
    Sortie : Series indexée par mois (Period), dans l'ordre.
    Exemple : monthly_counts(accidents["occurred_at"], pd.period_range("2024-01", "2025-12",
              freq="M")) -> 24 valeurs.
    """
    times = pd.to_datetime(times)
    if times.dt.tz is not None:
        times = times.dt.tz_localize(None)
    months = pd.PeriodIndex(months, freq="M")
    return times.dt.to_period("M").value_counts().reindex(months, fill_value=0).rename("events")
