# Scénarios cachés — clé des réponses

Les données de l'usine fictive « MicroMéca Demo » contiennent 13 anomalies volontaires.
Chaque chapitre du « Guide statistique de l'atelier » doit en retrouver une ou plusieurs ;
le scénario 9 est un **leurre** : l'analyse ne doit **rien** trouver.

- Paramètres : bloc `scenarios` de `config/plant.yaml` (retirer un bloc = désactiver le scénario).
- Code : `src/qhse/generate/scenarios.py` (un scénario = un « modificateur » appliqué par le
  générateur concerné), chaîne complète dans `src/qhse/generate/pipeline.py`.
- Usine sans scénario, pour comparer : `python -m qhse.generate --no-scenarios --output data/raw_normal`.

> Attention : ~150 événements HSE en 2 ans, c'est peu. Les scénarios santé-sécurité (3, 4, 9, 11)
> ont des effets réels mais des échantillons petits : selon la graine, un test peut ne pas conclure
> (manque de puissance) ou conclure à tort (faux positif, 5 % des cas). C'est voulu, c'est le métier.

## Tableau de synthèse

| # | Scénario | Où dans les données | Comment le trouver | Chapitre |
| --- | --- | --- | --- | --- |
| 1 | M07 : usure, Ø1 dérive vers le haut, rebut ↑ avant la casse | `measurements` (origin M07), `defect_counts` DIAM1, `maintenance_events` (casse, pièce « broche ») | carte X̄-R de Ø1 sur M07, règles de Nelson ; étude d'événement : rebut des 14 jours avant chaque casse | 4, 5 |
| 2 | M12 : machine ancienne, pannes × 2, rebut × 2 | `maintenance_events` (panne), `defect_counts` | MTBF par poste ; IC du % de rebut M12 vs autres ; Cpk M12 ≈ 1,0 | 2, 5, 6, 9 |
| 3 | Fatigue : micro-blessures et presqu'accidents × 1,8 dans les 2 dernières heures | `safety_events` (soins, accident_sans_arret, presqu_accident), heure dans l'équipe | proportion dans les 2 dernières heures vs 2/8 = 25 % (test binomial / χ²) | 7, 8 |
| 4 | Panne : blessures × 3 pendant l'intervention et 24 h après ; préventif sans effet | `safety_events.linked_maintenance_id` → `maintenance_events.kind` | blessures par intervention : panne vs préventif ; risque relatif + IC | 7 |
| 5 | Nouvel opérateur E041 (M07, après-midi, embauché le 02/09/2024) : rebut × 3 pendant 4 semaines, puis apprentissage | `shift_reports.employee_id`, `defect_counts` | % de rebut par semaine d'ancienneté ; comparaison de proportions ; régression (courbe) | 8, 10 |
| 6 | Fin de mois : rebut + 30 % les 3 derniers jours ouvrés | `shift_reports.date`, `defect_counts` | % de rebut fin de mois vs autres jours (χ² sur proportions) | 8 |
| 7 | Nouveau fournisseur (03/02/2025, 8 semaines) : bavures (BAV) × 4 à l'ébavurage (E01, E02) | `defect_counts` BAV, origine E01/E02 | p-carte mensuelle des BAV, Pareto avant/pendant ; comparaison de proportions | 4, 8 |
| 8 | Contrôleur C = E031 (C01, après-midi) : mesures + 0,003 mm (Ø1 et Ø2) | `measurements` des rapports de C01, auteur E031 vs E018 | comparer les deux contrôleurs sur les mêmes machines (ANOVA / t-test) ; MSA | 11 |
| 9 | **Leurre** : le jour de la semaine n'a **aucun** effet sur les accidents | `safety_events.occurred_at` | χ² blessures par jour / jours ouvrés : doit être **non significatif** ; sinon, faux positif | 5, 7 |
| 10 | Usure d'outil : rebut × (1 + 0,72 × équipes depuis le dernier `changement_outil` / durée de vie de l'outil) | `operator_interventions` (changement_outil), `defect_counts` | % de rebut selon le nombre d'équipes depuis le changement ; régression (pente) | 4, 10 |
| 11 | Intervention sans consignation (LOTO) : événements HSE du technicien × 4 | `maintenance_events.lockout_done`, `safety_events` pendant l'intervention | taux d'événements par intervention avec / sans LOTO ; risque relatif, test exact de Fisher | 7, 8 |
| 12 | Postes sans autocontrôle (M09, M10) : défauts échappés × 3 | `defect_counts.detection_stage` (controle_final, client) par `origin_workstation_id` | part détectée tard : M09/M10 vs autres machines ; coût selon l'étape de détection | 8, coût |
| 13 | Première pièce plus souvent NOK après réglage ou réparation | `control_checks` (premiere_piece, after_setup, after_repair) | comparaison de deux proportions : NOK de première pièce après intervention vs ordinaire | 15 (tableau du contrôleur) |

## Détail des scénarios

### 1. M07 — usure, dérive de Ø1, casse
- 3 casses (remplacement de la broche, 8 h d'arrêt) : 15/05/2024, 20/11/2024, 11/06/2025.
- Les 10 jours travaillés sur M07 avant chaque casse : Ø1 monte linéairement de 0,08 à 0,8
  demi-tolérance au-dessus de son réglage ; défauts DIAM1 × 1,5 → × 6. Après la casse : retour normal.
- La dérive concerne la pièce, donc aussi les prélèvements du contrôleur sur M07.
- Hors dérive, M07 a Cpk ≈ 1,33.

### 2. M12 — machine ancienne
- Temps de fonctionnement entre pannes × 0,5 (Weibull scale 85 h au lieu de 170 h).
- Rebut × 2 (tous types). Capabilité de base Cp 1,20, k 0,15 → Cpk ≈ 1,0.

### 3. Fatigue en fin d'équipe
- Les 2 dernières heures de chaque équipe : soins, accidents sans arrêt et presqu'accidents × 1,8.
- Sans effet, 2/8 = 25 % de ces événements tomberaient dans les 2 dernières heures ; avec effet,
  ≈ 37 % (dilué par les autres scénarios : ≈ 33 %). Effet réel mais échantillon petit (~130).

### 4. Maintenance corrective
- Fenêtre de risque d'une panne : du début de l'intervention à 24 h après la fin.
- Opérateurs du poste et technicien : blessures × 3 dans la fenêtre. Préventif et amélioration :
  aucun effet (référence de comparaison).

### 5. Nouvel opérateur
- E041 remplace le remplaçant E024 sur M07 l'après-midi à partir du 02/09/2024 (mois 9).
- Rebut × 3 pendant 4 semaines, puis l'excès est divisé par 2 toutes les 4 semaines
  (× 2 à 8 semaines, × 1,5 à 12 semaines, ≈ × 1 après 6 mois).

### 6. Rush de fin de mois
- Les 3 derniers jours ouvrés de chaque mois : rebut × 1,3 sur tous les postes de production.

### 7. Changement de fournisseur
- Du 03/02/2025 au 30/03/2025 : défauts BAV × 4 sur les postes d'ébavurage E01 et E02.

### 8. Biais d'un contrôleur
- E031 (contrôle en cours C01, équipe après-midi) ajoute + 0,003 mm à tout ce qu'il mesure.
- E018 (C01, matin) mesure juste. Les deux prélèvent des pièces des mêmes machines.
- Piège : ce n'est pas la machine qui dérive l'après-midi — l'autocontrôle des opérateurs
  de l'après-midi ne montre aucun écart.

### 9. Leurre : jour de la semaine
- Rien n'est généré : les événements HSE sont uniformes sur les jours ouvrés.
- Une « découverte » ici est un faux positif (à discuter : tests multiples, p-hacking).

### 10. Usure d'outil
- Sur les postes à outil (tours, fraiseuses, rectifieuses, graveur) : rebut × (1 + 0,72 × s / L),
  s = équipes travaillées depuis le dernier `changement_outil` (0 l'équipe du changement),
  L = durée de vie moyenne de l'outil du poste. Machines (L = 6) : + 12 % par équipe.
- Durée de vie moyenne d'un outil : 6 équipes (machines), 12 (rectifieuses), 40 (graveur).

### 11. Sans consignation (LOTO)
- ≈ 12 % des interventions sans consignation (15 % des pannes, 5 % du préventif et des améliorations).
- Événements HSE du technicien pendant l'intervention (tous types, presqu'accidents compris) × 4.

### 12. Détection tardive sans autocontrôle
- M09 et M10 (fraisage) ne mesurent pas Ø1/Ø2 : leurs défauts passent plus souvent l'étape
  « au poste » ; poids × 3 dans les défauts trouvés au contrôle final et chez le client.
- Coût : un défaut client coûte 10 × la pièce, au contrôle final 3 × (costs.detection_stage_factor).

### 13. Première pièce après réglage ou réparation
- Journal du contrôleur qualité production (E042, `control_checks`) : au contrôle de la
  **première pièce**, la probabilité qu'une pièce soit NOK = taux de rebut du poste ce jour-là
  × 2 (`control.nok_factor`), **× 3** si le poste a eu un réglage, un changement de série ou
  une réparation / un préventif (la veille ou le jour même).
- Corrigé par le régleur avant la série : l'effet n'apparaît **que** dans le journal, pas dans
  `defect_counts` (les scénarios 1–12 et leurs valeurs ne changent pas).
- Paramètre : `scenarios.after_intervention_nok.factor` ; base de la règle du plan de travail
  « après réparation ou réglage : première pièce + recontrôle au bout d'une heure ».

## Valeurs observées (graine 43, 2 ans)

Calculées par `qhse.generate.checks.scenario_indicators` sur les données de `python -m qhse.generate` ; vérifiées à chaque `pytest` (tests/test_dataset.py).

| # | Indicateur | Scénario | Référence | Unité | p | Attendu |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | M07 : % DIAM1, 14 jours avant casse vs reste | 1,188 | 0,325 | % | < 0,0001 | détecté ✓ |
| 2 | M12 : % rebut vs autres machines | 1,675 | 0,848 | % | < 0,0001 | détecté ✓ |
| 2 | M12 : pannes vs médiane des autres machines | 93 | 48 | pannes | 0,0001 | détecté ✓ |
| 3 | Fatigue : % des événements dans les 2 dernières heures | 36,735 | 25 | % | 0,0011 | détecté ✓ |
| 4 | Blessures / 1000 h : fenêtre panne (+24 h) vs préventif | 3,266 | 1,024 | /1000 h | 0,0009 | détecté ✓ |
| 5 | E041 : % rebut, 4 premières semaines vs autres sur M07 | 2,489 | 0,908 | % | < 0,0001 | détecté ✓ |
| 6 | % rebut : 3 derniers jours ouvrés vs autres jours | 0,887 | 0,687 | % | < 0,0001 | détecté ✓ |
| 7 | % BAV à l'ébavurage : nouveau fournisseur vs avant | 0,622 | 0,162 | % | < 0,0001 | détecté ✓ |
| 8 | Écart Ø1 au nominal (C01) : E031 vs autre contrôleur | 2,771 | -0,258 | µm | < 0,0001 | détecté ✓ |
| 9 | Leurre : blessures par jour de la semaine (max / min par jour ouvré) | 0,265 | 0,153 | /jour | 0,4235 | non détecté ✓ |
| 10 | % rebut : 0 vs 8 équipes depuis le changement d'outil (pente > 0) | 1,217 | 0,618 | % | < 0,0001 | détecté ✓ |
| 11 | Événements HSE par intervention : sans vs avec consignation | 0,076 | 0,032 | /intervention | 0,0163 | détecté ✓ |
| 12 | % des défauts détectés tard : M09/M10 vs autres machines | 8,165 | 3,167 | % | < 0,0001 | détecté ✓ |
| 13 | % de premières pièces NOK : après réglage/réparation vs autres | 10,227 | 2,594 | % | < 0,0001 | détecté ✓ |

Pourquoi la graine 43 : avec ~200 événements HSE, la graine 42 donnait un faux positif sur le leurre (n° 9, p = 0,013) et manquait la fatigue (n° 3, p = 0,32) ; la graine 49 manquait le n° 4. Les effets existent dans le générateur quelle que soit la graine ; la graine publiée est celle où l'échantillon les montre tous (et ne montre pas le leurre). À dire honnêtement dans le guide.
