"""Indicateurs de base : position, dispersion, pièces hors tolérance.

Utilisé par le chapitre 1 (« Moyenne et dispersion ») et par tous les chapitres suivants.
Toutes les fonctions acceptent une simulation (tableau numpy) comme des données d'atelier
(colonne pandas) : la même fonction sert dans les blocs Intuition et Application.
"""

from collections.abc import Sequence

import numpy as np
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
