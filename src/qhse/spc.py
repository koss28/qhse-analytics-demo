"""Maîtrise statistique des procédés (MSP / SPC) : capabilité, puis cartes de contrôle.

Chapitre 2 : capabilité Cp / Cpk et Pp / Ppk. Chapitre 3 : dispersion des moyennes (σ/√n,
sous-groupes, zone habituelle des moyennes).
Chapitre 4 : cartes X̄/R (limites, points hors limites).

Conventions retenues dans le guide (usages courants de l'industrie, pas des paramètres du
modèle de données) : un poste est « capable » si Cpk ≥ 1,33 ; en dessous de 1,0, il produit
forcément du rebut, même parfaitement réglé.
"""

import math
from collections.abc import Sequence

import numpy as np
import pandas as pd

CPK_TARGET = 1.33   # exigence client courante (automobile, micromécanique)
CPK_MINIMUM = 1.0   # limites de tolérance à ± 3σ : ~ 2 700 ppm si centré
GRR_GOOD = 10.0     # %R&R (P/T) : moins de 10 % = moyen de mesure acceptable (règle AIAG MSA)
GRR_MAX = 30.0      # plus de 30 % = moyen de mesure inacceptable pour cette tolérance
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


def xbar_r(values: pd.Series, subgroups: pd.Series, reference: int | None = None,
           rules: bool = False) -> tuple[pd.DataFrame, dict[str, float]]:
    """Carte X̄/R : moyenne et étendue de chaque sous-groupe, limites, points hors limites.

    Étapes :
      A. moyenne et étendue de chaque sous-groupe, dans l'ordre d'apparition (subgroup_stats) ;
      B. période de référence : les `reference` premiers sous-groupes (tous si None). On y
         calcule x̿ et R̄, puis les limites (xbar_r_limits). Idée : on fixe les limites sur une
         période où la machine tourne normalement, puis on les GARDE pour surveiller la suite ;
         recalculer les limites avec les points anormaux les élargirait et cacherait le problème ;
      C. chaque sous-groupe est-il signalé sur la carte X̄ ? sur la carte R ?
         rules=False : seulement « point hors limites » ; rules=True : les 3 règles de
         lecture (control_rules : hors limites, séries, tendances).

    Règles : n = taille la plus fréquente des sous-groupes (2 à 10) ; les sous-groupes d'une
    autre taille sont ignorés (les constantes dépendent de n).

    Entrée : mesures, sous-groupe de chaque mesure (même index), taille de la référence,
             règles de séries (oui / non).
    Sortie : (sous-groupes : n, mean, range, xbar_out, r_out = signalé ; limites :
             xbar_r_limits + "n").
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
    # C. points signalés (la carte R aussi : 7 étendues de suite au-dessus de R̄ = la
    #    dispersion a augmenté)
    column = "alerte" if rules else "hors_limites"
    stats["xbar_out"] = control_rules(stats["mean"], limits["xbar_center"], limits["xbar_lcl"],
                                      limits["xbar_ucl"])[column].to_numpy()
    stats["r_out"] = control_rules(stats["range"], limits["r_center"], limits["r_lcl"],
                                   limits["r_ucl"])[column].to_numpy()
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


# --- Règles de lecture et vitesse de détection (chapitre 4) ------------------------------

# Longueur des séries qui déclenchent une alerte (Pillet, règles AFNOR : 7 points ;
# les règles Western Electric / Nelson utilisent 8 ou 9 points pour la même idée).
RUN_RULE = 7
RULES = {
    "hors_limites": "point hors des limites de contrôle",
    "serie": f"{RUN_RULE} points consécutifs du même côté du centre",
    "tendance": f"{RUN_RULE} points consécutifs qui montent (ou qui descendent)",
}


def _rule_flags(x: np.ndarray, center: float, lcl: float, ucl: float,
                run: int = RUN_RULE) -> dict[str, np.ndarray]:
    """Les 3 règles sur un tableau 1D (une carte) ou 2D (une carte par ligne), axe = temps.

    Un point est signalé par une règle de série si la série de `run` points qui FINIT sur lui
    remplit la condition : l'alerte tombe au moment où la série est complète.
    """
    from numpy.lib.stride_tricks import sliding_window_view

    x = np.asarray(x, dtype=float)
    flags = {"hors_limites": (x < lcl) | (x > ucl)}

    def ending_runs(cond: np.ndarray, width: int) -> np.ndarray:
        # cond[..., i] vrai pour `width` positions de suite finissant en i
        out = np.zeros(x.shape, dtype=bool)
        if cond.shape[-1] >= width:
            out[..., x.shape[-1] - cond.shape[-1] + width - 1:] = (
                sliding_window_view(cond, width, axis=-1).all(axis=-1))
        return out

    flags["serie"] = ending_runs(x > center, run) | ending_runs(x < center, run)
    step = np.diff(x, axis=-1)  # 7 points qui montent = 6 hausses de suite
    flags["tendance"] = ending_runs(step > 0, run - 1) | ending_runs(step < 0, run - 1)
    return flags


def control_rules(values: Sequence[float], center: float, lcl: float, ucl: float,
                  run: int = RUN_RULE) -> pd.DataFrame:
    """Applique les règles de lecture d'une carte de contrôle, point par point.

    Règles (RULES) :
      - hors_limites : le point sort de [LIC, LSC] -> changement net ;
      - serie        : `run` points de suite du même côté du centre -> petit décalage de la
                       moyenne (chaque point seul reste dans les limites, mais le hasard ne
                       met pas 7 fois de suite le même côté : probabilité 2 × (1/2)^7 ≈ 1,6 %) ;
      - tendance     : `run` points de suite qui montent (ou descendent) -> dérive (usure).
    Un point exactement sur le centre casse une série.

    Entrée : valeurs dans l'ordre du temps (moyennes x̄, étendues R, proportions p…), centre,
             limites, longueur des séries.
    Sortie : DataFrame (même ordre) : une colonne booléenne par règle + "alerte" (au moins une).
    Exemple : control_rules([1, 1, 1, 1, 1, 1, 1], 0, -3, 3)["serie"] -> vrai au 7e point.
    """
    flags = _rule_flags(np.asarray(values, dtype=float), center, lcl, ucl, run)
    table = pd.DataFrame(flags)
    table["alerte"] = table[list(RULES)].any(axis=1)
    return table


def arl_limits_only(shift: float, n: int, k: float = 3.0) -> float:
    """Nombre MOYEN de sous-groupes avant l'alerte « point hors limites » (ARL, average run length).

    Idée : après un décalage de la moyenne de `shift` × σ (σ des pièces), la moyenne de n
    pièces se décale de shift·√n écarts-types des moyennes (chapitre 3). Chaque point a une
    probabilité p de sortir des limites ± k σ/√n ; en moyenne, il faut 1/p points pour en voir
    un sortir (comme un dé : 1 chance sur 6 -> 6 lancers en moyenne).

    Formule : p = Φ(−k − shift·√n) + 1 − Φ(k − shift·√n) ; ARL = 1 / p.
    Repères (n = 5, k = 3) : pas de décalage -> 370 (une fausse alerte tous les 370 points) ;
    1σ -> ≈ 4,5.

    Entrée : décalage en σ des pièces (≥ 0), taille n ≥ 1, k.
    Sortie : ARL (en sous-groupes).
    Exemple : arl_limits_only(0, 5) -> 370.4
    """
    from scipy.stats import norm

    delta = shift * math.sqrt(n)
    p = norm.cdf(-k - delta) + norm.sf(k - delta)
    return float(1 / p)


def simulate_run_length(shift: float, n: int, rules: bool = True, runs: int = 2000,
                        max_subgroups: int = 2000, seed: int = 42) -> np.ndarray:
    """Combien de sous-groupes avant la première alerte ? Simulation de `runs` cartes.

    Pourquoi simuler : avec les règles de séries, il n'y a pas de formule simple comme 1/p
    (une alerte dépend des points précédents). On fait tourner beaucoup de cartes et on compte.

    Étapes :
      A. moyennes réduites (en σ/√n) après un décalage de shift·√n : loi normale ;
      B. limites connues ± 3, centre 0 (on suppose la période de référence parfaite) ;
      C. règles : seulement « hors limites » (rules=False) ou les 3 règles (RULES) ;
      D. pour chaque carte, rang du premier point signalé (1 = le premier sous-groupe) ;
         sans alerte dans max_subgroups, on compte max_subgroups (la moyenne est alors un
         minimum).

    Entrée : décalage en σ des pièces, taille n, règles, nombre de cartes, longueur max, graine.
    Sortie : tableau de `runs` longueurs (sous-groupes avant l'alerte).
    Exemple : simulate_run_length(1.0, 5, rules=False).mean() ≈ 4,5 (= arl_limits_only(1, 5))
    """
    rng = np.random.default_rng(seed)
    # A. moyennes réduites
    z = rng.standard_normal((runs, max_subgroups)) + shift * math.sqrt(n)
    # B–C. règles
    flags = _rule_flags(z, 0.0, -3.0, 3.0)
    alert = flags["hors_limites"]
    if rules:
        alert = alert | flags["serie"] | flags["tendance"]
    # D. premier point signalé
    first = np.where(alert.any(axis=1), alert.argmax(axis=1) + 1, max_subgroups)
    return first


# --- Carte p : proportion de pièces mauvaises ---------------------------------------------


def p_chart(defectives: Sequence[float], sizes: Sequence[float],
            reference: int | None = None) -> tuple[pd.DataFrame, float]:
    """Carte p : la proportion de pièces mauvaises de chaque sous-groupe (équipe), et ses limites.

    Idée : comme la carte X̄, mais pour un comptage (bon / mauvais) au lieu d'une mesure.
    La proportion d'une équipe varie par hasard autour de p̄, d'autant moins que l'équipe a
    produit beaucoup de pièces (loi binomiale) : σ_p = √(p̄(1 − p̄) / n).

    Étapes :
      A. p de chaque équipe = pièces mauvaises / pièces produites ;
      B. p̄ = total mauvaises / total produites sur la période de référence (les `reference`
         premières équipes, toutes si None) ;
      C. limites de CHAQUE équipe : p̄ ± 3 √(p̄(1 − p̄) / n), LIC tronquée à 0 (une proportion
         n'est jamais négative) ; elles sont plus larges pour les petites équipes ;
      D. hors limites ? (équipes sans production ignorées : p n'existe pas).

    Entrée : pièces mauvaises et produites par équipe (ordre du temps), taille de la référence.
    Sortie : (DataFrame : n, p, lcl, ucl, out ; p̄).
    Exemple : 400 pièces par équipe, p̄ = 1 % -> limites 0 % à 2,49 %.
    """
    d = np.asarray(defectives, dtype=float)
    size = np.asarray(sizes, dtype=float)
    keep = size > 0
    table = pd.DataFrame({"n": size, "p": np.where(keep, d / np.where(keep, size, 1), np.nan)})
    table = table[keep].copy()
    # B. p̄ sur la référence
    ref_d, ref_n = d[keep], size[keep]
    if reference is not None:
        ref_d, ref_n = ref_d[:reference], ref_n[:reference]
    if ref_n.sum() == 0:
        raise ValueError("période de référence vide")
    p_bar = float(ref_d.sum() / ref_n.sum())
    # C. limites point par point
    half = 3 * np.sqrt(p_bar * (1 - p_bar) / table["n"])
    table["lcl"] = np.maximum(0.0, p_bar - half)
    table["ucl"] = p_bar + half
    # D. hors limites
    table["out"] = (table["p"] < table["lcl"]) | (table["p"] > table["ucl"])
    return table, p_bar


# --- Alerte avant un événement (chapitre 4, données) -----------------------------------------


def alert_lead_times(times: pd.Series, alerts: pd.Series, events: Sequence[pd.Timestamp],
                     window_days: float = 21) -> tuple[pd.DataFrame, int]:
    """La carte avait-elle donné l'alerte AVANT chaque événement (panne, casse) ? Combien avant ?

    Règles :
      - fenêtre d'un événement : les `window_days` jours qui le précèdent (l'événement exclu) ;
      - « première alerte » = premier sous-groupe signalé dans la fenêtre ; avance = temps entre
        cette alerte et l'événement, en jours et en sous-groupes (équipes) ;
      - les alertes HORS de toutes les fenêtres sont comptées à part : ce sont des alertes sans
        événement à la suite (fausses alertes, ou causes que le registre ne montre pas).

    Entrée : date de chaque sous-groupe, alerte (booléen, même index), dates des événements,
             largeur de la fenêtre en jours.
    Sortie : (une ligne par événement : event, first_alert, days_before, subgroups_before,
              alerts_in_window ; nombre d'alertes hors fenêtres).
    Exemple : casse le 15/05, première alerte le 06/05 -> days_before 8 (jours entiers).
    """
    times = pd.Series(times)
    alerts = pd.Series(alerts, index=times.index).astype(bool)
    in_any_window = pd.Series(False, index=times.index)
    rows = []
    for event in events:
        # A. sous-groupes de la fenêtre qui précède l'événement
        window = (times < event) & (times >= event - pd.Timedelta(days=window_days))
        in_any_window |= window
        flagged = times[window & alerts]
        # B. première alerte et avance
        first = flagged.min() if len(flagged) else pd.NaT
        rows.append({
            "event": event, "first_alert": first,
            "days_before": (event - first).days if len(flagged) else None,
            "subgroups_before": int((window & (times >= first)).sum()) if len(flagged) else 0,
            "alerts_in_window": int(len(flagged)),
        })
    # C. alertes sans événement à la suite
    others = int((alerts & ~in_any_window).sum())
    return pd.DataFrame(rows), others


# --- Fourchette du Cpk (chapitre 6) ----------------------------------------------------------


def cpk_ci(cpk: float, n: int, level: float = 0.95) -> tuple[float, float]:
    """Intervalle de confiance d'un Cpk estimé sur n pièces (approximation de Bissell).

    Formule : Cpk ± z · √( 1 / (9n) + Cpk² / (2(n − 1)) ).
    Idée : le Cpk dépend de la moyenne ET de σ estimés sur les pièces ; avec 25 pièces,
    tous deux sont incertains, et le Cpk aussi : ± 0,4 environ autour de 1,3.
    Limite : la fourchette ne couvre que le hasard du tirage des n pièces, pas les changements
    de la machine dans le temps (une étude courte ne voit qu'une période).

    Entrée : Cpk estimé, nombre de pièces n ≥ 2, niveau.
    Sortie : (bas, haut).
    Exemple : cpk_ci(1.33, 25) -> (0,93, 1,73) ; cpk_ci(1.33, 125) -> (1,15, 1,51)
    """
    from scipy.stats import norm

    if n < 2:
        raise ValueError("n doit être ≥ 2")
    z = float(norm.ppf((1 + level) / 2))
    half = z * math.sqrt(1 / (9 * n) + cpk**2 / (2 * (n - 1)))
    return cpk - half, cpk + half


def capability_verdict_ci(low: float, high: float, target: float = CPK_TARGET) -> str:
    """Verdict qui tient compte de la fourchette du Cpk.

    Règles : toute la fourchette ≥ objectif -> "capable" (prouvé) ; toute la fourchette sous
    l'objectif -> "non capable" (prouvé) ; sinon -> "indécis" (il faut plus de pièces).
    """
    if low >= target:
        return "capable"
    if high < target:
        return "non capable"
    return "indécis"


def capability_ci_table(df: pd.DataFrame, value_col: str, group_col: str, subgroup_col: str,
                        low: float | None, high: float | None, n_pieces: int | None = None,
                        level: float = 0.95) -> pd.DataFrame:
    """Cpk de chaque groupe (machine) sur ses n_pieces PREMIÈRES pièces, avec sa fourchette.

    Comme une étude de capabilité de lancement : on ne dispose que des premières pièces.
    Règles : df doit être trié dans l'ordre du temps ; n_pieces = None -> toutes les pièces ;
    Cpk sur σ intra (capability) ; fourchette cpk_ci ; verdict capability_verdict_ci.

    Entrée : mesures, colonnes valeur / groupe / sous-groupe, limites, nombre de pièces, niveau.
    Sortie : une ligne par groupe : n, cpk, cpk_low, cpk_high, verdict ; ordre des groupes.
    """
    rows = []
    for key, g in df.groupby(group_col, sort=True):
        part = g if n_pieces is None else g.head(n_pieces)
        cap = capability(part[value_col], part[subgroup_col], low, high)
        lo, hi = cpk_ci(cap["cpk"], cap["n"], level)
        rows.append({group_col: key, "n": cap["n"], "cpk": cap["cpk"], "cpk_low": lo,
                     "cpk_high": hi, "verdict": capability_verdict_ci(lo, hi)})
    return pd.DataFrame(rows)



# --- Erreur de mesure, MSA (chapitre 11) ------------------------------------------------------


def misclassified(true_values: Sequence[float], measured: Sequence[float],
                  low: float, high: float) -> np.ndarray:
    """True pour chaque pièce que la mesure classe mal (bonne refusée ou mauvaise acceptée).

    Règle : « bonne » = vraie cote dans [low, high] ; « déclarée bonne » = mesure dans
    [low, high] ; mal classée quand les deux ne sont pas d'accord.
    Exemple : vraies [0, 9, 11], mesurées [0, 11, 9], tolérance ± 10 -> [False, True, True].
    """
    true_values = np.asarray(true_values, dtype=float)
    measured = np.asarray(measured, dtype=float)
    good = (true_values >= low) & (true_values <= high)
    accepted = (measured >= low) & (measured <= high)
    return good != accepted


def measurement_decisions(true_values: Sequence[float], measured: Sequence[float],
                          low: float, high: float) -> dict:
    """Ce que la mesure fait des pièces : bonnes refusées, mauvaises acceptées.

    Règles : une pièce est BONNE si sa vraie cote est dans [low, high] ; elle est DÉCLARÉE
    bonne si sa MESURE est dans [low, high] (limites incluses). Quatre cas :
      - bonne et déclarée bonne, mauvaise et déclarée mauvaise : décisions justes ;
      - faux rebut (false_reject) : bonne pièce déclarée mauvaise -> on jette une pièce bonne ;
      - fausse acceptation (false_accept) : mauvaise pièce déclarée bonne -> elle part chez
        le client (le cas le plus grave).
    Les taux sont en % de TOUTES les pièces (pour comparer à un taux de rebut).

    Entrée : vraies cotes, cotes mesurées (même longueur, mêmes unités), limites de tolérance.
    Sortie : {"n", "bad", "declared_bad", "false_reject", "false_accept",
              "bad_pct", "declared_bad_pct", "false_reject_pct", "false_accept_pct"}.
    Exemple : vraies [0, 9, 11], mesurées [0, 11, 9], tolérance ± 10
              -> 1 faux rebut (la 2e), 1 fausse acceptation (la 3e).
    """
    true_values = np.asarray(true_values, dtype=float)
    measured = np.asarray(measured, dtype=float)
    if true_values.shape != measured.shape or len(true_values) == 0:
        raise ValueError("vraies cotes et mesures : même longueur, au moins une pièce")
    # A. Vérité et décision, pièce par pièce
    good = (true_values >= low) & (true_values <= high)
    accepted = (measured >= low) & (measured <= high)
    # B. Les quatre cas
    counts = {"n": len(true_values), "bad": int((~good).sum()),
              "declared_bad": int((~accepted).sum()),
              "false_reject": int((good & ~accepted).sum()),
              "false_accept": int((~good & accepted).sum())}
    # C. En % de toutes les pièces
    for key in ("bad", "declared_bad", "false_reject", "false_accept"):
        counts[f"{key}_pct"] = 100 * counts[key] / counts["n"]
    return counts


def gauge_ratio(gauge_sigma: float, low: float, high: float) -> float:
    """%R&R rapporté à la tolérance (ratio P/T) : la part de la tolérance « mangée » par la mesure.

    Formule : 100 × 6 σ_mesure / (LTs − LTi). σ_mesure = dispersion de la MESURE d'une même
    pièce (répétabilité de l'instrument + reproductibilité entre opérateurs).
    Lecture (règle AIAG MSA) : < GRR_GOOD (10 %) bon ; jusqu'à GRR_MAX (30 %) acceptable
    selon l'enjeu ; au-delà, la mesure ne peut pas trier les pièces de cette tolérance.
    Entrée : σ de la mesure ≥ 0, limites (mêmes unités).
    Sortie : % (0 = mesure parfaite).
    Exemple : gauge_ratio(1.0, -10, 10) -> 30 (σ 1 µm pour ± 10 µm : à la limite).
    """
    if gauge_sigma < 0:
        raise ValueError("gauge_sigma doit être ≥ 0")
    if high <= low:
        raise ValueError("il faut high > low")
    return 100 * 6 * gauge_sigma / (high - low)


def gauge_verdict(ratio_pct: float, good: float = GRR_GOOD, maximum: float = GRR_MAX) -> str:
    """Verdict lisible du %R&R : « bon » (< 10 %), « acceptable » (≤ 30 %), « inacceptable ».

    Exemple : gauge_verdict(18) -> 'acceptable'
    """
    if ratio_pct < good:
        return "bon"
    if ratio_pct <= maximum:
        return "acceptable"
    return "inacceptable"


def gap_to_reference(measures: pd.DataFrame, reference: pd.DataFrame, keys: list[str],
                     value: str) -> pd.Series:
    """Écart de chaque mesure à la moyenne des mesures de RÉFÉRENCE prises dans les mêmes cas.

    Usage MSA sans pièce étalon : le contrôleur et l'opérateur mesurent des pièces de la même
    machine, le même jour, à la même équipe ; la machine est la même pour les deux, donc ce qui
    reste comme écart moyen est le BIAIS du contrôleur (par rapport à l'autocontrôle).
    Comparer directement deux contrôleurs qui ne travaillent pas à la même équipe mélangerait
    leur biais avec un éventuel effet de l'équipe.

    Règles : référence = moyenne de `value` dans `reference` par combinaison de `keys` ;
    pas de référence pour une combinaison -> NaN.
    Entrée : mesures à juger, mesures de référence, colonnes clés (ex. poste d'origine, date,
             équipe), colonne de valeur (même unité dans les deux tables).
    Sortie : Series (même index que measures) : mesure − moyenne de référence.
    Exemple : contrôleur 4,0 µm ; opérateurs du même poste, même équipe : 1,0 et 0,0 -> + 3,5.
    """
    ref = reference.groupby(keys)[value].mean().rename("_ref")
    joined = measures[keys + [value]].join(ref, on=keys)
    return (joined[value] - joined["_ref"]).rename("gap")
