"""Rapports « Fin de poste » (shift_reports) : qui, où, quelle pièce, combien, combien d'arrêt.

Une ligne = une personne × un poste × une équipe × un jour (docs/data_model.md).
Ce module produit la base « normale » ; les scénarios agissent en aval (voir pipeline.py).
"""


import numpy as np
import pandas as pd

from qhse.generate.calendar import working_days

# Colonnes dans l'ordre de docs/data_model.md.
# « photo » n'est pas générée (fichier joint, utile seulement dans le projet 2).
SHIFT_REPORT_COLUMNS = [
    "report_id", "date", "shift", "employee_id", "workstation_id",
    "part_ref", "order_ref", "qty_produced", "downtime_min", "comment",
]

# Seules ces personnes remplissent un « Fin de poste »
REPORTING_ROLES = ("operateur", "controleur")


def staffing(
    cfg: dict,
    days: pd.DatetimeIndex,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Détermine qui travaille sur quel poste, chaque jour et dans chaque équipe.

    Règles :
        1. Personnes concernées : rôle dans REPORTING_ROLES et default_workstation_id renseigné.
        2. Une personne travaille un jour donné si :
           - elle est déjà embauchée (hire_date <= jour),
           - et elle n'est pas absente (tirage aléatoire, probabilité
             cfg["production"]["absence_rate"]).
        3. shift = team de la personne (pas l'heure).
        4. Personne présente -> une ligne sur son poste par défaut.
        5. Remplaçant (cfg["production"]["backup_operator"][team] = {poste: employé}) :
           une ligne supplémentaire (jour, team, remplaçant, poste) si le remplaçant est
           présent ET qu'aucun titulaire de cette équipe n'est présent sur ce poste.
           Exemple : M07 l'après-midi -> E024 avant l'embauche de E041 (2024-09-02)
           ou les jours où E041 est absent.

    Entrée :
        cfg : configuration (load_plant_config()).
        days : jours ouvrés (working_days()), avec fuseau horaire.
        rng : générateur numpy (np.random.default_rng(seed)).

    Sortie :
        DataFrame avec les colonnes ["date", "shift", "employee_id", "workstation_id"],
        date = datetime.date (sans heure ni fuseau). L'ordre des lignes est libre.

    Exemple (absence_rate = 0, un jour de 2024-10) :
        38 lignes : matin 10 opérateurs + 4 remplaçants + 1 contrôleur,
        après-midi idem (E041 sur M07, donc E024 seulement sur M08), journée 8.
    """
    prod = cfg["production"]

    # A. Personnes qui remplissent un « Fin de poste »
    emp = pd.DataFrame(cfg["employees"])
    emp = emp[emp["role"].isin(REPORTING_ROLES) & emp["default_workstation_id"].notna()]
    emp = emp[["employee_id", "team", "default_workstation_id", "hire_date"]]

    # B. Grille « chaque jour × chaque personne » (dates sans heure ni fuseau)
    dates = pd.DataFrame({"date": days.date})
    grid = dates.merge(emp, how="cross")

    # C. Présence : déjà embauché ET pas absent (un seul tirage par jour et par personne)
    hired = grid["hire_date"] <= grid["date"]
    not_absent = rng.random(len(grid)) >= prod["absence_rate"]
    grid["present"] = hired & not_absent

    # D. Titulaires présents, sur leur poste par défaut
    titulars = grid.loc[grid["present"], ["date", "team", "employee_id", "default_workstation_id"]]
    titulars = titulars.rename(
        columns={"team": "shift", "default_workstation_id": "workstation_id"}
    )

    # E. Remplaçants : poste tenu par le remplaçant si aucun titulaire présent
    present_people = set(zip(titulars["date"], titulars["employee_id"]))
    occupied = set(zip(titulars["date"], titulars["shift"], titulars["workstation_id"]))
    backups = []
    for day in dates["date"]:
        for team, mapping in prod["backup_operator"].items():
            for ws_id, emp_id in mapping.items():
                if (day, emp_id) in present_people and (day, team, ws_id) not in occupied:
                    backups.append(
                        {"date": day, "shift": team, "employee_id": emp_id, "workstation_id": ws_id}
                    )

    # F. Assemblage
    backups = pd.DataFrame(backups, columns=titulars.columns)
    return pd.concat([titulars, backups], ignore_index=True)


def part_sequence(
    n_shifts: int,
    parts: list[str],
    change_prob: float,
    rng: np.random.Generator,
) -> list[str]:
    """Pièce fabriquée sur UN poste, équipe après équipe (« comme la dernière fois »).

    Règles :
        - 1re équipe : pièce tirée au hasard dans `parts`.
        - Équipes suivantes : avec la probabilité `change_prob`, changement de série
          -> une AUTRE pièce de `parts` (jamais la même) ; sinon on garde la précédente.
        - Si `parts` ne contient qu'une pièce, elle ne change jamais.

    Entrée :
        n_shifts : nombre d'équipes du poste, dans l'ordre chronologique (peut être 0).
        parts : références autorisées sur le poste (cfg["production"]["parts_by_zone"][zone]).
        change_prob : probabilité de changement de série par équipe.
        rng : générateur numpy.

    Sortie :
        liste de n_shifts références.

    Exemple :
        >>> part_sequence(5, ["AX-1042", "GO-2010"], 0.0, np.random.default_rng(1))
        ['GO-2010', 'GO-2010', 'GO-2010', 'GO-2010', 'GO-2010']   # (pièce de départ au hasard)
    """
    if n_shifts == 0:
        return []

    current = str(rng.choice(parts))
    sequence = [current]
    for _ in range(n_shifts - 1):
        # Changement de série seulement s'il existe une autre pièce possible
        if len(parts) > 1 and rng.random() < change_prob:
            others = [p for p in parts if p != current]
            current = str(rng.choice(others))
        sequence.append(current)
    return sequence


def simulate_output(
    ws_types: pd.Series,
    prod: dict,
    rng: np.random.Generator,
) -> tuple[np.ndarray, np.ndarray]:
    """Simule l'arrêt (downtime_min) puis la quantité produite (qty_produced) par rapport.

    Règles (tout vectorisé, un tirage par ligne) :
        - Arrêt : avec la probabilité prod["downtime_prob"], durée exponentielle
          de moyenne prod["downtime_mean_min"] ; sinon 0. Arrondi à la minute,
          plafonné à la durée nette de l'équipe (net_hours_per_shift * 60).
        - Quantité : cadence (prod["rate_per_hour"][ws_type])
          × heures réellement travaillées (net_hours_per_shift - arrêt / 60)
          × bruit ~ Normal(1, qty_cv). Arrondi à l'entier, jamais négatif.

    Entrée :
        ws_types : type de poste de chaque rapport (ex. "machine", "controle").
        prod : cfg["production"].
        rng : générateur numpy.

    Sortie :
        (qty_produced, downtime_min) : deux np.ndarray d'entiers, de longueur len(ws_types).

    Exemple :
        machine (120 p/h), 7 h nettes, arrêt de 60 min -> environ 120 × 6 = 720 pièces.
    """
    n = len(ws_types)
    shift_minutes = prod["net_hours_per_shift"] * 60

    # A. Arrêts : oui/non, puis durée exponentielle, plafonnée à la durée de l'équipe
    has_stop = rng.random(n) < prod["downtime_prob"]
    durations = rng.exponential(prod["downtime_mean_min"], size=n)
    downtime = np.where(has_stop, durations, 0.0)
    downtime = np.minimum(np.round(downtime), shift_minutes).astype(int)

    # B. Quantité : cadence × heures réellement travaillées × bruit
    rate = ws_types.map(prod["rate_per_hour"]).to_numpy(dtype=float)
    hours = prod["net_hours_per_shift"] - downtime / 60
    noise = rng.normal(1.0, prod["qty_cv"], size=n)
    qty = np.clip(np.round(rate * hours * noise), 0, None).astype(int)

    return qty, downtime


def order_refs(reports: pd.DataFrame, ws_types: pd.Series) -> pd.Series:
    """Numéro d'ordre de fabrication (OF / lot) de chaque rapport, sans tirage aléatoire.

    Règles :
        A. un lot = une suite de rapports CONSÉCUTIFS d'un même poste avec la même pièce :
           un changement de série ouvre un nouveau lot (c'est le sens de « changement_serie ») ;
        B. les lots sont numérotés dans l'ordre où ils commencent (date, équipe, poste) :
           OF-00001, OF-00002… ;
        C. postes de contrôle (ws_type « controle ») : pas de lot (None), ils contrôlent les
           lots des autres postes.
    Pas de hasard : ajouter cette colonne ne change aucune autre donnée générée.

    Entrée :
        reports : rapports triés dans l'ordre chronologique (date, équipe, poste), avec
                  workstation_id et part_ref ;
        ws_types : type de poste de chaque rapport (même index).
    Sortie : Series de textes (ou None), même index.
    Exemple : M01 fait AX-1042, AX-1042, GO-2010 -> OF-00001, OF-00001, OF-00007 (si 5 autres
              lots ont commencé entre-temps).
    """
    production = ws_types != "controle"
    rows = reports[production]
    # A. nouveau lot quand la pièce change par rapport au rapport précédent du même poste
    previous = rows.groupby("workstation_id")["part_ref"].shift()
    new_lot = rows["part_ref"] != previous
    lot_key = new_lot.groupby(rows["workstation_id"]).cumsum()       # 1, 1, 2… par poste
    # B. numéro global : rang du premier rapport de chaque lot (ordre chronologique)
    first_row = pd.Series(rows.index, index=rows.index).groupby(
        [rows["workstation_id"], lot_key]).transform("min")
    number = first_row.rank(method="dense").astype(int)
    out = pd.Series(None, index=reports.index, dtype=object)
    out[production] = [f"OF-{n:05d}" for n in number]                   # C. contrôle : None
    return out


def build_shift_reports(cfg: dict, seed: int = 42) -> pd.DataFrame:
    """Assemble la table shift_reports complète.

    Étapes : jours ouvrés -> staffing -> tri chronologique -> pièce par poste
    -> production et arrêts -> report_id.

    Entrée :
        cfg : configuration (load_plant_config()).
        seed : graine du générateur aléatoire (même seed = mêmes données).

    Sortie :
        DataFrame avec exactement les colonnes SHIFT_REPORT_COLUMNS,
        report_id = 1, 2, 3… dans l'ordre (date, équipe, poste).
    """
    rng = np.random.default_rng(seed)
    prod = cfg["production"]
    days = working_days(cfg["period"]["start"], cfg["period"]["years"])

    df = staffing(cfg, days, rng)

    # Ordre chronologique : jour, puis équipe dans l'ordre de cfg["shifts"]["active"]
    shift_order = pd.CategoricalDtype(cfg["shifts"]["active"], ordered=True)
    df["shift"] = df["shift"].astype(shift_order)
    df = df.sort_values(["date", "shift", "workstation_id"], ignore_index=True)
    df["shift"] = df["shift"].astype(str)

    # Informations du poste (type, zone) depuis le référentiel
    ws = pd.DataFrame(cfg["workstations"]).set_index("workstation_id")
    df["ws_type"] = df["workstation_id"].map(ws["ws_type"])
    df["zone_id"] = df["workstation_id"].map(ws["zone_id"])

    # Pièce : une séquence par poste, dans l'ordre chronologique
    df["part_ref"] = None
    for ws_id, idx in df.groupby("workstation_id").groups.items():
        zone = ws.loc[ws_id, "zone_id"]
        parts = prod["parts_by_zone"][zone]
        df.loc[idx, "part_ref"] = part_sequence(len(idx), parts, prod["part_change_prob"], rng)

    df["qty_produced"], df["downtime_min"] = simulate_output(df["ws_type"], prod, rng)
    df["order_ref"] = order_refs(df, df["ws_type"])  # après les tirages : ne les change pas

    df["report_id"] = np.arange(1, len(df) + 1)
    df["comment"] = ""  # texte libre facultatif : vide dans les données de base
    return df[SHIFT_REPORT_COLUMNS]
