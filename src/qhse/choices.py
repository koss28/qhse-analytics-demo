"""Choix d'analyse du guide : les postes, dates et fenêtres retenus par les chapitres.

Pourquoi un module à part : ces valeurs servaient à la fois dans les pages des chapitres, dans la
vérification par la clé (qhse.verification, page 13) et dans la synthèse pour la direction
(qhse.synthesis, page 14). Recopiées à trois endroits, elles pouvaient diverger sans bruit (un
chapitre change sa fenêtre, la vérification garde l'ancienne). Ici, une seule source.

Attention, ce ne sont PAS les paramètres du générateur (bloc `scenarios` de config/plant.yaml) :
ce sont des faits connus de l'atelier (achats, RH, équipement), les conclusions et les réglages
d'analyse d'un chapitre, écrits APRÈS avoir regardé les données. Le guide ne lit jamais la clé
des réponses pour décider ce qu'il cherche.

Chaque valeur cite le chapitre qui l'a choisie.
"""

import pandas as pd

# --- A. Seuil commun des tests (chapitres 7 à 11, vérification) --------------------------------
ALPHA = 0.05                       # risque de fausse alerte accepté pour un test : 5 %

# --- B. Chapitre 4 : carte X̄ de la machine qui casse ses broches ------------------------------
DRIFT_MACHINE = "M07"              # la machine dont la carte X̄ annonce les casses
DRIFT_REFERENCE = 100              # les 100 premières équipes servent à calculer les limites
DRIFT_WINDOW_DAYS = 21             # « alerte utile » = dans les 21 jours avant la casse

# --- C. Chapitres 2, 5, 6, 9 : la machine ancienne --------------------------------------------
OLD_MACHINE = "M12"

# --- D. Chapitre 7 : santé-sécurité -----------------------------------------------------------
SHIFT_LENGTH, LAST_HOURS = 8, 2    # équipes de 8 h ; « fin d'équipe » = 2 dernières heures
ATTENTION_KINDS = ["soins", "accident_sans_arret", "presqu_accident"]  # liés à l'inattention
AFTER_REPAIR_H = 24                # redémarrage et réglages après une réparation

# --- E. Chapitre 8 : proportions de rebut -----------------------------------------------------
SUPPLIER_CHANGE = pd.Timestamp("2025-02-03")   # 1re livraison du nouveau fournisseur de barres
SUPPLIER_WINDOW = pd.Timedelta(weeks=8)        # « deux mois » avant / après, pour le χ²
UNMEASURED = ["M09", "M10"]                    # fraiseuses sans mesure de Ø1 / Ø2 au poste

# --- F. Chapitres 8 et 10 : nouvel opérateur, usure d'outil -----------------------------------
NEW_OPERATOR, NEW_OPERATOR_POST = "E041", "M07"
WEAR_EXCLUDED = ["M07", "M12"]     # rebut dominé par une autre cause (chapitres 4 et 5)

# --- G. Chapitre 11 : mesure -------------------------------------------------------------------
INSPECTION_POST = "C01"            # contrôle en cours : prélèvements sur les machines
BIASED_CONTROLLER = "E031"         # le contrôleur dont les mesures sont trop hautes
