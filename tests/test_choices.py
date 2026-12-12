"""Tests des choix d'analyse communs (qhse.choices)."""

import ast
from pathlib import Path

import pandas as pd

from qhse import choices

ROOT = Path(__file__).resolve().parents[1]
USERS = [*sorted((ROOT / "dashboard" / "pages").glob("*.py")),
         ROOT / "src" / "qhse" / "verification.py", ROOT / "src" / "qhse" / "synthesis.py"]
SHARED = {name for name in vars(choices) if name.isupper()}


def _top_level_names(path: Path) -> set[str]:
    """Noms affectés au niveau du module (NOM = …, A, B = …)."""
    names = set()
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                elts = target.elts if isinstance(target, ast.Tuple) else [target]
                names |= {e.id for e in elts if isinstance(e, ast.Name)}
    return names


def test_no_page_redefines_a_shared_choice():
    # Le but du module : une seule source. Une page qui réécrit OLD_MACHINE = … divergerait.
    for path in USERS:
        assert not (_top_level_names(path) & SHARED), path.name


def test_choices_are_consistent():
    assert 0 < choices.ALPHA < 1
    assert choices.LAST_HOURS < choices.SHIFT_LENGTH
    assert choices.NEW_OPERATOR_POST in choices.WEAR_EXCLUDED     # M07 : la même machine
    assert choices.OLD_MACHINE in choices.WEAR_EXCLUDED
    assert isinstance(choices.SUPPLIER_CHANGE, pd.Timestamp)
    assert choices.SUPPLIER_CHANGE.day_of_week == 0                # un lundi : semaines entières
