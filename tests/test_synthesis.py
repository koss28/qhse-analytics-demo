"""Tests de la synthèse direction (qhse.synthesis) sur les données publiées."""

import re

import pytest

from qhse.config import load_plant_config
from qhse.data import read_app_tables
from qhse.synthesis import _wrap, direction_summary, main, render_pdf


@pytest.fixture(scope="module")
def summary():
    return direction_summary(read_app_tables(), load_plant_config())


def test_summary_structure_and_numbers(summary):
    assert len(summary["findings"]) == 5 and len(summary["actions"]) == 5
    assert len(summary["limits"]) == 3
    n = summary["numbers"]
    assert n["total_per_year"] == pytest.approx(279_317, abs=1)
    assert n["downtime_share"] == pytest.approx(57.7, abs=0.1)
    assert n["old_machine_per_year"] == pytest.approx(29_382, abs=1)
    assert n["wear_per_year"] == pytest.approx(13_820, abs=5)
    assert n["refused_pct"] == pytest.approx(1.84, abs=0.01)
    assert n["bias_um"] == pytest.approx(3.0, abs=0.05)
    assert summary["headline"].startswith("La non-qualité coûte 279,3 k€ par an")
    assert "Non étudié : fin de mois" in summary["limits"][-1]


def test_wrap_keeps_numbers_with_units():
    lines = _wrap("x" * 20 + " 25 % de rebut et ± 5 µm", width=24)
    assert not any(line.startswith(("%", "µm", "5")) for line in lines)


def test_render_pdf_one_page(summary, tmp_path):
    path = render_pdf(summary, tmp_path / "s.pdf")
    content = path.read_bytes()
    assert content.startswith(b"%PDF")
    assert len(re.findall(rb"/Type\s*/Page[^s]", content)) == 1   # une seule page


def test_render_pdf_refuses_more_than_one_page(summary, tmp_path):
    too_long = {**summary, "actions": summary["actions"] * 8}
    with pytest.raises(ValueError):
        render_pdf(too_long, tmp_path / "long.pdf")


def test_cli_writes_pdf(tmp_path, capsys):
    main(["--output", str(tmp_path / "cli.pdf")])
    assert (tmp_path / "cli.pdf").exists() and "PDF écrit" in capsys.readouterr().out
