"""Tests des indicateurs de l'atelier (qhse.kpi) : heures, TF, TG, fréquences par poste, MTBF."""

import numpy as np
import pandas as pd
import pytest

from qhse.kpi import (
    frequency_rate,
    monthly_counts,
    mtbf_table,
    rates_by_group,
    report_hours,
    running_hours,
    severity_rate,
)


def _reports():
    # E1 conduit 2 machines le même matin (décolletage) ; E2 une seule ; M01 a un arrêt de 2 h
    return pd.DataFrame({
        "report_id": [1, 2, 3, 4],
        "employee_id": ["E1", "E1", "E2", "E2"],
        "date": pd.to_datetime(["2025-01-06"] * 3 + ["2025-01-07"]),
        "shift": ["matin", "matin", "apres_midi", "apres_midi"],
        "workstation_id": ["M01", "M02", "M01", "M01"],
        "downtime_min": [120, 0, 0, 30],
    })


def test_report_hours_shares_a_shift_between_machines():
    hours = report_hours(_reports())
    assert list(hours) == [4.0, 4.0, 8.0, 8.0]
    assert list(hours.index) == [1, 2, 3, 4]


def test_running_hours():
    hours = running_hours(_reports())
    assert hours["M01"] == pytest.approx(6.0 + 8.0 + 7.5)  # 3 équipes moins les arrêts
    assert hours["M02"] == 8.0


def test_frequency_and_severity_rates():
    tf = frequency_rate(7, 100_000)
    assert tf["rate"] == pytest.approx(70.0)
    assert (tf["low"], tf["high"]) == (pytest.approx(28.14, abs=0.01),
                                       pytest.approx(144.23, abs=0.01))
    assert severity_rate(235, 117_296) == pytest.approx(2.003, abs=1e-3)
    with pytest.raises(ValueError):
        severity_rate(10, 0)


def test_rates_by_group():
    counts = pd.Series({"A": 10, "B": 1})
    hours = pd.Series({"A": 10_000.0, "B": 10_000.0, "C": 5_000.0})
    table = rates_by_group(counts, hours, per=1e4)
    assert list(table.index) == ["A", "B", "C"]  # du plus haut taux au plus bas
    assert table.loc["A", "rate"] == 10.0 and table.loc["C", "events"] == 0
    assert table.loc["C", "low"] == 0.0 and table.loc["C", "high"] > 0
    assert table.loc["A", "p_vs_rest"] < 0.01  # 10 contre 1 sur 15 000 h


def test_mtbf_table():
    table = mtbf_table(pd.Series({"A": 50}), pd.Series({"A": 7_500.0, "B": 1_000.0}))
    assert table.loc["A", "mtbf"] == 150.0
    assert table.loc["A", "low"] < 150 < table.loc["A", "high"]
    assert (table.loc["A", "low"], table.loc["A", "high"]) == (pytest.approx(113.8, abs=0.1),
                                                               pytest.approx(202.1, abs=0.1))
    # aucune panne : MTBF inconnu par le haut, « au moins » la borne basse
    assert np.isinf(table.loc["B", "mtbf"]) and np.isinf(table.loc["B", "high"])
    assert table.loc["B", "low"] == pytest.approx(1000 / 3.689, rel=1e-3)


def test_monthly_counts_keeps_empty_months():
    times = pd.Series(pd.to_datetime(["2024-01-15 10:00", "2024-01-20 08:00", "2024-03-02 14:00"])
                      ).dt.tz_localize("Europe/Paris")
    counts = monthly_counts(times, pd.period_range("2024-01", "2024-04", freq="M"))
    assert list(counts) == [2, 0, 1, 0]
