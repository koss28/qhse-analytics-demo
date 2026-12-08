"""Indicateurs de base : position, dispersion, pièces hors tolérance.

Utilisé par le chapitre 1 (« Moyenne et dispersion ») et par tous les chapitres suivants.
Toutes les fonctions acceptent une simulation (tableau numpy) comme des données d'atelier
(colonne pandas) : la même fonction sert dans les blocs Intuition et Application.
"""

from collections.abc import Sequence

import numpy as np
import pandas as pd
from scipy.stats import norm


def summary_stats(values: Sequence[float] | np.ndarray) -> dict[str, float]:
    """Résumé d'une série de mesures : effectif, moyenne, écart-type, minimum, maximum.

    Règles :
      - valeurs manquantes (NaN) ignorées ;
      - écart-type « échantillon » (diviseur n - 1) : on estime la dispersion de la machine
        à partir de quelques pièces, pas celle de ces pièces seulement ;
      - moins de 2 valeurs : écart-type NaN (impossible d'estimer une dispersion).

    Entrée : valeurs.
    Sortie : {"n", "mean", "std", "min", "max"}.
    Exemple : summary_stats([1, 2, 3]) -> {'n': 3, 'mean': 2.0, 'std': 1.0, 'min': 1.0, 'max': 3.0}
    """
    x = np.asarray(values, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    return {
        "n": n,
        "mean": float(x.mean()) if n else float("nan"),
        "std": float(x.std(ddof=1)) if n >= 2 else float("nan"),
        "min": float(x.min()) if n else float("nan"),
        "max": float(x.max()) if n else float("nan"),
    }


def skewness(values: Sequence[float] | np.ndarray) -> float:
    """Asymétrie (skewness) : la distribution penche-t-elle d'un côté ?

    Idée : on fait la moyenne des écarts à la moyenne AU CUBE, en unités de σ. Le cube garde
    le signe et grossit les grands écarts : une longue queue à droite donne un nombre positif,
    à gauche un nombre négatif ; une cloche symétrique donne ≈ 0.

    Formule simple (sans correction de petit échantillon) : g1 = moyenne(((x − x̄) / s)³),
    s = écart-type avec diviseur n. Repères : |g1| < 0,5 ≈ symétrique ; loi gamma k = 2 ≈ 1,41.

    Règles : NaN ignorés ; moins de 3 valeurs ou toutes égales -> NaN.
    Entrée : valeurs.
    Sortie : g1 (sans unité).
    Exemple : skewness([1, 2, 3]) -> 0.0 ; skewness([0, 0, 0, 10]) -> 1.15
    """
    x = np.asarray(values, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 3:
        return float("nan")
    s = x.std(ddof=0)
    if s == 0:
        return float("nan")
    return float(np.mean(((x - x.mean()) / s) ** 3))


def out_of_tolerance_pct(
    values: Sequence[float] | np.ndarray,
    low: float | None,
    high: float | None,
) -> float:
    """Pourcentage de pièces OBSERVÉES hors tolérance (strictement sous low ou au-dessus de high).

    Règles : une limite à None n'existe pas (tolérance d'un seul côté) ; NaN ignorés ;
    une valeur égale à la limite est bonne.

    Exemple : out_of_tolerance_pct([-12, 0, 5, 11], -10, 10) -> 50.0
    """
    x = np.asarray(values, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) == 0:
        return float("nan")
    out = np.zeros(len(x), dtype=bool)
    if low is not None:
        out |= x < low
    if high is not None:
        out |= x > high
    return float(100 * out.mean())


def expected_out_of_tolerance_pct(
    mean: float,
    sigma: float,
    low: float | None,
    high: float | None,
) -> float:
    """Pourcentage ATTENDU hors tolérance si la machine suit une loi normale (μ, σ).

    Formule : p = Φ((LTi − μ) / σ) + 1 − Φ((LTs − μ) / σ), Φ = loi normale centrée réduite.
    C'est ce que la machine fera « en moyenne » sur un très grand nombre de pièces ; le
    pourcentage observé sur quelques centaines de pièces varie autour.

    Entrée : moyenne μ, écart-type σ > 0, limites (None = pas de limite de ce côté).
    Sortie : pourcentage (0–100).
    Exemple : expected_out_of_tolerance_pct(0, 5, -10, 10) -> 4.55 (limites à ± 2σ)
    """
    if sigma <= 0:
        raise ValueError("sigma doit être > 0")
    below = norm.cdf((low - mean) / sigma) if low is not None else 0.0
    above = norm.sf((high - mean) / sigma) if high is not None else 0.0
    return float(100 * (below + above))


def group_dispersion(
    df: pd.DataFrame,
    value_col: str,
    group_col: str,
    low: float | None,
    high: float | None,
) -> pd.DataFrame:
    """Moyenne, écart-type et pièces hors tolérance, groupe par groupe (machine, pièce…).

    Étapes :
      A. pour chaque groupe : summary_stats (n, moyenne, σ) ;
      B. % hors tolérance OBSERVÉ (out_of_tolerance_pct) ;
      C. % ATTENDU si le groupe suivait une loi normale de même moyenne et même σ
         (expected_out_of_tolerance_pct). Un observé bien plus grand que l'attendu signale
         une machine qui ne suit pas une cloche unique : dérive, réglages successifs…

    Entrée : table de mesures, colonne mesurée, colonne de groupe, limites.
    Sortie : DataFrame indexé par groupe : n, mean, std, out_pct, expected_pct (trié par groupe).
    Exemple : group_dispersion(mesures, "d1_pos", "origin_workstation_id", -1, 1)
    """
    rows = {}
    for group, values in df.groupby(group_col)[value_col]:
        stats = summary_stats(values)
        rows[group] = {
            "n": stats["n"],
            "mean": stats["mean"],
            "std": stats["std"],
            "out_pct": out_of_tolerance_pct(values, low, high),
            "expected_pct": (expected_out_of_tolerance_pct(stats["mean"], stats["std"], low, high)
                             if stats["std"] > 0 else float("nan")),
        }
    return pd.DataFrame.from_dict(rows, orient="index").rename_axis(group_col)


def scrap_rate_pct(shift_reports: pd.DataFrame, defect_counts: pd.DataFrame) -> pd.Series:
    """Taux de rebut (%) de chaque poste qui FABRIQUE : défauts d'origine / pièces produites.

    Règles :
      - le rebut est compté au poste d'origine (origin_workstation_id), quelle que soit l'étape
        qui l'a trouvé (voir docs/data_dictionary.md) ;
      - dénominateur : pièces produites par ce poste (qty_produced de ses rapports) ;
      - postes de contrôle (C…) exclus : ils ne fabriquent pas ; poste sans défaut -> 0.

    Entrée : tables shift_reports et defect_counts.
    Sortie : Series indexée par poste, en %.
    Exemple : scrap_rate_pct(t["shift_reports"], t["defect_counts"])["M12"] -> ~ 1,7
    """
    produced = shift_reports.groupby("workstation_id")["qty_produced"].sum()
    produced = produced[~produced.index.str.startswith("C")]
    scrap = defect_counts.groupby("origin_workstation_id")["qty"].sum()
    scrap = scrap.reindex(produced.index, fill_value=0)
    return (100 * scrap / produced).rename("scrap_pct")
