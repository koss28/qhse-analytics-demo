# qhse-analytics-demo

> 🇫🇷 Français · 🇬🇧 English below

## 🇫🇷 Présentation
Analyse QHSE (qualité, maintenance, sécurité) sur **deux ans de données entièrement fictives**
d'une usine de micromécanique imaginaire, « MicroMéca Demo » (22 postes de travail, 2×8 + journée).

- Générateur de données reproductible (graine publiée : 43)
- Base SQLite et requêtes SQL
- Analyses : Pareto, cartes de contrôle (SPC), Cp/Cpk, MTBF/MTTR, TF/TG, corrélations
- Tableau de bord Streamlit

👉 **Le guide en ligne : [Guide statistique de l'atelier](https://qhse-analytics-demo-bra2wcwc3pxeumzkajhe3x.streamlit.app/)** (en construction, un chapitre après l'autre)

⚠️ Toutes les données, personnes et références sont inventées.

### Données
```powershell
python -m qhse.generate   # data/raw/*.csv — 11 tables, 2024-2025
python -m qhse.load       # data/qhse.db (SQLite)
python -m qhse.queries 01 # requêtes d'exemple (sql/queries/)
python -m qhse.data       # data/app/*.parquet pour l'application (déjà dans le dépôt)
```
Description de chaque table et colonne : [docs/data_dictionary.md](docs/data_dictionary.md).

### Démarrage rapide
```powershell
pip install -r requirements-dev.txt   # application + notebooks, tests, lint
streamlit run dashboard/app.py        # le guide, en local
```
*À compléter (session S44).*

## 🇬🇧 Overview
QHSE analytics (quality, maintenance, safety) on **two years of fully synthetic data**
from a fictional micromechanics plant, "MicroMéca Demo" (22 workstations, 2 shifts + day shift).

👉 **Live app: [Guide statistique de l'atelier](https://qhse-analytics-demo-bra2wcwc3pxeumzkajhe3x.streamlit.app/)** (in French, work in progress)

All data, people and references are fictional.

### Data
Run `python -m qhse.generate` then `python -m qhse.load`; tables and columns are described
(in French) in [docs/data_dictionary.md](docs/data_dictionary.md).

### Quick start
*Coming soon.*
