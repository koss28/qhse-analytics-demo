# Série LinkedIn (S47) — lancement + un chapitre par semaine

Public visé : professionnels qualité / production / HSE en France, recruteurs industrie.
Décision du 15/12/2026 : un post de lancement, puis un chapitre par semaine (au lieu d'un seul post).

## Règles de la série

- **Quand** : le mardi vers 8 h. Lancement après la release v1.0 (les liens doivent marcher),
  pas pendant les fêtes : proposition **mardi 5 janvier 2027**, puis chaque mardi jusqu'au
  6 avril 2027 (14 posts). Le dernier peut annoncer l'application QHSE (projet 2).
- **Forme** : une question d'atelier en première ligne (LinkedIn coupe après ~3 lignes), un
  chiffre, une leçon, un lien **vers le chapitre**, 3 à 5 hashtags. 600 à 1 000 caractères.
- **Image** : capture du graphique du chapitre (bloc « Application »), format paysage.
- **Toujours** rappeler que les données sont fictives (une phrase suffit).
- **Chiffres** : relevés le 15/12/2026 sur les pages du guide (données graine 43). Si les données
  changent, revérifier avant de publier.
- **Liens** : base Streamlit + nom du chapitre (à ouvrir une fois avant de publier) :
  `https://qhse-analytics-demo-bra2wcwc3pxeumzkajhe3x.streamlit.app/<Chapitre>` ;
  version sans serveur : https://koss28.github.io/qhse-analytics-demo/ ;
  code : https://github.com/koss28/qhse-analytics-demo

## Calendrier

L'accueil du guide suit ce calendrier : bloc « Chapitre de la semaine » (de mardi à lundi),
calculé par `chapter_of_the_week` dans `dashboard/chapters.py` (`SERIES_START`, `SERIES_ORDER`).
Changer une date ici = changer ces deux constantes. Aperçu avant le début :
`<adresse du guide>/?jour=2027-01-19`.

| Date | Post | Lien (fin de l'adresse) |
| --- | --- | --- |
| 05/01/2027 | Lancement | accueil |
| 12/01 | 1. Moyenne et dispersion | `Moyenne_et_dispersion` |
| 19/01 | 2. Capabilité Cp / Cpk | `Capabilite_Cp_Cpk` |
| 26/01 | 3. Échantillonnage | `Echantillonnage_TCL` |
| 02/02 | 4. Cartes de contrôle | `Cartes_de_controle` |
| 09/02 | 5. Corrélation | `Correlation` |
| 16/02 | 6. Intervalle de confiance | `Loi_de_Student_IC` |
| 23/02 | 7. Tests et p-value | `Tests_et_p_value` |
| 02/03 | 8. Proportions et χ² | `Proportions_Chi2` |
| 09/03 | 9. Loi de Poisson | `Loi_de_Poisson` |
| 16/03 | 10. Régression | `Regression` |
| 23/03 | 11. Erreur de mesure | `MSA_erreur_de_mesure` |
| 30/03 | 12. Coût de la non-qualité | `Cout_de_non_qualite` |
| 06/04 | Final : vérification + synthèse | `Verification` |

---

## Lancement — 05/01/2027

Deux machines ont la même moyenne. Pourquoi l'une fait-elle deux fois plus de rebut ?

C'est la première question de mon « Guide statistique de l'atelier », un guide interactif et
gratuit que je viens de terminer : 11 chapitres, de l'écart-type à l'erreur de mesure.
Chaque chapitre est construit de la même façon :
🏭 une vraie question d'atelier ;
🎛️ des curseurs sur une simulation, pour voir ce que fait le hasard ;
📐 la formule, en mots simples ;
📊 la réponse sur deux ans de données d'une usine de micromécanique entièrement fictive.

Dans ces données, j'ai caché 13 phénomènes, dont un leurre. Le guide en retrouve 11 sur 11
cherchés, et écarte le leurre.

À partir de la semaine prochaine, un chapitre chaque mardi : une question, un chiffre, une leçon.

👉 Le guide : [lien Streamlit]
👉 Sans serveur (Python dans le navigateur) : [lien GitHub Pages]
💻 Code et 581 tests : [lien GitHub]

Contrôleur qualité, ancien responsable sécurité, j'apprends Python en l'appliquant à ce que je
connais : l'atelier. Vos retours m'intéressent.

#qualité #SPC #industrie #statistiques #Python

---

## 1. Moyenne et dispersion — 12/01

Deux machines visent exactement au même endroit. L'une fait deux fois plus de rebut.

Dans l'usine fictive du guide, M04 et M12 ont la même moyenne : toutes deux un peu au-dessus du
milieu de la tolérance. Mais M12 est plus dispersée (σ = 28 % de la demi-tolérance contre 22 %).
Résultat : 1,73 % de rebut contre 0,86 %.

La leçon : recentrer ne sert à rien ici. Le rebut vient des pièces qui « débordent » sur les
côtés, et c'est la dispersion qu'il faut réduire : usure, jeu, vibrations.

Le chapitre 1, avec deux curseurs (moyenne et σ) pour le voir soi-même : [lien]

#qualité #SPC #MSP #industrie

---

## 2. Capabilité Cp / Cpk — 19/01

Une machine non capable : faut-il la régler ou la réviser ?

Cp et Cpk répondent ensemble. Cp dit si la machine est assez précise ; Cpk, si elle est en plus
bien centrée. Sur les 12 machines du guide (Ø1) : 8 sont capables. Trois (M11, M04, M07) sont
assez précises mais mal visées : un réglage suffit. Une seule, M12, resterait sous l'objectif
même parfaitement centrée : là, il faut la rendre plus précise.

Deux machines non capables, deux actions différentes. Le chapitre 2 fait varier σ, le centre et
la tolérance pour voir bouger Cp et Cpk : [lien]

#qualité #capabilité #Cpk #industrie

---

## 3. Échantillonnage — 26/01

Pourquoi 5 pièces par équipe suffisent-elles à suivre une machine qui en fait des milliers ?

Parce que la moyenne de 5 pièces bouge √5 fois moins qu'une pièce seule : une grosse et une
petite se compensent. Sur 11 machines sur 12 du guide, la formule σ/√5 prévoit exactement la
dispersion des moyennes observées (rapport de 0,94 à 1,03).

La 12e, M07, sort du lot : ses moyennes bougent 1,5 fois plus que prévu. Ce n'est plus le hasard
du tirage, c'est la machine qui dérive. Le chapitre 4 dira quand.

Le chapitre 3, avec un curseur pour la taille de l'échantillon : [lien]

#qualité #statistiques #échantillonnage #industrie

---

## 4. Cartes de contrôle — 02/02

Quand faut-il arrêter la machine, et quand faut-il la laisser tranquille ?

Sur M07, machine fictive du guide, la carte X̄ a donné l'alerte 8 à 13 jours avant chacune des
3 casses de broche. La carte R, elle, est restée presque calme : ce n'est pas la dispersion qui
change, c'est la moyenne qui dérive. L'usure de l'outil.

Changer l'outil à la première alerte aurait évité 3 arrêts, 24 h de réparation. Le prix : 5
autres alertes en 2 ans, à vérifier sans casse à la suite. Une carte de contrôle ne dit pas
« panne », elle dit « allez voir ».

Le chapitre 4 : [lien]

#SPC #MSP #cartesdecontrôle #maintenance

---

## 5. Corrélation — 09/02

Plus une machine tombe en panne, plus elle fait de rebut ? Sur les 12 machines du guide : r = 0,93.
Un lien presque parfait.

Retirez une seule machine, M12, et r tombe à 0,37. Tout le lien tenait à elle : la plus ancienne
de l'atelier, à la fois la plus fragile et la moins précise. L'explication la plus simple n'est
pas « les pannes causent le rebut », mais un facteur commun aux deux : l'âge de la machine.
L'action qui en découle : un plan pour M12, pas une règle générale.

Corrélation n'est pas cause, et un nuage de points se regarde avant de calculer r. Dans le
chapitre 5, un curseur montre aussi comment un facteur caché (la cadence) fabrique un lien entre
rebut et blessures. Données fictives : [lien]

#statistiques #qualité #maintenance #analyse

---

## 6. Intervalle de confiance — 16/02

« Notre Cpk est de 1,4. » Sur combien de pièces ?

Sur les 12 machines du guide, avec la fourchette de confiance à 95 % autour de chaque Cpk :
2 machines sont capables de façon prouvée, aucune n'est prouvée non capable, et 10 restent
indécises. Le chiffre seul ne disait pas ça.

Même question pour un taux de rebut : 1,71 % sur 35 202 pièces de M12, c'est une fourchette de
1,58 à 1,85 %. Sur une semaine de production, la fourchette serait bien plus large.

Un chiffre sans fourchette est une affirmation, pas une mesure. Le chapitre 6 : [lien]

#qualité #statistiques #Cpk #industrie

---

## 7. Tests et p-value — 23/02

Les accidents sont-ils plus fréquents en fin d'équipe, ou est-ce le hasard ?

Dans l'usine fictive du guide, 38 % des événements arrivent dans les 2 dernières heures de
l'équipe, au lieu de 25 % attendus (p = 0,0005). Autour d'une panne, 2,8 fois plus de blessures
qu'autour d'un préventif (p = 0,008). Sans consignation (LOTO), 2,4 fois plus d'événements
(p = 0,010).

Mais attention : les interventions sans consignation sont plus souvent des pannes. Entre pannes
seulement, l'écart reste (× 1,9) mais la preuve faiblit (p = 0,08). Un test répond à une
question précise, pas à toutes celles qu'on lui prête. Et sur 20 tests faits sur du pur hasard,
on a près de 2 chances sur 3 d'obtenir au moins un « résultat » : le chapitre le montre aussi.

Le chapitre 7 : [lien]

#HSE #sécurité #statistiques #pvalue

---

## 8. Proportions et χ² — 02/03

Le nouveau fournisseur de barres donne-t-il plus de bavures ?

Dans l'usine fictive du guide : oui, 3,8 fois plus à l'ébavurage après le changement. La carte p
(la carte de contrôle des pourcentages) le montre, et la comparaison de deux proportions le
confirme.

Même outil, autre question : sur les deux postes sans autocontrôle des cotes, 8,2 % des défauts
sont trouvés tard (contrôle final ou client) contre 3,2 % ailleurs. Un défaut trouvé chez le
client coûte jusqu'à 10 fois la pièce.

Et pour comparer deux pourcentages, il faut beaucoup de pièces : un écart deux fois plus petit en
demande quatre fois plus. Le chapitre 8 : [lien]

#qualité #fournisseurs #SPC #industrie

---

## 9. Loi de Poisson — 09/03

Trois accidents ce mois-ci : alerte ou malchance ?

Avec 1,2 accident par mois en moyenne (usine fictive du guide), un mois à 3 accidents ou plus
arrive par pur hasard environ un mois sur huit : c'est arrivé 2 mois sur 24. Le seuil où le
hasard ne suffit plus : 6 accidents dans le mois. Jamais atteint en 2 ans.

Même prudence pour le taux de fréquence : TF 86 en 2024, 34 en 2025. Belle baisse ? Avec si peu
d'accidents, la différence n'est pas démontrée.

Pour les événements rares, la loi de Poisson évite deux erreurs : paniquer pour rien, et
célébrer trop tôt. Le chapitre 9 : [lien]

#HSE #sécurité #prévention #statistiques

---

## 10. Régression — 16/03

De combien le rebut augmente-t-il à chaque équipe depuis le changement d'outil ?

Dans l'usine fictive du guide : + 12 % à chaque équipe, au même rythme sur toutes les machines.
L'usure d'outil fait un quart du rebut des machines. De quoi fixer une règle de changement
d'outil, en nombre d'équipes.

Le même outil mesure l'apprentissage d'un nouvel opérateur : − 0,07 point de rebut par semaine.
Mais une droite ne se prolonge pas à l'infini : elle « atteindrait » 0 % de rebut en semaine 33,
ce qui n'arrivera pas.

Une régression décrit ce qu'on a observé, pas au-delà. Le chapitre 10 : [lien]

#qualité #maintenance #régression #industrie

---

## 11. Erreur de mesure (MSA) — 23/03

Peut-on faire confiance à la mesure, et à tous les contrôleurs de la même façon ?

Dans l'usine fictive du guide, un contrôleur mesure en moyenne 3,0 µm trop haut. Sur des
tolérances de ± 5 à ± 12 µm, ce n'est pas un détail : si ses mesures servaient au tri, 1,8 % des
pièces seraient refusées, presque toutes bonnes.

Le piège : comparer les contrôleurs entre eux, c'est aussi comparer leurs équipes et leurs
machines. Le guide compare à machine, jour et équipe égaux pour isoler le biais de la personne.

Avant de régler une machine sur une mesure, on vérifie la mesure. Le chapitre 11 : [lien]

#métrologie #MSA #qualité #contrôle

---

## 12. Coût de la non-qualité — 30/03

Combien coûtent le rebut et les arrêts, et où agir en premier ?

Dans l'usine fictive du guide : ≈ 279 k€ par an, dont 58 % d'arrêts machine et 42 % de rebut.
Une seule machine ancienne, M12, en pèse 29 k€. Les défauts trouvés trop tard ajoutent 13 k€ par
an : à l'étape client, une pièce coûte 10 fois son prix.

Le chiffre en euros change la conversation avec la direction : on ne parle plus de « taux », on
compare une rénovation de machine à ce qu'elle coûte chaque année.

Le chapitre 12 : [lien]

#qualité #coûts #nonqualité #industrie

---

## Final — 06/04 : le guide a-t-il trouvé ce qui était caché ?

Pendant 12 semaines, un chapitre par mardi. Dernière question : le guide a-t-il vraiment trouvé
ce que j'avais caché dans les données ?

La page « Vérification » refait chaque test et le compare à la clé des réponses :
✅ 11 phénomènes trouvés sur 11 cherchés ;
✅ le leurre écarté : le jour de la semaine n'a aucun effet sur les accidents (p = 0,42), et le
guide ne prétend pas le contraire ;
⬜ 1 phénomène jamais étudié (la fin de mois) : il reste invisible. Ce qu'on ne cherche pas, on
ne le trouve pas.

Et une synthèse d'une page pour la direction : 5 constats chiffrés, 5 actions.

Bonus, mon métier : un « Tableau du contrôleur qualité production ». Chaque matin, 5 machines
sur 14 : lesquelles d'abord ? Pesés par les données, les facteurs de risque envoient le
contrôleur là où se fait 43 % du rebut du jour, contre 36 % au hasard. Et une première pièce
après réparation est NOK 4 fois plus souvent qu'une première pièce ordinaire.

Prochaine étape : une application QHSE où opérateurs, régleurs, maintenance et contrôle saisissent
leurs données en moins d'une minute, et où ces mêmes calculs tournent sur des données réelles.

👉 Vérification : [lien] · Tableau du contrôleur : [lien] · Synthèse (PDF) : [lien GitHub vers reports/synthese_direction.pdf]

#qualité #SPC #HSE #Python #industrie
