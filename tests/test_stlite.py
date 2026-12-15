"""Tests de la version sans serveur (stlite/build.py, stlite/entry.py)."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    """Importe stlite/<name>.py (dossier hors paquet) comme un module."""
    spec = importlib.util.spec_from_file_location(f"stlite_{name}", ROOT / "stlite" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = _load("build")
entry = _load("entry")


def test_entry_files_home_then_pages_in_order():
    files = build.entry_files()
    assert files[0] == "dashboard/app.py"
    assert files[1].startswith("dashboard/pages/01_")
    assert files[1:] == sorted(files[1:])
    assert len(files) == 1 + len(list((ROOT / "dashboard" / "pages").glob("*.py")))


def test_module_file_local_package_and_external():
    assert build.module_file("qhse.metrics") == "src/qhse/metrics.py"
    assert build.module_file("qhse") == "src/qhse/__init__.py"
    assert build.module_file("ui") == "dashboard/ui.py"
    assert build.module_file("qhse.metrics.chi2_test") is None      # une fonction, pas un module
    assert build.module_file("pandas") is None


def test_imported_names(tmp_path):
    f = tmp_path / "x.py"
    f.write_text("import a.b\nfrom qhse import plots\nfrom . import rel\n"
                 "def g():\n    import matplotlib\n", encoding="utf-8")
    assert build.imported_names(f) == {"a.b", "qhse", "qhse.plots", "matplotlib"}


def test_collect_follows_imports_and_skips_generator():
    files, external = build.collect(build.entry_files())
    assert "src/qhse/__init__.py" in files                  # paquet parent de qhse.metrics
    assert "src/qhse/choices.py" in files                   # importé par les pages
    assert "src/qhse/generate/scenarios.py" not in files    # le générateur ne sert pas en ligne
    assert {"streamlit", "pandas", "plotly"} <= external
    assert "holidays" not in external


def test_missing_requirements():
    assert build.missing_requirements({"pandas", "plotly", "yaml", "matplotlib"}) == set()
    assert build.missing_requirements({"holidays"}) == {"holidays"}


def test_build_writes_site(tmp_path):
    out = tmp_path / "site"
    manifest = build.build(out)
    assert manifest["entrypoint"] == build.ENTRYPOINT
    assert manifest["requirements"] == build.REQUIREMENTS
    for rel, url in manifest["files"].items():
        assert (out / url).is_file(), rel
    assert "config/plant.yaml" in manifest["files"]
    assert sum(rel.endswith(".parquet") for rel in manifest["files"]) == 16
    assert (out / ".nojekyll").exists() and (out / "index.html").exists()
    assert json.loads((out / "files.json").read_text(encoding="utf-8")) == manifest


def test_build_starts_from_scratch(tmp_path):
    out = tmp_path / "site"
    (out / "app").mkdir(parents=True)
    (out / "app" / "old.py").write_text("", encoding="utf-8")
    build.build(out)
    assert not (out / "app" / "old.py").exists()


def test_index_html_reads_requirements_from_manifest():
    html = (ROOT / "stlite" / "index.html").read_text(encoding="utf-8")
    assert "requirements: manifest.requirements" in html
    assert "@stlite/browser@1.14.0" in html                 # version figée


def test_page_title_like_streamlit_menu():
    assert entry.page_title("08_Proportions_Chi2.py") == "Proportions Chi2"
    assert entry.page_title("14_Synthese_direction.py") == "Synthese direction"


def test_package_versions():
    found = entry.package_versions(["pandas", "paquet-qui-n-existe-pas"])
    assert found["paquet-qui-n-existe-pas"] == "absent"
    assert found["pandas"][0].isdigit()


def test_guide_pages_home_then_every_page():
    pages = entry.guide_pages(ROOT / "dashboard")
    assert len(pages) == 1 + len(list((ROOT / "dashboard" / "pages").glob("*.py")))


def test_pages_workflow_builds_and_publishes_same_folder():
    """Le workflow GitHub Actions construit avec build.py et publie le dossier construit."""
    import yaml

    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "stlite-pages.yml").read_text("utf-8"))
    steps = wf["jobs"]["build"]["steps"]
    run = next(s["run"] for s in steps if "run" in s)
    upload = next(s for s in steps if s.get("uses", "").startswith("actions/upload-pages-artifact"))
    assert run.startswith("python stlite/build.py --output ")
    out = run.split("--output ")[1].strip()
    assert upload["with"]["path"] == out
    assert ROOT / out == build.DEFAULT_OUTPUT
    # tout dossier lu par le guide déclenche une reconstruction
    paths = wf[True]["push"]["paths"]  # YAML 1.1 : la clé « on » est lue comme True
    for folder in ("dashboard/**", "src/qhse/**", "data/app/**", "stlite/**"):
        assert folder in paths
