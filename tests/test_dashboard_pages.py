"""Tests des pages Streamlit : chaque page s'exécute sans erreur et suit le plan en 4 blocs.

streamlit.testing.AppTest exécute le script comme Streamlit le ferait, sans navigateur.
"""

from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from chapters import (
    CHAPTERS,
    PAGES_DIR,
    SERIES_ORDER,
    SERIES_START,
    chapter_of_the_week,
    get_chapter,
    next_available,
    week_start,
)
from ui import BLOCKS

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"
TIMEOUT = 60  # secondes : le premier chargement lit les parquet


def run_page(path: Path) -> AppTest:
    at = AppTest.from_file(str(path), default_timeout=TIMEOUT)
    at.run()
    assert not at.exception, at.exception
    return at


# --- Table des matières ------------------------------------------------------------------


def test_chapters_numbers_and_files():
    assert [c.number for c in CHAPTERS] == list(range(1, 14))
    for chapter in CHAPTERS:
        assert chapter.page.startswith(f"{chapter.number:02d}_")
        assert chapter.question.endswith("?")
        assert chapter.path.parent == PAGES_DIR


def test_get_chapter():
    assert get_chapter(4).title == "Cartes de contrôle"
    with pytest.raises(KeyError):
        get_chapter(99)


def test_next_available_skips_unwritten_pages():
    written = [c.number for c in CHAPTERS if c.available]
    expected = written[0] if written else None
    following = next_available(0)
    assert (following.number if following else None) == expected


def test_chapter_of_the_week_tuesday_to_monday():
    assert SERIES_START.weekday() == 1                         # un mardi, comme les posts
    assert chapter_of_the_week(date(2027, 1, 11)) is None      # la veille du début
    assert chapter_of_the_week(date(2027, 1, 12)).number == 1
    assert chapter_of_the_week(date(2027, 1, 18)).number == 1  # lundi : même semaine
    assert chapter_of_the_week(date(2027, 1, 19)).number == 2
    assert chapter_of_the_week(date(2027, 4, 6)).number == 13  # dernier post
    assert chapter_of_the_week(date(2027, 4, 13)) is None      # série finie


def test_series_covers_every_chapter_once():
    assert sorted(SERIES_ORDER) == [c.number for c in CHAPTERS]


def test_week_start_is_the_tuesday():
    assert week_start(date(2027, 1, 18)) == date(2027, 1, 12)
    assert week_start(date(2027, 1, 19)) == date(2027, 1, 19)


# --- Pages ---------------------------------------------------------------------------------


def test_home_page():
    at = run_page(DASHBOARD / "app.py")
    assert at.title[0].value.endswith("Guide statistique de l'atelier")
    text = " ".join(m.value for m in at.markdown)
    for chapter in CHAPTERS:
        assert chapter.title in text or chapter.available
    assert len(at.metric) == 5
    assert at.metric[0].value == "22"
    captions = " ".join(c.value for c in at.caption)
    assert "quelles machines contrôler ce matin" in captions    # page 15, hors chapitres


def test_home_page_chapter_of_the_week():
    """?jour=… : le bloc montre le chapitre de cette semaine et celui de mardi prochain."""
    at = AppTest.from_file(str(DASHBOARD / "app.py"), default_timeout=TIMEOUT)
    at.query_params["jour"] = "2027-01-20"
    at.run()
    assert not at.exception, at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "Chapitre de la semaine" in text
    assert get_chapter(2).question in text
    captions = " ".join(c.value for c in at.caption)
    assert "Semaine du mardi 19/01/2027" in captions
    assert "Mardi prochain : 3." in captions


def test_home_page_no_block_outside_series():
    at = AppTest.from_file(str(DASHBOARD / "app.py"), default_timeout=TIMEOUT)
    at.query_params["jour"] = "2026-12-15"
    at.run()
    assert "Chapitre de la semaine" not in " ".join(m.value for m in at.markdown)


def test_template_has_four_blocks_in_order():
    at = run_page(DASHBOARD / "_template.py")
    headers = [h.value for h in at.header]
    assert headers == [f"{icon} {i}. {title}" for i, (icon, title) in enumerate(BLOCKS, 1)]


def test_template_slider_changes_simulation():
    at = run_page(DASHBOARD / "_template.py")
    before = at.metric[0].value
    at.slider[0].set_value(8.0).run()  # σ plus grand -> plus de pièces hors tolérance
    assert float(at.metric[0].value.split()[0]) > float(before.split()[0])


def test_template_new_draw_button():
    at = run_page(DASHBOARD / "_template.py")
    at.slider[0].set_value(5.0).run()
    at.button[0].click().run()
    assert at.session_state["template"] == 43  # graine 42 -> 43 : nouveau tirage
    assert not at.exception


@pytest.mark.parametrize("chapter", [c for c in CHAPTERS if c.available], ids=lambda c: c.page)
def test_written_chapters_run(chapter):
    at = run_page(chapter.path)
    assert len(at.header) == 4


# --- Chapitre 1 ----------------------------------------------------------------------------


def _out_pct(at, row):
    # Métriques par ligne : Moyenne, σ, Hors tolérance -> index 3 * row + 2
    return float(at.metric[3 * row + 2].value.split()[0].replace(",", "."))


def test_chapter1_more_dispersion_more_scrap_for_b_only():
    at = run_page(get_chapter(1).path)
    a_before, b_before = _out_pct(at, 0), _out_pct(at, 1)
    at.slider[0].set_value(8.0).run()  # σ du tour B
    assert _out_pct(at, 0) == a_before  # le tour A ne bouge pas
    assert _out_pct(at, 1) > b_before
    assert b_before > a_before  # même moyenne, B plus dispersé : plus de rebut


def test_chapter1_shift_increases_scrap():
    at = run_page(get_chapter(1).path)
    at.slider[0].set_value(3.0).run()
    centered = _out_pct(at, 1)
    at.slider[1].set_value(8.0).run()  # moyenne décalée de 8 µm vers la limite
    assert _out_pct(at, 1) > centered


def test_chapter1_application_block():
    at = run_page(get_chapter(1).path)
    conclusion = next(m.value for m in at.markdown if m.value.startswith("**Conclusion.**"))
    assert "M04" in conclusion and "M12" in conclusion
    assert "fois plus" in conclusion
    assert len(at.dataframe[0].value) == 2
    at.selectbox[1].set_value("M08").run()  # autre comparaison : la page reste valide
    assert not at.exception
    assert list(at.dataframe[0].value.index) == ["M04", "M08"]


def test_french_number_format():
    from ui import fr

    assert fr(1234.5) == "1 234,5"
    assert fr(0.153, 0, sign=True, unit=" %") == "+0 %"
    assert fr(-2.25, 2, unit=" µm") == "-2,25 µm"


def test_page_style_wraps_common_css(tmp_path):
    from ui import STYLE_PATH, page_style

    # A. la feuille du guide : une balise <style>, les 6 règles annoncées (A à F)
    css = page_style()
    assert css.startswith("<style>") and css.rstrip().endswith("</style>")
    for part in ["--- A.", "--- B.", "--- C.", "--- D.", "--- E.", "--- F."]:
        assert part in css
    assert STYLE_PATH.name == "style.css"
    # B. n'importe quel fichier : contenu repris tel quel
    other = tmp_path / "x.css"
    other.write_text("h1 { color: red; }", encoding="utf-8")
    assert page_style(other) == "<style>\nh1 { color: red; }\n</style>"


def test_pages_apply_common_style():
    # page_setup ajoute la feuille via st.html (pas st.markdown : les tests de texte ne bougent pas)
    at = run_page(DASHBOARD / "app.py")
    assert any("stPageLink" in h.proto.body for h in at.get("html"))


# --- Chapitre 2 ----------------------------------------------------------------------------


def _metric(at, label):
    return next(m.value for m in at.metric if m.label == label)


def test_chapter2_default_says_recenter():
    at = run_page(get_chapter(2).path)
    assert _metric(at, "Cp") == "1,33" and _metric(at, "Cpk") == "0,93"
    assert "Recentrer" in at.warning[0].value


def test_chapter2_centering_reaches_cp():
    at = run_page(get_chapter(2).path)
    at.slider[1].set_value(0.0).run()  # moyenne au milieu
    assert _metric(at, "Cpk") == _metric(at, "Cp")
    assert "Capable" in at.success[0].value


def test_chapter2_too_much_dispersion():
    at = run_page(get_chapter(2).path)
    at.slider[0].set_value(4.5).run()
    assert "Réduire la dispersion" in at.error[0].value
    assert "non capable" in _metric(at, "Verdict")


def test_chapter2_application_block():
    at = run_page(get_chapter(2).path)
    conclusion = next(m.value for m in at.markdown if m.value.startswith("**Conclusion (d1)"))
    to_center, to_reduce = conclusion.split("À rendre plus précises")
    assert "M04" in to_center and "M11" in to_center  # bien précises, mal visées
    assert "M12" in to_reduce  # trop dispersée, même centrée
    assert any("M07 n'est pas stable" in i.value for i in at.info)  # Pp < Cp : dérive
    table = next(d.value for d in at.dataframe if "machine" in d.value.columns)
    assert len(table) == 12 and table.iloc[0]["machine"] == "M12"  # pire Cpk en haut
    at.radio[0].set_value("d2").run()
    assert not at.exception
    assert any(m.value.startswith("**Conclusion (d2)") for m in at.markdown)


# --- Chapitre 3 ----------------------------------------------------------------------------


def _number(text):
    return float(text.split()[0].replace(",", "."))


def test_chapter3_default_means_tighter_than_pieces():
    at = run_page(get_chapter(3).path)
    pieces = _number(_metric(at, "σ des pièces"))
    means = _number(_metric(at, "σ des moyennes (tirage)"))
    assert _metric(at, "σ / √n (formule)") == "1,34 µm"  # 3 / √5
    assert means == pytest.approx(pieces / 5 ** 0.5, rel=0.1)
    before, after = _metric(at, "Asymétrie : pièces → moyennes").split(" → ")
    assert _number(after) < _number(before)  # TCL : les moyennes se symétrisent


def test_chapter3_n1_and_n25():
    at = run_page(get_chapter(3).path)
    at.slider[0].set_value(1).run()
    assert _metric(at, "σ des moyennes (tirage)") == _metric(at, "σ des pièces")
    assert any("n = 1" in i.value for i in at.info)
    at.slider[0].set_value(25).run()
    assert _metric(at, "σ / √n (formule)") == "0,60 µm"
    assert "5,0 fois plus serrées" in at.success[0].value
    at.radio[0].set_value("normale").run()
    assert not at.exception


def test_chapter3_application_block():
    at = run_page(get_chapter(3).path)
    assert _metric(at, "Rapport observé / attendu") == "0,94"  # M01, machine stable
    conclusion = next(m.value for m in at.markdown if m.value.startswith("**Conclusion.**"))
    assert "11 machines sur 12" in conclusion
    assert "M07" in conclusion and "dérive" in conclusion  # scénario 1 : usure d'outil
    at.selectbox[0].set_value("M07").run()
    assert not at.exception
    assert _number(_metric(at, "Rapport observé / attendu")) > 1.2


# --- Chapitre 4 ----------------------------------------------------------------------------


def test_chapter4_default_shift_signals_on_xbar_only():
    at = run_page(get_chapter(4).path)
    assert _metric(at, "Points signalés, carte R") == "0"
    assert int(_metric(at, "Points signalés, carte X̄")) > 0
    assert _metric(at, "Fausses alertes avant") == "0"
    assert "la moyenne a bougé" in at.warning[0].value


def test_chapter4_no_change_then_dispersion():
    at = run_page(get_chapter(4).path)
    at.slider[0].set_value(0.0).run()
    assert "on ne touche à rien" in at.success[0].value
    at.slider[1].set_value(2.0).run()
    assert int(_metric(at, "Points signalés, carte R")) > 0
    assert "dispersion a augmenté" in at.error[0].value



def test_chapter4_small_shift_needs_run_rules():
    at = run_page(get_chapter(4).path)
    at.slider[0].set_value(0.5).run()
    assert "on ne touche à rien" in at.success[0].value
    assert any("Activez les règles" in i.value for i in at.info)
    at.toggle[0].set_value(True).run()
    assert "la moyenne a bougé" in at.warning[0].value
    assert _metric(at, "Fausses alertes avant") == "0"


def test_chapter4_detection_speed_text():
    at = run_page(get_chapter(4).path)
    text = next(m.value for m in at.markdown if "petit décalage" in m.value)
    assert "33 équipes" in text and "370" in text  # point hors limites seul, 0,5σ et 0σ



def test_chapter4_application_m07_announces_spindle_breaks():
    at = run_page(get_chapter(4).path)
    assert _metric(at, "Casses annoncées à l'avance") == "3 / 3"  # scénario 1 : usure M07
    conclusion = next(m.value for m in at.markdown if m.value.startswith("**Conclusion.**"))
    assert "jours avant" in conclusion and "moyenne qui dérive" in conclusion
    plain_others = int(_metric(at, "Autres alertes en 2 ans"))
    assert "1 casse(s) sur 3" in at.warning[-1].value  # la tolérance voit trop tard
    at.toggle[1].set_value(True).run()  # règles des séries sur les données
    assert int(_metric(at, "Autres alertes en 2 ans")) > plain_others


# --- Chapitre 5 ----------------------------------------------------------------------------


def _r(at, label):
    return float(_metric(at, label).replace(",", "."))


def test_chapter5_one_outlier_breaks_pearson():
    at = run_page(get_chapter(5).path)
    clean = _r(at, "r de Pearson")
    assert clean == pytest.approx(0.6, abs=0.15)
    at.slider[1].set_value(1).run()  # un point aberrant en bas à droite
    assert _r(at, "r de Pearson") < clean - 0.3
    assert _r(at, "r de Spearman (rangs)") > _r(at, "r de Pearson")
    assert "1 point(s)" in at.warning[0].value


def test_chapter5_hidden_factor():
    at = run_page(get_chapter(5).path)
    assert _r(at, "r rebut × blessures") > 0.4
    assert abs(_r(at, "r à cadence égale")) < 0.15
    at.slider[2].set_value(0.0).run()  # pas de facteur caché : pas de lien du tout
    assert abs(_r(at, "r rebut × blessures")) < 0.2



def test_chapter5_application():
    at = run_page(get_chapter(5).path)
    # M12 fait toute la corrélation entre machines (scénario 2)
    assert _r(at, "r, 12 machines") > 0.8
    assert _r(at, "r, machines sans M12") < 0.5
    texts = " ".join(m.value for m in at.markdown)
    assert "Avant une **casse de broche**" in texts  # scénario 1 : rebut avant la casse
    # leurre (scénario 9) : pas de lien jour de la semaine × blessures
    weekday = next(m.value for m in at.markdown if m.value.startswith("Le vendredi"))
    r = float(weekday.split("r = ")[1].split("**")[0].replace(",", "."))
    assert abs(r) < 0.3 and "lien faible ou absent" in weekday


# --- Chapitre 6 ----------------------------------------------------------------------------


def _pct(at, label):
    return float(_metric(at, label).split()[0].replace(",", "."))


def test_chapter6_t_keeps_its_promise():
    at = run_page(get_chapter(6).path)
    assert _pct(at, "À long terme, avec t") == pytest.approx(95, abs=1)
    hits = int(_metric(at, "Contiennent μ (sur ces 50)").split("/")[0])
    assert 40 <= hits <= 50


def test_chapter6_z_with_few_pieces_misses():
    at = run_page(get_chapter(6).path)
    at.slider[0].set_value(3)
    at.toggle[0].set_value(True).run()
    assert _pct(at, "À long terme, avec z") < 85
    assert "au lieu des 95 %" in at.error[0].value
    at.select_slider[0].set_value(0.99).run()
    assert not at.exception



def test_chapter6_application_m12_and_short_cpk_study():
    at = run_page(get_chapter(6).path)
    assert "M12 fait vraiment plus" in at.success[-1].value  # un mois suffit (scénario 2)
    assert int(_metric(at, "Indécis")) >= 6  # 25 pièces : la plupart indécises
    at.radio[0].set_value("une semaine").run()
    assert "ne peut pas" in at.warning[0].value  # une semaine ne suffit pas
    at.select_slider[1].set_value(0).run()  # toutes les pièces : plus d'indécis
    assert _metric(at, "Indécis") == "0"
    assert _metric(at, "Capables (prouvé)") == "8"  # comme au chapitre 2 (d1)


# --- Chapitre 7 ----------------------------------------------------------------------------


def test_fr_p():
    from ui import fr_p

    assert fr_p(0.0004) == "< 0,001"
    assert fr_p(0.0123) == "0,012"


def test_chapter7_lucky_small_study_and_power():
    at = run_page(get_chapter(7).path)
    assert "significatif" in _metric(at, "Décision")
    assert "on a eu de la chance" in at.warning[0].value  # puissance faible : écart gonflé
    at.select_slider[0].set_value(100).run()
    assert int(_metric(at, "Effet de 1,5 µm détecté").split()[0]) > 85


def test_chapter7_no_effect_false_alarm_rate():
    at = run_page(get_chapter(7).path)
    at.slider[0].set_value(0.0).run()
    rate = float(_metric(at, "Fausses alertes (effet nul)").split()[0].replace(",", "."))
    assert rate == pytest.approx(5, abs=1.5)
    assert any("piège des tests multiples" in i.value for i in at.info)



def test_chapter7_application_scenarios_3_4_11():
    at = run_page(get_chapter(7).path)
    # 3 : fin d'équipe au-dessus des 25 % attendus
    last = float(_metric(at, "Dans les 2 dernières heures").split()[0].replace(",", "."))
    assert last > 30
    # 4 : plus de blessures autour d'une panne qu'autour d'un préventif
    assert _r(at, "Blessures / 100 pannes") > 2 * _r(at, "Blessures / 100 préventifs")
    # 11 : plus d'événements sans consignation ; entre pannes, preuve plus faible
    assert _r(at, "Événements / 100 sans consignation") > _r(
        at, "Événements / 100 avec consignation")
    loto = next(m.value for m in at.markdown if m.value.startswith("Sans consignation"))
    assert "Entre pannes seulement" in loto
    assert "pas assez de données" in at.warning[-1].value


def test_chapter7_multiple_tests_and_bonferroni():
    at = run_page(get_chapter(7).path)
    # 20 tests sur du bruit : une fausse découverte, risque de la famille ≈ 64 %
    assert _metric(at, "« Significatifs » ici") == "1 / 20"
    assert _metric(at, "Formule 1 − (1 − α)^k") == "64 %"
    assert any("p-hacking" in w.value for w in at.warning)
    at.toggle[-1].set_value(True).run()
    assert _metric(at, "« Significatifs » ici") == "0 / 20"
    simulated = float(_metric(at, "Au moins une fausse alerte").split()[0])
    assert simulated <= 7
    # les 3 tests de l'application survivent à Bonferroni
    caption = next(c.value for c in at.caption if c.value.startswith("Tests multiples"))
    assert "fin d'équipe, pannes, consignation" in caption


def test_chapter8_small_sample_and_pieces_needed():
    at = run_page(get_chapter(8).path)
    assert _metric(at, "Décision") == "— pas de preuve"  # 1 % -> 2 % sur 500 pièces
    assert _metric(at, "Pièces pour le voir 80 fois sur 100") == "2 316 par fournisseur"
    assert any("pas de preuve" in i.value for i in at.info)
    at.select_slider[0].set_value(5000).run()
    assert int(_metric(at, "Écart 1,0 % → 2,0 % détecté").split()[0]) > 95


def test_chapter8_p_chart_and_fisher_warning():
    at = run_page(get_chapter(8).path)
    out = _metric(at, "Équipes hors limites après le changement")
    assert 0 < int(out.split(" / ")[0]) < 20  # la carte p voit le doublement, pas à chaque équipe
    assert _metric(at, "χ² avant / après (cumulé)") == "< 0,001"
    at.select_slider[0].set_value(200).run()  # attendus < 5 : Fisher
    assert any("Fisher" in w.value for w in at.warning)


def test_chapter8_application_scenarios_5_7_10_12():
    at = run_page(get_chapter(8).path)
    # 7 : la carte p sonne pendant les 8 semaines du nouveau fournisseur, et seulement là
    assert _metric(at, "Semaines hors limites").startswith("8 / ")
    before, after = (float(v.replace(" %", "").replace(",", "."))
                     for v in _metric(at, "Bavures, 8 semaines avant → après").split(" → "))
    assert after > 3 * before
    texts = " ".join(m.value for m in at.markdown)
    # 12 : plus de défauts trouvés tard sans autocontrôle ; 5 : apprentissage, puis rattrapage
    assert "des défauts de M09 et M10 sont trouvés tard" in texts
    assert "plus d'écart démontrable" in texts
    # 10 : χ² sur 9 groupes, 8 degrés de liberté
    assert "pour 8 degrés de liberté" in texts
    assert "p-value minuscule" in at.warning[-1].value


def test_chapter9_three_accidents_is_bad_luck():
    at = run_page(get_chapter(9).path)
    assert _metric(at, "Un mois à 3 accidents ou plus") == "19 %"
    assert _metric(at, "Seuil d'alerte") == "6 accidents"
    assert any("n'a **jamais** changé" in i.value for i in at.info)
    assert any("entre **0,6 et 8,8**" in m.value for m in at.markdown)


def test_chapter9_real_rise_and_rate_test():
    at = run_page(get_chapter(9).path)
    at.slider[1].set_value(5.0).run()  # vraie dégradation forte : démontrée sur un an
    assert any("**démontré**" in m.value for m in at.markdown)
    at.slider[1].set_value(2.0).run()  # hausse modeste : un an ne suffit pas
    assert any("pourtant passé de 1,5 à 2,0" in w.value for w in at.warning)


def test_chapter9_application_workshop_kpis():
    at = run_page(get_chapter(9).path)
    # les mois « à 3 accidents » : ce que le hasard produit, sans grappe
    assert 0.8 < float(_metric(at, "Variance / moyenne").replace(",", ".")) < 1.5
    texts = " ".join(m.value for m in at.markdown)
    assert "**malchance**" in texts
    # TF avec sa fourchette ; l'écart entre les deux années n'est pas démontré
    assert "fourchette à 95 %" in _metric_help(at, "TF (accidents avec arrêt / 10⁶ h)")
    assert "**rien de démontré**" in texts
    # 2 : M12 tombe deux fois plus souvent en panne
    assert "M12 : **" in texts and "pannes × 1,9" in texts
    assert "zéro blessure" in at.warning[-1].value
    # poste à 0 blessure cité : toujours le moins d'heures (fourchette la plus large), quelle que
    # soit la version de pandas (kpi.rates_by_group trie les ex-aequo de façon fixe)
    assert "A01 n'a eu aucune blessure en 3 872 heures" in at.warning[-1].value


def _metric_help(at, label):
    return next(m.help for m in at.metric if m.label == label)


def test_chapter10_default_slope_proven_with_noise():
    at = run_page(get_chapter(10).path)
    assert _metric(at, "Pente retrouvée") == "+0,068 pt / équipe"
    assert _metric(at, "R²") == "45 %"
    assert "Fourchette à 95 % : 0,053 à 0,083" in _metric_help(at, "Pente retrouvée")
    assert any("la hausse est **démontrée**" in m.value for m in at.markdown)


def test_chapter10_low_r2_but_proven_and_no_effect():
    at = run_page(get_chapter(10).path)
    at.slider[1].set_value(0.6).run()   # beaucoup de bruit : R² faible, pente démontrée
    assert any("et pourtant la pente est démontrée" in i.value for i in at.info)
    at.slider[0].set_value(0.0).run()   # aucun effet : la fourchette contient 0
    assert any("**aucun** effet" in i.value for i in at.info)


def test_chapter10_small_effect_and_curve():
    at = run_page(get_chapter(10).path)
    at.slider[1].set_value(0.6).run()
    at.slider[0].set_value(0.02).run()  # petit effet noyé dans le bruit : pas de preuve
    assert any("ne peut pas la distinguer de 0" in w.value for w in at.warning)
    at = run_page(get_chapter(10).path)
    at.radio[0].set_value("courbe").run()
    start, middle, end = (float(_metric(at, f"Résidu moyen, {b}").replace(",", "."))
                          for b in ("début", "milieu", "fin"))
    assert start < 0 < middle and end < 0  # l'arc des résidus
    assert any("**arc**" in w.value for w in at.warning)


def test_chapter10_application_tool_wear_and_learning_curve():
    at = run_page(get_chapter(10).path)
    texts = " ".join(m.value for m in at.markdown)
    # 10 : + 0,075 point par équipe (+ 12 % d'un outil neuf), R² faible mais effet démontré
    assert _metric(at, "Pente") == "+0,075 pt / équipe"
    assert _metric(at, "Par rapport à un outil neuf") == "+12 % / équipe"
    assert _metric(at, "R² (usure)") == "19 %"
    assert "**R² faible, effet démontré**" in texts and "**au même rythme**" in texts
    # 5 : la droite d'apprentissage a un bon R² mais des résidus en arc
    assert _metric(at, "R² (apprentissage)") == "70 %"
    assert "forment un **arc** (début +0,12 ; milieu -0,30 ; fin +0,11)" in texts
    assert _metric(at, "La droite atteint 0 % de rebut") == "semaine 33"
    assert "**négatif**" in at.warning[-1].value


def test_chapter11_default_gauge_at_the_limit():
    at = run_page(get_chapter(11).path)
    assert _metric(at, "%R&R (part de la tolérance)") == "30 %"
    assert "acceptable" in _metric_help(at, "%R&R (part de la tolérance)")
    assert _metric(at, "Pièces vraiment mauvaises") == "13"
    assert _metric(at, "Faux rebuts") == "14" and _metric(at, "Fausses acceptations") == "5"
    assert any("vaut 0,97, pour un vrai Cp de 1,00" in m.value for m in at.markdown)


def test_chapter11_bias_makes_scrap_and_perfect_gauge():
    at = run_page(get_chapter(11).path)
    at.slider[0].set_value(3.0).run()               # biais du contrôleur C : + 3 µm
    at.select_slider[0].set_value(1.33).run()       # machine capable : aucune pièce mauvaise
    assert _metric(at, "Pièces vraiment mauvaises") == "0"
    assert int(_metric(at, "Faux rebuts")) > 0
    assert any("**fabrique du rebut**" in w.value for w in at.warning)
    at.slider[0].set_value(0.0).run()
    at.slider[1].set_value(0.0).run()
    assert any("Mesure parfaite" in i.value for i in at.info)
    assert _metric(at, "Faux rebuts") == "0"


def test_chapter11_application_controller_bias():
    at = run_page(get_chapter(11).path)
    texts = " ".join(m.value for m in at.markdown)
    # 8 : E031 mesure 3 µm trop haut ; ce n'est pas l'équipe (opérateurs sans écart)
    assert _metric(at, "Biais de E031") == "+3,0 µm"
    assert "**E031 (contrôleur, après-midi)**" in texts and "**la mesure** qui est" in texts
    assert _metric(at, "Opérateurs : matin contre après-midi") == "p = 0,511"
    assert "E018 : +0,07 µm" in texts
    assert _metric(at, "Refusées si E031 triait") == "1,84 %"
    assert "**confondus**" in at.warning[-1].value


def test_page12_simulation_tipping_point():
    at = run_page(get_chapter(12).path)
    assert _metric(at, "Part des euros trouvés tard") == "29 %"
    assert any("**moins de défauts** rapporte plus" in m.value for m in at.markdown)
    at.slider[0].set_value(25).run()   # beaucoup de fuites : mieux trouver rapporte plus
    at.slider[1].set_value(10).run()
    assert any("**mieux trouver** rapporte plus" in m.value for m in at.markdown)


def test_page12_application_costs():
    at = run_page(get_chapter(12).path)
    texts = " ".join(m.value for m in at.markdown)
    assert _metric(at, "Non-qualité par mois (moyenne)") == "23 276 €"
    assert "**559 k€**" in texts and "Les **arrêts** en font 58 %" in texts
    assert "chez le client, 0,3 % des pièces pour 2,6 % des euros" in texts
    assert "**26,2 k€**" in texts
    # Pareto : M12 en tête, puis M10 et M09 (sans autocontrôle, scénario 12)
    assert "- **M12** : 58,8 k€" in texts and "- **M10**" in texts and "- **M09**" in texts
    assert "pas de « 80/20 » marqué" in texts
    assert "M10, M09" in at.warning[-1].value


def test_page13_simulation_and_verification_table():
    at = run_page(get_chapter(13).path)
    assert _metric(at, "Trouvés en moyenne") == "9,6 / 12"
    assert _metric(at, "Au moins une fausse alerte") == "5 %"
    at.slider[1].set_value(20).run()   # 20 leurres : une fausse alerte devient probable
    assert _metric(at, "Au moins une fausse alerte") == "63 %"
    # données : 11 trouvés sur 11 cherchés, leurre écarté, fin de mois non étudiée
    assert _metric(at, "Trouvés") == "11 / 11" and _metric(at, "Fausses alertes") == "0"
    assert _metric(at, "Non étudiés") == "1"
    texts = " ".join(m.value for m in at.markdown)
    assert "**bien écarté**" in texts and "scénario 6 (fin de mois" in texts


def test_page14_synthesis():
    at = run_page(PAGES_DIR / "14_Synthese_direction.py")
    assert "279,3 k€ par an" in at.info[0].value
    texts = " ".join(m.value for m in at.markdown)
    assert "**1. M12, la machine la plus chère** — **29,4 k€ par an**" in texts
    assert "Non étudié : fin de mois" in texts
    assert len(at.get("download_button")) == 1


def test_page15_controller_board():
    at = run_page(PAGES_DIR / "15_Tableau_du_controleur.py")
    # A. machines du jour : 5 lignes, la plus risquée du 31/12/2025 en haut
    top = at.dataframe[0].value
    assert len(top) == 5 and top.iloc[0]["machine"] == "M12"
    assert top.iloc[0]["rebut attendu"] == "× 2,16"
    # C. règles comparées sur 2025 : le score pondéré bat le hasard
    assert _metric(at, "Score pondéré") == "43,0 %" and _metric(at, "Au hasard") == "36,0 %"
    # D. indicateurs (décembre 2025, semaine du 29/12)
    assert _metric(at, "2. Lots > 10 % NC") == "0 / 56"
    assert _metric(at, "4. 1re pièce NOK après réparation") == "10,8 %"
    texts = " ".join(m.value for m in at.markdown)
    assert "n'est **jamais** atteint" in texts and "**4,2 fois**" in texts
    assert "4 mois sur 24" in texts


def test_page15_day_without_production():
    at = run_page(PAGES_DIR / "15_Tableau_du_controleur.py")
    at.date_input[0].set_value(date(2025, 6, 14)).run()   # samedi
    assert at.warning and "Pas de production" in at.warning[0].value
    assert not at.exception
