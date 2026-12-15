"""Tests de la ligne de commande (python -m qhse.generate)."""

import pandas as pd

from qhse.generate.__main__ import main, parse_args


def test_parse_args_defaults():
    args = parse_args([])
    assert args.seed is None  # -> period.seed de plant.yaml
    assert args.years is None
    assert args.no_scenarios is False


def test_main_writes_all_csv(tmp_path, capsys):
    main(["--seed", "3", "--years", "1", "--output", str(tmp_path), "--no-scenarios"])
    names = sorted(p.stem for p in tmp_path.glob("*.csv"))
    assert len(names) == 16 and "safety_events" in names and "control_checks" in names
    reports = pd.read_csv(tmp_path / "shift_reports.csv")
    assert pd.to_datetime(reports["date"]).max() < pd.Timestamp("2025-01-01")  # 1 an
    out = capsys.readouterr().out
    assert "Seed 3" in out and "shift_reports" in out
