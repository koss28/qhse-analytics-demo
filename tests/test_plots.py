"""Tests du style commun des graphiques (qhse.plots)."""

import numpy as np
import plotly.graph_objects as go
import pytest

from qhse import plots


def test_style_figure_french_numbers_and_white_surface():
    fig = plots.style_figure(go.Figure(go.Scatter(y=[1, 2])), "jour", "mm")
    assert fig.layout.separators == ", "
    assert fig.layout.plot_bgcolor == plots.SURFACE
    assert fig.layout.xaxis.title.text == "jour"
    assert fig.layout.yaxis.gridcolor == plots.GRID
    assert fig.layout.xaxis.showgrid is False


def test_legend_only_for_two_series_or_more():
    one = plots.style_figure(go.Figure(go.Scatter(y=[1], name="a")))
    two = plots.style_figure(go.Figure([go.Scatter(y=[1], name="a"), go.Scatter(y=[2], name="b")]))
    assert one.layout.showlegend is False
    assert two.layout.showlegend is True


def test_add_limits_tolerance_and_control():
    fig = plots.add_limits(go.Figure(), -10, 10)
    assert len(fig.layout.shapes) == 2
    assert {s.line.color for s in fig.layout.shapes} == {plots.CRITICAL}
    assert [a.text for a in fig.layout.annotations] == ["Tol. inf", "Tol. sup"]
    control = plots.add_limits(go.Figure(), 1.0, 2.0, kind="control", axis="y")
    assert {s.line.color for s in control.layout.shapes} == {plots.WARNING}
    assert all(s.y0 == s.y1 for s in control.layout.shapes)  # horizontales
    assert [a.text for a in control.layout.annotations] == ["LIC", "LSC"]


def test_add_limits_one_sided_and_bad_kind():
    assert len(plots.add_limits(go.Figure(), None, 5).layout.shapes) == 1
    with pytest.raises(ValueError):
        plots.add_limits(go.Figure(), 0, 1, kind="autre")


def test_add_center():
    fig = plots.add_center(go.Figure(), 0)
    assert fig.layout.shapes[0].line.color == plots.TEXT_SECONDARY
    assert fig.layout.annotations[0].text == "Nominal"


def test_histogram():
    fig = plots.histogram(np.arange(10.0), "écart (µm)")
    assert len(fig.data) == 1
    assert fig.data[0].marker.color == plots.PRIMARY
    assert fig.layout.yaxis.title.text == "pièces"


def test_line_chart_fixed_color_order_and_limit():
    fig = plots.line_chart([1, 2], {"a": [1, 2], "b": [2, 3]}, y_title="%")
    assert [t.line.color for t in fig.data] == plots.SERIES[:2]
    assert all(t.line.width == plots.LINE_WIDTH for t in fig.data)
    assert fig.layout.hovermode == "x unified"
    with pytest.raises(ValueError, match="au plus 3"):
        plots.line_chart([1], {k: [1] for k in "abcd"})


def test_bar_ranking():
    fig = plots.bar_ranking(["M01", "M12", "M07"], [0.8, 1734.5, 1.0], "% rebut",
                            highlight=["M12"])
    bar = fig.data[0]
    assert list(bar.y) == ["M01", "M07", "M12"]  # le plus grand en dernier = en haut
    assert list(bar.marker.color) == [plots.MUTED, plots.MUTED, plots.PRIMARY]
    assert bar.text[-1] == "1 734,50"  # nombres à la française
    assert bar.marker.cornerradius == 4
    assert fig.layout.height == max(160, 28 * 3 + 40)


def test_never_two_y_axes():
    figs = [plots.histogram([1, 2], "x"), plots.line_chart([1], {"a": [1]}),
            plots.bar_ranking(["a"], [1])]
    for fig in figs:
        assert "yaxis2" not in fig.layout.to_plotly_json()
        assert all(getattr(t, "yaxis", None) in (None, "y") for t in fig.data)


def test_histogram_panels_same_bins_and_shared_axis():
    rng = np.random.default_rng(1)
    fig = plots.histogram_panels({"A": rng.normal(0, 2, 50), "B": rng.normal(0, 5, 50)},
                                 "écart (µm)", (-20, 20), 1.0)
    assert len(fig.data) == 2
    assert [t.marker.color for t in fig.data] == plots.SERIES[:2]
    assert fig.data[0].xbins.size == fig.data[1].xbins.size == 1.0
    assert [a.text for a in fig.layout.annotations] == ["A", "B"]
    assert fig.layout.showlegend is False
    assert list(fig.layout.xaxis.range) == [-20, 20]
    plots.add_limits(fig, -10, 10)  # les limites traversent les deux panneaux
    assert len(fig.layout.shapes) == 4
    with pytest.raises(ValueError):
        plots.histogram_panels({k: [0] for k in "abcd"}, "x", (0, 1), 1)


def test_tolerance_vs_process():
    fig = plots.tolerance_vs_process(-10, 10, 3, 2.5)
    tol, machine, mean = fig.data
    assert (tol.base[0], tol.base[0] + tol.x[0]) == (-10, 10)
    assert machine.base[0] == pytest.approx(3 - 7.5) and machine.x[0] == pytest.approx(15)
    assert machine.marker.color == plots.PRIMARY and tol.marker.color == plots.MUTED
    assert mean.x[0] == 3
    assert {s.line.color for s in fig.layout.shapes} == {plots.CRITICAL}


def test_dumbbell():
    fig = plots.dumbbell(["M12", "M04"], [1.0, 1.2], [1.2, 1.5], "Cpk", "Cp", "indice")
    connectors = [t for t in fig.data if t.mode == "lines"]
    start, end = [t for t in fig.data if t.mode == "markers"]
    assert len(connectors) == 2 and all(t.line.color == plots.MUTED for t in connectors)
    assert list(connectors[0].x) == [1.0, 1.2]
    assert (start.name, start.marker.color) == ("Cpk", plots.COMPARISON)
    assert (end.name, end.marker.color) == ("Cp", plots.PRIMARY)
    assert list(fig.layout.yaxis.categoryarray) == ["M04", "M12"]  # premier en haut
    assert fig.layout.showlegend



def test_control_chart():
    fig = plots.control_chart([1, 2, 3], [0.1, 0.5, 2.0], 0.0, -1.0, 1.0, "x̄",
                              out=[False, False, True], center_label="x̿")
    line, alarms = fig.data
    assert line.line.color == plots.PRIMARY
    assert list(alarms.x) == [3] and alarms.marker.color == plots.CRITICAL
    colors = [s.line.color for s in fig.layout.shapes]
    assert colors.count(plots.WARNING) == 2  # LIC et LSC
    assert [a.text for a in fig.layout.annotations] == ["x̿", "LIC", "LSC"]
    assert all(s.y0 == s.y1 for s in fig.layout.shapes)  # lignes horizontales
    assert len(plots.control_chart([1], [0.0], 0.0, 0.0, 1.0, "R").data) == 1  # sans masque



def test_scatter():
    fig = plots.scatter([1, 2, 3], [3, 2, 1], "x", "y")
    assert len(fig.data) == 1 and fig.data[0].marker.color == plots.PRIMARY
    assert fig.layout.showlegend is False
    assert fig.layout.xaxis.showgrid is True  # grille des deux côtés
    marked = plots.scatter([1, 2, 3], [3, 2, 1], "x", "y", highlight=[False, False, True],
                           highlight_name="aberrants")
    points, outliers = marked.data
    assert list(outliers.x) == [3] and outliers.marker.color == plots.COMPARISON
    assert outliers.name == "aberrants" and marked.layout.showlegend is True


def test_add_trend():
    fig = plots.scatter([1, 2, 3], [3, 2, 1], "x", "y")
    plots.add_trend(fig, [3, 0], [1, 4], "droite ajustée")
    plots.add_trend(fig, [0, 3], [4, 0], "vrai lien", color=plots.TEXT_SECONDARY, dash=True)
    fitted, truth = fig.data[1:]
    assert list(fitted.x) == [0, 3] and list(fitted.y) == [4, 1]  # x trié
    assert fitted.line.color == plots.COMPARISON and fitted.line.dash == "solid"
    assert truth.line.dash == "dash" and fig.layout.showlegend is True



def test_column_chart_keeps_order():
    fig = plots.column_chart(["lundi", "mardi", "vendredi"], [0.3, 0.1, 0.2], "par jour",
                             highlight=["vendredi"])
    bar = fig.data[0]
    assert list(bar.x) == ["lundi", "mardi", "vendredi"]  # pas de tri : l'ordre a un sens
    assert list(bar.marker.color) == [plots.MUTED, plots.MUTED, plots.PRIMARY]
    assert bar.text[0] == "0,30"



def test_interval_chart():
    fig = plots.interval_chart([0.0, 2.0], [-1.0, 1.5], [1.0, 2.5], [True, False], 0.0, "μ")
    lines = [t for t in fig.data if t.mode == "lines"]
    assert [t.line.color for t in lines] == [plots.PRIMARY, plots.CRITICAL]
    assert list(lines[1].y[:2]) == [1.5, 2.5]  # segment de l'intervalle manqué
    assert fig.layout.annotations[0].text == "μ"
    all_hit = plots.interval_chart([0.0], [-1.0], [1.0], [True], 0.0)
    assert len(all_hit.data) == 2  # pas de trace vide « la manque »



def test_ci_ranking():
    fig = plots.ci_ranking(["M01", "M12"], [0.9, 1.7], [0.8, 1.6], [1.0, 1.8], "%",
                           highlight=["M12"])
    lines = [t for t in fig.data if t.mode == "lines"]
    assert [t.line.color for t in lines] == [plots.MUTED, plots.PRIMARY]
    assert list(lines[1].x) == [1.6, 1.8]
    assert list(fig.layout.yaxis.categoryarray) == ["M12", "M01"]  # le premier en haut
    plain = plots.ci_ranking(["a"], [1.0], [0.5], [1.5])
    assert plain.data[0].line.color == plots.PRIMARY


def test_column_chart_without_values():
    fig = plots.column_chart(["a", "b"], [0.3, 0.1], "p", show_values=False)
    assert fig.data[0].text is None


def test_control_chart_variable_limits():
    fig = plots.control_chart([1, 2, 3], [0.2, 0.9, 0.3], 0.3, [0.0, 0.1, 0.0],
                              [0.6, 0.5, 0.6], "p (%)", out=[False, True, False])
    steps = [t for t in fig.data if t.name in ("LIC", "LSC")]
    assert [t.name for t in steps] == ["LIC", "LSC"]
    assert steps[1].line.shape == "hvh" and list(steps[1].y) == [0.6, 0.5, 0.6]
    assert fig.data[2].name == "sous-groupes"  # les points par-dessus les limites
