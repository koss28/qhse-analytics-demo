"""Table des matières du « Guide statistique de l'atelier » : une seule liste pour tout le site.

La page d'accueil (app.py) et les chapitres (en-tête, lien « chapitre suivant ») lisent cette
liste : pour ajouter ou renommer un chapitre, on ne modifie que CHAPTERS.
Un chapitre est « disponible » quand son fichier existe dans dashboard/pages/.
Le calendrier de la série LinkedIn (un chapitre par semaine, docs/linkedin_post.md) est ici
aussi : l'accueil affiche le « chapitre de la semaine ».
"""

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

PAGES_DIR = Path(__file__).resolve().parent / "pages"


@dataclass(frozen=True)
class Chapter:
    """Un chapitre (ou une page de synthèse) du guide.

    number   : numéro affiché (1 … 13) ;
    page     : nom du fichier dans dashboard/pages, sans .py (« 01_Moyenne_et_dispersion ») ;
    title    : titre affiché ;
    question : la question de l'atelier à laquelle le chapitre répond (1 phrase) ;
    notions  : ce qu'on apprend, en quelques mots.
    """

    number: int
    page: str
    title: str
    question: str
    notions: str

    @property
    def path(self) -> Path:
        """Chemin du fichier de la page."""
        return PAGES_DIR / f"{self.page}.py"

    @property
    def available(self) -> bool:
        """True si la page est écrite (le fichier existe)."""
        return self.path.exists()


CHAPTERS: list[Chapter] = [
    Chapter(1, "01_Moyenne_et_dispersion", "Moyenne et dispersion",
            "Deux machines ont la même moyenne : pourquoi l'une fait-elle plus de rebut ?",
            "moyenne, écart-type σ, % hors tolérance"),
    Chapter(2, "02_Capabilite_Cp_Cpk", "Capabilité Cp / Cpk",
            "Ce poste est-il capable de tenir la tolérance, et que faut-il régler en premier ?",
            "Cp, Cpk, centrage, ppm attendus"),
    Chapter(3, "03_Echantillonnage_TCL", "Échantillonnage et théorème central limite",
            "Pourquoi mesurer 5 pièces suffit-il à suivre une machine ?",
            "sous-groupe, moyenne d'échantillon, σ/√n"),
    Chapter(4, "04_Cartes_de_controle", "Cartes de contrôle",
            "Quand faut-il arrêter la machine, et quand faut-il la laisser tranquille ?",
            "carte X̄/R, limites de contrôle, règles de lecture, vitesse de détection"),
    Chapter(5, "05_Correlation", "Corrélation",
            "Le rebut monte-t-il vraiment avant une panne ?",
            "coefficient r, nuage de points, corrélation ≠ cause"),
    Chapter(6, "06_Loi_de_Student_IC", "Intervalle de confiance",
            "Avec si peu de données, quelle confiance accorder à un taux de rebut ou à un Cpk ?",
            "loi de Student, intervalle de confiance, taille d'échantillon"),
    Chapter(7, "07_Tests_et_p_value", "Tests et p-value",
            "Les accidents sont-ils plus fréquents en fin d'équipe, ou est-ce le hasard ?",
            "hypothèse nulle, p-value, test t, Mann-Whitney, piège des tests multiples"),
    Chapter(8, "08_Proportions_Chi2", "Proportions et χ²",
            "Le nouveau fournisseur de barres donne-t-il plus de bavures ?",
            "carte p, comparaison de deux proportions, test du χ²"),
    Chapter(9, "09_Loi_de_Poisson", "Événements rares : loi de Poisson",
            "Trois accidents ce mois-ci : alerte ou malchance ?",
            "loi de Poisson, TF, TG, MTBF, intervalle pour une fréquence"),
    Chapter(10, "10_Regression", "Régression",
            "De combien le rebut augmente-t-il à chaque équipe depuis le changement d'outil ?",
            "droite de régression, pente, R², résidus"),
    Chapter(11, "11_MSA_erreur_de_mesure", "Erreur de mesure (MSA)",
            "Peut-on faire confiance à la mesure, et à tous les contrôleurs de la même façon ?",
            "biais, répétabilité, faux rebuts et fausses acceptations, ANOVA"),
    Chapter(12, "12_Cout_de_non_qualite", "Coût de la non-qualité",
            "Combien coûtent le rebut et les arrêts, et où agir en premier ?",
            "coût par étape de détection, Pareto en euros"),
    Chapter(13, "13_Verification", "Vérification",
            "Le guide a-t-il retrouvé les phénomènes cachés dans les données ?",
            "trouvé / manqué / fausse alerte"),
]


def get_chapter(number: int) -> Chapter:
    """Chapitre par numéro ; KeyError si le numéro n'existe pas."""
    for chapter in CHAPTERS:
        if chapter.number == number:
            return chapter
    raise KeyError(f"chapitre inconnu : {number}")


def next_available(number: int) -> Chapter | None:
    """Premier chapitre DISPONIBLE après `number` (lien « chapitre suivant »), ou None."""
    later = [c for c in CHAPTERS if c.number > number and c.available]
    return later[0] if later else None


# --- Chapitre de la semaine (série LinkedIn, docs/linkedin_post.md) ----------------------
# Un post par mardi : la semaine k (de mardi à lundi) depuis SERIES_START met en avant
# SERIES_ORDER[k]. Tous les chapitres restent ouverts : on souligne, on ne cache rien.
SERIES_START = date(2027, 1, 12)        # mardi du post du chapitre 1
SERIES_ORDER = list(range(1, 14))       # 1 … 12, puis 13 (Vérification) le 06/04/2027


def chapter_of_the_week(day: date, start: date = SERIES_START,
                        order: list[int] = SERIES_ORDER) -> Chapter | None:
    """Chapitre mis en avant la semaine qui contient `day`, ou None hors de la série.

    Règles :
      A. avant `start` ou après la dernière semaine : None (l'accueil n'affiche rien) ;
      B. une semaine va du mardi au lundi, comme les posts (publiés le mardi) :
         semaine = nombre de jours depuis `start`, divisé par 7 (division entière) ;
      C. le numéro de chapitre de cette semaine est order[semaine].
    Entrée : un jour (datetime.date). Sortie : Chapter ou None.
    Exemple : chapter_of_the_week(date(2027, 1, 12)).number -> 1 (mardi, premier post)
              chapter_of_the_week(date(2027, 1, 18)).number -> 1 (lundi, même semaine)
              chapter_of_the_week(date(2027, 1, 19)).number -> 2
    """
    if day < start:                                   # A. la série n'a pas commencé
        return None
    week = (day - start).days // 7                    # B. semaines entières écoulées
    if week >= len(order):                            # A. la série est finie
        return None
    return get_chapter(order[week])                   # C.


def week_start(day: date, start: date = SERIES_START) -> date:
    """Mardi qui ouvre la semaine de la série contenant `day` (même découpage que ci-dessus).

    Exemple : week_start(date(2027, 1, 18)) -> date(2027, 1, 12)
    """
    return start + timedelta(days=7 * ((day - start).days // 7))
