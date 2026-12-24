import csv
import re
from pathlib import Path

from supplyroutes.constants import DOCS_DIR, RESULTS_DIR

ROOT = Path(__file__).resolve().parents[1]


def test_new_docs_exist_with_exercises_and_required_statements():
    doc2 = (DOCS_DIR / "02_disruption_models.md").read_text(encoding="utf-8")
    doc3 = (DOCS_DIR / "03_the_2026_test.md").read_text(encoding="utf-8")
    for text in (doc2, doc3):
        assert "## Exercises" in text
        assert "<summary>Short answers</summary>" in text
    assert "<!-- table:metrics_all -->" in doc3
    assert "<!-- table:scenario_summary -->" in doc3
    assert "<!-- table:inputs_2026 -->" in doc2
    required_doc3 = [
        "conditional",
        "2026 EIA numbers were known to the author",
        "not a blind forecast",
        "long-haul Suez rule",
        "not an independent check",
        "residual Hormuz flow is shared among Gulf exporters in proportion to",
        "evidence of who actually passed is not in our data",
        "AIS data for Hormuz are especially unreliable",
        "Demand response and stock draws",
        "Higher non-Gulf output",
        "Sanctions and trade-policy changes",
        "AIS gaps and measurement",
        "no single EU-27",
        "includes commercial stocks",
        "M0 matches or beats every model at Danish Straits crude",
        "Bab el-Mandeb depends mainly on the bypass input",
        "follows largely by arithmetic from the Hormuz input",
        "consistent with Asian buyers replacing Gulf LNG with Atlantic cargoes",
        "which M1 excludes by design and M2/M3 miss",
        "full closure, no bypass",
        "4.7 mb/d crude pipeline bypass",
        "EU has banned most seaborne Russian crude imports since December 2022",
        "use Frozen trade (M1)",
        "leave-one-chokepoint-out range",
        "USA shares exclude overland Canadian crude",
        "tonne-km",
    ]
    doc2_flat = " ".join(doc2.split())
    doc3_flat = " ".join(doc3.split())
    for token in required_doc3:
        assert token in doc3_flat, token
    required_doc2 = [
        "iterative proportional fitting",
        "Least-distance reallocation",
        "UAE spare",
        "No LNG bypass exists",
        "EU-27 imports exclude intra-EU trade",
        "days of cover",
        "7.33",
        "48.0",
        "full closure, no bypass",
        "Use **Frozen trade (M1)**",
        "3 March 2026",
        "June 2025",
        "USA shares cover seaborne imports only",
    ]
    for token in required_doc2:
        assert token in doc2_flat, token


def _parse_table_rows_after(text: str, header_start: str) -> list[list[str]]:
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(header_start))
    rows = []
    i = start
    while i < len(lines) and lines[i].startswith("|"):
        cells = [c.strip() for c in lines[i].strip("|").split("|")]
        if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            rows.append(cells)
        i += 1
    return rows


def test_docs_metrics_table_matches_results():
    doc3 = (DOCS_DIR / "03_the_2026_test.md").read_text(encoding="utf-8")
    table = _parse_table_rows_after(doc3, "| Avoidance | Product | Bypass | Model |")
    assert table[0] == [
        "Avoidance",
        "Product",
        "Bypass",
        "Model",
        "n",
        "MAE",
        "M0 MAE",
        "Ratio to M0",
        "Sign hits",
        "Leave-one-chokepoint-out range",
    ]
    csv_rows = list(csv.DictReader((RESULTS_DIR / "disruption_metrics.csv").open(encoding="utf-8")))
    expected = {}
    for r in csv_rows:
        if r["quarter"] != "all":
            continue
        leave_one_out = (
            "n/a"
            if r["leave_one_chokepoint_out_ratio_min"] == ""
            else (
                f"{float(r['leave_one_chokepoint_out_ratio_min']):.3f} to "
                f"{float(r['leave_one_chokepoint_out_ratio_max']):.3f}"
            )
        )
        expected[
            (r["avoidance"], r["product"], r["bypass_case"], r["model_label"])
        ] = [
            r["avoidance"],
            r["product"],
            r["bypass_case"],
            r["model_label"],
            r["n_scored"],
            f"{float(r['mae']):.3f}",
            f"{float(r['m0_mae']):.3f}",
            f"{float(r['ratio_to_m0']):.3f}",
            f"{r['sign_hits']}/{r['sign_scored']}",
            leave_one_out,
        ]
    assert len(table) - 1 == len(expected)
    for row in table[1:]:
        key = (row[0], row[1], row[2], row[3])
        assert row == expected[key], key


def test_docs_detail_and_exposure_tables_match_results():
    doc3 = (DOCS_DIR / "03_the_2026_test.md").read_text(encoding="utf-8")
    # A main-run detail row uses predicted change with error in parentheses.
    comparison_path = RESULTS_DIR / "disruption_comparison.csv"
    comparison = list(csv.DictReader(comparison_path.open(encoding="utf-8")))
    row = next(
        r
        for r in comparison
        if r["avoidance"] == "calibrated"
        and r["product"] == "crude"
        and r["bypass_case"] == "2.6"
        and r["quarter"] == "2Q26"
        and r["chokepoint"] == "malacca"
        and r["model"] == "M1"
    )
    cell = f"{float(row['predicted_change']):+.2f} ({float(row['error']):+.2f})"
    assert cell in doc3
    # Exposure key tables are product-specific: Hormuz M1 Japan crude row.
    exp = list(csv.DictReader((RESULTS_DIR / "exposure_by_country.csv").open(encoding="utf-8")))
    crude_jpn = next(
        r
        for r in exp
        if r["scenario"] == "hormuz"
        and r["model"] == "M1"
        and r["region"] == "JPN"
        and r["product"] == "crude"
    )
    assert f"{float(crude_jpn['baseline_imports_mt']):.1f}" in doc3
    assert f"{100 * float(crude_jpn['lost_share']):.1f}%" in doc3
    assert f"{float(crude_jpn['days_of_cover_4q25']):.1f}" in doc3
    # LNG is reported separately, not added to crude.
    lng_jpn = next(
        r
        for r in exp
        if r["scenario"] == "hormuz"
        and r["model"] == "M1"
        and r["region"] == "JPN"
        and r["product"] == "lng"
    )
    assert f"{100 * float(lng_jpn['lost_share']):.1f}%" in doc3
    # Scenario summary table includes the Hormuz crude M1 row.
    summary = list(csv.DictReader((RESULTS_DIR / "scenario_summary.csv").open(encoding="utf-8")))
    horm = next(
        r
        for r in summary
        if r["scenario"] == "hormuz" and r["model"] == "M1" and r["product"] == "crude"
    )
    assert f"{float(horm['lost_mt']):.2f}" in doc3


def test_2026_test_figures_exist_and_are_generated_by_examples():
    for name in ("disruption_2026_predicted_vs_observed.png", "scenario_exposure_heatmap.png"):
        path = DOCS_DIR / "img" / name
        assert path.exists() and path.stat().st_size > 10_000
    example1 = (ROOT / "examples" / "example_disruption_test.py").read_text(encoding="utf-8")
    example2 = (ROOT / "examples" / "example_scenarios.py").read_text(encoding="utf-8")
    assert "disruption_2026_predicted_vs_observed.png" in example1
    assert "scenario_exposure_heatmap.png" in example2


def test_conditional_test_wording_and_bypass_order():
    doc2 = (DOCS_DIR / "02_disruption_models.md").read_text(encoding="utf-8")
    doc3 = (DOCS_DIR / "03_the_2026_test.md").read_text(encoding="utf-8")
    for text in (doc2, doc3):
        assert "pre-2026 sources" not in " ".join(text.split())
        assert "Full closure, no bypass" not in text or "full closure, no bypass" in text
    # 2Q26/3Q26 residual values appear before the after-the-fact bypass date.
    assert doc3.index("2.6 mb/d") < doc3.index("4.7 mb/d")
    assert "3 March 2026" in " ".join(doc3.split())
    assert "after-the-fact" in doc3
    assert "conditional" in doc3.lower()
