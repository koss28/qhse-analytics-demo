"""Style commun des graphiques Plotly du guide (et, plus tard, du projet 2).

Principes (repris d'une méthode de visualisation validée, palette de référence) :
  - couleurs par RÔLE, jamais au hasard : série principale, comparaison, mise en évidence,
    tolérance, nominal… Un même rôle a la même couleur dans tous les chapitres ;
  - marques fines : lignes 2 px, barres ≤ 24 px aux bouts arrondis, grille discrète ;
  - au plus 3 séries colorées par graphique (au-delà, les couleurs se confondent pour les
    personnes daltoniennes : regrouper en « Autres » ou faire plusieurs petits graphiques) ;
  - jamais deux axes verticaux : deux grandeurs d'échelles différentes = deux graphiques ;
  - nombres à la française (virgule décimale, espace des milliers), textes en français ;
  - le texte n'a jamais la couleur d'une série : identité donnée par la légende ou la marque.
Thème clair uniquement (.streamlit/config.toml fixe base = "light").

Toutes les fonctions renvoient une go.Figure : la page l'affiche avec ui.show_chart.
"""

from collections.abc import Sequence

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# --- A. Palette (palette de référence, mode clair, fond blanc) ---------------------------

# Séries : ordre fixe, jamais recyclé. Les 3 premières restent distinctes pour toutes les
# formes de daltonisme, même toutes ensemble (nuages de points, petits multiples).
SERIES = ["#257de0", "#f47230", "#00b894"]  # bleu, orange, turquoise
PRIMARY = SERIES[0]          # la série dont parle le graphique (simulation ou données)
COMPARISON = SERIES[1]       # une 2e série à comparer (avant/après, poste A/B)
MUTED = "#c2c2c2"            # le reste (autres postes, contexte) : gris neutre

# États (réservés, jamais utilisés comme « série 4 ») : toujours avec un texte
CRITICAL = "#dc3c3d"         # hors tolérance, limite dépassée
WARNING = "#f18a59"          # limite de contrôle, alerte

# Encre et fond
SURFACE = "#ffffff"
TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'

LINE_WIDTH = 2
BAR_MAX_PX = 24
MAX_SERIES = len(SERIES)


def _fr(value: float, decimals: int = 1) -> str:
    """Nombre à la française pour un texte d'infobulle : 2.5 -> '2,5'."""
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


# --- B. Mise en page commune ---------------------------------------------------------------


def style_figure(
    fig: go.Figure,
    x_title: str = "",
    y_title: str = "",
    height: int = 340,
    legend: bool | None = None,
) -> go.Figure:
    """Applique le style du guide à une figure (modifiée sur place et renvoyée).

    Règles :
      - fond blanc, grille horizontale en trait fin gris clair, pas de grille verticale ;
      - polices système, titres d'axes en gris secondaire ;
      - séparateurs français : 1 234,5 ;
      - légende en haut, horizontale, seulement s'il y a au moins 2 séries nommées
        (une seule série : le titre du graphique suffit) ;
      - infobulle (survol) unifiée sur l'axe x pour les courbes.

    Entrée : figure, titres d'axes, hauteur en px, legend (None = automatique).
    Sortie : la même figure.
    Exemple : style_figure(go.Figure(go.Scatter(y=[1, 2])), "jour", "mm")
    """
    if legend is None:
        named = [t for t in fig.data if t.name and t.showlegend is not False]
        legend = len(named) >= 2
    fig.update_layout(
        template="none",
        height=height,
        separators=", ",  # décimale ',' et milliers ' '
        font=dict(family=FONT, size=13, color=TEXT),
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        margin=dict(l=10, r=10, t=30 if legend else 10, b=10),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font_color=TEXT_SECONDARY),
        hoverlabel=dict(bgcolor=SURFACE, bordercolor=AXIS, font=dict(family=FONT, color=TEXT)),
        bargap=0.35,
    )
    fig.update_xaxes(title=dict(text=x_title, font_color=TEXT_SECONDARY), showgrid=False,
                     showline=True, linecolor=AXIS, ticks="", tickfont_color=TEXT_SECONDARY,
                     automargin=True, zeroline=False)
    fig.update_yaxes(title=dict(text=y_title, font_color=TEXT_SECONDARY), showgrid=True,
                     gridcolor=GRID, gridwidth=1, showline=False, ticks="",
                     tickfont_color=TEXT_SECONDARY, automargin=True, zeroline=False)
    return fig


def add_limits(
    fig: go.Figure,
    low: float | None,
    high: float | None,
    kind: str = "tolerance",
    axis: str = "x",
) -> go.Figure:
    """Trace des limites (tolérance ou contrôle) en pointillés, chacune avec son nom.

    Règles :
      - kind = "tolerance" : rouge « critique », libellés « Tol. inf » / « Tol. sup » ;
        kind = "control"   : orange « alerte », libellés « LIC » / « LSC »
        (limite inférieure / supérieure de contrôle) ;
      - axis = "x" : lignes verticales (histogramme) ; "y" : horizontales (courbe dans le temps) ;
      - une limite à None n'est pas tracée (tolérance unilatérale).
    Les pointillés distinguent ces repères de la grille (traits pleins) et des données.

    Exemple : add_limits(fig, -10, 10) sur un histogramme d'écarts en µm.
    """
    styles = {
        "tolerance": (CRITICAL, ("Tol. inf", "Tol. sup")),
        "control": (WARNING, ("LIC", "LSC")),
    }
    if kind not in styles:
        raise ValueError(f"kind inconnu : {kind!r} (tolerance ou control)")
    color, labels = styles[kind]
    add_line = fig.add_vline if axis == "x" else fig.add_hline
    for value, label in zip((low, high), labels):
        if value is None:
            continue
        position = "top" if axis == "x" else "right"
        add_line(value, line=dict(color=color, width=1.5, dash="dash"),
                 annotation=dict(text=label, font=dict(color=TEXT_SECONDARY, size=12)),
                 annotation_position=position)
    return fig


def add_center(fig: go.Figure, value: float, label: str = "Nominal", axis: str = "x") -> go.Figure:
    """Ligne de référence centrale (nominal ou moyenne), grise, trait plein fin, nommée."""
    add_line = fig.add_vline if axis == "x" else fig.add_hline
    position = "top" if axis == "x" else "right"
    add_line(value, line=dict(color=TEXT_SECONDARY, width=1),
             annotation=dict(text=label, font=dict(color=TEXT_SECONDARY, size=12)),
             annotation_position=position)
    return fig


# --- C. Graphiques de base ------------------------------------------------------------------


def histogram(
    values: Sequence[float] | np.ndarray,
    x_title: str,
    bins: int = 40,
    color: str = PRIMARY,
    name: str = "pièces",
    height: int = 320,
) -> go.Figure:
    """Histogramme d'une série de valeurs (ex. écarts au nominal).

    Entrée : valeurs, titre de l'axe x, nombre de classes, couleur (rôle), nom de la série.
    Sortie : figure stylée ; l'axe y compte les pièces.
    Exemple : histogram(rng.normal(0, 3, 500), "écart au nominal (µm)")
    """
    fig = go.Figure(go.Histogram(
        x=np.asarray(values), nbinsx=bins, name=name,
        marker=dict(color=color, line=dict(color=SURFACE, width=1)),
        hovertemplate="%{x}<br>%{y} " + name + "<extra></extra>",
    ))
    return style_figure(fig, x_title, name, height)


def histogram_panels(
    groups: dict[str, Sequence[float] | np.ndarray],
    x_title: str,
    x_range: tuple[float, float],
    bin_size: float,
    height_per_panel: int = 170,
) -> go.Figure:
    """Histogrammes empilés (un panneau par groupe) sur le MÊME axe x et les MÊMES classes.

    Pourquoi : pour comparer deux machines, superposer deux histogrammes les cache l'un
    derrière l'autre ; deux panneaux alignés montrent tout de suite laquelle est plus large.

    Règles :
      - au plus MAX_SERIES groupes, couleurs dans l'ordre fixe SERIES ;
      - classes identiques (début x_range[0], largeur bin_size) : hauteurs comparables ;
      - le nom de chaque groupe est écrit au-dessus de son panneau (pas de légende) ;
      - les lignes ajoutées ensuite (add_limits, add_center) traversent tous les panneaux.

    Entrée : {nom: valeurs}, titre de l'axe x, étendue de x, largeur de classe, hauteur.
    Exemple : histogram_panels({"Tour A": a, "Tour B": b}, "écart (µm)", (-20, 20), 1)
    """
    if len(groups) > MAX_SERIES:
        raise ValueError(f"{len(groups)} groupes : au plus {MAX_SERIES} par graphique")
    names = list(groups)
    fig = make_subplots(rows=len(names), cols=1, shared_xaxes=True, vertical_spacing=0.12,
                        subplot_titles=names)
    for row, (name, color) in enumerate(zip(names, SERIES), start=1):
        fig.add_trace(go.Histogram(
            x=np.asarray(groups[name]), name=name, showlegend=False,
            xbins=dict(start=x_range[0], end=x_range[1], size=bin_size),
            marker=dict(color=color, line=dict(color=SURFACE, width=1)),
            hovertemplate="%{x}<br>%{y} pièces<extra>" + name + "</extra>",
        ), row=row, col=1)
    fig = style_figure(fig, "", "", height_per_panel * len(names) + 40, legend=False)
    fig.update_xaxes(range=list(x_range))
    fig.update_xaxes(title=dict(text=x_title, font_color=TEXT_SECONDARY), row=len(names), col=1)
    for annotation in fig.layout.annotations:  # titres des panneaux : encre, pas couleur
        annotation.update(font=dict(color=TEXT, size=13), x=0, xanchor="left")
    return fig


def tolerance_vs_process(
    low: float,
    high: float,
    mean: float,
    sigma: float,
    unit: str = "µm",
    height: int = 170,
) -> go.Figure:
    """Deux barres horizontales : l'intervalle de tolérance et l'intervalle μ ± 3σ de la machine.

    Pourquoi : Cp est littéralement le rapport des deux longueurs (tolérance / 6σ), et Cpk la
    marge entre le bout de la barre « machine » et la limite la plus proche. On le voit d'un coup
    d'œil, sans formule.

    Règles : tolérance en gris (le cadre), machine en couleur principale ; un point marque la
    moyenne ; si la machine dépasse la tolérance, les limites (rouges) le montrent.

    Exemple : tolerance_vs_process(-10, 10, 3, 2.5)
    """
    rows = [("Tolérance", low, high, MUTED), ("Machine : μ ± 3σ", mean - 3 * sigma,
                                              mean + 3 * sigma, PRIMARY)]
    fig = go.Figure()
    for name, start, end, color in rows:
        fig.add_trace(go.Bar(
            y=[name], x=[end - start], base=[start], orientation="h", width=0.45,
            marker=dict(color=color, cornerradius=4), showlegend=False,
            hovertemplate=f"{name} : {_fr(start)} à {_fr(end)} {unit}<extra></extra>",
        ))
    fig.add_trace(go.Scatter(
        y=["Machine : μ ± 3σ"], x=[mean], mode="markers", showlegend=False,
        marker=dict(size=10, color=SURFACE, line=dict(color=TEXT, width=2)),
        hovertemplate=f"moyenne μ : %{{x:.1f}} {unit}<extra></extra>",
    ))
    fig = style_figure(fig, unit, "", height, legend=False)
    fig.update_yaxes(showgrid=False, categoryorder="array",
                     categoryarray=["Machine : μ ± 3σ", "Tolérance"])
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    add_limits(fig, low, high)
    return fig


def dumbbell(
    labels: Sequence[str],
    start: Sequence[float],
    end: Sequence[float],
    start_name: str,
    end_name: str,
    x_title: str = "",
    height: int | None = None,
) -> go.Figure:
    """« Haltères » : pour chaque ligne, deux points reliés (ex. Cpk -> Cp d'une machine).

    Pourquoi : la longueur du trait montre l'écart entre deux indicateurs de la même chose,
    ici ce qu'on gagnerait en recentrant (de Cpk à Cp). Une ligne par catégorie, dans l'ordre
    donné (le premier en haut).

    Règles : point de départ en COMPARISON, point d'arrivée en PRIMARY, trait gris ;
    légende (2 séries) ; 28 px par ligne.

    Exemple : dumbbell(machines, cpk, cp, "Cpk (actuel)", "Cp (si centré)", "indice")
    """
    labels = list(labels)
    fig = go.Figure()
    for label, a, b in zip(labels, start, end):
        fig.add_trace(go.Scatter(x=[a, b], y=[label, label], mode="lines", showlegend=False,
                                 line=dict(color=MUTED, width=LINE_WIDTH), hoverinfo="skip"))
    for values, name, color in ((start, start_name, COMPARISON), (end, end_name, PRIMARY)):
        fig.add_trace(go.Scatter(
            x=list(values), y=labels, mode="markers", name=name,
            marker=dict(size=10, color=color, line=dict(color=SURFACE, width=2)),
            hovertemplate="%{y} : %{x:.2f}<extra>" + name + "</extra>",
        ))
    fig = style_figure(fig, x_title, "", height or max(180, 28 * len(labels) + 60), legend=True)
    fig.update_yaxes(showgrid=False, categoryorder="array", categoryarray=labels[::-1])
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    return fig


def line_chart(
    x: Sequence,
    series: dict[str, Sequence[float]],
    x_title: str = "",
    y_title: str = "",
    height: int = 340,
    markers: bool = False,
) -> go.Figure:
    """Courbes dans le temps : une courbe par entrée de `series`, au plus MAX_SERIES.

    Règles : couleurs dans l'ordre fixe SERIES (la 1re série = PRIMARY) ; lignes 2 px ;
    survol commun sur x ; plus de 3 séries -> ValueError (faire plusieurs graphiques).

    Entrée : x commun, {nom: valeurs}, titres, hauteur, markers (points ≥ 8 px).
    Exemple : line_chart(mois, {"Taux de rebut (%)": taux}, y_title="%")
    """
    if len(series) > MAX_SERIES:
        raise ValueError(f"{len(series)} séries : au plus {MAX_SERIES} par graphique")
    fig = go.Figure()
    for (name, y), color in zip(series.items(), SERIES):
        fig.add_trace(go.Scatter(
            x=list(x), y=list(y), name=name, mode="lines+markers" if markers else "lines",
            line=dict(color=color, width=LINE_WIDTH, shape="linear"),
            marker=dict(size=8, color=color, line=dict(color=SURFACE, width=2)),
            hovertemplate="%{y}<extra>" + name + "</extra>",
        ))
    fig = style_figure(fig, x_title, y_title, height)
    fig.update_layout(hovermode="x unified")
    return fig


def bar_ranking(
    labels: Sequence[str],
    values: Sequence[float],
    x_title: str = "",
    highlight: Sequence[str] = (),
    value_format: str = ",.2f",
    height: int | None = None,
) -> go.Figure:
    """Barres horizontales triées (classement de postes, Pareto…), une valeur au bout.

    Règles :
      - tri décroissant de haut en bas ;
      - barres grises (MUTED), sauf celles de `highlight` en couleur principale : la couleur
        désigne ce dont parle la phrase, pas le rang ;
      - barres ≤ 24 px, bout arrondi, valeur au bout de chaque barre (classement court) ;
      - hauteur automatique : 28 px par barre.

    Exemple : bar_ranking(postes, taux, "% rebut", highlight=["M12"])
    """
    order = np.argsort(np.asarray(values, dtype=float))  # croissant : le plus grand en haut
    labels = [labels[i] for i in order]
    values = [float(values[i]) for i in order]
    colors = [PRIMARY if label in set(highlight) else MUTED for label in labels]
    fig = go.Figure(go.Bar(
        x=values, y=labels, orientation="h",
        marker=dict(color=colors, cornerradius=4),
        width=0.6,
        text=[f"{v:{value_format}}".replace(",", " ").replace(".", ",") for v in values],
        textposition="outside", textfont=dict(color=TEXT_SECONDARY, size=12),
        cliponaxis=False,
        hovertemplate="%{y} : %{x}<extra></extra>",
    ))
    fig = style_figure(fig, x_title, "", height or max(160, 28 * len(labels) + 40))
    fig.update_xaxes(showgrid=True, gridcolor=GRID, showline=False)
    fig.update_yaxes(showgrid=False, showline=True, linecolor=AXIS)
    return fig


def control_chart(
    x: Sequence,
    values: Sequence[float],
    center: float,
    lcl: float | Sequence[float] | None,
    ucl: float | Sequence[float] | None,
    y_title: str,
    out: Sequence[bool] | None = None,
    center_label: str = "Centre",
    x_title: str = "sous-groupe",
    height: int = 260,
) -> go.Figure:
    """Carte de contrôle : une valeur par sous-groupe dans l'ordre du temps, centre et limites.

    Règles :
      - points reliés en couleur principale (l'ordre du temps compte : on lit des séries) ;
      - limites de contrôle LIC / LSC en pointillés orange (add_limits, kind="control") ;
        une limite à None n'est pas tracée (une LIC égale à 0, celle d'une carte R pour n ≤ 6,
        est tracée) ;
      - limites données point par point (liste, ex. carte p à effectifs variables) : tracées
        en escalier, même style, libellées au dernier point ;
      - ligne centrale grise, nommée (x̿, R̄…) ;
      - points hors limites (`out`) en rouge « critique », plus gros : c'est le signal.

    Entrée : abscisses, valeurs, centre, limites, titre de l'axe y, masque hors limites,
             libellé du centre, titre de l'axe x, hauteur.
    Exemple : control_chart(range(40), moyennes, 0, -3, 3, "moyenne (µm)", out=hors,
                            center_label="x̿")
    """
    x, values = list(x), [float(v) for v in values]
    fig = go.Figure()
    # A. Limites variables : une ligne en escalier, sous les points
    for limit, label in ((lcl, "LIC"), (ucl, "LSC")):
        if limit is None or np.ndim(limit) == 0:
            continue
        steps = [float(v) for v in limit]
        fig.add_trace(go.Scatter(
            x=x, y=steps, mode="lines", name=label, showlegend=False,
            line=dict(color=WARNING, width=1.5, dash="dash", shape="hvh"),
            hovertemplate=f"{label} : %{{y:.3f}}<extra></extra>",
        ))
        fig.add_annotation(x=x[-1], y=steps[-1], text=label, showarrow=False, xanchor="left",
                           xshift=6, font=dict(color=TEXT_SECONDARY, size=12))
    # B. Les points, reliés dans l'ordre du temps
    fig.add_trace(go.Scatter(
        x=x, y=values, mode="lines+markers", name="sous-groupes", showlegend=False,
        line=dict(color=PRIMARY, width=LINE_WIDTH),
        marker=dict(size=6, color=PRIMARY),
        hovertemplate="%{x} : %{y:.3f}<extra></extra>",
    ))
    if out is not None:
        mask = [bool(o) for o in out]
        fig.add_trace(go.Scatter(
            x=[xi for xi, m in zip(x, mask) if m], y=[v for v, m in zip(values, mask) if m],
            mode="markers", name="hors limites", showlegend=False,
            marker=dict(size=10, color=CRITICAL, line=dict(color=SURFACE, width=2)),
            hovertemplate="%{x} : %{y:.3f} (hors limites)<extra></extra>",
        ))
    fig = style_figure(fig, x_title, y_title, height, legend=False)
    add_center(fig, center, center_label, axis="y")
    fixed = [None if v is None or np.ndim(v) > 0 else v for v in (lcl, ucl)]
    add_limits(fig, *fixed, kind="control", axis="y")
    return fig


def scatter(
    x: Sequence[float],
    y: Sequence[float],
    x_title: str,
    y_title: str,
    highlight: Sequence[bool] | None = None,
    highlight_name: str = "points mis en évidence",
    height: int = 340,
) -> go.Figure:
    """Nuage de points : une paire (x, y) = un point (une équipe, une pièce…).

    Règles : points PRIMARY semi-transparents (on voit où ils s'entassent) ; les points de
    `highlight` (ex. points aberrants) en COMPARISON, plus gros, avec une légende ;
    axes avec grille fine des deux côtés (on lit x ET y).

    Entrée : x, y, titres, masque de mise en évidence, nom de ces points, hauteur.
    Exemple : scatter(x, y, "cadence", "rebut (%)", highlight=[False] * 48 + [True] * 2)
    """
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    mask = (np.zeros(len(x), dtype=bool) if highlight is None
            else np.asarray(highlight, dtype=bool))
    fig = go.Figure(go.Scatter(
        x=x[~mask], y=y[~mask], mode="markers", name="points",
        marker=dict(size=7, color=PRIMARY, opacity=0.6, line=dict(color=SURFACE, width=1)),
        hovertemplate="x %{x:.2f}<br>y %{y:.2f}<extra></extra>",
    ))
    if mask.any():
        fig.add_trace(go.Scatter(
            x=x[mask], y=y[mask], mode="markers", name=highlight_name,
            marker=dict(size=10, color=COMPARISON, line=dict(color=SURFACE, width=1.5)),
            hovertemplate="x %{x:.2f}<br>y %{y:.2f}<extra>" + highlight_name + "</extra>",
        ))
    fig = style_figure(fig, x_title, y_title, height, legend=bool(mask.any()))
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    return fig


def add_trend(
    fig: go.Figure,
    x: Sequence[float],
    y: Sequence[float],
    name: str,
    color: str = COMPARISON,
    dash: bool = False,
) -> go.Figure:
    """Ajoute une ligne de tendance (droite ajustée, vrai lien…) sur un nuage de points.

    Règles : trait 2 px ; dash=True pour une référence (le « vrai » lien d'une simulation),
    trait plein pour ce qu'on calcule ; x trié pour que la ligne ne fasse pas d'allers-retours ;
    la légende est affichée (le nom dit ce qu'est la ligne).

    Entrée : figure (en général plots.scatter), x, y de la ligne, nom, couleur, pointillés.
    Exemple : add_trend(fig, [0, 12], [0.6, 1.4], "droite ajustée")
    """
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    order = np.argsort(x)
    fig.add_trace(go.Scatter(
        x=x[order], y=y[order], mode="lines", name=name,
        line=dict(color=color, width=LINE_WIDTH, dash="dash" if dash else "solid"),
        hovertemplate="x %{x:.1f}<br>y %{y:.2f}<extra>" + name + "</extra>",
    ))
    fig.update_layout(showlegend=True, margin=dict(t=30))
    return fig


def column_chart(
    labels: Sequence[str],
    values: Sequence[float],
    y_title: str = "",
    highlight: Sequence[str] = (),
    value_format: str = ",.2f",
    height: int = 280,
    show_values: bool = True,
) -> go.Figure:
    """Colonnes verticales dans l'ORDRE donné (jours de la semaine, mois…), valeur au-dessus.

    Différence avec bar_ranking : ici l'ordre a un sens (le temps), on ne trie pas.
    Règles : colonnes grises (MUTED), celles de `highlight` en couleur principale ;
    ≤ 24 px de large conseillé (bargap du style), bout arrondi.

    show_values=False : pas de valeur au-dessus (beaucoup de colonnes : l'infobulle suffit).
    Exemple : column_chart(["lundi", …, "vendredi"], taux, "blessures par jour")
    """
    labels = list(labels)
    colors = [PRIMARY if label in set(highlight) else MUTED for label in labels]
    fig = go.Figure(go.Bar(
        x=labels, y=[float(v) for v in values], marker=dict(color=colors, cornerradius=4),
        text=([f"{v:{value_format}}".replace(",", " ").replace(".", ",") for v in values]
              if show_values else None),
        textposition="outside", textfont=dict(color=TEXT_SECONDARY, size=12), cliponaxis=False,
        hovertemplate="%{x} : %{y}<extra></extra>",
    ))
    return style_figure(fig, "", y_title, height)


def interval_chart(
    centers: Sequence[float],
    lows: Sequence[float],
    highs: Sequence[float],
    hit: Sequence[bool],
    reference: float,
    reference_label: str = "vraie valeur",
    y_title: str = "",
    x_title: str = "échantillon",
    height: int = 320,
) -> go.Figure:
    """Intervalles verticaux côte à côte (un par échantillon) et la vraie valeur en ligne.

    Règles : intervalle qui contient la vraie valeur en PRIMARY ; celui qui la manque en
    CRITICAL (c'est l'événement à voir) ; point = centre (moyenne de l'échantillon) ;
    ligne horizontale grise nommée = vraie valeur ; légende des deux cas.

    Entrée : centres, bornes basses et hautes, masque « contient », vraie valeur, libellés.
    Exemple : interval_chart(ci["mean"], ci["low"], ci["high"], hit, 0.0, "vraie moyenne μ")
    """
    centers, lows, highs = (np.asarray(v, dtype=float) for v in (centers, lows, highs))
    hit = np.asarray(hit, dtype=bool)
    x = np.arange(1, len(centers) + 1)
    fig = go.Figure()
    for mask, name, color in ((hit, "contient la vraie valeur", PRIMARY),
                              (~hit, "la manque", CRITICAL)):
        if not mask.any():
            continue
        # segments verticaux en une seule trace : (x, bas), (x, haut), coupure
        seg_x = np.repeat(x[mask], 3).astype(float)
        seg_y = np.column_stack([lows[mask], highs[mask], np.full(mask.sum(), np.nan)]).ravel()
        seg_x[2::3] = np.nan
        fig.add_trace(go.Scatter(x=seg_x, y=seg_y, mode="lines", name=name, legendgroup=name,
                                 line=dict(color=color, width=LINE_WIDTH), hoverinfo="skip"))
        fig.add_trace(go.Scatter(
            x=x[mask], y=centers[mask], mode="markers", name=name, legendgroup=name,
            showlegend=False, marker=dict(size=6, color=color),
            hovertemplate="échantillon %{x}<br>moyenne %{y:.2f}<extra></extra>"))
    fig = style_figure(fig, x_title, y_title, height, legend=True)
    add_center(fig, reference, reference_label, axis="y")
    return fig


def ci_ranking(
    labels: Sequence[str],
    centers: Sequence[float],
    lows: Sequence[float],
    highs: Sequence[float],
    x_title: str = "",
    highlight: Sequence[str] | None = None,
    height: int | None = None,
) -> go.Figure:
    """Une ligne par catégorie : la valeur (point) et sa fourchette (trait), dans l'ordre donné.

    Règles : sans `highlight`, tout en PRIMARY ; avec, les catégories citées en PRIMARY et les
    autres en MUTED (la couleur désigne ce dont parle la phrase) ; le premier en haut ;
    28 px par ligne ; infobulle « valeur (bas à haut) ».

    Exemple : ci_ranking(postes, taux, bas, haut, "rebut (%)", highlight=["M12"])
    """
    labels = list(labels)
    centers, lows, highs = (np.asarray(v, dtype=float) for v in (centers, lows, highs))
    marked = set(labels) if highlight is None else set(highlight)
    fig = go.Figure()
    for label, c, lo, hi in zip(labels, centers, lows, highs):
        color = PRIMARY if label in marked else MUTED
        fig.add_trace(go.Scatter(
            x=[lo, hi], y=[label, label], mode="lines", showlegend=False,
            line=dict(color=color, width=4), hoverinfo="skip"))
        fig.add_trace(go.Scatter(
            x=[c], y=[label], mode="markers", showlegend=False,
            marker=dict(size=10, color=color, line=dict(color=SURFACE, width=2)),
            hovertemplate=f"{label} : {_fr(c, 2)} ({_fr(lo, 2)} à {_fr(hi, 2)})<extra></extra>"))
    fig = style_figure(fig, x_title, "", height or max(180, 28 * len(labels) + 60), legend=False)
    fig.update_yaxes(showgrid=False, categoryorder="array", categoryarray=labels[::-1])
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    return fig
