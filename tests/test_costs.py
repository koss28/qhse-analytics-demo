"""Tests du coût de la non-qualité (qhse.costs)."""

import math

import pandas as pd
import pytest

from qhse.costs import (
    STAGES,
    attributable_cost,
    defect_costs,
    downtime_costs,
    monthly_costs,
    post_costs,
    share_pct,
    stage_costs,
    stage_summary,
)

FACTORS = {"au_poste": 1.0, "ebavurage": 1.5, "controle_final": 3.0, "client": 10.0}


@pytest.fixture
def tables():
    reports = pd.DataFrame({
        "report_id": [1, 2, 3],
        "date": pd.to_datetime(["2024-01-15", "2024-01-20", "2024-02-03"]),
        "workstation_id": ["M01", "C02", "M02"],
        "part_ref": ["AX-1042", "AX-1042", "GO-2010"],
        "downtime_min": [90, 0, 30],
    })
    defects = pd.DataFrame({
        "report_id": [1, 2, 3],
        "origin_workstation_id": ["M01", "M01", "M02"],
        "detection_stage": ["au_poste", "controle_final", "au_poste"],
        "qty": [5, 2, 10],
    })
    parts = pd.DataFrame({"part_ref": ["AX-1042", "GO-2010"], "unit_cost_eur": [1.80, 0.35]})
    return reports, defects, parts


def test_defect_costs_docstring_example(tables):
    reports, defects, parts = tables
    out = defect_costs(defects, reports, parts, FACTORS)
    assert out["cost_eur"].tolist() == pytest.approx([9.0, 10.8, 3.5])
    assert out["overcost_eur"].tolist() == pytest.approx([0.0, 7.2, 0.0])
    assert out["date"].iloc[1] == pd.Timestamp("2024-01-20")  # date du rapport de déclaration


def test_defect_costs_unknown_stage(tables):
    reports, defects, parts = tables
    with pytest.raises(ValueError):
        defect_costs(defects.assign(detection_stage="nulle_part"), reports, parts, FACTORS)


def test_downtime_and_monthly_costs(tables):
    reports, defects, parts = tables
    downtime = downtime_costs(reports, 90.0)
    assert downtime["hours"].tolist() == [1.5, 0.0, 0.5]
    assert downtime["cost_eur"].tolist() == [135.0, 0.0, 45.0]
    monthly = monthly_costs(defect_costs(defects, reports, parts, FACTORS), downtime)
    assert monthly["scrap_eur"].tolist() == pytest.approx([19.8, 3.5])
    assert monthly["downtime_eur"].tolist() == [135.0, 45.0]
    assert monthly["total_eur"].tolist() == pytest.approx([154.8, 48.5])


def test_stage_summary_order_and_shares(tables):
    reports, defects, parts = tables
    summary = stage_summary(defect_costs(defects, reports, parts, FACTORS))
    assert summary.index.tolist() == ["au_poste", "controle_final"]  # ordre de STAGES
    assert summary["qty_pct"].sum() == pytest.approx(100)
    assert summary.loc["controle_final", "qty_pct"] == pytest.approx(100 * 2 / 17)
    assert summary.loc["controle_final", "cost_pct"] == pytest.approx(100 * 10.8 / 23.3)
    assert list(STAGES)[0] == "au_poste" and list(STAGES)[-1] == "client"


def test_post_costs_pareto(tables):
    reports, defects, parts = tables
    posts = post_costs(defect_costs(defects, reports, parts, FACTORS),
                       downtime_costs(reports, 90.0))
    assert posts.index.tolist() == ["M01", "M02", "C02"]  # trié par coût total
    assert posts.loc["M01", "total_eur"] == pytest.approx(9.0 + 10.8 + 135.0)
    assert posts.loc["M01", "scrap_qty"] == 7     # défauts au poste d'ORIGINE
    assert posts["cum_pct"].iloc[-1] == pytest.approx(100)


def test_stage_costs_and_share():
    euros = stage_costs({"au_poste": 90, "client": 1}, 2.0, FACTORS)
    assert euros.to_dict() == {"au_poste": 180.0, "client": 20.0}
    assert share_pct(1, 4) == 25.0 and math.isnan(share_pct(1, 0))


def test_attributable_cost_docstring_example():
    x = pd.Series([0.0, 6.0], index=[1, 2])
    costs = pd.Series([5.0, 10.0], index=[1, 2])
    assert attributable_cost(costs, x, 0.075, 0.6) == pytest.approx(10 * 0.45 / 1.05)
    assert attributable_cost(pd.Series(dtype=float), x, 0.075, 0.6) == 0  # coût absent : 0
