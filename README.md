# Guide statistique de l'atelier · qhse-analytics-demo

> 🇫🇷 Français · 🇬🇧 [English below](#-english)

Un **guide interactif de statistique industrielle** : 11 chapitres, de l'écart-type à l'erreur
de mesure, appliqués à deux ans de données d'une usine de micromécanique **imaginaire**,
« MicroMéca Demo ». Chaque chapitre part d'une question de l'atelier, la fait comprendre avec
des curseurs, puis y répond sur les données.

👉 **Le guide en ligne : [Guide statistique de l'atelier](https://qhse-analytics-demo-bra2wcwc3pxeumzkajhe3x.streamlit.app/)**
· 🌐 [Version sans serveur](https://koss28.github.io/qhse-analytics-demo/) (Python dans le navigateur, premier chargement 20 à 30 s, voir [stlite/](stlite/README.md))
· 📄 [Synthèse pour la direction (PDF, une page)](reports/synthese_direction.pdf)
· 🧭 page « Tableau du contrôleur qualité production » : quelles machines contrôler ce matin

⚠️ Toutes les données, personnes et références sont **inventées**.

| | |
| --- | --- |
| ![Curseurs sur une simulation](docs/img/01_intuition.png) | ![Carte de contrôle de M07](docs/img/02_carte_controle.png) |
| *Bloc « Intuition » : les curseurs pilotent une simulation* | *Carte X̄ de M07 : la dérive annonce la casse* |
| ![Biais du contrôleur](docs/img/03_msa.png) | ![Vérification](docs/img/04_verification.png) |
| *Erreur de mesure : un contrôleur mesure 3 µm trop haut* | *Le guide face à la clé des réponses* |

![Tableau du contrôleur qualité production](docs/img/05_controleur.png)
*Tableau du contrôleur : les 5 machines à contrôler d'abord, pesées par les données*

## 🇫🇷 Le guide

Chaque chapitre suit le même plan, et se lit en 5 à 10 minutes :

1. 🏭 **Question atelier** : le problème concret, en une ou deux phrases ;
2. 🎛️ **Intuition** : des curseurs sur une **simulation** (on voit ce que fait le hasard) ;
3. 📐 **Formule** : la formule, expliquée en mots simples ;
4. 📊 **Application** : la même fonction sur les **données de l'atelier**, une conclusion
   chiffrée, et l'erreur fréquente à éviter.

| # | Chapitre | La question de l'atelier |
| --- | --- | --- |
| 1 | Moyenne et dispersion | Deux machines ont la même moyenne : pourquoi l'une fait-elle plus de rebut ? |
| 2 | Capabilité Cp / Cpk | Ce poste est-il capable de tenir la tolérance, et que faut-il régler en premier ? |
| 3 | Échantillonnage et théorème central limite | Pourquoi mesurer 5 pièces suffit-il à suivre une machine ? |
| 4 | Cartes de contrôle | Quand faut-il arrêter la machine, et quand faut-il la laisser tranquille ? |
| 5 | Corrélation | Le rebut monte-t-il vraiment avant une panne ? |
| 6 | Intervalle de confiance | Avec si peu de données, quelle confiance accorder à un taux de rebut ou à un Cpk ? |
| 7 | Tests et p-value | Les accidents sont-ils plus fréquents en fin d'équipe, ou est-ce le hasard ? |
| 8 | Proportions et χ² | Le nouveau fournisseur de barres donne-t-il plus de bavures ? |
| 9 | Événements rares : loi de Poisson | Trois accidents ce mois-ci : alerte ou malchance ? |
| 10 | Régression | De combien le rebut augmente-t-il à chaque équipe depuis le changement d'outil ? |
| 11 | Erreur de mesure (MSA) | Peut-on faire confiance à la mesure, et à tous les contrôleurs de la même façon ? |
| 12 | Coût de la non-qualité | Combien coûtent le rebut et les arrêts, et où agir en premier ? |
| 13 | Vérification | Le guide a-t-il retrouvé les phénomènes cachés dans les données ? |

**Ce que le guide trouve dans l'atelier** (détail : [synthèse direction](reports/synthese_direction.pdf)) :

- la non-qualité coûte **≈ 279 k€ par an**, dont 58 % d'arrêts machine ;
- une machine ancienne (M12) tombe **1,9 fois** plus souvent en panne : 29 k€ par an ;
- chaque équipe depuis le changement d'outil ajoute **+ 12 %** de rebut : un quart du rebut des machines ;
- un contrôleur mesure **3 µm trop haut** ; séparé de l'effet de son équipe par une comparaison à
  conditions égales ;
- **le leurre est écarté** : le jour de la semaine n'a pas d'effet sur les accidents, et le
  guide ne prétend pas le contraire ;
- pour le contrôleur qualité production : pesés par les données (régression de Poisson apprise
  sur 2024), les facteurs de risque l'envoient là où se fait **43 %** du rebut du jour, contre
  36 % au hasard ; une première pièce après réparation est NOK **4 fois** plus souvent.

### Données fictives, phénomènes cachés

Un générateur reproductible (`numpy.random.default_rng`, graine publiée : **43**) fabrique deux
ans (2024–2025) d'une usine de 22 postes en 2 × 8 et en journée :

| Table | Lignes | Contenu |
| --- | ---: | --- |
| `shift_reports` | 18 192 | rapports « Fin de poste » : qui, où, quelle pièce, combien, arrêts |
| `defect_counts` | 61 032 | défauts par type, poste d'origine et étape de détection |
| `measurements` | 65 070 | diamètres Ø1 / Ø2 (autocontrôle et contrôle par prélèvement) |
| `operator_interventions` | 8 478 | changements d'outil, réglages, changements de série |
| `maintenance_events` | 1 230 | pannes, préventifs, consignation (LOTO) |
| `safety_events` | 199 | accidents, soins, presqu'accidents, situations dangereuses |
| `control_checks` | 5 840 | journal du contrôleur : première pièce, recontrôle, audit, sondage |
| `audit_remeasures`, `hold_decisions`, `corrective_actions`, `red_list` | 1 049 · 435 · 596 · 8 | remesures d'audit, décisions sur pièces isolées, actions, liste rouge |

Plus 5 référentiels (zones, postes, personnes, pièces, types de défaut). Chaque table et chaque
colonne : [docs/data_dictionary.md](docs/data_dictionary.md) ; le modèle : [docs/data_model.md](docs/data_model.md).

Treize phénomènes y sont **cachés volontairement** (dont un leurre, qui ne doit rien donner).
La page 13 du guide refait le test de chaque chapitre et le confronte à la clé :
11 phénomènes trouvés sur 11 cherchés, leurre écarté, un phénomène non étudié.
La clé des réponses : [docs/scenarios.md](docs/scenarios.md) (⚠️ à lire **après** le guide).

### Démarrage en 3 commandes

Python 3.14 recommandé.

```powershell
git clone https://github.com/koss28/qhse-analytics-demo.git; cd qhse-analytics-demo
pip install -r requirements.txt
streamlit run dashboard/app.py
```

Les données de l'application (`data/app/*.parquet`) sont dans le dépôt : rien à générer.

### Pour aller plus loin

```powershell
pip install -r requirements-dev.txt   # notebooks, matplotlib, tests, lint
python -m qhse.generate               # regénère data/raw/*.csv (graine de plant.yaml)
python -m qhse.load                   # data/qhse.db (SQLite)
python -m qhse.queries 07             # requêtes SQL d'exemple (sql/queries/)
python -m qhse.data                   # data/app/*.parquet pour l'application
python -m qhse.synthesis              # reports/synthese_direction.pdf
pytest                                # plus de 500 tests
ruff check .
```

Tous les paramètres de l'usine (postes, cadences, coûts, phénomènes cachés) sont dans
[config/plant.yaml](config/plant.yaml) : retirer un bloc de `scenarios` le désactive.

### Organisation du code

```text
config/plant.yaml        paramètres de l'usine et des phénomènes cachés
src/qhse/generate/       générateur (calendrier, rapports, qualité, maintenance, sécurité, scénarios)
src/qhse/                calculs testés : metrics, spc, kpi, costs, simulation, plots, verification, synthesis
sql/                     schéma SQLite et requêtes d'analyse
dashboard/               application Streamlit : accueil, modèle de chapitre, pages
data/app/                données de l'application (parquet)
docs/                    modèle de données, dictionnaire, clé des scénarios
tests/                   pytest (fonctions de calcul, générateur, SQL, pages)
```

Principes : les **curseurs ne pilotent que des simulations**, les **conclusions viennent
seulement des données** ; une page ne fait aucun calcul, elle appelle des fonctions de
`src/qhse/` documentées et testées. Ces fonctions seront réutilisées par une application QHSE
(Django) dans un second projet.

---

## 🇬🇧 English

An **interactive guide to industrial statistics**: 11 chapters, from standard deviation to
measurement error, applied to two years of data from a **fictional** micromechanics plant,
"MicroMéca Demo". Each chapter starts from a shop-floor question, builds intuition with
sliders, then answers it on the plant's data. The app is in French.

👉 **Live app: [Guide statistique de l'atelier](https://qhse-analytics-demo-bra2wcwc3pxeumzkajhe3x.streamlit.app/)**
· 🌐 [Serverless version](https://koss28.github.io/qhse-analytics-demo/) (Python runs in your browser, first load 20–30 s, see [stlite/](stlite/README.md))
· 📄 [One-page management summary (PDF, French)](reports/synthese_direction.pdf)

⚠️ All data, people and references are **fictional**.

### The guide

Every chapter follows the same four blocks and takes 5–10 minutes:

1. 🏭 **Shop-floor question** — the concrete problem;
2. 🎛️ **Intuition** — sliders driving a **simulation**, to see what randomness does;
3. 📐 **Formula** — explained in plain words;
4. 📊 **Application** — the same function on the **plant data**, a quantified conclusion, and
   the common mistake to avoid.

Chapters: mean and dispersion · capability Cp/Cpk · sampling and the central limit theorem ·
control charts · correlation · confidence intervals · tests and p-values · proportions and χ² ·
rare events (Poisson) · regression · measurement system analysis (MSA); plus the cost of poor
quality, a verification page, and a **production quality inspector board** (which 5 machines
to check first each morning, with risk-factor weights learned by Poisson regression, and the
6 KPIs of the inspector's work plan).

**What the guide finds:** poor quality costs **≈ €279k per year** (58 % machine downtime); an
old machine (M12) fails **1.9×** more often; every shift since the last tool change adds
**+12 %** scrap; one inspector measures **3 µm too high** (told apart from a shift effect by
a like-for-like comparison); and the **decoy is rejected** — weekday has no effect on accidents.

### Synthetic data, hidden effects

A reproducible generator (`numpy.random.default_rng`, published seed **43**) produces two years
(2024–2025) for a 22-workstation plant: 18,192 shift reports, 61,032 defect records, 65,070
diameter measurements, 8,478 operator interventions, 1,230 maintenance events and 199 safety
events, a quality inspector's journal (5,840 checks with remeasures, hold decisions and
corrective actions), plus 5 reference tables ([data dictionary](docs/data_dictionary.md), in French).

Thirteen effects are **deliberately hidden** in the data, including one decoy that must show
nothing. Page 13 re-runs each chapter's test and checks it against the answer key: 11 of 11
investigated effects found, decoy rejected, one effect never investigated.
Answer key: [docs/scenarios.md](docs/scenarios.md) (spoilers — read it **after** the guide).

### Quick start (3 commands)

Python 3.14 recommended.

```bash
git clone https://github.com/koss28/qhse-analytics-demo.git && cd qhse-analytics-demo
pip install -r requirements.txt
streamlit run dashboard/app.py
```

The app data (`data/app/*.parquet`) ships with the repository: nothing to generate.
To regenerate data, rebuild the SQLite database, run the SQL queries, the PDF summary or the
tests, install `requirements-dev.txt` and see the commands in the French section above.

### Code layout

Plant and hidden-effect parameters live in [config/plant.yaml](config/plant.yaml); the
generator in `src/qhse/generate/`; all calculations (`metrics`, `spc`, `kpi`, `costs`,
`simulation`, `verification`, `synthesis`) in `src/qhse/`, documented and covered by 500+
pytest tests; the Streamlit app in `dashboard/`. Design rule: **sliders only drive
simulations, conclusions only come from the data**, and pages contain no calculations. The
`qhse` package is meant to be reused by a QHSE web application (Django) in a follow-up project.
