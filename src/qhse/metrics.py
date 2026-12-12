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


# --- Corrélation (chapitre 5) ---------------------------------------------------------------


def _paired(x: Sequence[float], y: Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    """Paires (x, y) sans valeur manquante ; x et y doivent avoir la même longueur."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if x.shape != y.shape:
        raise ValueError("x et y doivent avoir la même longueur")
    keep = ~(np.isnan(x) | np.isnan(y))
    return x[keep], y[keep]


def correlation(x: Sequence[float], y: Sequence[float], method: str = "pearson") -> float:
    """Coefficient de corrélation r entre deux séries : −1 (opposées) … 0 (aucun lien) … +1.

    Méthodes :
      - "pearson"  : lien en LIGNE DROITE ; r = covariance / (σx · σy). Sensible aux points
                     aberrants : un seul point très loin peut créer ou effacer un lien ;
      - "spearman" : même calcul sur les RANGS (1er, 2e, 3e…) au lieu des valeurs : mesure si
                     y monte quand x monte, même si ce n'est pas en ligne droite ; un point
                     aberrant n'est plus qu'un rang parmi d'autres, il pèse beaucoup moins.

    Règles : paires avec NaN ignorées ; moins de 3 paires, ou une série constante -> NaN.
    Entrée : x, y (même longueur), méthode.
    Sortie : r.
    Exemple : correlation([1, 2, 3], [2, 4, 7]) -> 0.99 ; spearman -> 1.0
    """
    if method not in ("pearson", "spearman"):
        raise ValueError(f"méthode inconnue : {method!r} (pearson ou spearman)")
    x, y = _paired(x, y)
    if len(x) < 3 or x.std() == 0 or y.std() == 0:
        return float("nan")
    if method == "spearman":
        # A. remplacer les valeurs par leurs rangs (ex aequo : rang moyen)
        x = pd.Series(x).rank().to_numpy()
        y = pd.Series(y).rank().to_numpy()
    # B. r de Pearson
    return float(np.corrcoef(x, y)[0, 1])


def partial_correlation(x: Sequence[float], y: Sequence[float],
                        control: Sequence[float]) -> float:
    """Corrélation entre x et y « à control égal » : le lien qui reste sans le facteur commun.

    Idée : si une troisième grandeur (la cadence, la saison…) fait monter x ET y, x et y sont
    corrélés sans que l'un agisse sur l'autre. On retire de x et de y ce que `control`
    explique (droite de régression), puis on corrèle ce qui reste (les résidus).

    Étapes :
      A. résidus de x après la droite x ~ control (linear_residuals) ;
      B. résidus de y après la droite y ~ control ;
      C. r de Pearson entre les deux résidus.

    Entrée : x, y, control (même longueur).
    Sortie : r partiel (NaN si moins de 4 paires complètes).
    Exemple : x et y tous deux poussés par la cadence, sans lien direct -> r ≈ 0,6 mais
              partial_correlation ≈ 0.
    """
    x, y, z = (np.asarray(v, dtype=float) for v in (x, y, control))
    if not (x.shape == y.shape == z.shape):
        raise ValueError("x, y et control doivent avoir la même longueur")
    keep = ~(np.isnan(x) | np.isnan(y) | np.isnan(z))
    x, y, z = x[keep], y[keep], z[keep]
    if len(x) < 4 or z.std() == 0:
        return float("nan")
    return correlation(linear_residuals(x, z), linear_residuals(y, z))


def linear_residuals(values: Sequence[float], control: Sequence[float]) -> np.ndarray:
    """Ce qui reste de `values` quand on retire la part expliquée par `control` (en ligne droite).

    Étapes : droite des moindres carrés values ≈ a · control + b, puis résidu = valeur − droite.
    Les résidus ont une moyenne nulle ; ils montrent les écarts « à control égal ».

    Entrée : valeurs et facteur de contrôle (même longueur, sans NaN, control non constant).
    Sortie : tableau des résidus.
    Exemple : linear_residuals([2, 4, 6], [1, 2, 3]) -> [0, 0, 0] (tout est expliqué).
    """
    v, z = np.asarray(values, dtype=float), np.asarray(control, dtype=float)
    slope, intercept = np.polyfit(z, v, 1)
    return v - (slope * z + intercept)


# --- Données datées : rebut par jour, autour d'un événement, par jour de semaine -----------


def daily_scrap(shift_reports: pd.DataFrame, defect_counts: pd.DataFrame) -> pd.DataFrame:
    """Pièces produites et rebutées par poste qui FABRIQUE et par jour.

    Règles (comme scrap_rate_pct) : défaut compté au poste d'origine ; date = date du rapport
    où il a été trouvé (le plus souvent le jour même) ; postes de contrôle (C…) exclus ;
    jour sans défaut -> 0.

    Entrée : tables shift_reports et defect_counts.
    Sortie : DataFrame indexé par (workstation_id, date), colonnes produced, scrap ; trié.
    """
    made = shift_reports[~shift_reports["workstation_id"].str.startswith("C")]
    produced = made.groupby(["workstation_id", "date"])["qty_produced"].sum()
    dated = defect_counts.merge(shift_reports[["report_id", "date"]], on="report_id")
    scrap = dated.groupby(["origin_workstation_id", "date"])["qty"].sum()
    scrap.index = scrap.index.set_names(["workstation_id", "date"])
    table = pd.DataFrame({"produced": produced}).join(scrap.rename("scrap")).fillna({"scrap": 0})
    return table.sort_index()


def event_study(daily: pd.DataFrame, events: pd.DataFrame, before: int = 10,
                after: int = 5) -> pd.DataFrame:
    """Rebut autour d'un événement (panne…) : jour par jour, comparé au rebut habituel du poste.

    Idée (« étude d'événement ») : on aligne tous les événements sur le même jour 0, puis on
    regarde le rebut les jours ouvrés d'avant (−1, −2…) et d'après (+1…). Si le rebut annonce
    l'événement, la courbe monte AVANT 0.

    Étapes :
      A. pour chaque événement : jours de production du poste, position du jour de l'événement ;
      B. pour chaque décalage k de −before à +after : rebut et production de ce jour-là ;
      C. rapport = (rebut / production au jour k, tous événements) / (rebut habituel des
         postes concernés, pondéré par la production du jour k). 1 = habituel ; 1,5 = +50 %.

    Entrée : daily_scrap(…), événements (colonnes workstation_id, date : jour normalisé),
             nombre de jours ouvrés avant / après.
    Sortie : DataFrame : k, ratio, events (événements qui ont un jour k).
    Exemple : event_study(daily_scrap(sr, dc), pannes_M07) -> ratio ≈ 1,6 à k = −5.
    """
    totals = daily.groupby(level="workstation_id")[["produced", "scrap"]].sum()
    usual = totals["scrap"] / totals["produced"]
    rows = []
    for event in events.itertuples():
        if event.workstation_id not in totals.index:
            continue
        # A. jours de production de ce poste
        machine = daily.loc[event.workstation_id]
        position = machine.index.searchsorted(event.date)
        # B. jour k
        for k in range(-before, after + 1):
            i = position + k
            if 0 <= i < len(machine):
                day = machine.iloc[i]
                rows.append((k, day["scrap"], day["produced"], usual[event.workstation_id]))
    frame = pd.DataFrame(rows, columns=["k", "scrap", "produced", "usual"])
    # C. rapport au rebut habituel
    frame["expected"] = frame["usual"] * frame["produced"]
    grouped = frame.groupby("k")
    return pd.DataFrame({
        "ratio": grouped["scrap"].sum() / grouped["expected"].sum(),
        "events": grouped.size(),
    }).reset_index()


WEEKDAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi"]


def weekday_profile(event_times: pd.Series, working_days: pd.Series) -> tuple[pd.DataFrame, float]:
    """Événements par jour ouvré selon le jour de la semaine, et corrélation jour × nombre.

    Règles :
      - on divise par le NOMBRE de lundis, mardis… travaillés (les jours fériés tombent
        inégalement : sans cela, un jour paraîtrait plus sûr seulement parce qu'il est moins
        travaillé) ;
      - corrélation de Spearman entre le rang du jour (lundi = 1 … vendredi = 5) et le nombre
        d'événements de chaque jour ouvré : y en a-t-il plus à mesure que la semaine avance ?

    Entrée : date-heure des événements, dates des jours ouvrés (sans doublon).
    Sortie : (DataFrame par jour : day, events, days, per_day ; r).
    """
    days = pd.Series(pd.to_datetime(working_days)).drop_duplicates().sort_values()
    when = pd.to_datetime(event_times)
    if getattr(when.dt, "tz", None) is not None:
        when = when.dt.tz_localize(None)  # heure locale gardée : on veut le jour du calendrier
    counts = when.dt.normalize().value_counts().reindex(days, fill_value=0)
    weekday = days.dt.day_of_week.to_numpy()
    table = pd.DataFrame({"events": counts.groupby(weekday).sum(),
                          "days": pd.Series(weekday).value_counts().sort_index()})
    table = table.reindex(range(5), fill_value=0)
    table["per_day"] = table["events"] / table["days"]
    table.insert(0, "day", WEEKDAYS)
    return table.reset_index(drop=True), correlation(weekday + 1, counts.to_numpy(), "spearman")


# --- Intervalle de confiance (chapitre 6) -----------------------------------------------------

CI_METHODS = ("t", "z")


def critical_value(level: float, n: int, method: str = "t") -> float:
    """Le « nombre d'écarts-types » à prendre de chaque côté pour un niveau de confiance donné.

    Règles :
      - "z" : loi normale, ne dépend pas de n (95 % -> 1,96) ;
      - "t" : loi de Student à n − 1 degrés de liberté. Avec peu de pièces, s (l'écart-type
              estimé) peut tomber trop petit par hasard : t est plus grand que z pour
              compenser (n = 5, 95 % -> 2,78). Quand n grandit, t se rapproche de z.

    Entrée : niveau entre 0 et 1 (0,95), nombre de mesures n ≥ 2, méthode.
    Sortie : valeur critique (> 0).
    Exemple : critical_value(0.95, 5) -> 2.776 ; critical_value(0.95, 5, "z") -> 1.960
    """
    from scipy.stats import t as student

    if not 0 < level < 1:
        raise ValueError("level doit être entre 0 et 1 (ex. 0.95)")
    if method not in CI_METHODS:
        raise ValueError(f"méthode inconnue : {method!r} ({', '.join(CI_METHODS)})")
    if n < 2:
        raise ValueError("n doit être ≥ 2")
    tail = (1 + level) / 2  # ex. 0,975 : 2,5 % de chaque côté
    return float(norm.ppf(tail) if method == "z" else student.ppf(tail, n - 1))


def mean_ci(values: Sequence[float] | np.ndarray, level: float = 0.95,
            method: str = "t") -> dict[str, float]:
    """Intervalle de confiance de la MOYENNE d'une machine, à partir de quelques pièces.

    Formule : x̄ ± c · s / √n, c = critical_value(level, n, method).
      - s / √n : dispersion de la moyenne (chapitre 3), avec s estimé sur les pièces ;
      - c : combien de ces écarts on prend de chaque côté (t, ou z par erreur).
    Lecture : si on refaisait l'échantillonnage souvent, `level` (95 %) des intervalles ainsi
    construits contiendraient la vraie moyenne.

    Règles : NaN ignorés ; moins de 2 valeurs -> bornes NaN.
    Entrée : mesures, niveau, méthode ("t" par défaut, "z" pour montrer l'erreur).
    Sortie : {"n", "mean", "low", "high", "half_width"}.
    Exemple : mean_ci([10, 12, 11, 13, 9]) -> moyenne 11, ± 1,96 (t à 4 ddl : 2,776 × 1,58 / √5).
    """
    x = np.asarray(values, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 2:
        nan = float("nan")
        return {"n": n, "mean": float(x.mean()) if n else nan, "low": nan, "high": nan,
                "half_width": nan}
    half = critical_value(level, n, method) * x.std(ddof=1) / np.sqrt(n)
    mean = float(x.mean())
    return {"n": n, "mean": mean, "low": float(mean - half), "high": float(mean + half),
            "half_width": float(half)}


def mean_ci_table(samples: np.ndarray, level: float = 0.95, method: str = "t") -> pd.DataFrame:
    """mean_ci pour chaque LIGNE d'un tableau (un échantillon par ligne), en une fois.

    Entrée : tableau (k échantillons, n mesures), niveau, méthode.
    Sortie : DataFrame de k lignes : mean, low, high.
    Exemple : mean_ci_table(simulate_subgroups(50, 5, sigma=3.0)) -> 50 intervalles.
    """
    samples = np.asarray(samples, dtype=float)
    n = samples.shape[1]
    mean = samples.mean(axis=1)
    half = critical_value(level, n, method) * samples.std(axis=1, ddof=1) / np.sqrt(n)
    return pd.DataFrame({"mean": mean, "low": mean - half, "high": mean + half})


def coverage_pct(intervals: pd.DataFrame, true_value: float) -> float:
    """Pourcentage des intervalles (colonnes low, high) qui contiennent la vraie valeur."""
    hit = (intervals["low"] <= true_value) & (intervals["high"] >= true_value)
    return float(100 * hit.mean())


def t_vs_normal_density(grid: Sequence[float], n: int) -> pd.DataFrame:
    """Hauteur des courbes de Student (n − 1 degrés de liberté) et de la loi normale.

    Pour le dessin du chapitre 6 : la courbe de Student est plus basse au centre et plus
    haute sur les bords (« bords épais ») ; elle rejoint la normale quand n grandit.

    Entrée : abscisses (en écarts-types), nombre de mesures n ≥ 2.
    Sortie : DataFrame : x, student, normal.
    """
    from scipy.stats import t as student

    if n < 2:
        raise ValueError("n doit être ≥ 2")
    x = np.asarray(grid, dtype=float)
    return pd.DataFrame({"x": x, "student": student.pdf(x, n - 1), "normal": norm.pdf(x)})


def proportion_ci(count: float, total: float, level: float = 0.95) -> dict[str, float]:
    """Intervalle de confiance d'une proportion (taux de rebut…), méthode de Wilson.

    Pourquoi Wilson : la formule « simple » p ± z·√(p(1 − p)/n) se trompe quand p est petit
    (rebut de 1 %) ou n faible : elle peut même descendre sous 0. Wilson reste dans [0, 1] et
    tient sa promesse de couverture.

    Formule : centre = (p + z²/2n) / (1 + z²/n) ;
              demi-largeur = z · √(p(1 − p)/n + z²/4n²) / (1 + z²/n).
    Hypothèse : pièces indépendantes. Les pièces d'une même équipe ne le sont pas tout à
    fait (même outil, même matière) : la fourchette réelle est un peu plus large.

    Entrée : nombre de pièces mauvaises, nombre de pièces, niveau.
    Sortie : {"p", "low", "high"} en proportions (0–1) ; NaN si total = 0.
    Exemple : proportion_ci(17, 1000) -> p 0,017, de 0,0106 à 0,0271.
    """
    if total <= 0:
        nan = float("nan")
        return {"p": nan, "low": nan, "high": nan}
    if not 0 <= count <= total:
        raise ValueError("count doit être entre 0 et total")
    z = critical_value(level, 2, "z")
    p = count / total
    denom = 1 + z**2 / total
    center = (p + z**2 / (2 * total)) / denom
    half = z * np.sqrt(p * (1 - p) / total + z**2 / (4 * total**2)) / denom
    return {"p": float(p), "low": float(max(0.0, center - half)),
            "high": float(min(1.0, center + half))}


def scrap_ci_by_post(daily: pd.DataFrame, level: float = 0.95) -> pd.DataFrame:
    """Taux de rebut de chaque poste sur la période donnée, avec sa fourchette (Wilson).

    Entrée : daily_scrap(…) déjà filtré sur la période (et les postes) voulus, niveau.
    Sortie : DataFrame indexé par poste : scrap, produced, pct, low_pct, high_pct (en %).
    Exemple : scrap_ci_by_post(daily[janvier]) -> M12 : 1,71 % (1,58 à 1,85).
    """
    totals = daily.groupby(level="workstation_id")[["scrap", "produced"]].sum()
    rows = {post: proportion_ci(r.scrap, r.produced, level) for post, r in totals.iterrows()}
    ci = pd.DataFrame(rows).T
    return totals.assign(pct=100 * ci["p"], low_pct=100 * ci["low"], high_pct=100 * ci["high"])


# --- Tests de comparaison et p-value (chapitre 7) ---------------------------------------------

TEST_METHODS = ("welch", "mann_whitney")


def two_sample_test(a: Sequence[float], b: Sequence[float],
                    method: str = "welch") -> dict[str, float]:
    """Les groupes A et B diffèrent-ils, ou l'écart observé est-il du hasard ?

    Hypothèse nulle H0 : « aucune différence entre A et B ». La p-value est la probabilité
    d'observer un écart au moins aussi grand QUE CELUI-CI si H0 était vraie. Petite p-value
    (< α, souvent 5 %) : le hasard explique mal l'écart -> on rejette H0.

    Méthodes :
      - "welch"        : test t de Welch, compare les MOYENNES ; n'exige pas la même
                         dispersion dans les deux groupes (version à préférer au t classique) ;
      - "mann_whitney" : compare les RANGS (qui est plus grand que qui) ; pour des données
                         asymétriques, des comptages, ou avec des points aberrants.

    Règles : NaN ignorés ; moins de 2 valeurs dans un groupe -> p NaN. Test bilatéral
    (A > B ou A < B).
    Entrée : valeurs des groupes A et B, méthode.
    Sortie : {"n_a", "n_b", "mean_a", "mean_b", "diff" (= moyenne B − moyenne A), "p_value"}.
    Exemple : two_sample_test([1, 2, 3, 4], [3, 4, 5, 6]) -> diff 2,0 ; p ≈ 0,07
    """
    from scipy.stats import mannwhitneyu, ttest_ind

    if method not in TEST_METHODS:
        raise ValueError(f"méthode inconnue : {method!r} ({', '.join(TEST_METHODS)})")
    x = np.asarray(a, dtype=float)
    y = np.asarray(b, dtype=float)
    x, y = x[~np.isnan(x)], y[~np.isnan(y)]
    result = {"n_a": len(x), "n_b": len(y),
              "mean_a": float(x.mean()) if len(x) else float("nan"),
              "mean_b": float(y.mean()) if len(y) else float("nan")}
    result["diff"] = result["mean_b"] - result["mean_a"]
    if len(x) < 2 or len(y) < 2:
        return {**result, "p_value": float("nan")}
    if method == "welch":
        p = ttest_ind(x, y, equal_var=False).pvalue
    else:
        p = mannwhitneyu(x, y, alternative="two-sided").pvalue
    return {**result, "p_value": float(p)}


def permutation_differences(a: Sequence[float], b: Sequence[float], draws: int = 5000,
                            seed: int = 42) -> np.ndarray:
    """Écarts de moyennes que donnerait le HASARD SEUL : on mélange les étiquettes A et B.

    Idée (la p-value « sur les doigts ») : si A et B ne diffèrent pas (H0), l'étiquette
    « A » ou « B » d'une pièce n'a aucune importance. On mélange donc toutes les pièces, on
    les redistribue au hasard en deux groupes de mêmes tailles, et on note l'écart de
    moyennes ; répété des milliers de fois, cela montre les écarts « normaux » sans effet.
    p-value ≈ part de ces écarts au moins aussi grands (en valeur absolue) que l'écart observé.

    Entrée : groupes A et B (sans NaN), nombre de mélanges, graine.
    Sortie : tableau de `draws` écarts (moyenne B − moyenne A) sous H0.
    """
    x, y = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    pooled = np.concatenate([x, y])
    rng = np.random.default_rng(seed)
    # A. une permutation par ligne ; B. écart entre les n_b derniers et les n_a premiers
    order = rng.permuted(np.tile(pooled, (draws, 1)), axis=1)
    return order[:, len(x):].mean(axis=1) - order[:, :len(x)].mean(axis=1)


def permutation_p_value(observed: float, null_diffs: np.ndarray) -> float:
    """Part des écarts « hasard seul » au moins aussi grands que l'écart observé (bilatéral)."""
    return float(np.mean(np.abs(null_diffs) >= abs(observed)))


# --- Santé-sécurité : heure dans l'équipe, événements pendant une intervention ---------------


def hours_into_shift(times: pd.Series, shifts: pd.Series,
                     shift_hours: dict[str, dict[str, str]]) -> pd.Series:
    """Heures écoulées depuis le début de l'équipe au moment de chaque événement.

    Règles : l'heure de début vient de la configuration (plant.yaml, shifts.hours, ex.
    matin 05:00) ; heure locale de Paris ; un événement après la fin de l'équipe donne une
    valeur > durée de l'équipe (dépassement), à traiter par l'appelant.

    Entrée : date-heure des événements, équipe de chaque événement, {équipe: {"start": "HH:MM"}}.
    Sortie : Series (même index), en heures décimales (2,5 = 2 h 30 après le début).
    Exemple : événement à 11:30 en équipe du matin (05:00) -> 6,5
    """
    start = shifts.map(lambda s: int(shift_hours[s]["start"][:2])
                       + int(shift_hours[s]["start"][3:]) / 60)
    clock = times.dt.hour + times.dt.minute / 60
    return (clock - start).rename("hours_into_shift")


def hourly_counts(hours: pd.Series, shift_length: int = 8) -> pd.Series:
    """Nombre d'événements dans chaque heure de l'équipe (1re heure … dernière heure).

    Règles : heure 1 = de 0 à 1 h après le début ; événements hors de l'équipe ignorés.
    Sortie : Series indexée de 1 à shift_length.
    """
    inside = hours[(hours >= 0) & (hours < shift_length)]
    hour = np.floor(inside).astype(int) + 1
    return hour.value_counts().reindex(range(1, shift_length + 1), fill_value=0).sort_index()


def share_vs_chance(count: int, total: int, expected_share: float, draws: int = 20_000,
                    seed: int = 42) -> dict[str, float]:
    """Une part observée (ex. événements dans les 2 dernières heures) dépasse-t-elle le hasard ?

    Idée (comme les mélanges du bloc 2) : si le moment n'avait aucune importance, chaque
    événement tomberait dans la « zone » avec la probabilité expected_share (2 h sur 8 =
    25 %). On simule des milliers de fois `total` événements placés au hasard et on compte
    combien de fois l'écart à l'attendu est au moins aussi grand qu'observé (bilatéral).
    (C'est le test binomial, vu par simulation ; chapitre 8.)

    Entrée : nombre dans la zone, nombre total, part attendue (0–1), tirages, graine.
    Sortie : {"share", "expected", "p_value"} (parts en 0–1).
    Exemple : share_vs_chance(54, 147, 0.25) -> part 0,37 ; p ≈ 0,002
    """
    if total <= 0:
        raise ValueError("total doit être > 0")
    rng = np.random.default_rng(seed)
    simulated = rng.binomial(total, expected_share, draws)
    expected_count = total * expected_share
    p = np.mean(np.abs(simulated - expected_count) >= abs(count - expected_count))
    return {"share": count / total, "expected": expected_share, "p_value": float(p)}


def events_per_intervention(interventions: pd.DataFrame, events: pd.DataFrame,
                            after_hours: float = 0.0) -> pd.Series:
    """Nombre d'événements sur le poste pendant chaque intervention (et `after_hours` après).

    Règles : même poste (workstation_id) ; fenêtre [start_at, end_at + after_hours],
    bornes incluses ; un événement peut compter pour deux interventions qui se chevauchent.

    Entrée : interventions (workstation_id, start_at, end_at), événements (workstation_id,
             occurred_at), heures ajoutées après la fin.
    Sortie : Series indexée comme interventions : nombre d'événements (0, 1, 2…).
    Exemple : events_per_intervention(pannes, blessures, 24) -> surtout des 0, quelques 1.
    """
    after = pd.Timedelta(hours=after_hours)
    counts = pd.Series(0, index=interventions.index, name="events")
    events_by_post = dict(tuple(events.groupby("workstation_id")))
    for post, group in interventions.groupby("workstation_id"):
        if post not in events_by_post:
            continue
        # A. dates des événements du poste, triées (recherche par dichotomie)
        times = np.sort(_utc_ns(events_by_post[post]["occurred_at"]))
        # B. nombre de dates dans [début, fin + after] = position de fin − position de début
        first = np.searchsorted(times, _utc_ns(group["start_at"]), side="left")
        last = np.searchsorted(times, _utc_ns(group["end_at"] + after), side="right")
        counts.loc[group.index] = last - first
    return counts


def _utc_ns(times: pd.Series) -> np.ndarray:
    """Dates en instants UTC (datetime64[ns]) : comparables quel que soit le fuseau d'origine."""
    if times.dt.tz is not None:
        times = times.dt.tz_convert("UTC").dt.tz_localize(None)
    return times.to_numpy().astype("datetime64[ns]")



# --- Tests multiples (chapitre 7) ---------------------------------------------------------------


def bonferroni_alpha(alpha: float, k: int) -> float:
    """Seuil corrigé de Bonferroni : α / k quand on fait k tests.

    Idée : chaque test a un risque α de fausse alerte ; avec k tests, les risques
    s'additionnent (presque). En exigeant p < α / k pour chaque test, le risque d'au moins
    une fausse alerte sur l'ensemble reste ≤ α. Simple et prudent (on rate plus d'effets).

    Exemple : bonferroni_alpha(0.05, 20) -> 0.0025
    """
    if k < 1:
        raise ValueError("k doit être ≥ 1")
    return alpha / k


def family_false_alarm_pct(alpha: float, k: int) -> float:
    """Risque (%) d'au moins une fausse alerte en faisant k tests indépendants sans effet.

    Formule : 1 − (1 − α)^k. Chaque test « passe » sans alerte avec la probabilité 1 − α ;
    tous les k passent avec (1 − α)^k ; le reste, c'est au moins une alerte.
    Exemple : family_false_alarm_pct(0.05, 20) -> 64,2 %
    """
    if k < 1:
        raise ValueError("k doit être ≥ 1")
    return float(100 * (1 - (1 - alpha) ** k))



# --- Proportions et χ² (chapitre 8) -----------------------------------------------------------


def chi2_test(table: Sequence[Sequence[float]] | np.ndarray) -> dict:
    """Test du χ² d'indépendance sur un tableau de comptages (lignes = groupes, colonnes = issues).

    Idée : si le groupe n'a aucun effet (H0), chaque ligne se répartit entre les colonnes
    comme le total. On calcule ce qu'on ATTENDRAIT dans chaque case, puis l'écart avec ce
    qu'on OBSERVE.

    Étapes :
      A. attendu E = total de la ligne × total de la colonne / grand total ;
      B. χ² = Σ (O − E)² / E : chaque case ajoute son écart, rapporté à ce qu'on attendait ;
      C. degrés de liberté = (lignes − 1) × (colonnes − 1) ;
      D. p-value = probabilité d'un χ² au moins aussi grand sous H0 (loi du χ²).
    Règle d'usage : la loi du χ² n'est fiable que si chaque attendu E ≥ 5 (`min_expected`) ;
    sinon, préférer le test exact de Fisher (voir two_proportion_test).

    Entrée : tableau r × c de comptages (r, c ≥ 2), aucune ligne ni colonne vide.
    Sortie : {"chi2", "dof", "p_value", "expected" (tableau r × c), "min_expected"}.
    Exemple : chi2_test([[10, 490], [20, 480]]) -> χ² ≈ 3,44, dof 1, p ≈ 0,064
    """
    from scipy.stats import chi2

    observed = np.asarray(table, dtype=float)
    if observed.ndim != 2 or min(observed.shape) < 2:
        raise ValueError("il faut un tableau d'au moins 2 lignes et 2 colonnes")
    rows, cols = observed.sum(axis=1), observed.sum(axis=0)
    if (rows == 0).any() or (cols == 0).any():
        raise ValueError("une ligne ou une colonne est vide : le χ² n'existe pas")
    # A. attendus sous H0
    expected = np.outer(rows, cols) / observed.sum()
    # B. somme des écarts relatifs
    stat = float(((observed - expected) ** 2 / expected).sum())
    # C–D. degrés de liberté et p-value
    dof = (observed.shape[0] - 1) * (observed.shape[1] - 1)
    return {"chi2": stat, "dof": dof, "p_value": float(chi2.sf(stat, dof)),
            "expected": expected, "min_expected": float(expected.min())}


def two_proportion_test(count_a: int, n_a: int, count_b: int, n_b: int) -> dict:
    """Compare deux proportions (pièces mauvaises / pièces) : A (avant) et B (après).

    Règles :
      - tableau 2 × 2 : lignes A, B ; colonnes mauvaises, bonnes ; test du χ² (chi2_test),
        sans correction de continuité (pour un 2 × 2, χ² = z² du test classique de deux
        proportions : les deux tests sont le même) ;
      - p-value exacte de Fisher en plus : à utiliser si un attendu est < 5 (défauts rares) ;
      - ratio = p_B / p_A (inf si p_A = 0) : la taille de l'effet, à lire avant la p-value.

    Entrée : mauvaises et total de A, mauvaises et total de B.
    Sortie : {"p_a", "p_b", "diff" (p_B − p_A), "ratio", "chi2", "p_value", "fisher_p",
              "min_expected", "expected"}.
    Exemple : two_proportion_test(10, 500, 20, 500) -> p_a 2 %, p_b 4 %, ratio 2, p ≈ 0,064
    """
    from scipy.stats import fisher_exact

    if not (0 <= count_a <= n_a and 0 <= count_b <= n_b) or min(n_a, n_b) < 1:
        raise ValueError("comptages impossibles : 0 ≤ mauvaises ≤ total, total ≥ 1")
    table = [[count_a, n_a - count_a], [count_b, n_b - count_b]]
    p_a, p_b = count_a / n_a, count_b / n_b
    result = {"p_a": p_a, "p_b": p_b, "diff": p_b - p_a,
              "ratio": p_b / p_a if p_a > 0 else float("inf")}
    if count_a + count_b in (0, n_a + n_b):
        # aucune pièce mauvaise (ou aucune bonne) : rien à comparer
        return result | {"chi2": 0.0, "p_value": 1.0, "fisher_p": 1.0, "min_expected": 0.0,
                         "expected": np.array(table, dtype=float)}
    test = chi2_test(table)
    return result | {"chi2": test["chi2"], "p_value": test["p_value"],
                     "fisher_p": float(fisher_exact(table).pvalue),
                     "min_expected": test["min_expected"], "expected": test["expected"]}


def pieces_needed_two_proportions(p_a: float, p_b: float, alpha: float = 0.05,
                                  power: float = 0.8) -> int:
    """Pièces nécessaires PAR GROUPE pour voir l'écart entre p_a et p_b (formule approchée).

    Formule : n = (z_{1−α/2} + z_{puissance})² × (p_a(1 − p_a) + p_b(1 − p_b)) / (p_b − p_a)².
    Lecture : l'écart à voir est au dénominateur, au carré : un écart deux fois plus petit
    demande quatre fois plus de pièces. Les défauts rares demandent beaucoup de pièces.

    Entrée : proportions (0 à 1, différentes), α, puissance voulue (0,8 = 80 % de chances).
    Sortie : nombre de pièces par groupe, arrondi au-dessus.
    Exemple : pieces_needed_two_proportions(0.01, 0.02) -> 2 316
    """
    if p_a == p_b:
        raise ValueError("p_a et p_b doivent différer : un écart nul ne se détecte pas")
    z = norm.ppf(1 - alpha / 2) + norm.ppf(power)
    variance = p_a * (1 - p_a) + p_b * (1 - p_b)
    return int(np.ceil(z**2 * variance / (p_b - p_a) ** 2))


def scrap_by_group(shift_reports: pd.DataFrame, defect_counts: pd.DataFrame, groups: pd.Series,
                   defect_code: str | None = None) -> pd.DataFrame:
    """Pièces produites, défauts et taux (%) pour des groupes de rapports d'équipe.

    Règles :
      - `groups` dit à quel groupe appartient chaque rapport (Series indexée par report_id :
        semaine, opérateur, « avant / après »…) ; les rapports absents sont ignorés ;
      - un défaut compte dans le groupe du rapport où il est DÉCLARÉ (trouvé pendant l'équipe :
        au poste, ou à l'ébavurage) ; les défauts trouvés plus tard (contrôle final, client)
        sont dans d'autres rapports et ne comptent pas ici ;
      - `defect_code` : un seul type de défaut (ex. "BAV") ; None = tous ;
      - groupes dans l'ordre trié (le temps, si ce sont des dates).

    Entrée : shift_reports, defect_counts, groupes, code de défaut éventuel.
    Sortie : DataFrame indexé par groupe : produced, defects, pct.
    Exemple : groupes « avant » / « après » sur les rapports d'ébavurage, code "BAV"
              -> avant 0,16 %, après 0,62 %.
    """
    # A. Défauts par rapport (un seul type si demandé)
    found = defect_counts if defect_code is None else (
        defect_counts[defect_counts["defect_code"] == defect_code])
    per_report = found.groupby("report_id")["qty"].sum()
    # B. Chaque rapport du groupe : pièces produites et défauts déclarés
    reports = shift_reports.set_index("report_id").loc[groups.index]
    table = pd.DataFrame({
        "group": groups.to_numpy(),
        "produced": reports["qty_produced"].to_numpy(),
        "defects": per_report.reindex(groups.index, fill_value=0).to_numpy(),
    })
    # C. Somme par groupe, puis taux
    table = table.groupby("group").sum()
    table["pct"] = 100 * table["defects"] / table["produced"].where(table["produced"] > 0)
    return table


def week_start(dates: pd.Series) -> pd.Series:
    """Lundi de la semaine de chaque date (pour regrouper par semaine). Garde l'index.

    Exemple : 2025-02-05 (mercredi) -> 2025-02-03.
    """
    dates = pd.to_datetime(dates)
    return (dates - pd.to_timedelta(dates.dt.day_of_week, unit="D")).dt.normalize()


LATE_STAGES = ("controle_final", "client")  # trouvé après le poste qui l'a fait : « tard »


def late_detection_share(defect_counts: pd.DataFrame, groups: pd.Series,
                         late_stages: Sequence[str] = LATE_STAGES) -> pd.DataFrame:
    """Part (%) des défauts trouvés TARD (contrôle final, client), par groupe de postes d'origine.

    Idée : un défaut vu au poste coûte une pièce ; vu au contrôle final ou chez le client,
    il coûte beaucoup plus (tri, retour, réclamation). Une part « tardive » élevée signale
    un poste qui laisse passer ses défauts.

    Entrée : defect_counts ; groups : Series indexée par poste d'origine -> groupe
             (postes absents ignorés) ; étapes considérées comme tardives.
    Sortie : DataFrame indexé par groupe : defects, late, pct.
    Exemple : {M09, M10 -> « sans autocontrôle », autres machines -> « avec »} -> 8 % contre 3 %.
    """
    d = defect_counts[defect_counts["origin_workstation_id"].isin(groups.index)]
    table = pd.DataFrame({
        "group": d["origin_workstation_id"].map(groups).to_numpy(),
        "defects": d["qty"].to_numpy(),
        "late": d["qty"].where(d["detection_stage"].isin(late_stages), 0).to_numpy(),
    }).groupby("group").sum()
    table["pct"] = 100 * table["late"] / table["defects"]
    return table


def weeks_since(dates: pd.Series, start: str | pd.Timestamp) -> pd.Series:
    """Numéro de semaine depuis `start` : semaine 1 = les 7 premiers jours (jour 0 à 6).

    Règles : dates avant `start` -> numéro ≤ 0 (à filtrer par l'appelant) ; garde l'index.
    Entrée : dates (Series), date de départ (embauche, changement…).
    Sortie : Series d'entiers.
    Exemple : départ 02/09/2024 ; 02/09 -> 1, 08/09 -> 1, 09/09 -> 2, 30/09 -> 5.
    """
    return (pd.to_datetime(dates) - pd.Timestamp(start)).dt.days // 7 + 1


def before_events(dates: pd.Series, event_dates: Sequence, days: int) -> pd.Series:
    """True pour les dates situées dans les `days` jours AVANT un événement (jour J inclus).

    Usage : retirer d'une analyse une période dominée par une autre cause connue
    (ex. la dérive de M07 dans les deux semaines avant une casse de broche, chapitre 4).
    Entrée : dates (Series), dates des événements, nombre de jours calendaires ≥ 0.
    Sortie : Series booléenne, même index.
    Exemple : événement 20/11/2024, days = 14 -> True du 06/11 au 20/11 inclus.
    """
    dates = pd.to_datetime(dates)
    mask = pd.Series(False, index=dates.index)
    for event in pd.to_datetime(pd.Series(list(event_dates), dtype=object)):
        mask |= (dates >= event - pd.Timedelta(days=days)) & (dates <= event)
    return mask


def seniority_period(dates: pd.Series, hire_date: str | pd.Timestamp,
                     edges_weeks: Sequence[int] = (4, 8, 12, 26)) -> pd.Series:
    """Tranche d'ancienneté de chaque date : « semaines 1–4 »… « après 26 semaines ».

    Règles : semaine 1 = les 7 premiers jours depuis l'embauche ; tranches bornées par
    `edges_weeks` (inclus à droite) ; dates avant l'embauche -> NaN.
    Entrée : dates (Series), date d'embauche, bornes en semaines (croissantes).
    Sortie : Series de libellés (catégorie ordonnée), même index.
    Exemple : embauche 02/09/2024, date 30/09/2024 (5e semaine) -> « semaines 5–8 ».
    """
    weeks = weeks_since(dates, hire_date)
    bounds = [0, *edges_weeks, np.inf]
    labels = [f"semaines {lo + 1}–{hi}" for lo, hi in zip(bounds[:-2], bounds[1:-1])]
    labels.append(f"après {edges_weeks[-1]} semaines")
    return pd.cut(weeks.where(weeks >= 1), bounds, labels=labels)



def shifts_since_tool_change(
    shift_reports: pd.DataFrame,
    interventions: pd.DataFrame,
    workstation_ids: list[str],
) -> pd.Series:
    """Nombre d'équipes travaillées depuis le dernier changement d'outil, par rapport.

    Utilisée par le générateur (scénario 10) ET par le guide (chapitres 8, 10, vérification) :
    elle est ici, dans metrics, pour que les pages n'importent pas le générateur.

    Règles :
        - Poste par poste, dans l'ordre chronologique (report_id).
        - Rapport avec changement_outil -> 0 (outil neuf pendant l'équipe), puis 1, 2, 3…
        - Avant le premier changement connu : on compte depuis le début des données.

    Entrée :
        shift_reports ; interventions : table operator_interventions ;
        workstation_ids : postes concernés (ceux qui ont des outils).

    Sortie :
        Series indexée par report_id (seulement les rapports des postes demandés).

    Exemple :
        équipes 1 2 3 4 5 avec changement en 3 -> 0 1 0 1 2
        (avant le 1er changement : 0, 1… depuis le début).
    """
    changed = set(interventions.loc[interventions["kind"] == "changement_outil", "report_id"])
    reports = shift_reports[shift_reports["workstation_id"].isin(workstation_ids)]
    reports = reports.sort_values("report_id")
    counts = {}
    for _, group in reports.groupby("workstation_id"):
        since = 0
        for i, report_id in enumerate(group["report_id"]):
            if report_id in changed:
                since = 0
            elif i > 0:
                since += 1
            counts[report_id] = since
    return pd.Series(counts, name="shifts_since_tool_change", dtype=int)


# --- Événements rares : loi de Poisson (chapitre 9) -------------------------------------------


def poisson_probabilities(lam: float, k_max: int) -> pd.DataFrame:
    """Loi de Poisson : P(exactement k événements) et au moins k, pour k = 0…k_max.

    Idée : des événements rares et indépendants (accidents, pannes) arrivent en moyenne λ fois
    par période ; le nombre observé dans UNE période varie beaucoup autour de λ.
    Formule : P(X = k) = e^(−λ) λ^k / k!  ;  P(X ≥ k) = 1 − P(X ≤ k − 1).

    Entrée : λ > 0 (moyenne par période), plus grand k affiché.
    Sortie : DataFrame [k, p, p_at_least].
    Exemple : λ = 1,5 -> P(X = 3) ≈ 12,6 %, P(X ≥ 3) ≈ 19,1 %.
    """
    from scipy.stats import poisson

    if lam <= 0:
        raise ValueError("λ doit être > 0")
    k = np.arange(k_max + 1)
    return pd.DataFrame({"k": k, "p": poisson.pmf(k, lam), "p_at_least": poisson.sf(k - 1, lam)})


def poisson_alert_threshold(lam: float, risk: float = 0.01) -> int:
    """Seuil d'alerte : le plus petit nombre k tel que P(X ≥ k) < risk si le taux n'a pas changé.

    Lecture : « k événements ou plus dans la période, c'est trop rare pour être de la
    malchance (moins de `risk` de chances) : on cherche une cause ». Pour λ petit, ce seuil
    exact remplace la limite λ + 3√λ des cartes c, qui suppose une loi en cloche.
    Entrée : λ > 0, risque de fausse alerte accepté par période (0,01 = 1 %).
    Sortie : seuil entier.
    Exemple : poisson_alert_threshold(1.5) -> 6 (P(X ≥ 6) ≈ 0,4 %, P(X ≥ 5) ≈ 1,9 %).
    """
    from scipy.stats import poisson

    if lam <= 0 or not 0 < risk < 1:
        raise ValueError("λ > 0 et 0 < risk < 1")
    # P(X ≥ k) = sf(k − 1) ; isf donne le plus petit m tel que sf(m) ≤ risk
    k = int(poisson.isf(risk, lam)) + 1
    while poisson.sf(k - 2, lam) < risk:  # sécurité : descendre si k − 1 suffit déjà
        k -= 1
    return k


def poisson_ci(count: int, exposure: float = 1.0, level: float = 0.95) -> dict[str, float]:
    """Intervalle de confiance EXACT d'une fréquence (événements par unité d'exposition).

    Méthode de Garwood (via la loi du χ²) : bornes du vrai nombre moyen λ compatibles avec
    `count` événements observés, puis division par l'exposition (mois, heures travaillées…).
      bas  = χ²(α/2 ; 2k) / 2      (0 si k = 0)
      haut = χ²(1 − α/2 ; 2k + 2) / 2
    Exacte : fiable même pour 0, 1, 2 événements, là où « k ± 2√k » donne des absurdités.

    Entrée : nombre d'événements k ≥ 0, exposition > 0, niveau.
    Sortie : {"rate", "low", "high"} par unité d'exposition.
    Exemple : poisson_ci(3) -> 3 par mois, de 0,62 à 8,77 ; poisson_ci(36, 12) -> 3, de 2,10 à 4,15.
    """
    from scipy.stats import chi2

    if count < 0 or exposure <= 0:
        raise ValueError("count ≥ 0 et exposure > 0")
    alpha = 1 - level
    low = chi2.ppf(alpha / 2, 2 * count) / 2 if count > 0 else 0.0
    high = chi2.ppf(1 - alpha / 2, 2 * count + 2) / 2
    return {"rate": count / exposure, "low": float(low / exposure),
            "high": float(high / exposure)}


def poisson_rate_test(count_a: int, exposure_a: float, count_b: int,
                      exposure_b: float) -> dict[str, float]:
    """Compare deux fréquences d'événements rares : A (avant) et B (après). Test exact.

    Idée (test binomial conditionnel) : si le vrai taux est le même, chacun des k_A + k_B
    événements tombe dans B avec la probabilité T_B / (T_A + T_B) (la part du temps passée
    en B), comme une pièce qu'on lance. On teste si la part observée s'en écarte trop.
    Plus juste que « les deux fourchettes se chevauchent-elles ? », qui rate des écarts réels.

    Entrée : événements et exposition (mois, heures…) de A, puis de B.
    Sortie : {"rate_a", "rate_b", "ratio" (B / A ; inf si A = 0 ; nan si aucun événement),
              "p_value"}.
    Exemple : poisson_rate_test(18, 12, 36, 12) -> 1,5 contre 3 par mois, ratio 2, p ≈ 0,02.
    """
    from scipy.stats import binomtest

    if min(count_a, count_b) < 0 or min(exposure_a, exposure_b) <= 0:
        raise ValueError("comptages ≥ 0 et expositions > 0")
    rate_a, rate_b = count_a / exposure_a, count_b / exposure_b
    total = count_a + count_b
    p = 1.0 if total == 0 else binomtest(count_b, total, exposure_b / (exposure_a + exposure_b)
                                         ).pvalue
    return {"rate_a": rate_a, "rate_b": rate_b,
            "ratio": rate_b / rate_a if rate_a > 0 else float("inf" if rate_b > 0 else "nan"),
            "p_value": float(p)}


def dispersion_index(counts: Sequence[float] | np.ndarray) -> float:
    """Indice de dispersion : variance / moyenne des comptages par période.

    Lecture : pour une loi de Poisson, variance = moyenne, donc indice ≈ 1. Nettement plus
    que 1 : les événements arrivent en grappes (une cause commune certains mois) ; moins
    que 1 : plus réguliers que le hasard.
    Entrée : comptages par période (au moins 2, moyenne > 0).
    Sortie : variance (n − 1) / moyenne.
    Exemple : dispersion_index([1, 2, 1, 1, 0, 1, 2]) -> 0,42.
    """
    x = np.asarray(counts, dtype=float)
    if len(x) < 2 or x.mean() == 0:
        raise ValueError("il faut au moins 2 périodes et au moins un événement")
    return float(x.var(ddof=1) / x.mean())


# --- Régression (chapitre 10) -----------------------------------------------------------------


def linear_regression(x: Sequence[float], y: Sequence[float], level: float = 0.95) -> dict:
    """Droite des moindres carrés y ≈ intercept + slope · x, avec sa fourchette et son R².

    Lecture atelier : x = équipes depuis le changement d'outil, y = taux de rebut (%).
    La pente (slope) répond à « de combien le rebut monte-t-il à chaque équipe ? ».

    Règles :
      - droite des moindres carrés : celle qui rend la somme des (écarts verticaux)² minimale ;
      - fourchette de la pente : pente ± t(n − 2) · erreur-type de la pente (loi de Student,
        chapitre 6) ; elle suppose des écarts indépendants, de même dispersion partout ;
      - p_value : test « la vraie pente est nulle » (aucun lien en ligne droite) ;
      - R² = part de la variation de y expliquée par la droite (0 à 1) ; R² = r² (chapitre 5).
        Un R² FAIBLE n'empêche pas une pente DÉMONTRÉE : il dit seulement qu'il reste
        beaucoup de bruit autour de la droite ;
      - paires avec NaN ignorées ; moins de 3 paires, x ou y constant -> ValueError.

    Étapes : A. paires complètes ; B. droite (scipy.stats.linregress) ;
             C. fourchette de la pente ; D. dispersion des résidus.

    Entrée : x, y (même longueur), niveau de confiance (0,95 par défaut).
    Sortie : {"n", "slope", "intercept", "slope_low", "slope_high", "r2", "p_value",
              "residual_sigma"} (residual_sigma : écart-type des points autour de la droite).
    Exemple : linear_regression([0, 1, 2, 3], [1.0, 1.1, 1.3, 1.4]) -> pente ≈ 0,14, R² ≈ 0,98.
    """
    from scipy.stats import linregress
    from scipy.stats import t as student

    # A. Paires complètes (même règle que correlation)
    x, y = _paired(x, y)
    if len(x) < 3:
        raise ValueError("il faut au moins 3 paires (x, y)")
    if x.std() == 0 or y.std() == 0:
        raise ValueError("x et y ne doivent pas être constants")
    # B. Droite des moindres carrés
    fit = linregress(x, y)
    # C. Fourchette de la pente : n − 2 degrés de liberté (2 paramètres estimés : a et b)
    margin = student.ppf(0.5 + level / 2, len(x) - 2) * fit.stderr
    # D. Écart-type des résidus (le bruit qui reste autour de la droite)
    residuals = y - (fit.intercept + fit.slope * x)
    sigma = np.sqrt(np.sum(residuals**2) / (len(x) - 2))
    return {"n": len(x), "slope": float(fit.slope), "intercept": float(fit.intercept),
            "slope_low": float(fit.slope - margin), "slope_high": float(fit.slope + margin),
            "r2": float(fit.rvalue**2), "p_value": float(fit.pvalue),
            "residual_sigma": float(sigma)}


def mean_by_band(x: Sequence[float], values: Sequence[float], bands: int = 3) -> pd.DataFrame:
    """Moyenne de `values` par tranche de x de même largeur (début, milieu, fin…).

    Usage : lire la FORME d'un nuage trop bruité pour l'œil. Sur des résidus, des moyennes
    toutes proches de 0 = la droite convient ; un « arc » (début et fin négatifs, milieu
    positif) = le vrai lien est courbe, la droite le résume mal.

    Règles : tranches égales entre min(x) et max(x) (pd.cut, bornes incluses) ; tranche
    vide -> moyenne NaN, n = 0 ; paires avec NaN ignorées.
    Entrée : x, valeurs (même longueur), nombre de tranches ≥ 1.
    Sortie : DataFrame (une ligne par tranche) : x_low, x_high, mean, n.
    Exemple : mean_by_band([0, 1, 2, 3, 4, 5], [-1, -1, 2, 2, -1, -1], 3)
              -> moyennes −1, 2, −1 (un arc).
    """
    if bands < 1:
        raise ValueError("bands doit être ≥ 1")
    x, v = _paired(x, values)
    if len(x) == 0:
        raise ValueError("aucune paire complète")
    # A. Tranches de même largeur ; une seule valeur de x -> une seule tranche utile
    if x.min() == x.max():
        edges = np.array([x.min(), x.max()])
        cut = pd.Series(np.zeros(len(x), dtype=int))
    else:
        edges = np.linspace(x.min(), x.max(), bands + 1)
        cut = pd.Series(pd.cut(x, edges, include_lowest=True, labels=False))
    # B. Moyenne et effectif par tranche (tranches vides comprises)
    grouped = pd.Series(v).groupby(cut)
    index = range(len(edges) - 1)
    return pd.DataFrame({"x_low": edges[:-1], "x_high": edges[1:],
                         "mean": grouped.mean().reindex(index).to_numpy(),
                         "n": grouped.size().reindex(index, fill_value=0).to_numpy()})


def x_at(fit: dict, y: float) -> float:
    """Valeur de x où la droite ajustée atteint y : x = (y − intercept) / slope.

    Usage : « quand le rebut atteindra-t-il 1 % ? », « la droite dit 0 % à la semaine… ».
    ATTENTION : hors des x observés, c'est une EXTRAPOLATION ; elle n'a de sens que si le
    lien reste en ligne droite au-delà, ce que les données ne peuvent pas montrer.
    Entrée : résultat de linear_regression, valeur visée.
    Sortie : x (inf si la pente est nulle).
    Exemple : pente −0,075, ordonnée 2,5 -> x_at(fit, 0) = 33,3.
    """
    if fit["slope"] == 0:
        return float("inf")
    return float((y - fit["intercept"]) / fit["slope"])


# --- Comparer plusieurs groupes : ANOVA (chapitre 11) ------------------------------------------


def anova_oneway(groups: dict[str, Sequence[float]]) -> dict:
    """Analyse de la variance à un facteur : les moyennes de k groupes sont-elles égales ?

    Idée : on compare deux dispersions.
      - ENTRE les groupes : à quel point les moyennes des groupes s'écartent de la moyenne
        générale (pondéré par la taille de chaque groupe) ;
      - À L'INTÉRIEUR des groupes : la dispersion normale des valeurs autour de la moyenne
        de leur groupe (le bruit).
    F = (dispersion entre) / (dispersion à l'intérieur). Si tous les groupes ont la même vraie
    moyenne, F ≈ 1 ; un F grand dit « au moins un groupe est différent » — sans dire lequel :
    regarder ensuite les moyennes et leurs fourchettes.
    Avec 2 groupes, l'ANOVA donne la même p-value que le test t (F = t²).

    Étapes : A. valeurs sans NaN ; B. sommes des carrés entre / à l'intérieur ;
             C. carrés moyens (divisés par leurs degrés de liberté), F, p-value (loi de Fisher).

    Entrée : {nom du groupe: valeurs} ; au moins 2 groupes d'au moins 2 valeurs.
    Sortie : {"f", "p_value", "dof_between", "dof_within", "eta2"} ; eta2 = part de la
             variation totale due aux groupes (0 à 1, comme un R²).
    Exemple : anova_oneway({"A": [1, 2, 3], "B": [4, 5, 6]}) -> F = 13,5 ; p = 0,021 ; η² 0,77.
    """
    from scipy.stats import f as fisher

    # A. Groupes sans NaN
    values = [np.asarray(v, dtype=float) for v in groups.values()]
    values = [v[~np.isnan(v)] for v in values]
    if len(values) < 2 or any(len(v) < 2 for v in values):
        raise ValueError("il faut au moins 2 groupes d'au moins 2 valeurs")
    # B. Sommes des carrés : entre les groupes, à l'intérieur des groupes
    grand_mean = np.concatenate(values).mean()
    ss_between = sum(len(v) * (v.mean() - grand_mean) ** 2 for v in values)
    ss_within = sum(((v - v.mean()) ** 2).sum() for v in values)
    # C. Carrés moyens et F
    dof_between = len(values) - 1
    dof_within = sum(len(v) for v in values) - len(values)
    f_stat = (ss_between / dof_between) / (ss_within / dof_within)
    return {"f": float(f_stat), "p_value": float(fisher.sf(f_stat, dof_between, dof_within)),
            "dof_between": dof_between, "dof_within": dof_within,
            "eta2": float(ss_between / (ss_between + ss_within))}
