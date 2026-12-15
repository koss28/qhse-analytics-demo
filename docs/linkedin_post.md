# Post LinkedIn (S47) — brouillon

Public visé : professionnels qualité / production / HSE en France, recruteurs industrie.
À publier après la release v1.0 (les deux liens doivent fonctionner). Image conseillée :
`docs/img/02_carte_controle.png` ou le GIF du parcours d'un chapitre.
Longueur : ~1 300 caractères (LinkedIn coupe après ~3 lignes : la question doit être en tête).

---

Deux machines ont la même moyenne. Pourquoi l'une fait-elle plus de rebut ?

C'est la première question de mon « Guide statistique de l'atelier », un guide interactif et
gratuit que je viens de terminer. 11 chapitres, de l'écart-type à l'erreur de mesure, chacun
construit de la même façon :
🏭 une vraie question d'atelier ;
🎛️ des curseurs sur une simulation, pour voir ce que fait le hasard ;
📐 la formule, en mots simples ;
📊 la réponse sur deux ans de données d'une usine de micromécanique (entièrement fictive).

Dans ces données, j'avais caché 12 phénomènes, dont un leurre. Trois exemples de ce que le
guide retrouve :

1️⃣ La carte de contrôle voit dériver le diamètre d'une machine plusieurs jours avant chaque
casse de broche : de quoi intervenir avant l'arrêt.
2️⃣ Un contrôleur mesure systématiquement 3 µm trop haut : la comparaison à conditions égales le
sépare de l'effet de son équipe.
3️⃣ Le leurre : le jour de la semaine n'a aucun effet sur les accidents, et le guide ne
prétend pas le contraire. Ne pas trouver ce qui n'existe pas fait aussi partie du métier.

Au total, la non-qualité de cette usine imaginaire coûte ≈ 279 k€ par an, dont 58 % d'arrêts
machine.

Le guide s'ouvre dans le navigateur, sans installation :
👉 [lien Streamlit]
👉 version sans serveur : [lien GitHub Pages]
Code, générateur de données et 546 tests : [lien GitHub]

Contrôleur qualité, ancien responsable sécurité, j'apprends Python et je l'applique à ce que
je connais : l'atelier. Vos retours m'intéressent, surtout sur les chapitres 4 (cartes de
contrôle) et 11 (MSA).

#qualité #SPC #MSP #industrie #statistiques #Python #amélioration_continue

---

Liens à coller :
- Streamlit : https://qhse-analytics-demo-bra2wcwc3pxeumzkajhe3x.streamlit.app/
- Sans serveur : https://koss28.github.io/qhse-analytics-demo/
- GitHub : https://github.com/koss28/qhse-analytics-demo
