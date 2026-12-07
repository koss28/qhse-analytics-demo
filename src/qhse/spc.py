"""Maîtrise statistique des procédés (MSP / SPC) : capabilité, puis cartes de contrôle.

Chapitre 2 : capabilité Cp / Cpk (ce module). Chapitre 4 : cartes X̄/R (à venir).

Conventions retenues dans le guide (usages courants de l'industrie, pas des paramètres du
modèle de données) : un poste est « capable » si Cpk ≥ 1,33 ; en dessous de 1,0, il produit
forcément du rebut, même parfaitement réglé.
"""

import math

CPK_TARGET = 1.33   # exigence client courante (automobile, micromécanique)
CPK_MINIMUM = 1.0   # limites de tolérance à ± 3σ : ~ 2 700 ppm si centré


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
