"""Qualité : rebuts par type (defect_counts) et mesures Ø1/Ø2 (measurements).

Les deux tables sont rattachées aux rapports « Fin de poste » (shift_reports) par report_id
(docs/data_model.md). Ce module produit la situation « normale » de l'usine ;
les scénarios agissent via scrap_factors et d1_shift (voir scenarios.py, pipeline.py).

Qui trouve quoi :
    1. L'opérateur trouve des défauts sur SON poste           -> au_poste (ou ebavurage).
    2. Le contrôleur (C01, C02) trouve des défauts « échappés » d'autres postes
       -> controle_final, origin_workstation_id = poste d'où vient la pièce.
    3. Le client renvoie des pièces ; le contrôle final (C02) les saisit -> client.
    4. Autocontrôle : sur les postes listés dans quality.capability, l'opérateur mesure
       Ø1 et Ø2 plusieurs fois par équipe (cartes de contrôle, Cp/Cpk).
    5. Prélèvement : le contrôleur (C01) mesure des pièces de ces mêmes postes ;
       origin_workstation_id dit de quelle machine vient la pièce (comparaison des contrôleurs).

Paramètres : bloc `quality` de config/plant.yaml.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from qhse.generate.calendar import TIMEZONE, shift_window
from qhse.generate.reference import DEFAULT_OUTPUT_DIR

# Colonnes dans l'ordre de docs/data_model.md
DEFECT_COUNT_COLUMNS = [
    "report_id", "defect_code", "origin_workstation_id", "detection_stage", "qty",
]
MEASUREMENT_COLUMNS = [
    "report_id", "origin_workstation_id", "measured_at", "d1", "d2", "instrument",
]
# Plan de mesures (interne) : une ligne par mesure à faire, avant le tirage des valeurs
PLAN_COLUMNS = ["report_id", "origin_workstation_id", "part_ref", "date", "shift", "rank", "n"]

# Flux aléatoires séparés : avec la même seed, shift_reports, defect_counts et measurements
# ne réutilisent pas les mêmes tirages (np.random.default_rng([seed, flux])).
DEFECT_STREAM = 1
MEASUREMENT_STREAM = 2


# --- Outils -------------------------------------------------------------------


def process_params(
    nominal: float | np.ndarray,
    tol_low: float | np.ndarray,
    tol_high: float | np.ndarray,
    cp: float | np.ndarray,
    k: float | np.ndarray,
) -> tuple[float | np.ndarray, float | np.ndarray]:
    """Moyenne et écart-type d'un procédé qui a la capabilité voulue (Cp, décentrage k).

    C'est la formule de Cp/Cpk « à l'envers » : on choisit la capabilité,
    on en déduit le réglage de la machine (μ) et sa dispersion (σ).

    Règles :
        - Limites : LSL = nominal + tol_low, USL = nominal + tol_high ; T = USL - LSL.
        - Cp = T / (6σ)            ->  σ = T / (6 × cp)
        - Centre de la tolérance : m = (LSL + USL) / 2
        - Décentrage : μ = m + k × T/2  (k = 0 centré ; k = 0,2 -> 20 % de la demi-tolérance)
        - On obtient alors Cpk = cp × (1 - |k|).

    Entrée :
        nominal, tol_low, tol_high : cote et tolérances en mm (tolérances relatives au nominal).
        cp : capabilité potentielle voulue (> 0).
        k : décentrage signé, entre -1 et 1.
        Les arguments peuvent être des nombres ou des tableaux numpy de même taille.

    Sortie :
        (mu, sigma) en mm.

    Exemple :
        >>> process_params(4.0, -0.010, 0.010, cp=1.0, k=0.0)
        (4.0, 0.00333...)                  # T = 0,020 mm, σ = 0,020 / 6
        >>> process_params(4.0, -0.010, 0.010, cp=1.0, k=0.5)
        (4.005, 0.00333...)                # Cpk = 0,5
    """
    lsl = nominal + tol_low
    usl = nominal + tol_high
    width = usl - lsl
    sigma = width / (6 * cp)
    mu = (lsl + usl) / 2 + k * width / 2
    return mu, sigma


def _with_workstation_info(shift_reports: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Ajoute ws_type et zone_id du poste à chaque rapport (copie, sans modifier l'entrée)."""
    ws = pd.DataFrame(cfg["workstations"]).set_index("workstation_id")
    df = shift_reports.copy()
    df["ws_type"] = df["workstation_id"].map(ws["ws_type"])
    df["zone_id"] = df["workstation_id"].map(ws["zone_id"])
    df["date"] = pd.to_datetime(df["date"])  # date (datetime.date ou texte du CSV) -> Timestamp
    return df


# --- defect_counts ------------------------------------------------------------


def defect_rates(
    reports: pd.DataFrame,
    quality: dict,
    scrap_factors: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Probabilité qu'une pièce ait chaque type de défaut, pour chaque rapport de production.

    Règles :
        - Base : scrap_rate[ws_type] × defect_mix[ws_type][code] (0 si le code n'est pas
          dans le mix du poste). La somme d'une ligne = scrap_rate du poste.
        - Scénarios : scrap_factors multiplie ces probabilités.
          defect_code = "*" -> tous les codes du rapport ; sinon ce code seulement.
          Plusieurs facteurs pour la même case se multiplient.
        - Plafond à 1 (une probabilité).

    Entrée :
        reports : rapports enrichis par _with_workstation_info (seulement la production).
        quality : cfg["quality"].
        scrap_factors : DataFrame [report_id, defect_code, factor] ou None.

    Sortie :
        DataFrame indexé comme `reports`, une colonne par code défaut (ordre alphabétique).

    Exemple :
        machine, scrap_rate 0,006, DIAM1 pèse 0,35 -> 0,0021 ;
        facteur ("*", 2) et (DIAM1, 3) -> 0,0021 × 2 × 3 = 0,0126.
    """
    codes = sorted({c for mix in quality["defect_mix"].values() for c in mix})
    base = pd.DataFrame(
        {
            ws_type: {c: quality["scrap_rate"][ws_type] * mix.get(c, 0.0) for c in codes}
            for ws_type, mix in quality["defect_mix"].items()
        }
    ).T  # index = ws_type, colonnes = codes
    rates = base.loc[reports["ws_type"]].set_axis(reports.index)

    if scrap_factors is not None and not scrap_factors.empty:
        # Facteurs « tous codes » : produit par rapport, puis une multiplication par ligne
        all_codes = scrap_factors[scrap_factors["defect_code"] == "*"]
        mult = all_codes.groupby("report_id")["factor"].prod()
        per_row = reports["report_id"].map(mult).fillna(1.0).to_numpy()
        rates = rates.mul(per_row, axis=0)
        # Facteurs d'un code précis : produit par (rapport, code), case par case
        one_code = scrap_factors[scrap_factors["defect_code"] != "*"]
        row_of = pd.Series(reports.index, index=reports["report_id"].to_numpy())
        for (report_id, code), f in one_code.groupby(["report_id", "defect_code"])["factor"]:
            if report_id in row_of.index:
                rates.loc[row_of[report_id], code] *= f.prod()
    return rates.clip(upper=1.0)


def operator_defects(
    reports: pd.DataFrame,
    rates: pd.DataFrame,
    quality: dict,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Défauts trouvés par l'opérateur sur son propre poste.

    Règles :
        - Pour chaque rapport et chaque code : nombre ~ Binomiale(qty_produced, probabilité)
          (chaque pièce a la même petite probabilité d'avoir ce défaut).
        - origin_workstation_id = poste du rapport ; detection_stage selon
          detection_stage_by_ws_type (au_poste, ou ebavurage pour les postes d'ébavurage).
        - Seules les lignes avec qty > 0 sont gardées (un compteur à 0 n'est pas saisi).

    Entrée :
        reports : rapports de production enrichis (_with_workstation_info).
        rates : sortie de defect_rates() pour ces rapports.
        quality : cfg["quality"] ; rng : générateur numpy.

    Sortie :
        DataFrame avec les colonnes DEFECT_COUNT_COLUMNS.
    """
    qty = reports["qty_produced"].to_numpy()[:, None]  # une colonne -> diffusée sur les codes
    counts = pd.DataFrame(
        rng.binomial(qty, rates.to_numpy()), index=reports.index, columns=rates.columns
    )
    counts["report_id"] = reports["report_id"]
    counts["origin_workstation_id"] = reports["workstation_id"]
    counts["detection_stage"] = reports["ws_type"].map(quality["detection_stage_by_ws_type"])
    # Format « large » (une colonne par code) -> format « long » (une ligne par code)
    long = counts.melt(
        id_vars=["report_id", "origin_workstation_id", "detection_stage"],
        var_name="defect_code",
        value_name="qty",
    )
    return long[long["qty"] > 0].reset_index(drop=True)[DEFECT_COUNT_COLUMNS]


def expected_defects(
    reports: pd.DataFrame,
    rates: pd.DataFrame,
    escape_factor: dict[str, float] | None = None,
) -> pd.DataFrame:
    """Pièces défectueuses attendues par rapport et par code : qty_produced × probabilité.

    Sert de poids pour l'origine des défauts échappés (contrôle, client) : un poste qui
    produit beaucoup et rebute beaucoup envoie plus de pièces mauvaises en aval.
    Scénarios : escape_factor {workstation_id: facteur} multiplie le poids d'un poste
    (ex. poste sans autocontrôle : ses défauts passent plus souvent l'étape « au poste »).

    Sortie :
        DataFrame [date, zone_id, workstation_id, defect_code, weight], weight > 0.
    """
    weights = rates.mul(reports["qty_produced"], axis=0)
    if escape_factor:
        weights = weights.mul(reports["workstation_id"].map(escape_factor).fillna(1.0), axis=0)
    weights[["date", "zone_id", "workstation_id"]] = reports[["date", "zone_id", "workstation_id"]]
    long = weights.melt(
        id_vars=["date", "zone_id", "workstation_id"], var_name="defect_code", value_name="weight"
    )
    return long[long["weight"] > 0].reset_index(drop=True)


def _draw_from_weights(
    n: int,
    weights: pd.Series,
    rng: np.random.Generator,
) -> list[dict]:
    """Répartit n défauts entre les couples (poste, code) au prorata des poids.

    weights : Series indexée par (workstation_id, defect_code).
    Sortie : liste de lignes {origin_workstation_id, defect_code, qty}, qty > 0.
    """
    counts = rng.multinomial(n, (weights / weights.sum()).to_numpy())
    return [
        {"origin_workstation_id": ws, "defect_code": code, "qty": int(q)}
        for (ws, code), q in zip(weights.index, counts)
        if q > 0
    ]


def controller_defects(
    reports: pd.DataFrame,
    expected: pd.DataFrame,
    quality: dict,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Défauts « échappés » trouvés au contrôle (C01, C02), avec leur poste d'origine.

    Règles :
        - Un rapport de contrôleur sur un poste listé dans controlled_zones.
        - Nombre de défauts ~ Poisson(qty_produced × controller_find_rate)
          (pour un contrôleur, qty_produced = pièces contrôlées).
        - Origine et type : couples (poste, code) des zones contrôlées, CE JOUR-LÀ,
          au prorata des défauts attendus (expected_defects) ; detection_stage = controle_final.

    Entrée :
        reports : tous les rapports enrichis ; expected : sortie de expected_defects ;
        quality : cfg["quality"] ; rng.
    Sortie : DataFrame avec les colonnes DEFECT_COUNT_COLUMNS.
    """
    stage = quality["detection_stage_by_ws_type"]["controle"]

    # Poids calculés une seule fois par (poste de contrôle, jour)
    weights_by_control = {}
    for ctrl_ws, zones in quality["controlled_zones"].items():
        in_zones = expected[expected["zone_id"].isin(zones)]
        weights_by_control[ctrl_ws] = {
            day: g.groupby(["workstation_id", "defect_code"])["weight"].sum()
            for day, g in in_zones.groupby("date")
        }

    controls = reports[reports["workstation_id"].isin(list(quality["controlled_zones"]))]
    n_found = rng.poisson(controls["qty_produced"].to_numpy() * quality["controller_find_rate"])

    rows = []
    for report_id, ctrl_ws, day, n in zip(
        controls["report_id"], controls["workstation_id"], controls["date"], n_found
    ):
        weights = weights_by_control[ctrl_ws].get(day)
        if n == 0 or weights is None:  # rien trouvé, ou aucune production ce jour-là
            continue
        for row in _draw_from_weights(int(n), weights, rng):
            rows.append({"report_id": report_id, "detection_stage": stage, **row})
    return pd.DataFrame(rows, columns=DEFECT_COUNT_COLUMNS)


def client_returns(
    reports: pd.DataFrame,
    expected: pd.DataFrame,
    quality: dict,
    rng: np.random.Generator,
    lookback_days: int = 30,
) -> pd.DataFrame:
    """Retours client saisis par le contrôle final (C02), detection_stage = client.

    Règles :
        - Chaque rapport C02 : un retour client avec la probabilité client_return_prob.
        - Quantité = 1 + Poisson(client_return_mean_qty) : un retour = un lot de pièces.
        - Un retour = un seul poste d'origine et un seul type de défaut
          (le client renvoie un lot pour un problème précis).
        - Origine et type : un couple (poste, code) tiré au prorata des défauts attendus
          sur les `lookback_days` jours précédents (pièces fabriquées avant la livraison).

    Entrée / sortie : comme controller_defects (+ lookback_days, en jours calendaires).
    """
    final = reports[reports["workstation_id"] == "C02"]
    has_return = rng.random(len(final)) < quality["client_return_prob"]

    rows = []
    for report_id, day in zip(final.loc[has_return, "report_id"], final.loc[has_return, "date"]):
        start = day - pd.Timedelta(days=lookback_days)
        window = expected[(expected["date"] >= start) & (expected["date"] < day)]
        if window.empty:  # tout début de période : rien n'a encore été livré
            continue
        weights = window.groupby(["workstation_id", "defect_code"])["weight"].sum()
        i = rng.choice(len(weights), p=(weights / weights.sum()).to_numpy())
        origin, code = weights.index[i]
        rows.append({
            "report_id": report_id,
            "defect_code": str(code),
            "origin_workstation_id": str(origin),
            "detection_stage": "client",
            "qty": 1 + int(rng.poisson(quality["client_return_mean_qty"])),
        })
    return pd.DataFrame(rows, columns=DEFECT_COUNT_COLUMNS)


def build_defect_counts(
    cfg: dict,
    shift_reports: pd.DataFrame,
    seed: int = 42,
    scrap_factors: pd.DataFrame | None = None,
    escape_factor: dict[str, float] | None = None,
) -> pd.DataFrame:
    """Assemble la table defect_counts : opérateurs + contrôleurs + retours client.

    Entrée :
        cfg : configuration (load_plant_config()).
        shift_reports : table produite par build_shift_reports().
        seed : graine (même seed + mêmes rapports = mêmes défauts).
        scrap_factors : facteurs des scénarios [report_id, defect_code, factor] (voir
            defect_rates) ; None = usine « normale ».
        escape_factor : poids des défauts échappés par poste (voir expected_defects).

    Sortie :
        DataFrame avec exactement les colonnes DEFECT_COUNT_COLUMNS,
        triée par report_id, puis poste d'origine et code défaut.
    """
    rng = np.random.default_rng([seed, DEFECT_STREAM])
    quality = cfg["quality"]
    reports = _with_workstation_info(shift_reports, cfg)
    production = reports[reports["ws_type"] != "controle"]
    rates = defect_rates(production, quality, scrap_factors)
    expected = expected_defects(production, rates, escape_factor)

    df = pd.concat(
        [
            operator_defects(production, rates, quality, rng),
            controller_defects(reports, expected, quality, rng),
            client_returns(reports, expected, quality, rng),
        ],
        ignore_index=True,
    )
    df["qty"] = df["qty"].astype(int)
    df = df.sort_values(["report_id", "origin_workstation_id", "defect_code"], ignore_index=True)
    return df[DEFECT_COUNT_COLUMNS]


# --- measurements -------------------------------------------------------------


def operator_measurement_plan(reports: pd.DataFrame, quality: dict) -> pd.DataFrame:
    """Plan de l'autocontrôle : quelles mesures l'opérateur fait sur son propre poste.

    Règles :
        - Postes équipés = clés de quality.capability ; les autres postes ne mesurent pas.
        - measurements_per_shift mesures par rapport ; origine = poste du rapport,
          pièce = part_ref du rapport.

    Entrée :
        reports : shift_reports.
        quality : cfg["quality"].

    Sortie :
        DataFrame [report_id, origin_workstation_id, part_ref, date, shift, rank, n] :
        une ligne par mesure ; rank = 0…n-1 (ordre dans l'équipe), n = mesures du rapport.
    """
    n = quality["measurements_per_shift"]
    own = reports[reports["workstation_id"].isin(list(quality["capability"]))]
    plan = own.loc[own.index.repeat(n)].reset_index(drop=True)
    plan["origin_workstation_id"] = plan["workstation_id"]
    plan["rank"] = np.tile(np.arange(n), len(own))
    plan["n"] = n
    return plan[PLAN_COLUMNS]


def controller_measurement_plan(
    reports: pd.DataFrame,
    quality: dict,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Plan du contrôle par prélèvement : le contrôleur mesure des pièces d'autres postes.

    Règles :
        - Postes de contrôle = clés de quality.controller_measurements (ex. C01 : 8 pièces).
        - Chaque pièce vient d'un poste équipé (quality.capability) qui a travaillé
          LE MÊME JOUR et DANS LA MÊME ÉQUIPE, tiré au hasard (avec remise).
        - Pièce mesurée = part_ref du rapport de ce poste pour cette équipe.
        - S'il n'y a aucun poste équipé dans l'équipe, le contrôleur ne mesure rien.

    Entrée / sortie : comme operator_measurement_plan (+ rng).
    """
    equipped = reports[reports["workstation_id"].isin(list(quality["capability"]))]
    candidates = dict(tuple(equipped.groupby(["date", "shift"])))
    rows = []
    for ctrl_ws, n in quality["controller_measurements"].items():
        controls = reports[reports["workstation_id"] == ctrl_ws]
        keys = zip(controls["report_id"], controls["date"], controls["shift"])
        for report_id, day, shift in keys:
            pool = candidates.get((day, shift))
            if pool is None:
                continue
            picked = rng.integers(0, len(pool), size=n)  # indices des postes prélevés
            for rank, i in enumerate(picked):
                rows.append({
                    "report_id": report_id,
                    "origin_workstation_id": pool["workstation_id"].iloc[i],
                    "part_ref": pool["part_ref"].iloc[i],
                    "date": day,
                    "shift": shift,
                    "rank": rank,
                    "n": n,
                })
    return pd.DataFrame(rows, columns=PLAN_COLUMNS)


def measure(
    plan: pd.DataFrame,
    cfg: dict,
    rng: np.random.Generator,
    d1_shift: pd.DataFrame | None = None,
    bias_mm: np.ndarray | None = None,
) -> pd.DataFrame:
    """Transforme un plan de mesures en mesures : heure, Ø1, Ø2, instrument.

    Règles :
        - Heure : début d'équipe + (rank + 0,5) / n × durée de l'équipe, ±5 min, à la minute.
        - d1, d2 ~ Normale(μ, σ), (μ, σ) = process_params(cote de la pièce, cp et k du poste
          d'ORIGINE) : la capabilité est celle de la machine qui a fait la pièce,
          quel que soit celui qui mesure.
        - Scénarios : d1_shift décale le réglage de Ø1 d'une machine un jour donné,
          en fraction de la demi-tolérance (0,5 -> μ monte de T/4). Mesure de l'opérateur
          ou du contrôleur : même pièce, même décalage.
        - Scénarios : bias_mm = erreur de la personne qui mesure, ajoutée à Ø1 et Ø2
          (la pièce n'a pas changé, c'est la mesure qui est fausse).
        - Arrondi à measurement_decimals décimales (résolution de l'instrument).

    Entrée :
        plan : sortie de operator_measurement_plan / controller_measurement_plan.
        cfg : configuration complète ; rng : générateur numpy.
        d1_shift : DataFrame [workstation_id, date, shift_frac] ou None.
        bias_mm : tableau aligné sur plan (mm), ou None.

    Sortie :
        DataFrame avec exactement les colonnes MEASUREMENT_COLUMNS (même ordre que plan).
    """
    quality = cfg["quality"]
    plan = plan.reset_index(drop=True)

    # A. Heure de mesure : début d'équipe + position régulière + petite variation
    windows = {
        (d, s): shift_window(pd.Timestamp(d), s, cfg["shifts"]["hours"])
        for d, s in plan[["date", "shift"]].drop_duplicates().itertuples(index=False)
    }
    keys = list(zip(plan["date"], plan["shift"]))
    starts = pd.Series([windows[key][0] for key in keys], dtype=f"datetime64[ns, {TIMEZONE}]")
    durations_min = np.array(
        [(windows[key][1] - windows[key][0]).total_seconds() / 60 for key in keys]
    )
    position = (plan["rank"].to_numpy() + 0.5) / plan["n"].to_numpy()
    offset_min = position * durations_min + rng.normal(0, 5, len(plan))
    offset_min = np.clip(offset_min, 0, durations_min)
    measured_at = (starts + pd.to_timedelta(offset_min, unit="min")).dt.floor("min")

    # B. Réglage (μ) et dispersion (σ) de la machine d'origine, puis tirage des cotes
    cap = pd.DataFrame(quality["capability"]).T  # index = poste, colonnes cp, k
    parts = pd.DataFrame(cfg["parts"]).set_index("part_ref").loc[plan["part_ref"]]
    cp = plan["origin_workstation_id"].map(cap["cp"]).to_numpy(dtype=float)
    k = plan["origin_workstation_id"].map(cap["k"]).to_numpy(dtype=float)
    values = {}
    for dim in ("d1", "d2"):
        mu, sigma = process_params(
            parts[f"{dim}_nominal"].to_numpy(),
            parts[f"{dim}_tol_low"].to_numpy(),
            parts[f"{dim}_tol_high"].to_numpy(),
            cp,
            k,
        )
        if dim == "d1" and d1_shift is not None and not d1_shift.empty:
            half_tol = (parts["d1_tol_high"] - parts["d1_tol_low"]).to_numpy() / 2
            shift_of = d1_shift.set_index(
                [d1_shift["workstation_id"], pd.to_datetime(d1_shift["date"])]
            )["shift_frac"]
            keys = pd.MultiIndex.from_arrays(
                [plan["origin_workstation_id"], pd.to_datetime(plan["date"])]
            )
            mu = mu + shift_of.reindex(keys).fillna(0.0).to_numpy() * half_tol
        value = rng.normal(mu, sigma)
        if bias_mm is not None:
            value = value + bias_mm
        values[dim] = np.round(value, quality["measurement_decimals"])

    return pd.DataFrame({
        "report_id": plan["report_id"].to_numpy(),
        "origin_workstation_id": plan["origin_workstation_id"].to_numpy(),
        "measured_at": measured_at,  # Series avec fuseau (même index 0…n-1)
        "d1": values["d1"],
        "d2": values["d2"],
        "instrument": quality["instrument"],
    })[MEASUREMENT_COLUMNS]


def build_measurements(
    cfg: dict,
    shift_reports: pd.DataFrame,
    seed: int = 42,
    d1_shift: pd.DataFrame | None = None,
    measurement_bias: dict[str, float] | None = None,
) -> pd.DataFrame:
    """Assemble la table measurements : autocontrôle des opérateurs + prélèvements du contrôle.

    Entrée :
        cfg : configuration (load_plant_config()).
        shift_reports : table produite par build_shift_reports().
        seed : graine.
        d1_shift : dérive de Ø1 des scénarios [workstation_id, date, shift_frac] (voir measure) ;
            None = usine « normale ».
        measurement_bias : {employee_id: erreur en mm} de la personne qui mesure
            (auteur du rapport) ; None = instruments et méthodes justes.

    Sortie :
        DataFrame avec exactement les colonnes MEASUREMENT_COLUMNS,
        measured_at = Timestamp avec fuseau Europe/Paris, trié par report_id puis heure.
    """
    rng = np.random.default_rng([seed, MEASUREMENT_STREAM])
    quality = cfg["quality"]
    plan = pd.concat(
        [
            operator_measurement_plan(shift_reports, quality),
            controller_measurement_plan(shift_reports, quality, rng),
        ],
        ignore_index=True,
    )
    bias = None
    if measurement_bias:
        who = plan["report_id"].map(shift_reports.set_index("report_id")["employee_id"])
        bias = who.map(measurement_bias).fillna(0.0).to_numpy()
    out = measure(plan, cfg, rng, d1_shift, bias)
    return out.sort_values(["report_id", "measured_at"], ignore_index=True)


# --- Écriture -----------------------------------------------------------------


def write_quality_csv(
    defect_counts: pd.DataFrame,
    measurements: pd.DataFrame,
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
) -> list[Path]:
    """Écrit defect_counts.csv et measurements.csv (UTF-8, sans index). Sortie : les chemins."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, df in (("defect_counts", defect_counts), ("measurements", measurements)):
        path = output_dir / f"{name}.csv"
        df.to_csv(path, index=False, encoding="utf-8")
        paths.append(path)
    return paths
