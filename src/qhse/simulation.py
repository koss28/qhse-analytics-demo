"""Simulations pour les blocs « Intuition » des chapitres (curseurs -> pièces simulées).

Règle du guide : les curseurs ne pilotent QUE des simulations ; les conclusions se tirent
sur les données de l'atelier. Toute simulation passe par numpy.random.default_rng(seed) :
même réglage + même graine = mêmes pièces (le bouton « Nouveau tirage » change la graine).
"""

import numpy as np


def simulate_normal(n: int, mean: float, sigma: float, seed: int = 42) -> np.ndarray:
    """n pièces d'une machine « normale » : valeurs autour de `mean`, dispersion `sigma`.

    Modèle : loi normale (courbe en cloche), le modèle de base d'une cote usinée quand
    beaucoup de petites causes (température, vibrations, matière…) s'additionnent.

    Entrée : nombre de pièces n ≥ 1, moyenne, écart-type ≥ 0, graine.
    Sortie : tableau numpy de n valeurs.
    Exemple : simulate_normal(3, 0.0, 2.5, seed=42) -> 3 écarts au nominal, en µm.
    """
    if n < 1:
        raise ValueError("n doit être ≥ 1")
    if sigma < 0:
        raise ValueError("sigma doit être ≥ 0")
    return np.random.default_rng(seed).normal(mean, sigma, n)
