"""Tests de la vérification du guide (qhse.verification), sur les données publiées."""

import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.data import read_app_tables
from qhse.verification import CHECKS, KEY, VERDICTS, guide_findings, verdict, verdict_counts


def test_verdict_rules():
    assert verdict(True, decoy=False) == "trouvé"
    assert verdict(False, decoy=False) == "manqué"
    assert verdict(True, decoy=True) == "fausse alerte"
    assert verdict(False, decoy=True) == "leurre écarté"
    assert verdict(None, decoy=False) == "non étudié"


def test_key_matches_scenarios():
    assert [k[0] for k in KEY] == list(range(1, 14)) == sorted(CHECKS)
    assert [k[0] for k in KEY if k[-1]] == [9]            # un seul leurre : le scénario 9
    assert all(len(k) == 5 for k in KEY)


def test_verdict_counts_order():
    table = pd.DataFrame({"verdict": ["trouvé", "trouvé", "non étudié"]})
    counts = verdict_counts(table)
    assert counts.index.tolist() == list(VERDICTS)
    assert counts["trouvé"] == 2 and counts["manqué"] == 0 and counts["non étudié"] == 1


@pytest.fixture(scope="module")
def findings():
    return guide_findings(read_app_tables(), load_plant_config())


def test_guide_findings_on_published_data(findings):
    assert findings.index.tolist() == list(range(1, 14))
    assert findings.loc[9, "verdict"] == "leurre écarté"   # le leurre n'est pas pris
    assert findings.loc[6, "verdict"] == "non étudié"       # aucun chapitre sur la fin de mois
    others = findings.drop([6, 9])
    assert (others["verdict"] == "trouvé").all()


def test_guide_findings_match_chapters(findings):
    # mêmes chiffres que les chapitres (tests des pages)
    assert findings.loc[1, "result"] == "3 casses sur 3 annoncées par la carte X̄"
    assert findings.loc[2, "result"].startswith("pannes × 1,9")
    assert findings.loc[7, "result"].startswith("bavures × 3,8")
    assert findings.loc[8, "result"].startswith("E031 : 3,0 µm")
    assert findings.loc[10, "result"].startswith("0,075 point")
    assert findings.loc[12, "result"].startswith("8,2 % trouvés tard contre 3,2 %")
    assert findings.loc[13, "result"] == "10,2 % NOK après intervention contre 2,6 %"
    assert findings.loc[9, "p_value"] >= 0.05
