import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_required_repository_files_exist():
    required = [
        "pyproject.toml",
        "LICENSE",
        "CITATION.cff",
        "CONTRIBUTING.md",
        "CHANGELOG.md",
        ".gitignore",
        ".github/workflows/ci.yml",
        ".github/ISSUE_TEMPLATE/bug_report.md",
        ".github/ISSUE_TEMPLATE/feature_request.md",
        "README.md",
        "data/README.md",
        "docs/data.md",
        "docs/00_basics.md",
        "docs/01_sea_routes.md",
        "docs/02_disruption_models.md",
        "docs/03_the_2026_test.md",
        "docs/04_reserve_hubs.md",
        "docs/api.md",
        "docs/img/baseline_2024.png",
        "docs/img/disruption_2026_predicted_vs_observed.png",
        "docs/img/scenario_exposure_heatmap.png",
        "docs/img/reserve_hubs.png",
        "setup.py",
        "MANIFEST.in",
        "tools/check_readme.py",
        "src/supplyroutes/__init__.py",
        "src/supplyroutes/seagraph.py",
        "src/supplyroutes/ports.py",
        "src/supplyroutes/baseline.py",
    ]
    for rel in required:
        assert (ROOT / rel).exists(), rel


def test_license_and_citation_metadata():
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "Copyright (c) 2026 Kürşat Deniz" in license_text
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    for token in [
        "cff-version: 1.2.0",
        "family-names: Deniz",
        "given-names: Kürşat",
        "version: 0.1.0",
        "date-released: 2026-12-24",
        "repository-code: https://github.com/Kursat6155/energy-supply-routes",
    ]:
        assert token in citation


def test_no_email_addresses_or_local_user_paths_in_public_files():
    skip_dirs = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}
    public_root_md = {"CHANGELOG.md", "CONTRIBUTING.md", "README.md"}
    extensions = {".md", ".py", ".toml", ".yml", ".yaml", ".cff", ".txt"}
    email_pattern = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    local_path_pattern = re.compile(r"/Users/[A-Za-z0-9_.-]+")
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix not in extensions:
            continue
        if any(part in skip_dirs for part in path.parts):
            continue
        if path.parent == ROOT and path.suffix == ".md" and path.name not in public_root_md:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        assert not email_pattern.search(text), f"email address in {path}"
        assert not local_path_pattern.search(text), f"local user path in {path}"


def test_results_files_exist_and_parse():
    results = ROOT / "results"
    for name in [
        "baseline_results.json",
        "baseline_table.csv",
        "avoidance_calibration.csv",
        "distance_validation.json",
        "distance_validation.csv",
        "cleaning_summary.json",
        "ports_summary.json",
        "quantity_corrections.csv",
        "lng_exclusions.csv",
        "incomplete_importers.csv",
        "routing_assumptions.csv",
        "mys_attribution_effect.csv",
        "suez_bab_decomposition.csv",
        "route_cache.json",
    ]:
        assert (results / name).exists(), name
    summary = json.loads((results / "cleaning_summary.json").read_text(encoding="utf-8"))
    assert summary["conversions"]["days_2024"] == 366
    assert summary["malaysia_own_export_cap_mt"] == 20.0
    ports = json.loads((results / "ports_summary.json").read_text(encoding="utf-8"))
    assert 30 <= ports["loading_ports"] <= 45
    assert 25 <= ports["discharge_ports"] <= 40


def test_check_readme_script_passes():
    subprocess.run(
        [sys.executable, str(ROOT / "tools" / "check_readme.py")],
        cwd=ROOT,
        check=True,
    )


def test_public_wording_is_release_ready():
    forbidden = (
        ["Stage " + letter for letter in "ABC"]
        + ["stage " + letter for letter in "abc"]
        + ["wor" + "ker", "super" + "visor", "br" + "ief", "\\o" + "peratorname"]
    )
    skip_dirs = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}
    for rel_root in ("README.md", "docs", "src", "examples", "tools", "tests"):
        target = ROOT / rel_root
        paths = [target] if target.is_file() else sorted(target.rglob("*"))
        for path in paths:
            if not path.is_file() or path.suffix not in {".md", ".py"}:
                continue
            if any(part in skip_dirs for part in path.parts):
                continue
            if path.resolve() == Path(__file__).resolve():
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for term in forbidden:
                assert term not in text, (term, path)


def test_pyproject_has_release_metadata_and_dev_extra():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for token in ['name = "energy-supply-routes"', 'version = "0.1.0"',
                  'readme = "README.md"', 'dev = ["pytest", "ruff"]',
                  'line-length = 100', 'requires-python = ">=3.10"']:
        assert token in text, token
    assert (ROOT / "setup.py").exists()
    manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
    assert "data/raw/*" in manifest and "route_cache.json" in manifest
