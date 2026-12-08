"""Maîtrise statistique des procédés (MSP / SPC) : capabilité, puis cartes de contrôle.

Chapitre 2 : capabilité Cp / Cpk et Pp / Ppk. Chapitre 3 : dispersion des moyennes (σ/√n,
sous-groupes, zone habituelle des moyennes).
Chapitre 4 : cartes X̄/R (limites, points hors limites).

Conventions retenues dans le guide (usages courants de l'industrie, pas des paramètres du
modèle de données) : un poste est « capable » si Cpk ≥ 1,33 ; en dessous de 1,0, il produit
forcément du rebut, même parfaitement réglé.
"""

import math

import numpy as np
import pandas as pd

CPK_TARGET = 1.33   # exigence client courante (automobile, micromécanique)
CPK_MINIMUM = 1.0   # limites de tolérance à ± 3σ : ~ 2 700 ppm si centré
# Pp / Cp sous ce seuil : la dispersion sur la période dépasse nettement celle d'une équipe
# (σ globale > σ intra de plus de ~ 10 %) -> procédé « instable », à suivre en carte de contrôle
STABILITY_RATIO = 0.9
# σ des moyennes observée / σ attendue (σ intra / √n) au-dessus de ce seuil : les moyennes
# bougent plus que le hasard ne l'explique. Avec ~ 1 000 sous-groupes, le hasard seul fait
# varier ce rapport de quelques % ; 1,2 laisse une marge nette (chapitre 3).
MEANS_RATIO_ALERT = 1.2


def capability_indices(mean: float, sigma: float, low: float | None,
                       high: float | None) -> dict[str, float]:
    """Indices de capabilité d'un procédé de moyenne `mean` et d'écart-type `sigma`.

    Formules :
      Cp  = (LTs − LTi) / 6σ           -> la tolérance « contient » combien de fois la machine ?
      CPU = (LTs − μ) / 3σ             -> marge côté haut, en « 3σ »
      CPL = (μ − LTi) / 3σ             -> marge côté bas
      Cpk = min(CPU, CPL)              -> la marge du côté le plus serré
    Tolérance d'un seul côté (low ou high à None) : Cp n'existe pas (NaN), Cpk = la marge
    du côté qui existe.

    Entrée : moyenne, σ > 0, limites de tolérance (mêmes unités).
    Sortie : {"cp", "cpk", "cpl", "cpu"}.
    Exemple : capability_indices(3, 2.5, -10, 10) -> cp 1,33 ; cpu 0,93 ; cpl 1,73 ; cpk 0,93
    """
    if sigma <= 0:
        raise ValueError("sigma doit être > 0")
    if low is None and high is None:
        raise ValueError("au moins une limite de tolérance est nécessaire")
    cpu = (high - mean) / (3 * sigma) if high is not None else math.nan
    cpl = (mean - low) / (3 * sigma) if low is not None else math.nan
    cp = (high - low) / (6 * sigma) if low is not None and high is not None else math.nan
    cpk = min(v for v in (cpu, cpl) if not math.isnan(v))
    return {"cp": cp, "cpk": cpk, "cpl": cpl, "cpu": cpu}


def capability_verdict(cpk: float, target: float = CPK_TARGET,
                       minimum: float = CPK_MINIMUM) -> str:
    """Verdict lisible : « capable » (≥ target), « limite » (≥ minimum), « non capable ».

    Exemple : capability_verdict(1.1) -> 'limite'
    """
    if cpk >= target:
        return "capable"
    if cpk >= minimum:
        return "limite"
    return "non capable"


def diagnose(cp: float, cpk: float, target: float = CPK_TARGET) -> str:
    """Que régler en premier ? Compare Cp (dispersion seule) et Cpk (dispersion + centrage).

    Règles :
      - "ok"            : Cpk ≥ target, rien d'urgent ;
      - "recentrer"     : Cp ≥ target mais Cpk < target -> la machine est assez précise,
                          elle vise mal : un réglage de la moyenne suffit ;
      - "reduire_sigma" : Cp < target -> même parfaitement centrée, elle resterait trop
                          dispersée : recentrer ne suffira pas (outil, jeu, vibrations…).

    Exemple : diagnose(1.6, 0.9) -> 'recentrer'
    """
    if cpk >= target:
        return "ok"
    if not math.isnan(cp) and cp >= target:
        return "recentrer"
    return "reduire_sigma"


# --- Capabilité sur des mesures réelles ---------------------------------------------------

# Constante d2 : espérance de l'étendue R d'un sous-groupe de n pièces d'une loi normale
# d'écart-type 1. Donc σ ≈ R̄ / d2. Valeurs des tables MSP (n = 5 vérifié avec Pillet, S23).
D2 = {2: 1.128, 3: 1.693, 4: 2.059, 5: 2.326, 6: 2.534, 7: 2.704, 8: 2.847, 9: 2.970,
      10: 3.078}


def subgroup_stats(values: pd.Series, subgroups: pd.Series) -> pd.DataFrame:
    """Résumé de chaque sous-groupe : taille, moyenne, étendue (la base des cartes X̄/R).

    Règles : valeurs manquantes ignorées ; un sous-groupe = un identifiant (ex. report_id :
    les 5 pièces mesurées pendant une équipe).

    Entrée : valeurs et identifiant de sous-groupe (même index).
    Sortie : DataFrame indexé par sous-groupe, dans l'ordre d'apparition (= ordre
             chronologique si les mesures sont triées par date) : n, mean, range (= max − min).
    Exemple : valeurs [1, 3, 2, 2], sous-groupes [a, a, b, b]
              -> a : n 2, mean 2, range 2 ; b : n 2, mean 2, range 0
    """
    grouped = pd.DataFrame({"x": values, "g": subgroups}).dropna().groupby("g", sort=False)["x"]
    return pd.DataFrame({"n": grouped.size(), "mean": grouped.mean(),
                         "range": grouped.max() - grouped.min()})


def within_subgroup_sigma(values: pd.Series, subgroups: pd.Series) -> float:
    """σ « court terme » : la dispersion À L'INTÉRIEUR des sous-groupes (σ = R̄ / d2).

    Idée : 5 pièces mesurées dans la même équipe sont faites dans les mêmes conditions ;
    leur étendue R ne contient que la dispersion propre de la machine, pas les dérives ni les
    réglages qui changent d'une équipe à l'autre.

    Étapes :
      A. pour chaque sous-groupe : étendue R = max − min et taille n ;
      B. R / d2(n) estime σ (d2 dépend de n, table D2) ;
      C. moyenne sur les sous-groupes (si tous ont la même taille, c'est exactement R̄ / d2).
    Sous-groupes de taille 1 ou > 10 ignorés (pas de d2).

    Entrée : valeurs et identifiant de sous-groupe (même index).
    Sortie : σ intra, NaN si aucun sous-groupe utilisable.
    Exemple : sous-groupes [1, 3] et [2, 2] -> (2/1,128 + 0/1,128) / 2 = 0,887
    """
    stats = subgroup_stats(values, subgroups)
    stats = stats[stats["n"].isin(list(D2))]
    if stats.empty:
        return float("nan")
    return float((stats["range"] / stats["n"].map(D2)).mean())


def capability(values: pd.Series, subgroups: pd.Series, low: float | None,
               high: float | None) -> dict[str, float]:
    """Capabilité d'un procédé à partir de ses mesures : Cp/Cpk ET Pp/Ppk.

    Règles :
      - Cp, Cpk : σ intra-sous-groupe (within_subgroup_sigma) = ce que la machine SAIT faire ;
      - Pp, Ppk : σ globale (toutes les mesures, n − 1) = ce qu'elle a VRAIMENT fait sur la
        période, dérives et réglages compris ;
      - Pp ≈ Cp : procédé stable ; Pp nettement < Cp : la moyenne bouge d'un sous-groupe à
        l'autre (dérive, usure, réglages) -> cartes de contrôle (chapitre 4).

    Entrée : mesures, sous-groupe de chaque mesure, limites de tolérance.
    Sortie : {"n", "mean", "sigma_within", "sigma_overall", "cp", "cpk", "pp", "ppk"}.
    """
    x = pd.Series(values, dtype=float)
    mean, overall = float(x.mean()), float(x.std(ddof=1))
    within = within_subgroup_sigma(x, pd.Series(subgroups, index=x.index))
    short = capability_indices(mean, within, low, high)
    long = capability_indices(mean, overall, low, high)
    return {"n": int(x.notna().sum()), "mean": mean, "sigma_within": within,
            "sigma_overall": overall, "cp": short["cp"], "cpk": short["cpk"],
            "pp": long["cp"], "ppk": long["cpk"]}


def capability_table(df: pd.DataFrame, value_col: str, group_cols: list[str],
                     subgroup_col: str, low: float | None,
                     high: float | None) -> pd.DataFrame:
    """capability() pour chaque groupe (machine, ou machine × pièce), avec verdict et action.

    Sortie : une ligne par groupe : n, mean, sigma_within, sigma_overall, cp, cpk, pp, ppk,
    verdict (capability_verdict(cpk)), action (diagnose(cp, cpk)), stable (Pp / Cp ≥
    STABILITY_RATIO) ; triée par Cpk croissant (les postes à traiter d'abord en haut).
    Exemple : capability_table(mesures, "d1_pos", ["origin_workstation_id"], "report_id", -1, 1)
    """
    rows = []
    for key, g in df.groupby(group_cols):
        key = key if isinstance(key, tuple) else (key,)
        cap = capability(g[value_col], g[subgroup_col], low, high)
        rows.append({**dict(zip(group_cols, key)), **cap,
                     "verdict": capability_verdict(cap["cpk"]),
                     "action": diagnose(cap["cp"], cap["cpk"]),
                     "stable": bool(cap["pp"] >= STABILITY_RATIO * cap["cp"])})
    return pd.DataFrame(rows).sort_values("cpk").reset_index(drop=True)


# --- Échantillonnage (chapitre 3) ---------------------------------------------------------


def sigma_of_means(sigma: float | np.ndarray, n: int | np.ndarray) -> float | np.ndarray:
    """Écart-type des MOYENNES de n pièces : σ / √n (« erreur type », standard error).

    Idée : dans la moyenne de n pièces, les écarts au-dessus et au-dessous se compensent en
    partie. La moyenne bouge donc moins qu'une pièce seule, mais pas n fois moins : √n fois
    moins. Pour diviser la dispersion par 2, il faut 4 fois plus de pièces.

    Règles : pièces indépendantes, venant de la même machine stable (même moyenne, même σ) ;
    vrai quelle que soit la forme de la distribution des pièces.

    Entrée : σ des pièces (≥ 0), taille du sous-groupe n ≥ 1 (nombres ou tableaux numpy).
    Sortie : σ des moyennes, même type que l'entrée.
    Exemple : sigma_of_means(3.0, 9) -> 1.0 ; sigma_of_means(3.0, 5) -> 1.342
    """
    n = np.asarray(n, dtype=float)
    if np.any(n < 1):
        raise ValueError("n doit être ≥ 1")
    if np.any(np.asarray(sigma) < 0):
        raise ValueError("sigma doit être ≥ 0")
    result = np.asarray(sigma, dtype=float) / np.sqrt(n)
    return float(result) if result.ndim == 0 else result


def means_dispersion(values: pd.Series, subgroups: pd.Series) -> dict[str, float]:
    """Les moyennes des sous-groupes bougent-elles comme le hasard le prévoit (σ intra / √n) ?

    Idée : si la machine est stable, la seule chose qui fait bouger la moyenne d'une équipe à
    l'autre, c'est le hasard du tirage des n pièces : σ des moyennes ≈ σ intra / √n. Si la
    moyenne de la machine se déplace (usure, dérive, réglages), les moyennes bougent PLUS :
    le rapport observé / attendu dépasse nettement 1.

    Étapes :
      A. moyenne et étendue de chaque sous-groupe (subgroup_stats) ;
      B. σ intra = R̄ / d2 (within_subgroup_sigma) : la dispersion « court terme » ;
      C. attendu : sigma_of_means(σ intra, n), n = taille la plus fréquente des sous-groupes ;
      D. observé : écart-type (n − 1) des moyennes des sous-groupes ;
      E. rapport = observé / attendu (≈ 1 : stable ; > MEANS_RATIO_ALERT : la moyenne bouge).

    Entrée : mesures et sous-groupe de chaque mesure.
    Sortie : {"n_subgroups", "n", "mean", "sigma_within", "sigma_means",
              "sigma_means_expected", "ratio"}.
    Exemple : 1 000 équipes de 5 pièces d'une machine stable -> ratio ≈ 1,0.
    """
    # A. résumé des sous-groupes
    stats = subgroup_stats(values, subgroups)
    # B. dispersion court terme
    within = within_subgroup_sigma(values, subgroups)
    # C. attendu si seul le hasard joue
    n = int(stats["n"].mode().iloc[0])
    expected = sigma_of_means(within, n)
    # D. observé
    observed = float(stats["mean"].std(ddof=1))
    return {"n_subgroups": len(stats), "n": n, "mean": float(stats["mean"].mean()),
            "sigma_within": within, "sigma_means": observed,
            "sigma_means_expected": expected,
            "ratio": observed / expected if expected > 0 else float("nan")}  # E.


def means_dispersion_table(df: pd.DataFrame, value_col: str, group_col: str,
                           subgroup_col: str) -> pd.DataFrame:
    """means_dispersion() pour chaque groupe (machine), avec un drapeau « la moyenne bouge ».

    Sortie : une ligne par groupe : colonnes de means_dispersion + moves (ratio >
    MEANS_RATIO_ALERT) ; triée par rapport décroissant (les machines qui bougent en haut).
    Exemple : means_dispersion_table(mesures, "d1_pos", "origin_workstation_id", "report_id")
    """
    rows = [{group_col: key, **means_dispersion(g[value_col], g[subgroup_col])}
            for key, g in df.groupby(group_col)]
    table = pd.DataFrame(rows)
    table["moves"] = table["ratio"] > MEANS_RATIO_ALERT
    return table.sort_values("ratio", ascending=False).reset_index(drop=True)


def means_zone(center: float, sigma: float, n: int, k: float = 3.0) -> tuple[float, float]:
    """Zone habituelle des moyennes de n pièces : centre ± k · σ / √n.

    Idée : 99,7 % des moyennes d'une machine stable tombent dans centre ± 3σ/√n. C'est
    l'idée des limites d'une carte X̄ (chapitre 4, qui les calculera avec R̄ et la constante
    A2 : même résultat, A2 = 3 / (d2 · √n)). Cette zone est bien plus étroite que la
    tolérance, qui s'applique aux pièces, pas aux moyennes.

    Entrée : centre (moyenne des moyennes), σ des pièces (σ intra), taille n, k (3 par défaut).
    Sortie : (bas, haut).
    Exemple : means_zone(0.0, 0.2, 5) -> (-0.268, 0.268)
    """
    half = k * sigma_of_means(sigma, n)
    return center - half, center + half


# --- Cartes de contrôle X̄ / R (chapitre 4) ------------------------------------------------

# Constantes des cartes X̄/R pour des sous-groupes de n pièces (tables MSP ; n = 5 vérifié
# avec Pillet : A2 = 0,577, D3 = 0, D4 = 2,114).
#   A2 = 3 / (d2 · √n) : passe de R̄ à 3σ/√n, la demi-largeur de la zone des moyennes ;
#   D3, D4 : limites de l'étendue R (D3 = 0 jusqu'à n = 6 : une étendue ne peut pas être < 0).
A2 = {2: 1.880, 3: 1.023, 4: 0.729, 5: 0.577, 6: 0.483, 7: 0.419, 8: 0.373, 9: 0.337,
      10: 0.308}
D3 = {2: 0.0, 3: 0.0, 4: 0.0, 5: 0.0, 6: 0.0, 7: 0.076, 8: 0.136, 9: 0.184, 10: 0.223}
D4 = {2: 3.267, 3: 2.574, 4: 2.282, 5: 2.114, 6: 2.004, 7: 1.924, 8: 1.864, 9: 1.816,
      10: 1.777}


def xbar_r_limits(xbar_bar: float, r_bar: float, n: int) -> dict[str, float]:
    """Limites des cartes X̄ et R à partir de la moyenne des moyennes et de l'étendue moyenne.

    Formules (n = taille des sous-groupes) :
      carte X̄ : centre x̿, LIC = x̿ − A2·R̄, LSC = x̿ + A2·R̄ ;
      carte R : centre R̄, LIC = D3·R̄, LSC = D4·R̄.
    A2·R̄ = 3 · (R̄/d2) / √n = 3 σ/√n : c'est la zone habituelle des moyennes du chapitre 3,
    calculée directement avec l'étendue (plus simple à l'atelier qu'un écart-type).

    Entrée : x̿, R̄ ≥ 0, n entre 2 et 10.
    Sortie : {"xbar_center", "xbar_lcl", "xbar_ucl", "r_center", "r_lcl", "r_ucl"}.
    Exemple (Pillet, p. 57) : xbar_r_limits(10, 0.04, 5)
        -> carte X̄ 9,977 à 10,023 ; carte R 0 à 0,085.
    """
    if n not in A2:
        raise ValueError(f"n = {n} : constantes disponibles pour n de 2 à 10")
    if r_bar < 0:
        raise ValueError("R̄ doit être ≥ 0")
    return {"xbar_center": xbar_bar, "xbar_lcl": xbar_bar - A2[n] * r_bar,
            "xbar_ucl": xbar_bar + A2[n] * r_bar, "r_center": r_bar,
            "r_lcl": D3[n] * r_bar, "r_ucl": D4[n] * r_bar}


def xbar_r(values: pd.Series, subgroups: pd.Series,
           reference: int | None = None) -> tuple[pd.DataFrame, dict[str, float]]:
    """Carte X̄/R : moyenne et étendue de chaque sous-groupe, limites, points hors limites.

    Étapes :
      A. moyenne et étendue de chaque sous-groupe, dans l'ordre d'apparition (subgroup_stats) ;
      B. période de référence : les `reference` premiers sous-groupes (tous si None). On y
         calcule x̿ et R̄, puis les limites (xbar_r_limits). Idée : on fixe les limites sur une
         période où la machine tourne normalement, puis on les GARDE pour surveiller la suite ;
         recalculer les limites avec les points anormaux les élargirait et cacherait le problème ;
      C. chaque sous-groupe : hors limites sur la carte X̄ ? sur la carte R ?

    Règles : n = taille la plus fréquente des sous-groupes (2 à 10) ; les sous-groupes d'une
    autre taille sont ignorés (les constantes dépendent de n).

    Entrée : mesures, sous-groupe de chaque mesure (même index), taille de la référence.
    Sortie : (sous-groupes : n, mean, range, xbar_out, r_out ; limites : xbar_r_limits + "n").
    Exemple : xbar_r(mesures["d1_pos"], mesures["report_id"], reference=20)
    """
    # A. résumé des sous-groupes, une seule taille n
    stats = subgroup_stats(values, subgroups)
    n = int(stats["n"].mode().iloc[0])
    stats = stats[stats["n"] == n].copy()
    # B. limites calculées sur la période de référence
    ref = stats if reference is None else stats.iloc[:reference]
    if ref.empty:
        raise ValueError("période de référence vide")
    limits = xbar_r_limits(float(ref["mean"].mean()), float(ref["range"].mean()), n)
    # C. points hors limites
    stats["xbar_out"] = (stats["mean"] < limits["xbar_lcl"]) | (stats["mean"] > limits["xbar_ucl"])
    stats["r_out"] = (stats["range"] < limits["r_lcl"]) | (stats["range"] > limits["r_ucl"])
    return stats, {**limits, "n": n}


def xbar_r_signal(stats: pd.DataFrame) -> str:
    """Que dit la carte X̄/R ? Lecture dans l'ordre recommandé : la carte R D'ABORD.

    Règles (Pillet : « on analyse toujours la carte R avant la carte X̄ ») :
      - un point hors limites sur la carte R -> "dispersion" : la machine est devenue moins
        régulière (jeu, vibration, matière) ; tant que R n'est pas maîtrisée, la carte X̄ n'est
        pas interprétable, car ses limites sont calculées avec R̄ ;
      - sinon, un point hors limites sur la carte X̄ -> "centrage" : la moyenne a bougé
        (usure d'outil, réglage) : recentrer ;
      - sinon -> "stable" : ne pas toucher à la machine (la régler quand même ajouterait de
        la dispersion).

    Entrée : sous-groupes renvoyés par xbar_r (colonnes xbar_out, r_out).
    Sortie : "dispersion", "centrage" ou "stable".
    """
    if stats["r_out"].any():
        return "dispersion"
    if stats["xbar_out"].any():
        return "centrage"
    return "stable"
