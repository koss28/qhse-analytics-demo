"""Tests des requêtes SQL d'analyse (sql/queries, qhse.queries).

Principe : chaque requête est exécutée sur la base « 1 an, graine 42 » (tests/conftest.py) et son
résultat est comparé au même calcul fait en pandas sur les tables d'origine.
"""

import sqlite3

import numpy as np
import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.queries import (
    _shift_minutes,
    find_query,
    list_queries,
    main,
    query_params,
    query_title,
    read_query,
    run_query,
)


@pytest.fixture(scope="module")
def db_path(one_year_db):
    return one_year_db[0]


@pytest.fixture(scope="module")
def t(one_year_tables):
    return one_year_tables


@pytest.fixture(scope="module")
def cfg():
    return load_plant_config()


def run(name, db_path, **params):
    return run_query(name, db_path, params=params)


# --- Fichiers et paramètres ---------------------------------------------------


def test_ten_numbered_queries_with_header():
    files = list_queries()
    assert [p.name[:2] for p in files] == [f"{i:02d}" for i in range(1, 11)]
    for path in files:
        sql = path.read_text(encoding="utf-8")
        assert query_title(sql).startswith(path.name[:2] + " · ")
        assert "-- Question :" in sql
        assert "-- Techniques :" in sql
        code = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
        assert code.count(";") == 1  # une seule requête par fichier


def test_find_query_accepts_number_and_name():
    expected = find_query("03")
    assert find_query("3") == expected
    assert find_query(expected.stem) == expected
    assert find_query(expected.name) == expected
    with pytest.raises(KeyError, match="requête inconnue"):
        find_query("99")


def test_query_title():
    assert query_title("-- 01 · Titre\n-- autre\nSELECT 1;") == "01 · Titre"
    assert query_title("SELECT 1;") == ""


def test_shift_minutes():
    assert _shift_minutes({"start": "05:00", "end": "13:00"}) == 480
    assert _shift_minutes({"start": "08:00", "end": "15:30"}) == 450


def test_query_params_from_config(cfg):
    params = query_params(cfg)
    assert params["downtime_eur_per_hour"] == cfg["costs"]["downtime_eur_per_hour"]
    assert params["factor_client"] == cfg["costs"]["detection_stage_factor"]["client"]
    assert params["minutes_matin"] == 480
    assert params["workstation_id"] == "M07"


@pytest.mark.parametrize("path", list_queries(), ids=lambda p: p.stem)
def test_every_query_runs(path, db_path):
    df = run_query(path.stem, db_path)
    assert len(df) > 0
    assert len(df.columns) >= 4


def test_run_query_is_read_only(db_path, tmp_path):
    (tmp_path / "01_ecrire.sql").write_text("-- 01 · Écriture\nDELETE FROM zones;", "utf-8")
    with pytest.raises((sqlite3.OperationalError, pd.errors.DatabaseError), match="readonly"):
        run_query("01", db_path, queries_dir=tmp_path)


def test_run_query_missing_db(tmp_path):
    with pytest.raises(FileNotFoundError):
        run_query("01", tmp_path / "absente.db")


# --- Résultats comparés à pandas -------------------------------------------------


def test_01_scrap_rate_matches_pandas(db_path, t):
    df = run("01", db_path).set_index("workstation_id")
    produced = t["shift_reports"].groupby("workstation_id")["qty_produced"].sum()
    scrap = t["defect_counts"].groupby("origin_workstation_id")["qty"].sum()
    for ws in ["M07", "M12", "E01"]:
        assert df.loc[ws, "qty_produced"] == produced[ws]
        assert df.loc[ws, "scrap_pct"] == pytest.approx(100 * scrap[ws] / produced[ws], abs=1e-3)
    assert df["qty_scrap"].sum() == t["defect_counts"]["qty"].sum()
    assert not df.index.str.startswith("C").any()  # postes de contrôle exclus
    assert df["scrap_pct"].is_monotonic_decreasing


def test_02_pareto(db_path, t):
    df = run("02", db_path)
    assert df["qty"].sum() == t["defect_counts"]["qty"].sum()
    assert df["qty"].is_monotonic_decreasing
    assert df["cum_pct"].iloc[-1] == pytest.approx(100)
    # Les codes « à traiter » sont les premiers de la liste, sans trou
    flags = df["in_top_80"].tolist()
    assert flags == sorted(flags, reverse=True) and flags[0] == 1


def test_03_monthly(db_path, t):
    df = run("03", db_path)
    assert len(df) == 12
    assert df["qty_scrap"].sum() == t["defect_counts"]["qty"].sum()
    assert np.isnan(df["delta_pts"].iloc[0])
    assert df["delta_pts"].iloc[1] == pytest.approx(
        df["scrap_pct"].iloc[1] - df["scrap_pct"].iloc[0], abs=2e-3
    )
    assert df["avg_3m"].iloc[2] == pytest.approx(df["scrap_pct"].iloc[:3].mean(), abs=2e-3)


def test_04_downtime(db_path, t, cfg):
    df = run("04", db_path).set_index("workstation_id")
    sr = t["shift_reports"]
    minutes = sr.groupby("workstation_id")["downtime_min"].sum()
    assert df.loc["M07", "downtime_h"] == pytest.approx(minutes["M07"] / 60, abs=0.05)
    rate = cfg["costs"]["downtime_eur_per_hour"]
    assert df.loc["M07", "cost_eur"] == pytest.approx(minutes["M07"] / 60 * rate, abs=1)
    n_m07 = (sr["workstation_id"] == "M07").sum()
    assert df.loc["M07", "downtime_pct"] == pytest.approx(
        100 * minutes["M07"] / (n_m07 * 480), abs=0.01
    )
    pannes = t["maintenance_events"].query("kind == 'panne'").groupby("workstation_id").size()
    assert df.loc["M12", "n_pannes"] == pannes["M12"]


def test_05_mtbf_mttr(db_path, t):
    df = run("05", db_path).set_index("workstation_id")
    assert df.index[0] == "M12"  # scénario 2 : vieille machine, pannes 2 fois plus souvent
    m = t["maintenance_events"].query("kind == 'panne' and workstation_id == 'M07'")
    mttr = (m["end_at"] - m["start_at"]).dt.total_seconds().mean() / 60
    assert df.loc["M07", "mttr_min"] == pytest.approx(mttr, abs=0.5)
    assert df.loc["M07", "mtbf_h"] == pytest.approx(
        df.loc["M07", "running_h"] / df.loc["M07", "n_pannes"], rel=1e-2
    )


def test_06_detection_stage(db_path):
    df = run("06", db_path)
    stages = df[["au_poste", "ebavurage", "controle_final", "client"]].sum(axis=1)
    assert (stages == df["total"]).all()
    assert df["escaped_pct"].between(0, 100).all()
    assert df["share_of_client_pct"].sum() == pytest.approx(100, abs=0.5)
    # Scénario 12 : M09 et M10 (cotes non mesurées) laissent passer le plus de défauts
    assert set(df["workstation_id"].iloc[:2]) == {"M09", "M10"}


def test_07_cost_matches_pandas(db_path, t, cfg):
    df = run("07", db_path)
    d = t["defect_counts"].merge(t["shift_reports"][["report_id", "part_ref"]], on="report_id")
    d = d.merge(t["parts"][["part_ref", "unit_cost_eur"]], on="part_ref")
    factor = d["detection_stage"].map(cfg["costs"]["detection_stage_factor"])
    total = (d["qty"] * d["unit_cost_eur"] * factor).sum()
    assert df["cost_eur"].sum() == pytest.approx(total, abs=len(df))  # arrondi à l'euro
    assert df["cum_pct"].iloc[-1] == pytest.approx(100)


def test_07_cost_matches_costs_module(db_path, t, cfg):
    # même règle de coût en SQL (requête 07) et en Python (qhse.costs), poste par poste
    from qhse.costs import defect_costs

    sql = run("07", db_path).set_index("workstation_id")["cost_eur"]
    costed = defect_costs(t["defect_counts"], t["shift_reports"], t["parts"],
                          cfg["costs"]["detection_stage_factor"])
    by_post = costed.groupby("origin_workstation_id")["cost_eur"].sum()
    assert (sql - by_post.reindex(sql.index)).abs().max() <= 0.5  # SQL arrondi à l'euro


def test_08_safety_pyramid(db_path, t):
    df = run("08", db_path)
    assert df["n"].sum() == len(t["safety_events"])
    for _, year in df.groupby("year"):
        assert year["pct_year"].sum() == pytest.approx(100, abs=0.5)
        assert year["level"].tolist() == sorted(year["level"])
    assert (df.loc[df["level"] == 1, "per_lost_time"] == 1).all()


def test_09_drift_alarm_before_m07_breakdown(db_path):
    df = run("09", db_path)
    alarms = pd.to_datetime(df.loc[df["alarm"] == 1, "date"])
    assert len(alarms) > 0
    # Scénario 1 : la dérive précède la casse d'outil du 15/05/2024 (10 jours de dérive)
    may = alarms[(alarms >= "2024-05-05") & (alarms <= "2024-05-16")]
    assert len(may) > 0
    # En dehors des épisodes d'usure (± 2 semaines autour des casses), pas d'alarme
    episodes = pd.to_datetime(["2024-05-15", "2024-11-20"])
    near = np.abs((alarms.to_numpy()[:, None] - episodes.to_numpy()[None, :])).min(axis=1)
    assert (near <= pd.Timedelta(days=14)).all()


def test_09_other_workstation(db_path):
    m12 = run("09", db_path, workstation_id="M12")
    m07 = run("09", db_path)
    assert len(m12) > 0
    assert not m12["dev_um"].equals(m07["dev_um"])


def test_10_learning_curve(db_path):
    df = run("10", db_path)
    assert set(df["newcomer_id"]) == {"E041"}  # seul opérateur embauché pendant la période
    assert df["week"].between(1, 21).all()
    # Scénario 5 : rebut × 3 au début. Sur 1 an, E041 (embauché le 02/09) n'atteint pas la
    # semaine 21 : on compare donc à ses collègues du même poste, mêmes semaines.
    first_weeks = df[df["week"] <= 4]
    assert first_weeks["newcomer_pct"].mean() > 2 * first_weeks["colleagues_pct"].mean()


# --- Ligne de commande ------------------------------------------------------------


def test_cli_lists_queries(capsys):
    main([])
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 10
    assert out[0].startswith("01 · ")


def test_cli_runs_query(db_path, capsys):
    main(["02", "--db", str(db_path), "--limit", "3"])
    out = capsys.readouterr().out
    assert out.startswith(query_title(read_query("02")))
    assert "DIAM1" in out


def test_cli_set_param(db_path, capsys):
    main(["09", "--db", str(db_path), "--limit", "2", "--set", "workstation_id=M12"])
    assert "lignes au total" in capsys.readouterr().out
