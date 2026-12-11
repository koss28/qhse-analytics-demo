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



# --- Chapitre 4 : un changement dans le procédé --------------------------------------------


def simulate_process_change(
    n_subgroups: int,
    subgroup_size: int,
    change_at: int,
    shift: float = 0.0,
    sigma_factor: float = 1.0,
    mean: float = 0.0,
    sigma: float = 1.0,
    seed: int = 42,
) -> np.ndarray:
    """Sous-groupes d'une machine qui CHANGE à un moment donné (pour les cartes de contrôle).

    Règles :
      - sous-groupes 0 à change_at − 1 : machine normale (moyenne `mean`, écart-type `sigma`) ;
      - à partir de change_at : la moyenne se décale de `shift` × σ (décentrage : outil qui
        s'use, réglage déplacé) et/ou σ est multiplié par `sigma_factor` (dispersion : jeu,
        vibration, matière irrégulière) ;
      - loi normale.

    Entrée : nombre de sous-groupes, taille n, indice du changement (0 ≤ change_at ≤
             n_subgroups), décalage en σ, facteur de σ (> 0), moyenne, σ, graine.
    Sortie : tableau (n_subgroups, subgroup_size).
    Exemple : simulate_process_change(40, 5, 25, shift=1.5) -> décalage de 1,5σ dès le 26e.
    """
    if not 0 <= change_at <= n_subgroups:
        raise ValueError("change_at doit être entre 0 et n_subgroups")
    if sigma_factor <= 0:
        raise ValueError("sigma_factor doit être > 0")
    # A. toutes les pièces centrées réduites ; B. moyenne et σ de chaque ligne
    z = simulate_shape((n_subgroups, subgroup_size), "normale", 0.0, 1.0, seed)
    after = np.arange(n_subgroups) >= change_at
    row_sigma = np.where(after, sigma * sigma_factor, sigma)[:, None]
    row_mean = np.where(after, mean + shift * sigma, mean)[:, None]
    return row_mean + row_sigma * z


def simulate_defectives(
    n_subgroups: int,
    size: int,
    p: float,
    change_at: int,
    p_after: float,
    seed: int = 42,
) -> np.ndarray:
    """Pièces mauvaises par équipe : `size` pièces produites, chacune mauvaise avec probabilité p.

    Règles : loi binomiale (chaque pièce est bonne ou mauvaise, indépendamment) ; la
    probabilité passe de p à p_after à partir de l'équipe change_at (ex. nouvel outil,
    nouvelle matière).

    Entrée : nombre d'équipes, pièces par équipe, proportion avant / après (0 à 1), indice du
             changement, graine.
    Sortie : tableau d'entiers (n_subgroups,) : pièces mauvaises de chaque équipe.
    Exemple : simulate_defectives(40, 400, 0.01, 25, 0.025) -> ~4 par équipe, puis ~10.
    """
    if not (0 <= p <= 1 and 0 <= p_after <= 1):
        raise ValueError("p et p_after doivent être entre 0 et 1")
    if not 0 <= change_at <= n_subgroups:
        raise ValueError("change_at doit être entre 0 et n_subgroups")
    probs = np.where(np.arange(n_subgroups) >= change_at, p_after, p)
    return np.random.default_rng(seed).binomial(size, probs)


# --- Chapitre 5 : corrélation ---------------------------------------------------------------

OUTLIER_CORNERS = {"haut": 1.0, "bas": -1.0}  # position verticale des points aberrants


def simulate_correlated(n: int, r: float, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    """n paires (x, y) centrées réduites dont la corrélation « vraie » vaut r.

    Construction : x normal ; y = r · x + √(1 − r²) · bruit. La part r · x est ce que y
    « suit » de x, le bruit est le reste ; avec ces poids, σ de y vaut 1 et corr(x, y) = r.

    Entrée : nombre de paires n ≥ 2, r entre −1 et 1, graine.
    Sortie : (x, y), deux tableaux de n valeurs.
    Exemple : simulate_correlated(50, 0.6) -> r observé proche de 0,6 (± le hasard).
    """
    if n < 2:
        raise ValueError("n doit être ≥ 2")
    if not -1 <= r <= 1:
        raise ValueError("r doit être entre −1 et 1")
    rng = np.random.default_rng(seed)
    x = rng.standard_normal(n)
    y = r * x + np.sqrt(1 - r**2) * rng.standard_normal(n)
    return x, y


def add_outliers(x: np.ndarray, y: np.ndarray, count: int, corner: str = "bas",
                 distance: float = 4.0, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    """Ajoute `count` points aberrants loin à droite, en haut ou en bas (ex. erreur de saisie).

    Règles : points vers x ≈ +distance et y ≈ ± distance (OUTLIER_CORNERS), avec un petit
    écart aléatoire pour qu'ils ne se superposent pas ; ils sont placés À LA FIN des tableaux
    (les `count` derniers points).

    Entrée : x, y, nombre de points ≥ 0, coin ("haut" ou "bas"), distance (en σ), graine.
    Sortie : (x, y) allongés de `count` points.
    Exemple : add_outliers(x, y, 2, "bas") -> 2 points vers (4, −4).
    """
    if corner not in OUTLIER_CORNERS:
        raise ValueError(f"coin inconnu : {corner!r} ({', '.join(OUTLIER_CORNERS)})")
    if count < 0:
        raise ValueError("count doit être ≥ 0")
    jitter = np.random.default_rng(seed).normal(0, 0.3, (2, count))
    new_x = distance + jitter[0]
    new_y = OUTLIER_CORNERS[corner] * distance + jitter[1]
    return np.concatenate([x, new_x]), np.concatenate([y, new_y])


def simulate_confounded(n: int, strength: float, seed: int = 42) -> dict[str, np.ndarray]:
    """Deux grandeurs SANS lien direct, poussées toutes deux par un facteur caché (la cadence).

    Modèle (tout en écarts réduits) :
      cadence ~ normale ;
      rebut   = strength · cadence + √(1 − strength²) · bruit₁ ;
      blessés = strength · cadence + √(1 − strength²) · bruit₂ ;
    rebut et blessures ne dépendent pas l'un de l'autre : leur corrélation vaut strength²,
    entièrement due à la cadence. À cadence égale, elle est nulle.

    Entrée : nombre d'équipes n ≥ 2, force du facteur caché entre 0 et 1, graine.
    Sortie : {"cadence", "scrap", "injuries"} (tableaux de n valeurs).
    Exemple : simulate_confounded(200, 0.8) -> corr(scrap, injuries) ≈ 0,64.
    """
    if n < 2:
        raise ValueError("n doit être ≥ 2")
    if not 0 <= strength <= 1:
        raise ValueError("strength doit être entre 0 et 1")
    rng = np.random.default_rng(seed)
    cadence = rng.standard_normal(n)
    noise = np.sqrt(1 - strength**2)
    return {"cadence": cadence,
            "scrap": strength * cadence + noise * rng.standard_normal(n),
            "injuries": strength * cadence + noise * rng.standard_normal(n)}


# --- Chapitre 7 : tests -----------------------------------------------------------------------


def simulate_two_groups(n: int, effect: float, sigma: float = 1.0, mean: float = 0.0,
                        seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    """Deux groupes de n pièces : A autour de `mean`, B décalé de `effect` (même σ).

    Exemple : diamètre avant (A) et après (B) un changement de fournisseur, effect en µm.
    Entrée : n ≥ 2 par groupe, effet (vrai décalage de B), σ ≥ 0, moyenne de A, graine.
    Sortie : (a, b).
    """
    if n < 2:
        raise ValueError("n doit être ≥ 2")
    if sigma < 0:
        raise ValueError("sigma doit être ≥ 0")
    rng = np.random.default_rng(seed)
    return rng.normal(mean, sigma, n), rng.normal(mean + effect, sigma, n)


def simulate_detection_rate(n: int, effect: float, sigma: float = 1.0, alpha: float = 0.05,
                            runs: int = 2000, seed: int = 42) -> float:
    """Sur `runs` comparaisons A/B simulées, part (%) où le test de Welch trouve p < α.

    Lecture : si effect = 0, c'est le taux de FAUSSES alertes (≈ α) ; sinon, c'est la
    PUISSANCE du test (sa chance de voir un vrai effet), qui grandit avec n et l'effet.
    Entrée : n par groupe, vrai effet, σ, α, nombre d'essais, graine.
    Sortie : pourcentage d'essais « significatifs ».
    """
    from scipy.stats import ttest_ind

    if n < 2:
        raise ValueError("n doit être ≥ 2")
    rng = np.random.default_rng(seed)
    a = rng.normal(0.0, sigma, (runs, n))
    b = rng.normal(effect, sigma, (runs, n))
    p = ttest_ind(a, b, axis=1, equal_var=False).pvalue
    return float(100 * np.mean(p < alpha))


def simulate_null_p_values(k: int, n: int, runs: int = 1, seed: int = 42) -> np.ndarray:
    """p-values de k tests de Welch faits sur du BRUIT pur (aucun effet nulle part).

    Exemple : on compare 20 postes, 20 jours de la semaine, 20 critères… alors que rien ne
    diffère. Chaque comparaison oppose deux groupes de n valeurs tirées de la même loi.

    Entrée : nombre de tests k ≥ 1, valeurs par groupe n ≥ 2, nombre de séries `runs`, graine.
    Sortie : tableau (runs, k) de p-values (runs = 1 : une seule série de k tests).
    """
    from scipy.stats import ttest_ind

    if k < 1 or n < 2:
        raise ValueError("k doit être ≥ 1 et n ≥ 2")
    rng = np.random.default_rng(seed)
    a = rng.standard_normal((runs, k, n))
    b = rng.standard_normal((runs, k, n))
    return ttest_ind(a, b, axis=2, equal_var=False).pvalue



# --- Chapitre 8 : proportions -----------------------------------------------------------------


def simulate_two_proportions(n: int, p_a: float, p_b: float, seed: int = 42) -> tuple[int, int]:
    """Pièces mauvaises chez deux fournisseurs : n pièces chacun, proportions vraies p_a et p_b.

    Règle : loi binomiale (chaque pièce est mauvaise avec sa probabilité, indépendamment).
    Entrée : pièces par groupe, proportions vraies (0 à 1), graine.
    Sortie : (mauvaises chez A, mauvaises chez B).
    Exemple : simulate_two_proportions(500, 0.01, 0.02) -> environ (5, 10)
    """
    if not (0 <= p_a <= 1 and 0 <= p_b <= 1) or n < 1:
        raise ValueError("p_a, p_b entre 0 et 1, n ≥ 1")
    rng = np.random.default_rng(seed)
    return int(rng.binomial(n, p_a)), int(rng.binomial(n, p_b))


def simulate_proportion_detection_rate(n: int, p_a: float, p_b: float, alpha: float = 0.05,
                                       runs: int = 2000, seed: int = 42) -> float:
    """Sur `runs` comparaisons simulées, part (%) où le χ² 2 × 2 trouve p < α.

    Lecture : si p_a = p_b, c'est le taux de FAUSSES alertes (≈ α) ; sinon la PUISSANCE.
    Calcul (vectorisé, mêmes résultats que metrics.two_proportion_test) : pour un 2 × 2,
    χ² = z², z = (p̂_B − p̂_A) / √(p̄(1 − p̄) × 2 / n), p̄ = proportion commune ;
    un essai sans aucune pièce mauvaise ne donne pas d'alerte.
    Entrée : pièces par groupe, proportions vraies, α, nombre d'essais, graine.
    Sortie : pourcentage d'essais « significatifs ».
    """
    from scipy.stats import chi2

    if n < 1:
        raise ValueError("n doit être ≥ 1")
    rng = np.random.default_rng(seed)
    a = rng.binomial(n, p_a, runs) / n
    b = rng.binomial(n, p_b, runs) / n
    pooled = (a + b) / 2
    variance = pooled * (1 - pooled) * 2 / n
    with np.errstate(divide="ignore", invalid="ignore"):
        stat = np.where(variance > 0, (b - a) ** 2 / variance, 0.0)
    return float(100 * np.mean(chi2.sf(stat, 1) < alpha))



# --- Chapitre 9 : événements rares ------------------------------------------------------------


def simulate_event_counts(periods: int, lam: float, change_at: int | None = None,
                          lam_after: float | None = None, seed: int = 42) -> np.ndarray:
    """Nombre d'événements rares (accidents, pannes) par période : loi de Poisson.

    Règles : en moyenne λ événements par période, indépendants ; à partir de la période
    change_at (si donnée), la moyenne devient lam_after (une vraie dégradation ou amélioration).
    Entrée : nombre de périodes (mois), λ, indice du changement, λ après, graine.
    Sortie : tableau d'entiers (periods,).
    Exemple : simulate_event_counts(24, 1.5) -> 24 mois autour de 1,5 accident, de 0 à 4 ou 5.
    """
    if lam < 0 or (lam_after is not None and lam_after < 0):
        raise ValueError("λ doit être ≥ 0")
    rates = np.full(periods, float(lam))
    if change_at is not None:
        if not 0 <= change_at <= periods:
            raise ValueError("change_at doit être entre 0 et periods")
        rates[change_at:] = lam if lam_after is None else lam_after
    return np.random.default_rng(seed).poisson(rates)


# --- Chapitre 10 : régression -----------------------------------------------------------------

TREND_SHAPES = ("droite", "courbe")
CURVE_BEND = 4.0   # « courbe » : l'effet atteint ~98 % de son maximum à la fin (1 − e⁻⁴)


def true_trend(x: np.ndarray | float, slope: float, intercept: float, x_max: float,
               shape: str = "droite") -> np.ndarray:
    """Le VRAI lien (sans bruit) entre x et y, que la régression cherche à retrouver.

    Formes :
      - "droite" : y = intercept + slope · x (chaque équipe ajoute la même chose) ;
      - "courbe" : même départ et même arrivée en x_max que la droite, mais l'effet monte
        vite puis PLAFONNE : y = intercept + slope · x_max · (1 − e^(−k·x/x_max)) / (1 − e^(−k)),
        k = CURVE_BEND. Une droite ajustée sur ce lien laisse des résidus en arc.

    Entrée : x (valeur ou tableau), pente, ordonnée à l'origine, x_max > 0, forme.
    Sortie : tableau des y « vrais ».
    Exemple : true_trend([0, 12], 0.07, 0.6, 12) -> [0,6 ; 1,44] (les deux formes).
    """
    if shape not in TREND_SHAPES:
        raise ValueError(f"forme inconnue : {shape!r} ({', '.join(TREND_SHAPES)})")
    if x_max <= 0:
        raise ValueError("x_max doit être > 0")
    x = np.asarray(x, dtype=float)
    if shape == "droite":
        return intercept + slope * x
    bend = (1 - np.exp(-CURVE_BEND * x / x_max)) / (1 - np.exp(-CURVE_BEND))
    return intercept + slope * x_max * bend


def simulate_regression(n: int, slope: float, noise: float, intercept: float = 0.6,
                        x_max: int = 12, shape: str = "droite",
                        seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    """n équipes simulées : x = équipes depuis le changement d'outil, y = taux de rebut (%).

    Modèle :
      A. x entier tiré au hasard entre 0 (outil neuf) et x_max ;
      B. y = vrai lien (true_trend) + bruit normal d'écart-type `noise` : le hasard d'une
         équipe (quelques pièces de rebut de plus ou de moins) ;
      C. un taux de rebut ne peut pas être négatif : y coupé à 0. Rare tant que le bruit
         reste petit devant le rebut à outil neuf (σ = 0,3 pour 0,6 % : 2 % des équipes à
         x = 0) ; avec un gros bruit, la coupure aplatit un peu la pente retrouvée.

    Entrée : n ≥ 3, pente (points de % par équipe), bruit σ ≥ 0, rebut à outil neuf (%),
             x_max (équipes), forme ("droite" ou "courbe"), graine.
    Sortie : (x, y), deux tableaux de n valeurs.
    Exemple : simulate_regression(100, 0.07, 0.3) -> pente retrouvée ≈ 0,07 ± 0,02.
    """
    if n < 3:
        raise ValueError("n doit être ≥ 3")
    if noise < 0:
        raise ValueError("noise doit être ≥ 0")
    rng = np.random.default_rng(seed)
    x = rng.integers(0, x_max + 1, n).astype(float)
    y = true_trend(x, slope, intercept, x_max, shape) + rng.normal(0, noise, n)
    return x, np.clip(y, 0, None)



# --- Chapitre 11 : erreur de mesure -----------------------------------------------------------


def simulate_gauge(n: int, process_sigma: float, gauge_sigma: float, bias: float = 0.0,
                   process_mean: float = 0.0, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    """n pièces : leur VRAIE cote, et ce qu'un instrument imparfait en mesure.

    Modèle :
      A. vraie cote ~ normale(process_mean, process_sigma) : la dispersion de la machine ;
      B. mesure = vraie cote + biais + erreur normale(0, gauge_sigma) :
         - biais : erreur SYSTÉMATIQUE, la même à chaque mesure (instrument mal étalonné,
           méthode d'un contrôleur) ;
         - gauge_sigma : erreur ALÉATOIRE (répétabilité) : mesurée deux fois, la même pièce
           ne donne pas deux fois le même chiffre.

    Entrée : n ≥ 1, σ de la machine > 0, σ de la mesure ≥ 0, biais, moyenne machine, graine
             (toutes les cotes dans la même unité, ex. µm d'écart au nominal).
    Sortie : (vraies cotes, mesures), deux tableaux de n valeurs.
    Exemple : simulate_gauge(2000, 3.3, 1.0, 3.0) -> mesures en moyenne 3 µm trop hautes.
    """
    if n < 1:
        raise ValueError("n doit être ≥ 1")
    if process_sigma <= 0 or gauge_sigma < 0:
        raise ValueError("process_sigma doit être > 0 et gauge_sigma ≥ 0")
    rng = np.random.default_rng(seed)
    true_values = rng.normal(process_mean, process_sigma, n)
    return true_values, true_values + bias + rng.normal(0, gauge_sigma, n)


# --- Page 12 : coût de la non-qualité --------------------------------------------------------


def simulate_defect_stages(n: int, escape_share: float, client_share: float,
                           seed: int = 42) -> dict[str, int]:
    """Où sont trouvées n pièces défectueuses : au poste, au contrôle final, chez le client.

    Modèle (chaque pièce au hasard, indépendamment) :
      A. avec la probabilité escape_share, le défaut ÉCHAPPE au poste (pas vu à l'autocontrôle) ;
      B. une pièce échappée arrive chez le client avec la probabilité client_share, sinon le
         contrôle final l'arrête.
    Entrée : n ≥ 0, part échappée au poste (0 à 1), part des échappées qui passent le contrôle
             final (0 à 1), graine.
    Sortie : {"au_poste", "controle_final", "client"} (nombres de pièces, somme = n).
    Exemple : simulate_defect_stages(1000, 0.10, 0.05) -> ≈ 900 / 95 / 5.
    """
    if n < 0:
        raise ValueError("n doit être ≥ 0")
    if not (0 <= escape_share <= 1 and 0 <= client_share <= 1):
        raise ValueError("les parts doivent être entre 0 et 1")
    rng = np.random.default_rng(seed)
    escaped = rng.binomial(n, escape_share)
    client = rng.binomial(escaped, client_share)
    return {"au_poste": int(n - escaped), "controle_final": int(escaped - client),
            "client": int(client)}


# --- Page 13 : vérification -------------------------------------------------------------------


def simulate_guide_runs(n_real: int, power: float, n_decoys: int, alpha: float,
                        runs: int = 2000, seed: int = 42) -> dict[str, np.ndarray]:
    """Des milliers de « guides » qui cherchent n_real vrais effets et n_decoys leurres.

    Modèle : chaque vrai effet est trouvé avec la probabilité `power` (la puissance du test,
    chapitre 7) ; chaque leurre donne une fausse alerte avec la probabilité α. Tout est
    indépendant : trouvés ~ binomiale(n_real, power), fausses alertes ~ binomiale(n_decoys, α).
    Entrée : nombre de vrais effets, puissance (0 à 1), nombre de leurres, α, nombre de guides
             simulés, graine.
    Sortie : {"found": (runs,), "false_alarms": (runs,)} (entiers).
    Exemple : simulate_guide_runs(11, 0.8, 1, 0.05) -> en moyenne 8,8 trouvés, 0,05 fausse alerte.
    """
    if not (0 <= power <= 1 and 0 <= alpha <= 1):
        raise ValueError("power et alpha doivent être entre 0 et 1")
    if n_real < 0 or n_decoys < 0 or runs < 1:
        raise ValueError("n_real, n_decoys ≥ 0 et runs ≥ 1")
    rng = np.random.default_rng(seed)
    return {"found": rng.binomial(n_real, power, runs),
            "false_alarms": rng.binomial(n_decoys, alpha, runs)}
