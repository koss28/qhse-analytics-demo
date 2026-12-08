"""Maîtrise statistique des procédés (MSP / SPC) : capabilité, puis cartes de contrôle.

Chapitre 2 : capabilité Cp / Cpk et Pp / Ppk. Chapitre 3 : dispersion des moyennes (σ/√n).
Chapitre 4 : cartes X̄/R (à venir).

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
# d'écart-type 1. Donc σ ≈ R̄ / d2. Valeurs des tables MSP (à vérifier avec Pillet en S23).
D2 = {2: 1.128, 3: 1.693, 4: 2.059, 5: 2.326, 6: 2.534, 7: 2.704, 8: 2.847, 9: 2.970,
      10: 3.078}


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
    grouped = pd.DataFrame({"x": values, "g": subgroups}).dropna().groupby("g")["x"]
    stats = pd.DataFrame({"r": grouped.max() - grouped.min(), "n": grouped.size()})
    stats = stats[stats["n"].isin(list(D2))]
    if stats.empty:
        return float("nan")
    return float((stats["r"] / stats["n"].map(D2)).mean())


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
