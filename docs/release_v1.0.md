# Release v1.0 — texte et marche à suivre

Préparé en S46 (15/12/2026). Les gestes sur GitHub (tag poussé, release, topics, Pages,
épinglage) sont faits **après accord**, dans l'ordre ci-dessous.

## Marche à suivre

1. **Pages** (une fois) : github.com/koss28/qhse-analytics-demo → *Settings → Pages →
   Build and deployment → Source = GitHub Actions*.
2. **Push** de `main` : le workflow `stlite-pages.yml` construit et publie le guide sans serveur
   sur https://koss28.github.io/qhse-analytics-demo/ (onglet *Actions*, ~2 min).
   Puis **Reboot app** sur Streamlit Community Cloud (sinon ancienne version).
3. **Vérifier** les deux adresses (accueil + un chapitre, menu des 15 pages).
4. **Tag** : `git tag -a v1.0 -m "v1.0 : Guide statistique de l'atelier"` puis `git push origin v1.0`.
5. **Release** : *Releases → Draft a new release → tag v1.0*, titre et texte ci-dessous.
6. **Topics** (*About → ⚙*) : liste ci-dessous.
7. **Épingler** : profil github.com/koss28 → *Customize your pins* → cocher `qhse-analytics-demo`.
8. Ancien site du pilote (dépôt `koss28/stlite-pilot`) : à archiver ou à garder — décision à
   prendre (il n'est plus mis à jour).

## Topics

`statistics` `spc` `statistical-process-control` `quality-control` `streamlit` `stlite`
`pyodide` `python` `manufacturing` `qhse` `synthetic-data` `education` `french`

## Titre de la release

v1.0 — Guide statistique de l'atelier

## Texte de la release

Un guide interactif de statistique industrielle en 11 chapitres (de l'écart-type à l'erreur de
mesure), appliqué à deux ans de données **fictives** d'une usine de micromécanique,
« MicroMéca Demo » (22 postes, 2 × 8 + journée).

**Deux façons de l'ouvrir**
- Streamlit Community Cloud : https://qhse-analytics-demo-bra2wcwc3pxeumzkajhe3x.streamlit.app/
- Sans serveur (Python dans le navigateur, premier chargement 20 à 30 s) :
  https://koss28.github.io/qhse-analytics-demo/

**Contenu**
- 11 chapitres en 4 blocs : question atelier → curseurs sur une simulation → formule →
  application aux données de l'usine ; + coût de la non-qualité, vérification face à la clé
  des réponses, synthèse pour la direction (PDF, une page) ;
- un générateur reproductible (graine 43) : 6 tables d'événements, 5 référentiels, 12
  phénomènes cachés dont un leurre ; base SQLite et requêtes SQL d'exemple ;
- les calculs dans `src/qhse/` (metrics, spc, kpi, costs…), documentés et couverts par 546
  tests ; ils seront réutilisés par une application QHSE (Django).

**Ce que le guide retrouve** : 10 phénomènes sur 10 cherchés, leurre écarté ; non-qualité
≈ 279 k€ par an ; M12 tombe 1,9 fois plus souvent en panne ; + 12 % de rebut par équipe depuis
le changement d'outil ; un contrôleur mesure 3 µm trop haut.

Toutes les données, personnes et références sont inventées.
