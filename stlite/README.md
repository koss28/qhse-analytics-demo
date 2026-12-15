# Le guide sans serveur (stlite)

Le même « Guide statistique de l'atelier », mais Python tourne **dans le navigateur**
([stlite](https://github.com/whitphx/stlite) = Streamlit + Pyodide). Aucun serveur de calcul :
le site est un dossier de fichiers statiques, publiable sur GitHub Pages.

Le code des chapitres n'est pas copié à la main : `build.py` suit les imports depuis
`dashboard/app.py` et `dashboard/pages/*.py`, puis recopie les fichiers trouvés, les données
(`data/app/*.parquet`), `config/plant.yaml`, les styles et le PDF de synthèse. Une seule source
pour les deux versions.

## Construire et tester en local

```powershell
.venv\Scripts\Activate.ps1
python stlite/build.py                                   # -> stlite/build/ (non versionné)
python -m http.server 8000 --directory stlite/build      # puis http://localhost:8000
```

## Publication automatique

À chaque push dans `main` qui touche le guide (`dashboard/`, `src/qhse/`, `data/app/`,
`config/plant.yaml`, le PDF de synthèse ou `stlite/`), GitHub Actions
(`.github/workflows/stlite-pages.yml`) lance `python stlite/build.py` et publie le dossier sur
GitHub Pages : https://koss28.github.io/qhse-analytics-demo/. Republier à la main : onglet
*Actions* → *Run workflow*. Réglage à faire une seule fois : *Settings → Pages → Source =
GitHub Actions*.

## Fichiers

| Fichier | Rôle |
|---|---|
| `build.py` | construit `build/` : fichiers suivis par les imports, données, `files.json` (fichiers + paquets), `index.html`, `.nojekyll` |
| `entry.py` | point d'entrée dans le navigateur : ajoute `src/` au chemin, menu des 15 pages (`st.navigation`), versions des paquets dans la console (F12) |
| `index.html` | écran de chargement + démarrage de stlite (version figée 1.14.0) |

## Ce qu'il faut savoir

- **Premier chargement : ~56 Mo, 20 à 30 s** (Python et pandas, scipy, pyarrow téléchargés une
  fois). Ensuite, 1 à 11 s par chapitre à la première ouverture.
- **Versions** : Streamlit, pandas, numpy, scipy, pyarrow sont ceux livrés avec stlite / Pyodide
  (par exemple pandas 3.0.2 au lieu de 3.1.1). Vérification du 12/12/2026 : texte des 15 pages
  identique à la version serveur.
- **Nouveau paquet dans une page** : l'ajouter à `REQUIREMENTS` dans `build.py`, sinon la
  construction s'arrête avec un message (et `tests/test_stlite.py` échoue).
- Le cache `@st.cache_data` ne vit que dans l'onglet ouvert : chaque visiteur refait les calculs.

Historique du pilote (mesures, problèmes rencontrés) : `docs/stlite_pilot_results.md`.
