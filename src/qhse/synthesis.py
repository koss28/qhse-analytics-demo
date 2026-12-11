"""Synthèse pour la direction : 1 page, 5 constats chiffrés, 5 actions, 3 limites.

Une seule source pour la page Streamlit (dashboard/pages/14_Synthese_direction.py) et pour
le PDF (reports/synthese_direction.pdf) : direction_summary() calcule les chiffres sur les
données et écrit les phrases ; render_pdf() les met en page.

Usage : python -m qhse.synthesis  -> écrit reports/synthese_direction.pdf
        (données publiées data/app ; matplotlib nécessaire : requirements-dev.txt).
"""

import argparse
from pathlib import Path

import pandas as pd

from qhse.config import load_plant_config
from qhse.costs import attributable_cost, defect_costs, downtime_costs, post_costs
from qhse.data import read_app_tables
from qhse.generate.scenarios import shifts_since_tool_change
from qhse.metrics import linear_regression, scrap_by_group
from qhse.spc import gap_to_reference, measurement_decisions
from qhse.verification import guide_findings

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PDF_PATH = PROJECT_ROOT / "reports" / "synthese_direction.pdf"
OLD_MACHINE = "M12"                     # chapitres 2, 5, 9
UNMEASURED = ["M09", "M10"]             # chapitre 8
WEAR_EXCLUDED = ["M07", "M12"]          # chapitre 10
BIASED_CONTROLLER, INSPECTION_POST = "E031", "C01"   # chapitre 11


def _k(euros: float) -> str:
    """Euros en milliers, à la française : 29381 -> '29,4 k€'."""
    return f"{euros / 1000:,.1f}".replace(",", " ").replace(".", ",") + " k€"


def _fr(value: float, decimals: int = 1) -> str:
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


def _wear_cost(t: dict, defects: pd.DataFrame) -> tuple[float, float, float]:
    """Coût du rebut dû à l'usure d'outil (chapitre 10) : (€ dus à l'usure, € total, pente %)."""
    posts = t["workstations"]
    machines = posts.loc[posts["ws_type"] == "machine", "workstation_id"]
    tooled = [w for w in machines if w not in WEAR_EXCLUDED]
    reports = t["shift_reports"]
    since = shifts_since_tool_change(reports, t["operator_interventions"], tooled)
    per_shift = scrap_by_group(reports, t["defect_counts"],
                               pd.Series(since.index, index=since.index))
    per_shift = per_shift[per_shift["produced"] > 0]
    x = since.loc[per_shift.index].astype(float)
    fit = linear_regression(x, per_shift["pct"])
    euros = defects[defects["origin_workstation_id"].isin(tooled)].groupby("report_id")[
        "cost_eur"].sum()
    worn = attributable_cost(euros, x, fit["slope"], fit["intercept"])
    return worn, float(euros.reindex(x.index, fill_value=0).sum()), 100 * fit["slope"] / fit[
        "intercept"]


def _bias_effect(t: dict) -> tuple[float, float]:
    """Biais du contrôleur (µm) et % de pièces refusées s'il triait (chapitre 11)."""
    from qhse.data import measurements_with_parts

    m = measurements_with_parts(t)
    who = m["report_id"].map(t["shift_reports"].set_index("report_id")["employee_id"])
    middle = m["d1_nominal"] + (m["d1_tol_low"] + m["d1_tol_high"]) / 2
    m = m.assign(employee_id=who, um=1000 * (m["d1"] - middle),
                 half_um=1000 * (m["d1_tol_high"] - m["d1_tol_low"]) / 2)
    inspection = m[m["measured_by_ws"] == INSPECTION_POST]
    own = m[(m["measured_by_ws"] == m["origin_workstation_id"])
            & m["origin_workstation_id"].isin(inspection["origin_workstation_id"].unique())]
    gaps = gap_to_reference(inspection, own, ["origin_workstation_id", "date", "shift"], "um")
    bias = float(gaps[inspection["employee_id"] == BIASED_CONTROLLER].mean())
    effect = measurement_decisions(own["d1_pos"], own["d1_pos"] + bias / own["half_um"], -1, 1)
    return bias, effect["declared_bad_pct"]


def direction_summary(tables: dict[str, pd.DataFrame], cfg: dict) -> dict:
    """Chiffres et phrases de la synthèse, calculés sur les données de l'atelier.

    Étapes :
      A. coûts : rebut selon l'étape de détection, arrêts, par poste (qhse.costs) ;
      B. constats des chapitres : refaits par qhse.verification (mêmes tests) ;
      C. chiffrage complémentaire : rebut dû à l'usure d'outil, effet du biais du contrôleur ;
      D. phrases (français, pour la direction) : 5 constats, 5 actions, 3 limites.

    Entrée : tables de l'atelier, configuration.
    Sortie : {"title", "period", "headline", "findings": [{"title", "text", "euros"}],
              "actions": [str], "limits": [str], "numbers": {…}} (numbers : pour les tests).
    """
    costs = cfg["costs"]
    years = cfg["period"]["years"]
    # A. Coûts
    defects = defect_costs(tables["defect_counts"], tables["shift_reports"], tables["parts"],
                           costs["detection_stage_factor"])
    downtime = downtime_costs(tables["shift_reports"], costs["downtime_eur_per_hour"])
    posts = post_costs(defects, downtime)
    total = float(posts["total_eur"].sum())
    downtime_share = 100 * float(downtime["cost_eur"].sum()) / total
    # B. Constats des chapitres
    found = guide_findings(tables, cfg)
    # C. Chiffrage complémentaire
    worn, tooled_scrap, wear_pct = _wear_cost(tables, defects)
    overcost = float(defects["overcost_eur"].sum())
    bias, refused = _bias_effect(tables)
    old = posts.loc[OLD_MACHINE]
    parts = tables["parts"]
    half_tol = 1000 * (parts["d1_tol_high"] - parts["d1_tol_low"]) / 2
    # D. Phrases
    per_year = 1 / years
    findings = [
        {"title": f"{OLD_MACHINE}, la machine la plus chère",
         "text": f"Machine ancienne qui tombe plus souvent en panne que les autres "
                 f"({found.loc[2, 'result']}) ; rebut et arrêts : "
                 f"{_k(old['total_eur'] * per_year)} par an, "
                 f"{_fr(100 * old['total_eur'] / total, 0)} % de toute la non-qualité.",
         "euros": old["total_eur"] * per_year},
        {"title": "L'usure d'outil, un quart du rebut des machines",
         "text": f"+ {_fr(wear_pct, 0)} % de rebut à chaque équipe depuis le changement "
                 f"d'outil, au même rythme sur toutes les machines : "
                 f"{_fr(100 * worn / tooled_scrap, 0)} % de leur rebut.",
         "euros": worn * per_year},
        {"title": "Des défauts trouvés trop tard",
         "text": f"Sur {' et '.join(UNMEASURED)}, sans autocontrôle des cotes, "
                 f"{found.loc[12, 'result']} ailleurs. Dans tout l'atelier, trouver un défaut "
                 "après le poste coûte 3 à 10 fois la pièce : surcoût annuel ci-dessus.",
         "euros": overcost * per_year},
        {"title": f"Un contrôleur mesure trop haut ({BIASED_CONTROLLER})",
         "text": f"{_fr(bias, 1)} µm de trop sur des tolérances de "
                 f"± {_fr(half_tol.min(), 0)} à ± {_fr(half_tol.max(), 0)} µm : si ses "
                 f"mesures servaient au tri, {_fr(refused, 1)} % des pièces "
                 "seraient refusées, presque toutes bonnes.",
         "euros": None},
        {"title": "Sécurité : trois moments à risque",
         "text": f"Fin d'équipe ({found.loc[3, 'result']}) ; après une panne "
                 f"({found.loc[4, 'result'].replace(" autour d'une panne", '')} de "
                 "blessures) ; "
                 f"intervention sans consignation "
                 f"({found.loc[11, 'result'].replace(' sans consignation', '')} "
                 "d'événements).",
         "euros": None},
    ]
    actions = [
        f"{OLD_MACHINE} : chiffrer rénovation ou remplacement face à "
        f"{_k(old['total_eur'] * per_year)} par an ; d'ici là, préventif renforcé.",
        "Fixer une règle de changement d'outil (en nombre d'équipes), commune aux machines ; "
        "l'essayer sur deux machines en comparant coût des outils et rebut évité.",
        f"Équiper {' et '.join(UNMEASURED)} de l'autocontrôle des cotes, comme les autres "
        "machines.",
        f"Contrôle {INSPECTION_POST} : pièce étalon et étude R&R (répétabilité) avant toute "
        "décision de réglage fondée sur ses mesures.",
        "Consignation systématique, point sécurité au redémarrage après panne, vigilance et "
        "pauses en fin d'équipe.",
    ]
    limits = ["Les variations du taux de fréquence (TF) d'une année sur l'autre ne sont pas "
              "démontrées : trop peu d'accidents pour conclure."]
    if found.loc[9, "verdict"] == "leurre écarté":
        limits.append("Le jour de la semaine n'a pas d'effet sur les blessures : inutile "
                      "d'agir dessus.")
    if (found["verdict"] == "non étudié").any():
        missing = found[found["verdict"] == "non étudié"]["title"].str.split(" :").str[0]
        limits.append(f"Non étudié : {', '.join(missing).lower()}. Un éventuel effet reste "
                      "invisible.")
    first_year = pd.Timestamp(cfg["period"]["start"]).year
    period = f"{first_year}–{first_year + years - 1}"
    return {
        "title": "Atelier MicroMéca Demo — synthèse QHSE pour la direction",
        "period": f"Données {period} (fictives) · Guide statistique de l'atelier",
        "headline": f"La non-qualité coûte {_k(total * per_year)} par an "
                    f"({_k(total / (12 * years))} par mois) : "
                    f"{_fr(downtime_share, 0)} % d'arrêts machine, "
                    f"{_fr(100 - downtime_share, 0)} % de rebut.",
        "findings": findings, "actions": actions, "limits": limits,
        "numbers": {"total_per_year": total * per_year, "downtime_share": downtime_share,
                    "old_machine_per_year": float(old["total_eur"]) * per_year,
                    "wear_per_year": worn * per_year, "overcost_per_year": overcost * per_year,
                    "refused_pct": refused, "bias_um": bias},
    }


# --- Mise en page PDF (matplotlib : une page A4) ----------------------------------------------

A4 = (8.27, 11.69)   # pouces
MARGIN = 0.07        # marges, en fraction de la page
LINE = 0.0175        # hauteur d'une ligne de texte courant (fraction de la page)
WRAP = 98            # caractères par ligne (corps 9,5 pt)
NBSP = "\u00a0"      # espace insécable : « 25 % » ne se coupe pas en fin de ligne
KEEP_TOGETHER = [(" %", NBSP + "%"), (" k€", NBSP + "k€"), (" µm", NBSP + "µm"),
                 ("× ", "×" + NBSP), ("± ", "±" + NBSP), (" ;", NBSP + ";"),
                 (" :", NBSP + ":")]


def _wrap(text: str, width: int = WRAP) -> list[str]:
    """Coupe un texte en lignes, sans séparer un nombre de son unité (règle typographique)."""
    import textwrap

    for plain, glued in KEEP_TOGETHER:
        text = text.replace(plain, glued)
    return textwrap.wrap(text, width) or [""]


def render_pdf(summary: dict, path: Path | str = PDF_PATH) -> Path:
    """Écrit la synthèse sur UNE page A4 (titre, chiffre clé, constats, actions, limites).

    Règles : police DejaVu Sans (accents, €, µ) ; texte en noir, intertitres en couleur
    principale du guide ; si le texte dépasse la page -> ValueError (la synthèse doit tenir
    sur une page : raccourcir les phrases).
    Entrée : sortie de direction_summary, chemin du PDF.
    Sortie : chemin écrit.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from qhse.plots import PRIMARY, TEXT, TEXT_SECONDARY

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=A4)
    fig.patch.set_facecolor("white")
    y = 1 - MARGIN

    def put(text, size=9.5, weight="normal", color=TEXT, step=LINE, x=MARGIN):
        nonlocal y
        fig.text(x, y, text, fontsize=size, fontweight=weight, color=color, va="top",
                 family="DejaVu Sans")
        y -= step

    # A. Titre et chiffre clé
    for line in _wrap(summary["title"], 62):
        put(line, 15, "bold", step=0.026)
    y -= 0.004
    put(summary["period"], 9, color=TEXT_SECONDARY, step=0.03)
    for line in _wrap(summary["headline"], 72):
        put(line, 12, "bold", PRIMARY, step=0.022)
    y -= 0.012
    # B. Constats
    put("Cinq constats", 11, "bold", PRIMARY, step=0.024)
    for i, finding in enumerate(summary["findings"], 1):
        euros = f"  —  {_k(finding['euros'])} par an" if finding["euros"] is not None else ""
        put(f"{i}. {finding['title']}{euros}", 10, "bold", step=LINE * 1.05)
        for line in _wrap(finding["text"]):
            put(line, x=MARGIN + 0.025)
        y -= 0.006
    y -= 0.008
    # C. Actions
    put("Cinq actions", 11, "bold", PRIMARY, step=0.024)
    for i, action in enumerate(summary["actions"], 1):
        for j, line in enumerate(_wrap(action, WRAP - 4)):
            put(f"{i}. {line}" if j == 0 else line, x=MARGIN + (0 if j == 0 else 0.025))
        y -= 0.004
    y -= 0.01
    # D. Limites
    put("Ce qu'il ne faut pas conclure", 11, "bold", PRIMARY, step=0.024)
    for limit in summary["limits"]:
        for j, line in enumerate(_wrap(limit, WRAP - 4)):
            put(f"• {line}" if j == 0 else line, x=MARGIN + (0 if j == 0 else 0.025))
    if y < MARGIN / 2:
        plt.close(fig)
        raise ValueError("la synthèse dépasse une page : raccourcir le texte")
    fig.text(MARGIN, MARGIN / 2, "Méthodes, données et calculs : Guide statistique de "
             "l'atelier (application Streamlit et dépôt du projet). Données entièrement "
             "fictives.", fontsize=7, color=TEXT_SECONDARY, family="DejaVu Sans")
    fig.savefig(path, format="pdf")
    plt.close(fig)
    return path


def main(argv: list[str] | None = None) -> None:
    """CLI : python -m qhse.synthesis [--output chemin.pdf]."""
    parser = argparse.ArgumentParser(description="Synthèse direction (PDF, une page)")
    parser.add_argument("--output", default=str(PDF_PATH))
    args = parser.parse_args(argv)
    summary = direction_summary(read_app_tables(), load_plant_config())
    print(f"PDF écrit : {render_pdf(summary, args.output)}")


if __name__ == "__main__":
    main()
