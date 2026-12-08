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


# --- Chapitre 3 : formes de distribution et sous-groupes ----------------------------------

# Formes proposées dans le guide, toutes ramenées à la même moyenne et au même écart-type :
# seule la FORME change. Clé = code interne, valeur = libellé affiché.
SHAPES = {
    "normale": "Normale (cloche)",
    "asymetrique": "Asymétrique (ex. faux-rond : jamais sous 0, longue queue à droite)",
    "uniforme": "Uniforme (ex. usure régulière de l'outil entre deux réglages)",
}


def simulate_shape(
    size: int | tuple[int, ...],
    shape: str = "normale",
    mean: float = 0.0,
    sigma: float = 1.0,
    seed: int = 42,
) -> np.ndarray:
    """Pièces simulées d'une forme donnée, avec la moyenne et l'écart-type demandés.

    Pourquoi : le théorème central limite dit que les MOYENNES deviennent « normales » quelle
    que soit la forme des pièces. Pour le voir, il faut des pièces qui ne sont PAS normales,
    mais avec la même moyenne et le même σ, sinon on comparerait deux choses à la fois.

    Étapes :
      A. tirer z de moyenne 0 et d'écart-type 1 selon la forme :
         - normale     : loi normale centrée réduite ;
         - asymetrique : loi gamma de forme k = 2, recentrée et réduite : (G − 2) / √2
                         (asymétrie 2/√k ≈ 1,41 : pas de valeur sous −1,41σ, queue à droite) ;
         - uniforme    : uniforme entre −√3 et +√3 (σ d'une uniforme de largeur L = L/√12) ;
      B. remettre à l'échelle : mean + sigma · z.

    Entrée : taille (entier ou tuple, ex. (500, 5) = 500 sous-groupes de 5 pièces), forme
             (clé de SHAPES), moyenne, écart-type ≥ 0, graine.
    Sortie : tableau numpy de cette taille.
    Exemple : simulate_shape((2, 5), "uniforme", 0.0, 3.0) -> 2 sous-groupes de 5 écarts en µm.
    """
    if shape not in SHAPES:
        raise ValueError(f"forme inconnue : {shape!r} ({', '.join(SHAPES)})")
    if sigma < 0:
        raise ValueError("sigma doit être ≥ 0")
    rng = np.random.default_rng(seed)
    # A. z centré réduit selon la forme
    if shape == "normale":
        z = rng.standard_normal(size)
    elif shape == "asymetrique":
        k = 2.0  # forme de la loi gamma : moyenne k, variance k
        z = (rng.gamma(k, 1.0, size) - k) / np.sqrt(k)
    else:
        z = rng.uniform(-np.sqrt(3), np.sqrt(3), size)
    # B. mise à l'échelle
    return mean + sigma * z


def simulate_subgroups(
    n_subgroups: int,
    subgroup_size: int,
    shape: str = "normale",
    mean: float = 0.0,
    sigma: float = 1.0,
    seed: int = 42,
) -> np.ndarray:
    """Sous-groupes de pièces : comme l'opérateur qui mesure n pièces à chaque équipe.

    Règles : une ligne = un sous-groupe (une équipe), une colonne = une pièce ; toutes les
    pièces viennent de la même machine stable (même forme, même moyenne, même σ).

    Entrée : nombre de sous-groupes ≥ 1, taille n ≥ 1, forme, moyenne, σ, graine.
    Sortie : tableau (n_subgroups, subgroup_size). Moyennes des sous-groupes : .mean(axis=1).
    Exemple : simulate_subgroups(500, 5, "asymetrique", 0.0, 3.0) -> 500 × 5 écarts en µm.
    """
    if n_subgroups < 1 or subgroup_size < 1:
        raise ValueError("n_subgroups et subgroup_size doivent être ≥ 1")
    return simulate_shape((n_subgroups, subgroup_size), shape, mean, sigma, seed)
