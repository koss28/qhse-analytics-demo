"""Tests du dictionnaire des données (qhse.dictionary, docs/data_dictionary.md)."""

import pandas as pd
import pytest

from qhse.dictionary import (
    DICTIONARY_PATH,
    PROFILE_END,
    PROFILE_START,
    _fmt_number,
    documented_columns,
    main,
    profile_column,
    profile_markdown,
    read_tables,
    replace_profile,
    schema_columns,
)
from qhse.load import LOAD_ORDER


@pytest.fixture(scope="module")
def doc():
    return DICTIONARY_PATH.read_text(encoding="utf-8")


# --- Schéma et descriptions écrites à la main ----------------------------------


def test_schema_columns():
    cols = schema_columns()
    assert list(cols) == LOAD_ORDER
    assert cols["zones"] == [("zone_id", "TEXT"), ("name", "TEXT"), ("responsible_id", "TEXT")]
    assert ("origin_workstation_id", "TEXT") in cols["measurements"]


def test_documented_columns_parsing():
    md = (
        "### `zones`\nTexte\n| `zone_id` | TEXT |\n| Colonne | Type |\n"
        "### `parts`\n| `part_ref` | x |"
    )
    assert documented_columns(md) == {"zones": ["zone_id"], "parts": ["part_ref"]}
    # Le profil généré n'est pas lu comme une description
    md += f"\n{PROFILE_START}\n### `ghost`\n| `x` | 1 |\n{PROFILE_END}"
    assert "ghost" not in documented_columns(md)


def test_every_schema_column_is_documented(doc):
    documented = documented_columns(doc)
    for table, columns in schema_columns().items():
        assert documented.get(table) == [c for c, _ in columns], table
    assert set(documented) == set(LOAD_ORDER)


# --- Profil ----------------------------------------------------------------------


def test_fmt_number():
    assert _fmt_number(0.0035) == "0,0035"
    assert _fmt_number(1200.0) == "1200"
    assert _fmt_number(-0.015) == "-0,015"


def test_profile_numeric():
    p = profile_column(pd.Series([3, 1, None, 2]))
    assert p == {"empty_pct": 25.0, "distinct": 3, "range": "1 … 3"}


def test_profile_categories():
    p = profile_column(pd.Series(["a", "a", "b", "c", "d", "a"]))
    assert p["range"] == "a (50 %), b (17 %), c (17 %), …"


def test_profile_unique_and_empty():
    assert profile_column(pd.Series(["Z2", "Z1"]))["range"] == "Z1 … Z2"
    assert profile_column(pd.Series([None, None], dtype=object)) == {
        "empty_pct": 100.0, "distinct": 0, "range": "—"
    }


def test_profile_markdown_all_tables(one_year_db):
    tables = read_tables(one_year_db[0])
    md = profile_markdown(tables)
    for name, df in tables.items():
        assert f"| `{name}` | {len(df)} |" in md
        assert f"#### {name} — {len(df)} lignes" in md
    assert md == profile_markdown(read_tables(one_year_db[0]))  # même données -> même texte


def test_replace_profile():
    md = f"avant\n{PROFILE_START}\nancien\n{PROFILE_END}\naprès"
    out = replace_profile(md, "nouveau")
    assert out == f"avant\n{PROFILE_START}\n\nnouveau\n\n{PROFILE_END}\naprès"
    assert replace_profile(out, "nouveau") == out
    with pytest.raises(ValueError):
        replace_profile("sans marqueurs", "x")


def test_cli_write_then_check(one_year_db, doc, tmp_path, capsys):
    copy = tmp_path / "dico.md"
    copy.write_text(doc, encoding="utf-8")
    db = str(one_year_db[0])
    with pytest.raises(SystemExit, match="pas à jour"):  # profil 2 ans ≠ base de 1 an
        main(["--db", db, "--doc", str(copy), "--check"])
    main(["--db", db, "--doc", str(copy)])
    main(["--db", db, "--doc", str(copy), "--check"])
    assert "à jour" in capsys.readouterr().out
    assert copy.read_text(encoding="utf-8").split(PROFILE_START)[0] == doc.split(PROFILE_START)[0]
