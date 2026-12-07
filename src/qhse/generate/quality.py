"""Qualité : rebuts par type (defect_counts) et mesures Ø1/Ø2 (measurements).

Les deux tables sont rattachées aux rapports « Fin de poste » (shift_reports) par report_id
(docs/data_model.md). Ce module produit la situation « normale » de l'usine ;
les scénarios (dérive M07, machine ancienne M12, contrôleur C…) sont ajoutés en S7–S8.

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


def _split_by_type(
    n_defects: np.ndarray,
    mix: dict[str, float],
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Répartit des nombres de défauts entre les types de défaut (loi multinomiale).

    Entrée :
        n_defects : nombre de défauts de chaque ligne (tableau d'entiers ≥ 0).
        mix : {code défaut: poids}, poids de somme 1.
        rng : générateur numpy.

    Sortie :
        DataFrame (une ligne par entrée, une colonne par code), entiers ;
        la somme de chaque ligne = n_defects.
    """
    codes = list(mix)
    weights = np.array([mix[c] for c in codes], dtype=float)
    weights = weights / weights.sum()  # sécurité si les poids du YAML ne font pas 1 exactement
    counts = rng.multinomial(n_defects, weights)  # une ligne de tirages par valeur de n_defects
    return pd.DataFrame(counts.reshape(len(n_defects), len(codes)), columns=codes)


# --- defect_counts ------------------------------------------------------------


def operator_defects(
    reports: pd.DataFrame,
    quality: dict,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Défauts trouvés par l'opérateur sur son propre poste.

    Règles :
        - Postes de production uniquement (ws_type ≠ controle).
        - Nombre de pièces défectueuses ~ Binomiale(qty_produced, scrap_rate[ws_type]) :
          chaque pièce a la même petite probabilité d'être mauvaise.
        - Répartition par type selon defect_mix[ws_type].
        - origin_workstation_id = poste du rapport ; detection_stage selon
          detection_stage_by_ws_type (au_poste, ou ebavurage pour les postes d'ébavurage).
        - Seules les lignes avec qty > 0 sont gardées (un compteur à 0 n'est pas saisi).

    Entrée :
        reports : shift_reports enrichis (ws_type, zone_id) par _with_workstation_info.
        quality : cfg["quality"].
        rng : générateur numpy.

    Sortie :
        DataFrame avec les colonnes DEFECT_COUNT_COLUMNS.
    """
    prod = reports[reports["ws_type"] != "controle"]
    parts = []
    # Un groupe par type de poste : chaque type a son taux de rebut et sa répartition
    for ws_type, group in prod.groupby("ws_type"):
        n_defects = rng.binomial(group["qty_produced"].to_numpy(), quality["scrap_rate"][ws_type])
        by_type = _split_by_type(n_defects, quality["defect_mix"][ws_type], rng)
        by_type["report_id"] = group["report_id"].to_numpy()
        by_type["origin_workstation_id"] = group["workstation_id"].to_numpy()
        # Format « large » (une colonne par code) -> format « long » (une ligne par code)
        long = by_type.melt(
            id_vars=["report_id", "origin_workstation_id"],
            var_name="defect_code",
            value_name="qty",
        )
        long["detection_stage"] = quality["detection_stage_by_ws_type"][ws_type]
        parts.append(long[long["qty"] > 0])
    return pd.concat(parts, ignore_index=True)[DEFECT_COUNT_COLUMNS]


def _origin_weights(production: pd.DataFrame, quality: dict) -> pd.Series:
    """Poids de chaque poste comme origine d'un défaut échappé.

    Poids = pièces produites × taux de rebut du poste : un poste qui produit beaucoup
    et rebute beaucoup envoie plus de pièces mauvaises au contrôle.
    Sortie : Series indexée par workstation_id (somme des poids sur la période donnée).
    """
    rate = production["ws_type"].map(quality["scrap_rate"])
    weight = production["qty_produced"] * rate
    return weight.groupby(production["workstation_id"]).sum()


def _defects_from_origins(
    n_defects: int,
    weights: pd.Series,
    ws_types: pd.Series,
    quality: dict,
    rng: np.random.Generator,
) -> list[dict]:
    """Tire l'origine puis le type de n_defects défauts.

    Sortie : liste de lignes {origin_workstation_id, defect_code, qty}, qty > 0.
    """
    origins = weights.index.to_numpy()
    per_origin = rng.multinomial(n_defects, (weights / weights.sum()).to_numpy())
    rows = []
    for origin, n in zip(origins, per_origin):
        if n == 0:
            continue
        mix = quality["defect_mix"][ws_types[origin]]
        probs = np.array(list(mix.values()), dtype=float)
        per_code = rng.multinomial(n, probs / probs.sum())
        for code, qty in zip(mix, per_code):
            if qty > 0:
                rows.append({"origin_workstation_id": origin, "defect_code": code, "qty": int(qty)})
    return rows


def controller_defects(
    reports: pd.DataFrame,
    quality: dict,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Défauts « échappés » trouvés au contrôle (C01, C02), avec leur poste d'origine.

    Règles :
        - Un rapport de contrôleur sur un poste listé dans controlled_zones.
        - Nombre de défauts ~ Poisson(qty_produced × controller_find_rate)
          (pour un contrôleur, qty_produced = pièces contrôlées).
        - Origine : postes de production des zones contrôlées qui ont produit CE JOUR-LÀ,
          tirés au prorata de _origin_weights.
        - Type : defect_mix du poste d'origine ; detection_stage = controle_final.

    Entrée / sortie : comme operator_defects.
    """
    ws_types = reports.drop_duplicates("workstation_id").set_index("workstation_id")["ws_type"]
    production = reports[reports["ws_type"] != "controle"]
    stage = quality["detection_stage_by_ws_type"]["controle"]

    # Poids d'origine calculés une seule fois par (poste de contrôle, jour)
    weights_by_control = {}
    for ctrl_ws, zones in quality["controlled_zones"].items():
        in_zones = production[production["zone_id"].isin(zones)]
        weights_by_control[ctrl_ws] = {
            day: _origin_weights(day_prod, quality) for day, day_prod in in_zones.groupby("date")
        }

    controls = reports[reports["workstation_id"].isin(list(quality["controlled_zones"]))]
    n_found = rng.poisson(controls["qty_produced"].to_numpy() * quality["controller_find_rate"])

    rows = []
    for report_id, ctrl_ws, day, n in zip(
        controls["report_id"], controls["workstation_id"], controls["date"], n_found
    ):
        if n == 0:
            continue
        weights = weights_by_control[ctrl_ws].get(day)
        if weights is None or weights.sum() == 0:  # aucune production ce jour-là
            continue
        for row in _defects_from_origins(int(n), weights[weights > 0], ws_types, quality, rng):
            rows.append({"report_id": report_id, "detection_stage": stage, **row})
    return pd.DataFrame(rows, columns=DEFECT_COUNT_COLUMNS)


def client_returns(
    reports: pd.DataFrame,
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
        - Origine : tirée au prorata de _origin_weights sur la production des
          `lookback_days` jours précédents (les pièces ont été fabriquées avant la livraison).

    Entrée / sortie : comme operator_defects (+ lookback_days, en jours calendaires).
    """
    ws_types = reports.drop_duplicates("workstation_id").set_index("workstation_id")["ws_type"]
    production = reports[reports["ws_type"] != "controle"]
    final = reports[reports["workstation_id"] == "C02"]
    has_return = rng.random(len(final)) < quality["client_return_prob"]

    rows = []
    for _, ctrl in final[has_return].iterrows():
        start = ctrl["date"] - pd.Timedelta(days=lookback_days)
        window = production[(production["date"] >= start) & (production["date"] < ctrl["date"])]
        weights = _origin_weights(window, quality)
        weights = weights[weights > 0]
        if weights.empty:  # tout début de période : rien n'a encore été livré
            continue
        origin = rng.choice(weights.index.to_numpy(), p=(weights / weights.sum()).to_numpy())
        mix = quality["defect_mix"][ws_types[origin]]
        code = rng.choice(list(mix), p=np.array(list(mix.values())) / sum(mix.values()))
        rows.append({
            "report_id": ctrl["report_id"],
            "defect_code": str(code),
            "origin_workstation_id": str(origin),
            "detection_stage": "client",
            "qty": 1 + int(rng.poisson(quality["client_return_mean_qty"])),
        })
    return pd.DataFrame(rows, columns=DEFECT_COUNT_COLUMNS)


def build_defect_counts(cfg: dict, shift_reports: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """Assemble la table defect_counts : opérateurs + contrôleurs + retours client.

    Entrée :
        cfg : configuration (load_plant_config()).
        shift_reports : table produite par build_shift_reports().
        seed : graine (même seed + mêmes rapports = mêmes défauts).

    Sortie :
        DataFrame avec exactement les colonnes DEFECT_COUNT_COLUMNS,
        triée par report_id, puis poste d'origine et code défaut.
    """
    rng = np.random.default_rng([seed, DEFECT_STREAM])
    quality = cfg["quality"]
    reports = _with_workstation_info(shift_reports, cfg)

    df = pd.concat(
        [
            operator_defects(reports, quality, rng),
            controller_defects(reports, quality, rng),
            client_returns(reports, quality, rng),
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


def measure(plan: pd.DataFrame, cfg: dict, rng: np.random.Generator) -> pd.DataFrame:
    """Transforme un plan de mesures en mesures : heure, Ø1, Ø2, instrument.

    Règles :
        - Heure : début d'équipe + (rank + 0,5) / n × durée de l'équipe, ±5 min, à la minute.
        - d1, d2 ~ Normale(μ, σ), (μ, σ) = process_params(cote de la pièce, cp et k du poste
          d'ORIGINE) : la capabilité est celle de la machine qui a fait la pièce,
          quel que soit celui qui mesure.
        - Arrondi à measurement_decimals décimales (résolution de l'instrument).

    Entrée :
        plan : sortie de operator_measurement_plan / controller_measurement_plan.
        cfg : configuration complète ; rng : générateur numpy.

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
        values[dim] = np.round(rng.normal(mu, sigma), quality["measurement_decimals"])

    return pd.DataFrame({
        "report_id": plan["report_id"].to_numpy(),
        "origin_workstation_id": plan["origin_workstation_id"].to_numpy(),
        "measured_at": measured_at,  # Series avec fuseau (même index 0…n-1)
        "d1": values["d1"],
        "d2": values["d2"],
        "instrument": quality["instrument"],
    })[MEASUREMENT_COLUMNS]


def build_measurements(cfg: dict, shift_reports: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """Assemble la table measurements : autocontrôle des opérateurs + prélèvements du contrôle.

    Entrée :
        cfg : configuration (load_plant_config()).
        shift_reports : table produite par build_shift_reports().
        seed : graine.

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
    out = measure(plan, cfg, rng)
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
