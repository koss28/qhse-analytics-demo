# Dictionnaire des données — MicroMéca Demo

Données **entièrement fictives** d'un atelier de micromécanique : 22 postes, 41 personnes,
2 ans (2024-01-02 → 2025-12-31), jours ouvrés français. Aucune donnée réelle d'usine.

Ce document décrit ce que contient chaque table et comment la lire sans se tromper.
La conception (formulaires, rôles, paramètres du générateur) est dans
[data_model.md](data_model.md) ; les phénomènes cachés dans les données (12 scénarios), dans
[scenarios.md](scenarios.md) — **à ne lire qu'après avoir cherché soi-même**.

## Obtenir les données

```powershell
python -m qhse.generate   # data/raw/*.csv (graine publiée : period.seed = 43 dans config/plant.yaml)
python -m qhse.load       # data/qhse.db (SQLite, schéma sql/schema.sql)
python -m qhse.queries    # 10 requêtes d'exemple (sql/queries/)
python -m qhse.data       # data/app/*.parquet : mêmes tables, typées (déjà dans le dépôt)
```

Même graine = mêmes données, octet pour octet. Pour pandas, le plus simple est
`qhse.data.read_app_tables()` (parquet, types déjà rétablis : heure de Paris, booléens, entiers vides)
ou `qhse.data.read_sqlite_tables()`. Le profil chiffré en fin de document est
recalculé par `python -m qhse.dictionary` et vérifié par les tests.

## Conventions

| Sujet | Règle | Piège à éviter |
| --- | --- | --- |
| Dates | `TEXT` `AAAA-MM-JJ` | — |
| Date-heure | `TEXT` ISO avec fuseau Europe/Paris : `2024-03-12 14:05:00+01:00` | Les fonctions de date de SQLite passent en **UTC** : `strftime('%H', x)` donne l'heure UTC (1 à 2 h de moins qu'à Paris) et `date(x)` met un événement de 00:30 la veille. Date locale : `substr(x, 1, 10)` ; heure locale : `substr(x, 12, 2)`. Les **différences** `julianday(fin) - julianday(début)` restent justes. |
| Oui / non | `INTEGER` 0 ou 1 | — |
| Texte libre vide | `NULL` (jamais la chaîne vide) | `WHERE comment = ''` ne trouve rien : utiliser `IS NULL`. |
| Codes | `E017` personne, `M07` poste, `Z1` zone, `AX-1042` pièce | Les codes sont des textes : `'M07'`, pas `M07`. |
| Mesures | millimètres, 4 décimales | 1 µm = 0,001 mm. Les tolérances de `parts` sont **relatives** au nominal. |
| Équipes | `matin` 05–13 h, `apres_midi` 13–21 h, `journee` 08–16 h (`nuit` prévue, non utilisée) | L'équipe d'un rapport = l'équipe de la personne, pas l'heure. |

## Liens entre les tables

```mermaid
erDiagram
    zones ||--o{ workstations : contient
    workstations ||--o{ shift_reports : "poste du rapport"
    employees ||--o{ shift_reports : remplit
    parts ||--o{ shift_reports : "pièce produite"
    shift_reports ||--o{ defect_counts : "défauts déclarés"
    shift_reports ||--o{ operator_interventions : "entretien de l'équipe"
    shift_reports ||--o{ measurements : "mesures de l'équipe"
    defect_types ||--o{ defect_counts : code
    workstations ||--o{ defect_counts : "poste d'origine"
    workstations ||--o{ maintenance_events : machine
    employees ||--o{ maintenance_events : technicien
    workstations ||--o{ safety_events : lieu
    maintenance_events ||--o{ safety_events : "lié à (±24 h)"
```

Les trois clés communes pour croiser qualité, maintenance et sécurité : **poste**
(`workstation_id`), **date-heure**, **équipe** (`shift`).

---

## Référentiels

### `zones`
Une ligne = un îlot de l'atelier (5). Clé : `zone_id`.

| Colonne | Type | Valeurs / unité | Description |
| --- | --- | --- | --- |
| `zone_id` | TEXT | Z1 … Z5 | Identifiant de la zone. |
| `name` | TEXT | Décolletage, Usinage, Rectification, Finition, Assemblage et contrôle | Nom affiché. |
| `responsible_id` | TEXT | → `employees` | Chef de zone (rôle `direction`). |

### `workstations`
Une ligne = un poste de travail (22). Clé : `workstation_id`.

| Colonne | Type | Valeurs / unité | Description |
| --- | --- | --- | --- |
| `workstation_id` | TEXT | M01–M12, R01–R02, E01–E02, P01, S01, G01, A01, C01–C02 | Lettre = famille : M machine, R rectification, E ébavurage, P polissage, S sablage, G gravure, A assemblage, C contrôle. |
| `name` | TEXT | Tour CN n°2 … | Nom affiché. |
| `zone_id` | TEXT | → `zones` | Zone du poste. |
| `ws_type` | TEXT | machine, rectification, ebavurage, polissage, sablage, gravage, assemblage, controle (lavage : prévu, aucun poste) | Type de poste : fixe la cadence, le taux de rebut, l'étape de détection. |
| `operation` | TEXT | tournage, fraisage, … | Opération réalisée. |
| `schedule` | TEXT | `2x8`, `journee` | 2×8 = équipes matin + après-midi ; journée = une équipe 08–16 h. |
| `commissioning_year` | INTEGER | année | Mise en service : les machines anciennes tombent plus souvent en panne. |
| `risk_assessment_date` | TEXT | date | Dernière révision de l'évaluation des risques (DUERP). |

### `employees`
Une ligne = une personne (41), codes seulement, aucun nom. Clé : `employee_id`.

| Colonne | Type | Valeurs / unité | Description |
| --- | --- | --- | --- |
| `employee_id` | TEXT | E001 … E041 | Identifiant. |
| `role` | TEXT | operateur, controleur, maintenance, hse, direction, admin | Fonction. |
| `team` | TEXT | matin, apres_midi, journee | Équipe : donne le `shift` de ses rapports. |
| `default_workstation_id` | TEXT | → `workstations`, vide possible | Poste habituel (vide pour direction, HSE, maintenance). |
| `hire_date` | TEXT | date | Embauche. Une seule personne arrive pendant la période (E041). |

### `parts`
Une ligne = une référence de pièce (8). Clé : `part_ref`.

| Colonne | Type | Valeurs / unité | Description |
| --- | --- | --- | --- |
| `part_ref` | TEXT | AX-1042 … | Référence. |
| `designation` | TEXT | Axe Ø4 … | Désignation. |
| `d1_nominal` | REAL | mm | Diamètre 1 visé. |
| `d1_tol_low` | REAL | mm, relatif | Tolérance basse : limite = nominal + tol_low (tol_low < 0). |
| `d1_tol_high` | REAL | mm, relatif | Tolérance haute : limite = nominal + tol_high. |
| `d2_nominal` | REAL | mm | Diamètre 2 visé. |
| `d2_tol_low` | REAL | mm, relatif | Comme d1. |
| `d2_tol_high` | REAL | mm, relatif | Comme d1. |
| `unit_cost_eur` | REAL | € | Coût d'une pièce, base du coût de non-qualité. |

### `defect_types`
Une ligne = un code de défaut (8). Clé : `code`.

| Colonne | Type | Valeurs / unité | Description |
| --- | --- | --- | --- |
| `code` | TEXT | DIAM1, DIAM2, LONG, BAV, RAY, CHOC, OXY, AUTRE | Code saisi par l'opérateur. |
| `label` | TEXT | Diamètre 1 hors tolérance … | Libellé. |
| `category` | TEXT | DIAM, DIM, ASP | Diamètre, autre dimension, aspect. |

---

## Rapports « Fin de poste » (qualité)

### `shift_reports`
Une ligne = **une personne × un poste × une équipe × un jour**. Clé : `report_id`.
C'est la table centrale : défauts, entretien et mesures s'y rattachent.

| Colonne | Type | Valeurs / unité | Description |
| --- | --- | --- | --- |
| `report_id` | INTEGER | 1 … | Identifiant, dans l'ordre chronologique. |
| `date` | TEXT | date | Jour ouvré. |
| `shift` | TEXT | matin, apres_midi, journee | Équipe de la personne. |
| `employee_id` | TEXT | → `employees` | Auteur (opérateur ou contrôleur). |
| `workstation_id` | TEXT | → `workstations` | Poste tenu. |
| `part_ref` | TEXT | → `parts` | Pièce produite (ou contrôlée) pendant l'équipe. |
| `qty_produced` | INTEGER | pièces | Pièces sorties du poste ; aux postes C : pièces **contrôlées**. |
| `downtime_min` | INTEGER | minutes | Arrêt total de l'équipe, pannes comprises. |
| `comment` | TEXT | vide | Prévu dans le formulaire, non généré. |

À savoir :
- en décolletage, un opérateur tient **2 machines** : deux rapports, même personne, même équipe ;
- une même pièce passe par plusieurs postes : additionner `qty_produced` de tous les postes
  compte la pièce plusieurs fois. Un « taux de rebut de l'usine » est un taux moyen par opération.

### `defect_counts`
Une ligne = **un code de défaut × un poste d'origine × une étape de détection, dans un rapport**.
Clé : (`report_id`, `defect_code`, `origin_workstation_id`, `detection_stage`).

| Colonne | Type | Valeurs / unité | Description |
| --- | --- | --- | --- |
| `report_id` | INTEGER | → `shift_reports` | Rapport où le défaut est **déclaré** (celui qui l'a trouvé). |
| `defect_code` | TEXT | → `defect_types` | Type de défaut. |
| `origin_workstation_id` | TEXT | → `workstations` | Poste qui a **fabriqué** le défaut. |
| `detection_stage` | TEXT | au_poste, ebavurage, controle_final, client | Où il a été trouvé ; plus c'est tard, plus il coûte (×1 → ×10). |
| `qty` | INTEGER | pièces, > 0 | Nombre de pièces rebutées. |

À savoir :
- **rebut d'un poste = filtrer sur `origin_workstation_id`**, pas sur le poste du rapport :
  un défaut trouvé au contrôle final est déclaré dans le rapport du contrôleur (C01, C02) ;
- un poste d'ébavurage déclare ses propres défauts avec l'étape `ebavurage` (pas `au_poste`) ;
- un code absent = 0 pièce (pas de ligne à zéro).

### `operator_interventions`
Une ligne = **un type d'entretien fait pendant un rapport** (case cochée). Clé : (`report_id`, `kind`).

| Colonne | Type | Valeurs / unité | Description |
| --- | --- | --- | --- |
| `report_id` | INTEGER | → `shift_reports` | Rapport. |
| `kind` | TEXT | changement_outil, reglage, changement_serie, nettoyage, autre | Ce qui a été fait. |
| `detail` | TEXT | vide sauf changement_serie (`AX-1065 -> AX-1042`) | Précision libre. |

À savoir : absence de ligne = rien coché. Le nombre d'équipes depuis le dernier
`changement_outil` d'un poste mesure l'usure de l'outil.

### `measurements`
Une ligne = **une pièce mesurée** (Ø1 et Ø2). Pas de clé naturelle (numéro de ligne SQLite).

| Colonne | Type | Valeurs / unité | Description |
| --- | --- | --- | --- |
| `report_id` | INTEGER | → `shift_reports` | Rapport de la personne qui mesure. |
| `origin_workstation_id` | TEXT | → `workstations` | Poste qui a fabriqué la pièce. |
| `measured_at` | TEXT | date-heure | Heure de la mesure. |
| `d1` | REAL | mm | Diamètre 1 mesuré. |
| `d2` | REAL | mm | Diamètre 2 mesuré. |
| `instrument` | TEXT | Comparateur électronique | Instrument. |

À savoir :
- **autocontrôle** : 5 mesures par équipe, par l'opérateur, sur son poste (`origin` = poste du
  rapport) ; **contrôle** : 8 mesures par équipe au poste C01, pièces de plusieurs machines ;
- M09 et M10 ne sont **pas** mesurés : pas de carte de contrôle possible pour ces postes ;
- la pièce mesurée n'est pas stockée : c'est `part_ref` du rapport du **poste d'origine**, même date, même
  équipe. Piège : pour une mesure du contrôleur, la pièce de **son** rapport (C01) est une autre pièce.
  `qhse.data.measurements_with_parts` fait la jointure et calcule la position dans la tolérance.

---

## Maintenance

### `maintenance_events`
Une ligne = **une intervention de maintenance**. Clé : `event_id`.

| Colonne | Type | Valeurs / unité | Description |
| --- | --- | --- | --- |
| `event_id` | INTEGER | 1 … | Identifiant. |
| `workstation_id` | TEXT | → `workstations` | Machine concernée. |
| `kind` | TEXT | panne, preventif, amelioration | Type d'intervention. |
| `status` | TEXT | signale, en_cours, termine | Toutes terminées dans les données publiées. |
| `reported_by` | TEXT | → `employees`, vide possible | Qui a signalé la panne ; vide pour le préventif et les améliorations (planifiés). |
| `start_at` | TEXT | date-heure | Début. |
| `end_at` | TEXT | date-heure, vide si en cours | Fin. Durée : `(julianday(end_at) - julianday(start_at)) * 24 * 60` minutes. |
| `machine_stopped` | INTEGER | 0/1 | La machine était-elle arrêtée ? |
| `symptom` | TEXT | bruit, fuite, casse, electrique, precision, autre ; vide possible | Symptôme : rempli pour les pannes, vide pour le préventif et les améliorations. |
| `actions` | TEXT | remplacement_piece, reglage, graissage, nettoyage, autre | Action principale. |
| `parts_replaced` | TEXT | vide possible | Pièce de rechange (ex. broche, pince de serrage). |
| `technician_id` | TEXT | → `employees` | Technicien. |
| `operator_id` | TEXT | → `employees`, vide possible | Opérateur du poste à ce moment. |
| `lockout_done` | INTEGER | 0/1 | Consignation (LOTO) faite — lien avec la sécurité. |
| `first_piece_check_required` | INTEGER | 0/1 | Contrôle de la première pièce demandé après l'intervention — lien avec la qualité. |

À savoir : les minutes d'arrêt d'une panne sont aussi comptées dans `shift_reports.downtime_min`
des équipes touchées — ne pas les additionner deux fois.

---

## Santé-sécurité

### `safety_events`
Une ligne = **un événement santé-sécurité déclaré**. Clé : `event_id`.

| Colonne | Type | Valeurs / unité | Description |
| --- | --- | --- | --- |
| `event_id` | INTEGER | 1 … | Identifiant. |
| `occurred_at` | TEXT | date-heure | Moment de l'événement. |
| `shift` | TEXT | matin, apres_midi, journee | Équipe. |
| `reported_by` | TEXT | → `employees` | Déclarant : l'animateur HSE (E007) pour tous les types, sauf `situation_dangereuse`, déclarée par la personne qui l'a vue. |
| `workstation_id` | TEXT | → `workstations` | Lieu. |
| `kind` | TEXT | accident_arret, accident_sans_arret, soins, presqu_accident, situation_dangereuse | Niveau de la pyramide de Bird, du plus grave au plus léger. |
| `description` | TEXT | phrase courte | Description générée. |
| `victim_id` | TEXT | → `employees`, vide sans blessé | Victime (accidents et soins seulement). |
| `body_part` | TEXT | main_doigt, oeil, bras, dos, pied, jambe, tete, autre | Partie du corps (si blessure). |
| `injury_nature` | TEXT | coupure, contusion, pincement_ecrasement, lombalgie_tms, brulure, corps_etranger, autre | Nature de la lésion (si blessure). |
| `severity` | INTEGER | 1 (léger) … 4 (grave) | Gravité. |
| `days_lost` | INTEGER | jours ; 0 sans arrêt ; vide sans blessé | Jours d'arrêt. |
| `linked_maintenance_id` | INTEGER | → `maintenance_events`, vide possible | Intervention sur le même poste, de 24 h avant son début à 24 h après sa fin. |
| `immediate_actions` | TEXT | phrase courte | Mesures immédiates. |
| `witnesses` | TEXT | vide | Prévu, non généré. |
| `root_cause_analysis` | TEXT | « Arbre des causes réalisé » ou vide | Analyse faite (accidents avec arrêt). |

À savoir : environ 100 événements par an — petits nombres, donc grandes fluctuations au hasard.
Un écart entre deux mois ou deux postes n'est une tendance qu'après un test statistique.

---

## Profil des données publiées

Calculé sur `data/qhse.db` (graine 43). « Valeurs fréquentes » : les 3 premières avec leur part,
pour les colonnes à 12 valeurs différentes au plus (dont au moins une répétée) ; sinon le
minimum et le maximum (ordre alphabétique pour les textes : première et dernière date).

<!-- profil:debut (généré par python -m qhse.dictionary, ne pas modifier) -->

| Table | Lignes |
| --- | ---: |
| `zones` | 5 |
| `workstations` | 22 |
| `employees` | 41 |
| `parts` | 8 |
| `defect_types` | 8 |
| `shift_reports` | 18192 |
| `maintenance_events` | 1230 |
| `operator_interventions` | 8478 |
| `defect_counts` | 61032 |
| `measurements` | 65070 |
| `safety_events` | 199 |

#### zones — 5 lignes

| Colonne | % vide | Valeurs différentes | Étendue ou valeurs fréquentes |
| --- | ---: | ---: | --- |
| zone_id | 0 | 5 | Z1 … Z5 |
| name | 0 | 5 | Assemblage et contrôle … Usinage |
| responsible_id | 0 | 5 | E002 … E006 |

#### workstations — 22 lignes

| Colonne | % vide | Valeurs différentes | Étendue ou valeurs fréquentes |
| --- | ---: | ---: | --- |
| workstation_id | 0 | 22 | A01 … S01 |
| name | 0 | 22 | Cabine de sablage … Tour à poupée mobile n°8 |
| zone_id | 0 | 5 | Z1 (36 %), Z4 (23 %), Z2 (18 %), … |
| ws_type | 0 | 8 | machine (55 %), rectification (9 %), ebavurage (9 %), … |
| operation | 0 | 10 | décolletage (36 %), fraisage (9 %), tournage (9 %), … |
| schedule | 0 | 2 | 2x8 (68 %), journee (32 %) |
| commissioning_year | 0 | 14 | 1998 … 2022 |
| risk_assessment_date | 0 | 10 | 2023-11-20 (14 %), 2022-06-14 (14 %), 2024-02-12 (14 %), … |

#### employees — 41 lignes

| Colonne | % vide | Valeurs différentes | Étendue ou valeurs fréquentes |
| --- | ---: | ---: | --- |
| employee_id | 0 | 41 | E001 … E041 |
| role | 0 | 5 | operateur (66 %), direction (12 %), controleur (10 %), … |
| team | 0 | 3 | journee (34 %), apres_midi (34 %), matin (32 %) |
| default_workstation_id | 24,4 | 22 | A01 … S01 |
| hire_date | 0 | 41 | 2005-04-11 … 2024-09-02 |

#### parts — 8 lignes

| Colonne | % vide | Valeurs différentes | Étendue ou valeurs fréquentes |
| --- | ---: | ---: | --- |
| part_ref | 0 | 8 | AR-6025 … VI-4016 |
| designation | 0 | 8 | Arbre de transmission Ø2.5 … Vis épaulée M1.6 |
| d1_nominal | 0 | 7 | 1,6 … 6 |
| d1_tol_low | 0 | 7 | -0,015 … 0 |
| d1_tol_high | 0 | 6 | 0 … 0,012 |
| d2_nominal | 0 | 7 | 1,2 … 4 |
| d2_tol_low | 0 | 5 | -0,01 … 0 |
| d2_tol_high | 0 | 4 | 0,005 … 0,01 |
| unit_cost_eur | 0 | 8 | 0,35 … 3,9 |

#### defect_types — 8 lignes

| Colonne | % vide | Valeurs différentes | Étendue ou valeurs fréquentes |
| --- | ---: | ---: | --- |
| code | 0 | 8 | AUTRE … RAY |
| label | 0 | 8 | Autre … Rayure |
| category | 0 | 3 | ASP (62 %), DIAM (25 %), DIM (12 %) |

#### shift_reports — 18192 lignes

| Colonne | % vide | Valeurs différentes | Étendue ou valeurs fréquentes |
| --- | ---: | ---: | --- |
| report_id | 0 | 18192 | 1 … 18192 |
| date | 0 | 503 | 2024-01-02 … 2025-12-31 |
| shift | 0 | 3 | apres_midi (40 %), matin (39 %), journee (21 %) |
| employee_id | 0 | 31 | E006 … E041 |
| workstation_id | 0 | 22 | A01 … S01 |
| part_ref | 0 | 8 | AX-1065 (17 %), AX-1042 (17 %), GO-2010 (13 %), … |
| qty_produced | 0 | 2240 | 0 … 3524 |
| downtime_min | 0 | 281 | 0 … 420 |
| comment | 100 | 0 | — |

#### maintenance_events — 1230 lignes

| Colonne | % vide | Valeurs différentes | Étendue ou valeurs fréquentes |
| --- | ---: | ---: | --- |
| event_id | 0 | 1230 | 1 … 1230 |
| workstation_id | 0 | 20 | A01 … S01 |
| kind | 0 | 3 | panne (63 %), preventif (34 %), amelioration (3 %) |
| status | 0 | 1 | termine (100 %) |
| reported_by | 37 | 27 | E008 … E041 |
| start_at | 0 | 1120 | 2024-01-03 10:34:00+01:00 … 2025-12-31 13:09:00+01:00 |
| end_at | 0 | 1227 | 2024-01-03 11:22:00+01:00 … 2025-12-31 14:05:00+01:00 |
| machine_stopped | 0 | 2 | 0 … 1 |
| symptom | 37 | 6 | bruit (22 %), casse (21 %), fuite (19 %), … |
| actions | 0 | 5 | remplacement_piece (31 %), reglage (26 %), graissage (19 %), … |
| parts_replaced | 68,9 | 9 | pince de serrage (15 %), vérin (13 %), joint (13 %), … |
| technician_id | 0 | 4 | E020 (34 %), E019 (31 %), E033 (18 %), … |
| operator_id | 0 | 27 | E008 … E041 |
| lockout_done | 0 | 2 | 0 … 1 |
| first_piece_check_required | 0 | 2 | 0 … 1 |

#### operator_interventions — 8478 lignes

| Colonne | % vide | Valeurs différentes | Étendue ou valeurs fréquentes |
| --- | ---: | ---: | --- |
| report_id | 0 | 6955 | 3 … 18192 |
| kind | 0 | 5 | nettoyage (40 %), changement_outil (25 %), reglage (24 %), … |
| detail | 90,4 | 56 | AR-6025 -> AX-1042 … VI-4016 -> PI-5012 |

#### defect_counts — 61032 lignes

| Colonne | % vide | Valeurs différentes | Étendue ou valeurs fréquentes |
| --- | ---: | ---: | --- |
| report_id | 0 | 17843 | 1 … 18192 |
| defect_code | 0 | 8 | DIAM1 (22 %), DIAM2 (20 %), LONG (14 %), … |
| origin_workstation_id | 0 | 20 | A01 … S01 |
| detection_stage | 0 | 4 | au_poste (89 %), controle_final (6 %), ebavurage (5 %), … |
| qty | 0 | 29 | 1 … 36 |

#### measurements — 65070 lignes

| Colonne | % vide | Valeurs différentes | Étendue ou valeurs fréquentes |
| --- | ---: | ---: | --- |
| report_id | 0 | 12441 | 1 … 18184 |
| origin_workstation_id | 0 | 12 | M07 (9 %), M05 (8 %), M06 (8 %), … |
| measured_at | 0 | 50498 | 2024-01-02 05:30:00+01:00 … 2025-12-31 20:41:00+01:00 |
| d1 | 0 | 1032 | 1,5863 … 6,0134 |
| d2 | 0 | 923 | 1,195 … 4,0109 |
| instrument | 0 | 1 | Comparateur électronique (100 %) |

#### safety_events — 199 lignes

| Colonne | % vide | Valeurs différentes | Étendue ou valeurs fréquentes |
| --- | ---: | ---: | --- |
| event_id | 0 | 199 | 1 … 199 |
| occurred_at | 0 | 199 | 2024-01-22 12:36:00+01:00 … 2025-12-29 16:15:00+01:00 |
| shift | 0 | 3 | apres_midi (44 %), matin (37 %), journee (19 %) |
| reported_by | 0 | 29 | E006 … E041 |
| workstation_id | 0 | 22 | A01 … S01 |
| kind | 0 | 5 | soins (30 %), presqu_accident (30 %), situation_dangereuse (21 %), … |
| description | 0 | 44 | Arrêt d'urgence difficile d'accès … Éclairage insuffisant sur le poste |
| victim_id | 50,8 | 26 | E008 … E040 |
| body_part | 50,8 | 8 | main_doigt (45 %), dos (15 %), oeil (12 %), … |
| injury_nature | 50,8 | 7 | coupure (28 %), corps_etranger (22 %), contusion (15 %), … |
| severity | 0 | 4 | 1 … 4 |
| days_lost | 50,8 | 10 | 0 … 65 |
| linked_maintenance_id | 63,8 | 71 | 31 … 1212 |
| immediate_actions | 0 | 5 | Soins à l'infirmerie (30 %), Analyse flash avec l'équipe (30 %), Zone balisée, chef d'atelier prévenu (21 %), … |
| witnesses | 100 | 0 | — |
| root_cause_analysis | 94,5 | 1 | Arbre des causes réalisé (100 %) |

<!-- profil:fin -->
