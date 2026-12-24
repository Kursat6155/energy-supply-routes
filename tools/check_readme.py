#!/usr/bin/env python3
"""Verify documented tables and headline numbers against results/*.

Reads README.md and every page in docs/ (00_basics, 01_sea_routes, data,
02_disruption_models, 03_the_2026_test, 04_reserve_hubs, api) and compares
marked tables and headline values with the generated files in results/.
Run from the repository root.
"""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
DOCS = ROOT / "docs"
README = ROOT / "README.md"


def parse_marked_table(text: str, marker: str) -> list[list[str]]:
    if marker not in text:
        raise AssertionError(f"marker not found: {marker}")
    after = text.split(marker, 1)[1]
    lines = []
    started = False
    for line in after.splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            lines.append(stripped)
            started = True
        elif started:
            break
    if len(lines) < 3:
        raise AssertionError(f"table after {marker} is missing or too short")
    rows = []
    for line in lines:
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            continue
        rows.append(cells)
    return rows


def assert_table(text: str, marker: str, expected: list[list[str]]) -> None:
    actual = parse_marked_table(text, marker)
    if actual != expected:
        for i in range(max(len(actual), len(expected))):
            a = actual[i] if i < len(actual) else "<missing>"
            e = expected[i] if i < len(expected) else "<missing>"
            if a != e:
                raise AssertionError(
                    f"table {marker} row {i} differs:\n  doc:    {a}\n  result: {e}"
                )
        raise AssertionError(f"table {marker} shape differs")


def load_csv(name: str) -> list[dict[str, str]]:
    with (RESULTS / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_json(name: str) -> dict:
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def fnum(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}"


# ---------------------------------------------------------------------------
# Tables from data.md and 01_sea_routes.md
# ---------------------------------------------------------------------------


def expected_corrections() -> list[list[str]]:
    rows = [["Year", "Product", "Exporter", "Importer", "Q raw (Mt)", "Unit value (USD/t)",
             "Median (USD/t)", "Q corrected (Mt)", "Change (Mt)"]]
    for r in load_csv("quantity_corrections.csv"):
        rows.append([
            r["year"], r["product"], r["exporter"], r["importer"],
            f"{float(r['q_raw_mt']):.2f}",
            f"{float(r['unit_value_usd_per_t']):.1f}",
            f"{float(r['median_usd_per_t']):.1f}",
            f"{float(r['q_corrected_mt']):.2f}",
            f"{float(r['q_change_mt']):+.2f}",
        ])
    return rows


def expected_lng_exclusions() -> list[list[str]]:
    agg: dict[str, list[float]] = defaultdict(lambda: [0, 0.0])
    for r in load_csv("lng_exclusions.csv"):
        e, i = r["exporter"], r["importer"]
        if e == "IRN":
            cat = "Iran pipeline gas (all destinations)"
        elif e == "ISR":
            cat = "Israel pipeline gas (all destinations)"
        elif e == "MOZ" and i == "ZAF":
            cat = "Mozambique -> South Africa pipeline"
        elif e == "EGY" and i == "JOR":
            cat = "Egypt -> Jordan pipeline"
        else:
            cat = "Other exporters outside LNG allow-list"
        agg[cat][0] += 1
        agg[cat][1] += float(r["q_mt"])
    rows = [["Exclusion category", "Rows (2022-2024)", "Excluded quantity (Mt)"]]
    for cat in sorted(agg):
        rows.append([cat, f"{int(agg[cat][0])}", f"{agg[cat][1]:.1f}"])
    return rows


def expected_incomplete_importers() -> list[list[str]]:
    rows = [["Year", "Importer", "Product", "Reported BACI imports (Mt)"]]
    for r in load_csv("incomplete_importers.csv"):
        rows.append([
            r["year"], r["importer"], r["product"],
            f"{float(r['reported_baci_imports_mt']):.2f}",
        ])
    return rows


def expected_overland() -> list[list[str]]:
    rows = [["Product", "Exporter", "Importer", "Loading port", "Share", "Basis"]]
    for r in load_csv("routing_assumptions.csv"):
        if r["loading_port"] == "overland" and r["importer"] != "*":
            rows.append([r["product"], r["exporter"], r["importer"],
                         r["loading_port"], r["share"], r["basis"]])
    return rows


def expected_distance() -> list[list[str]]:
    rows = [["Origin", "Destination", "Our distance (km)", "searoute distance (km)",
             "Error (%)", "Chokepoints"]]
    for r in load_csv("distance_validation.csv"):
        rows.append([
            r["origin"], r["destination"],
            f"{float(r['our_distance_km']):.0f}",
            f"{float(r['searoute_km']):.0f}",
            f"{float(r['relative_error_pct']):+.1f}",
            r["chokepoints"].replace(";", ", "),
        ])
    return rows


ORDER = [
    "malacca", "hormuz", "suez_sumed", "bab_el_mandeb", "cape_good_hope",
    "danish_straits", "dardanelles", "bosporus", "panama", "sunda", "lombok",
    "gibraltar",
]


def _baseline_index() -> dict[tuple[str, str, str, str], dict[str, str]]:
    return {
        (r["year"], r["case"], r["product"], r["chokepoint"]): r
        for r in load_csv("baseline_table.csv")
    }


def _fmt_val(value: str, digits: int = 2) -> str:
    return "n/a" if value == "" else f"{float(value):.{digits}f}"


def _fmt_err(value: str) -> str:
    return "n/a" if value == "" else f"{float(value):+.2f}"


def expected_baseline_2024() -> list[list[str]]:
    idx = _baseline_index()
    rows = [["Chokepoint", "EIA crude (mb/d)", "Model crude (mb/d)", "Crude error",
             "EIA LNG (Bcf/d)", "Model LNG (Bcf/d)", "LNG error"]]
    for ch in ORDER:
        c = idx[("2024", "malaysia", "crude", ch)]
        lng_row = idx[("2024", "malaysia", "lng", ch)]
        rows.append([
            ch, _fmt_val(c["eia_value"]), _fmt_val(c["modeled_native"]),
            _fmt_err(c["error_native"]), _fmt_val(lng_row["eia_value"]),
            _fmt_val(lng_row["modeled_native"]), _fmt_err(lng_row["error_native"]),
        ])
    return rows


def expected_baseline_2022_2023() -> list[list[str]]:
    idx = _baseline_index()
    rows = [["Chokepoint", "2022 crude model / EIA", "2023 crude model / EIA",
             "2022 LNG model / EIA", "2023 LNG model / EIA"]]
    for ch in ORDER[:8]:
        cells = [ch]
        for year, product in (("2022", "crude"), ("2023", "crude"),
                              ("2022", "lng"), ("2023", "lng")):
            r = idx[(year, "malaysia", product, ch)]
            cells.append(f"{_fmt_val(r['modeled_native'])} / {_fmt_val(r['eia_value'])}")
        rows.append(cells)
    return rows


def expected_decomposition() -> list[list[str]]:
    rows = [["Year", "Chokepoint", "Origin region", "Destination region",
             "Quantity (Mt/yr)", "Native value"]]
    selected = [r for r in load_csv("suez_bab_decomposition.csv")
                if float(r["q_mt"]) >= 5.0]
    selected.sort(key=lambda r: (r["year"], r["chokepoint"], -float(r["q_mt"])))
    for r in selected:
        rows.append([
            r["year"], r["chokepoint"], r["origin_region"],
            r["destination_region"], f"{float(r['q_mt']):.1f}",
            f"{float(r['native_value']):.2f}",
        ])
    return rows


def expected_avoidance() -> list[list[str]]:
    rows = [["Year", "Product", "Avoidance share", "Default Bab (Mt)",
             "Target Bab (Mt)", "Eligible non-Russian Bab (Mt)",
             "Modeled Bab native", "Bound hit"]]
    for r in load_csv("avoidance_calibration.csv"):
        if r["case"] != "malaysia":
            continue
        rows.append([
            r["year"], r["product"],
            f"{float(r['avoidance_share']):.3f}",
            f"{float(r['default_bab_mt']):.1f}",
            "n/a" if r["target_bab_mt"] == "" else f"{float(r['target_bab_mt']):.1f}",
            f"{float(r['eligible_non_russian_bab_mt']):.1f}",
            f"{float(r['modeled_bab_native']):.2f}",
            "yes" if r["avoidance_bound_hit"] == "True" else "no",
        ])
    return rows


def expected_mys_effect() -> list[list[str]]:
    rows = [["Chokepoint", "Model, Malaysia origin (mb/d)",
             "Model, Gulf origin (mb/d)", "Delta Gulf minus Malaysia (mb/d)",
             "EIA 2024 (mb/d)"]]
    for r in load_csv("mys_attribution_effect.csv"):
        if r["chokepoint"] not in ("hormuz", "malacca"):
            continue
        rows.append([
            r["chokepoint"], f"{float(r['malaysia_mbd']):.2f}",
            f"{float(r['gulf_mbd']):.2f}",
            f"{float(r['delta_gulf_minus_malaysia_mbd']):+.2f}",
            "n/a" if r["eia_mbd"] == "" else f"{float(r['eia_mbd']):.2f}",
        ])
    return rows


def expected_panama() -> list[list[str]]:
    rows = [["Year", "Panama share", "Default Panama (Mt)", "Eligible Panama (Mt)",
             "Target 2024 (Bcf/d)", "Modeled Panama (Bcf/d)", "Status"]]
    for r in load_csv("avoidance_calibration.csv"):
        if r["case"] != "malaysia" or r["product"] != "lng":
            continue
        status = (
            "calibrated on 0.3 Bcf/d in 2024"
            if r["panama_share_is_calibration"] == "True"
            else "same 2024 share; not a check"
        )
        rows.append([
            r["year"], f"{float(r['panama_avoidance_share']):.3f}",
            f"{float(r['panama_default_mt']):.1f}",
            f"{float(r['panama_eligible_mt']):.1f}",
            "n/a" if r["panama_target_bcfd"] == ""
            else f"{float(r['panama_target_bcfd']):.1f}",
            f"{float(r['modeled_panama_native']):.2f}", status,
        ])
    return rows


def expected_are_sensitivity() -> list[list[str]]:
    rows = [["UAE inside-Gulf share", "Hormuz model (mb/d)",
             "EIA Hormuz (mb/d)", "Error (mb/d)"]]
    for r in load_csv("hormuz_are_sensitivity.csv"):
        rows.append([
            f"{float(r['are_inside_gulf_share']):.1f}",
            f"{float(r['hormuz_model_mbd']):.2f}",
            "n/a" if r["eia_mbd"] == "" else f"{float(r['eia_mbd']):.2f}",
            "n/a" if r["error_mbd"] == "" else f"{float(r['error_mbd']):+.2f}",
        ])
    return rows


def expected_rules() -> list[list[str]]:
    rows = [["Rule", "Product", "Chokepoint", "Setting", "Value", "Basis", "Reason"]]
    for r in load_csv("chokepoint_rules.csv"):
        rows.append([
            r["rule_id"], r["product"], r["chokepoint"], r["setting"],
            r["value"] if r["value"] != "" else "-", r["basis"], r["reason"],
        ])
    return rows


# ---------------------------------------------------------------------------
# Tables from 02, 03, 04 and README
# ---------------------------------------------------------------------------


def metrics_all_rows() -> list[dict[str, str]]:
    return [r for r in load_csv("disruption_metrics.csv") if r["quarter"] == "all"]


def _leave_one_out_text(r: dict[str, str]) -> str:
    low = r["leave_one_chokepoint_out_ratio_min"]
    high = r["leave_one_chokepoint_out_ratio_max"]
    if low == "" or high == "":
        return "n/a"
    return f"{float(low):.3f} to {float(high):.3f}"


def expected_metrics_all() -> list[list[str]]:
    rows = [["Avoidance", "Product", "Bypass", "Model", "n", "MAE", "M0 MAE",
             "Ratio to M0", "Sign hits", "Leave-one-chokepoint-out range"]]
    for r in metrics_all_rows():
        rows.append([
            r["avoidance"], r["product"], r["bypass_case"], r["model_label"],
            r["n_scored"], f"{float(r['mae']):.3f}", f"{float(r['m0_mae']):.3f}",
            f"{float(r['ratio_to_m0']):.3f}",
            f"{r['sign_hits']}/{r['sign_scored']}", _leave_one_out_text(r),
        ])
    return rows


def expected_result_rows(bypass_labels: dict[str, str]) -> list[list[str]]:
    rows = [["Product", "Bypass case", "Model", "MAE", "Ratio to Persistence (M0)",
             "Leave-one-chokepoint-out range"]]
    for product, bypass in (("crude", "2.6"), ("crude", "4.7"), ("lng", "no_bypass")):
        subset = [r for r in metrics_all_rows()
                  if r["avoidance"] == "calibrated" and r["product"] == product
                  and r["bypass_case"] == bypass]
        chosen = {r["model"]: r for r in subset}
        label = "Crude oil" if product == "crude" else "LNG"
        bcase = bypass_labels[bypass]
        for r in (chosen["M1"], chosen["M2"]):
            rows.append([
                label, bcase, r["model_label"], f"{float(r['mae']):.3f}",
                f"{float(r['ratio_to_m0']):.3f}", _leave_one_out_text(r),
            ])
        m3 = [r for r in subset if r["model"].startswith("M3_")]
        mae_values = [float(r["mae"]) for r in m3]
        ratio_values = [float(r["ratio_to_m0"]) for r in m3]
        loo_lows = [float(r["leave_one_chokepoint_out_ratio_min"]) for r in m3
                    if r["leave_one_chokepoint_out_ratio_min"] != ""]
        loo_highs = [float(r["leave_one_chokepoint_out_ratio_max"]) for r in m3
                     if r["leave_one_chokepoint_out_ratio_max"] != ""]
        loo_range = (
            "n/a" if not loo_lows or not loo_highs
            else f"{min(loo_lows):.3f} to {max(loo_highs):.3f}"
        )
        rows.append([
            label, bcase, "Least-distance reallocation (M3), all theta",
            f"{min(mae_values):.3f} to {max(mae_values):.3f}",
            f"{min(ratio_values):.3f} to {max(ratio_values):.3f}",
            loo_range,
        ])
    return rows


def expected_readme_results() -> list[list[str]]:
    return expected_result_rows({
        "2.6": "2.6 mb/d (June 2025, pre-crisis)",
        "4.7": "4.7 mb/d (3 March 2026, after-the-fact)",
        "no_bypass": "no bypass",
    })


def expected_doc3_summary() -> list[list[str]]:
    return expected_result_rows({
        "2.6": "2.6 mb/d (June 2025, pre-crisis)",
        "4.7": "4.7 mb/d (updated 3 March 2026, after-the-fact)",
        "no_bypass": "no bypass",
    })


def expected_readme_hormuz() -> list[list[str]]:
    exp = load_csv("exposure_by_country.csv")
    regions = [("EU-27", "EU27"), ("China", "CHN"), ("United States", "USA"),
               ("India", "IND"), ("Japan", "JPN"), ("South Korea", "KOR")]
    rows = [["Region", "Crude lost share: Frozen trade (M1)",
             "Crude lost share: Shared shortage (M2)",
             "LNG lost share: Frozen trade (M1)",
             "LNG lost share: Shared shortage (M2)",
             "Crude days of cover (4Q25, M1)"]]
    for label, iso in regions:
        def share(product: str, model: str) -> str:
            r = next(x for x in exp if x["scenario"] == "hormuz"
                     and x["model"] == model and x["region"] == iso
                     and x["product"] == product)
            return f"{100 * float(r['lost_share']):.1f}%"
        days_row = next(x for x in exp if x["scenario"] == "hormuz"
                        and x["model"] == "M1" and x["region"] == iso
                        and x["product"] == "crude")
        days = "n/a" if days_row["days_of_cover_4q25"] == "" else (
            f"{float(days_row['days_of_cover_4q25']):.1f}"
        )
        rows.append([
            label, share("crude", "M1"), share("crude", "M2"),
            share("lng", "M1"), share("lng", "M2"), days,
        ])
    return rows


def expected_scenario_summary() -> list[list[str]]:
    rows = [["Scenario", "Closed chokepoints", "Treatment", "Model", "Product",
             "Baseline Mt", "Scenario Mt", "Lost Mt", "Lost share", "Availability",
             "Extra distance %", "Extra x10^9 tonne-km", "Isolated loading ports"]]
    for r in load_csv("scenario_summary.csv"):
        if r["scenario"] in ("turkish_straits", "danish_straits") and r["model"] == "M2":
            continue
        treatment = (
            "full closure, no bypass"
            if r["scenario"] != "hormuz_bypass47"
            else "4.7 mb/d crude bypass, zero residual"
        )
        isolated = r["isolated_loading_ports"].replace(";", ", ")
        rows.append([
            r["scenario"], r["closed_chokepoints"].replace(";", ", "), treatment,
            r["model_label"], r["product"],
            f"{float(r['baseline_total_mt']):.1f}",
            f"{float(r['scenario_total_mt']):.1f}",
            f"{float(r['lost_mt']):.2f}",
            f"{100 * float(r['lost_share']):.1f}%",
            f"{float(r['world_availability']):.3f}",
            f"{float(r['extra_distance_pct']):.2f}",
            f"{float(r['extra_tonne_km']) / 1e9:.1f}",
            isolated if isolated else "-",
        ])
    return rows


def expected_exposure(product: str) -> list[list[str]]:
    exp = load_csv("exposure_by_country.csv")
    rows = [["Model", "Region", "Baseline imports Mt", "Exposed share", "Lost Mt",
             "Lost share", "Extra 10^9 tonne-miles", "HHI baseline to scenario",
             "Days of cover (crude only)"]]
    for r in exp:
        if r["scenario"] != "hormuz" or r["product"] != product:
            continue
        if r["model"] not in ("M1", "M2"):
            continue
        exposed = "n/a" if r["exposed_share"] == "" else f"{100 * float(r['exposed_share']):.1f}%"
        days = "n/a" if r["days_of_cover_4q25"] == "" else f"{float(r['days_of_cover_4q25']):.1f}"
        rows.append([
            r["model_label"], r["region"],
            f"{float(r['baseline_imports_mt']):.1f}", exposed,
            f"{float(r['volume_lost_mt']):.1f}",
            f"{100 * float(r['lost_share']):.1f}%",
            f"{float(r['extra_tonne_miles']) / 1e9:.3f}",
            f"{float(r['supplier_hhi_baseline']):.3f} to "
            f"{float(r['supplier_hhi_scenario']):.3f}",
            days,
        ])
    return rows


def expected_lost_share(product: str) -> list[list[str]]:
    exp = load_csv("exposure_by_country.csv")
    scenarios = ["hormuz", "malacca_open", "malacca_all_closed", "suez_bab",
                 "hormuz_bab", "turkish_straits", "danish_straits", "panama"]
    regions = ["EU27", "CHN", "USA", "IND", "JPN", "KOR"]
    rows = [["Scenario", "Model", "EU-27", "China", "United States", "India",
             "Japan", "South Korea"]]
    for scenario in scenarios:
        models = [("M1", "Frozen trade (M1)")]
        if scenario not in ("turkish_straits", "danish_straits"):
            models.append(("M2", "Shared shortage (M2)"))
        for model, model_label in models:
            cells = []
            for region in regions:
                row = next(r for r in exp if r["scenario"] == scenario
                           and r["model"] == model and r["region"] == region
                           and r["product"] == product)
                cells.append("n/a" if row["lost_share"] == ""
                             else f"{100 * float(row['lost_share']):.1f}%")
            rows.append([scenario, model_label] + cells)
    return rows


def expected_inputs_2026() -> list[list[str]]:
    rows = [["Product", "Quarter", "Bypass case (mb/d)", "Residual Mt/yr",
             "Bypass used Mt/yr", "Lost supply Mt/yr", "World availability"]]
    supply = load_csv("disruption_supply.csv")
    for product, quarter, bypass in (
        ("crude", "2Q26", "2.6"), ("crude", "2Q26", "4.7"),
        ("crude", "3Q26", "2.6"), ("crude", "3Q26", "4.7"),
        ("lng", "2Q26", "no_bypass"), ("lng", "3Q26", "no_bypass"),
    ):
        subset = [r for r in supply if r["avoidance"] == "calibrated"
                  and r["product"] == product and r["quarter"] == quarter
                  and r["bypass_case"] == bypass]
        native_input = float(subset[0]["residual_native_input"])
        if product == "crude":
            residual = native_input * 366.0 / 7.33
        else:
            residual = native_input * 366.0 / 48.0
        bypass_mt = sum(float(r["bypass_mt"]) for r in subset)
        lost = sum(float(r["lost_supply_mt"]) for r in subset)
        avail = float(subset[0]["world_availability"])
        rows.append([
            product, quarter, bypass.replace("_", " "),
            f"{residual:.2f}", f"{bypass_mt:.2f}", f"{lost:.2f}",
            f"{avail:.3f}",
        ])
    return rows


def expected_scenario_definitions() -> list[list[str]]:
    rows = [["Scenario", "Closed chokepoints", "Description"]]
    for r in load_csv("scenario_definitions.csv"):
        rows.append([
            r["scenario"], r["closed_chokepoints"].replace(";", ", "),
            r["description"],
        ])
    return rows


def expected_designs_table() -> list[list[str]]:
    rows = [["Objective", "p", "Chosen hubs", "Eq. km", "Cost (Mt km/yr)", "Solver s"]]
    for r in load_csv("reserves_designs.csv"):
        cost = float(r["cost_mt_km"])
        rows.append([
            r["objective"], r["p"], r["hubs"], f"{float(r['equivalent_km']):.2f}",
            f"{cost:,.0f}", f"{float(r['time_s']):.2f}",
        ])
    return rows



def expected_robustness_table() -> list[list[str]]:
    rows = [["p", "Design basis", "Normal km", "Average km", "Worst km",
             "Normal regret %", "Average regret %", "Worst regret %"]]
    for r in load_csv("reserves_robustness.csv"):
        if r["design_basis"] == "average":
            continue
        rows.append([
            r["p"], r["design_basis"],
            f"{float(r['normal_cost_km']):.1f}",
            f"{float(r['average_cost_km']):.1f}",
            f"{float(r['worst_cost_km']):.1f}",
            f"{float(r['normal_regret_pct']):.1f}",
            f"{float(r['average_regret_pct']):.1f}",
            f"{float(r['worst_regret_pct']):.1f}",
        ])
    return rows


def expected_penalty_table() -> list[list[str]]:
    rows = [["Penalty km", "Objective", "p", "Hubs", "Eq. km",
             "Max unreachable Mt/yr", "Total unreachable Mt/yr"]]
    ordering = {"median_average": 0, "median_worst": 1}
    data = sorted(
        load_csv("reserves_penalty_sensitivity.csv"),
        key=lambda r: (ordering.get(r["objective"], 9), float(r["penalty_km"])),
    )
    for r in data:
        rows.append([
            f"{float(r['penalty_km']):.0f}", r["objective"], r["p"], r["hubs"],
            f"{float(r['equivalent_km']):.2f}",
            f"{float(r['unreachable_mt_max_scenario']):.3f}",
            f"{float(r['unreachable_mt_total']):.3f}",
        ])
    return rows


def expected_heuristics_p3() -> list[list[str]]:
    rows = [["Objective", "Heuristic", "Runs", "Mean gap %", "Worst gap %",
             "Mean evals", "Mean time (ms)"]]
    for r in load_csv("reserves_heuristics.csv"):
        if r["p"] != "3":
            continue
        rows.append([
            r["objective"], r["heuristic"], r["runs"],
            f"{float(r['mean_gap_pct']):.2f}",
            f"{float(r['worst_gap_pct']):.2f}",
            f"{float(r['mean_evaluations']):.1f}",
            f"{1000 * float(r['mean_time_s']):.2f}",
        ])
    return rows


def expected_synthetic_table() -> list[list[str]]:
    rows = [["Method", "Cost (synthetic units)", "Gap to dual bound %",
             "Evaluations", "Time (s)"]]
    names = {"milp_time_limited": "MILP, 4 s time limit", "greedy": "greedy",
             "greedy_swap": "greedy_swap", "tabu": "tabu (seed 0)",
             "genetic": "genetic (seed 0)"}
    for r in load_csv("reserves_synthetic.csv"):
        method = r["method"]
        cost = f"{float(r['cost']):,.0f}"
        gap = f"{float(r['gap_to_bound_pct']):.2f}"
        evals = "-" if method == "milp_time_limited" else r["evaluations"]
        time_s = (f"{float(r['time_s']):.2f}" if method == "milp_time_limited"
                  else f"{float(r['time_s']):.4f}")
        rows.append([names[method], cost, gap, evals, time_s])
    return rows


def check_marked_tables() -> None:
    readme_text = README.read_text(encoding="utf-8")
    data_text = (DOCS / "data.md").read_text(encoding="utf-8")
    routes_text = (DOCS / "01_sea_routes.md").read_text(encoding="utf-8")
    doc2 = (DOCS / "02_disruption_models.md").read_text(encoding="utf-8")
    doc3 = (DOCS / "03_the_2026_test.md").read_text(encoding="utf-8")
    doc4 = (DOCS / "04_reserve_hubs.md").read_text(encoding="utf-8")

    assert_table(data_text, "<!-- table:corrections -->", expected_corrections())
    assert_table(data_text, "<!-- table:lng_exclusions -->", expected_lng_exclusions())
    assert_table(data_text, "<!-- table:incomplete_importers -->",
                 expected_incomplete_importers())
    assert_table(data_text, "<!-- table:overland -->", expected_overland())
    assert_table(data_text, "<!-- table:chokepoint_rules -->", expected_rules())

    assert_table(routes_text, "<!-- table:distance_validation -->", expected_distance())
    assert_table(routes_text, "<!-- table:baseline_2024 -->", expected_baseline_2024())
    assert_table(routes_text, "<!-- table:baseline_2022_2023 -->",
                 expected_baseline_2022_2023())
    assert_table(routes_text, "<!-- table:avoidance -->", expected_avoidance())
    assert_table(routes_text, "<!-- table:suez_bab_decomposition -->",
                 expected_decomposition())
    assert_table(routes_text, "<!-- table:panama -->", expected_panama())
    assert_table(routes_text, "<!-- table:are_sensitivity -->", expected_are_sensitivity())
    assert_table(routes_text, "<!-- table:mys_effect -->", expected_mys_effect())

    assert_table(doc2, "<!-- table:inputs_2026 -->", expected_inputs_2026())
    assert_table(doc2, "<!-- table:scenario_definitions -->",
                 expected_scenario_definitions())

    assert_table(doc3, "<!-- table:doc3_summary -->", expected_doc3_summary())
    assert_table(doc3, "<!-- table:metrics_all -->", expected_metrics_all())
    assert_table(doc3, "<!-- table:scenario_summary -->", expected_scenario_summary())
    assert_table(doc3, "<!-- table:exposure_crude -->", expected_exposure("crude"))
    assert_table(doc3, "<!-- table:exposure_lng -->", expected_exposure("lng"))
    assert_table(doc3, "<!-- table:lost_share_crude -->",
                 expected_lost_share("crude"))
    assert_table(doc3, "<!-- table:lost_share_lng -->", expected_lost_share("lng"))

    assert_table(doc4, "<!-- table:designs_p3 -->", expected_designs_table())
    assert_table(doc4, "<!-- table:robustness -->", expected_robustness_table())
    assert_table(doc4, "<!-- table:penalty -->", expected_penalty_table())
    assert_table(doc4, "<!-- table:heuristics_p3 -->", expected_heuristics_p3())
    assert_table(doc4, "<!-- table:synthetic -->", expected_synthetic_table())

    assert_table(readme_text, "<!-- table:readme_results -->", expected_readme_results())
    assert_table(readme_text, "<!-- table:readme_hormuz -->", expected_readme_hormuz())


# ---------------------------------------------------------------------------
# Headline numbers and required statements
# ---------------------------------------------------------------------------


def check_docs() -> None:
    basics_text = (DOCS / "00_basics.md").read_text(encoding="utf-8")
    data_text = (DOCS / "data.md").read_text(encoding="utf-8")
    routes_text = (DOCS / "01_sea_routes.md").read_text(encoding="utf-8")
    doc2 = (DOCS / "02_disruption_models.md").read_text(encoding="utf-8")
    doc3 = (DOCS / "03_the_2026_test.md").read_text(encoding="utf-8")
    doc4 = (DOCS / "04_reserve_hubs.md").read_text(encoding="utf-8")
    api_text = (DOCS / "api.md").read_text(encoding="utf-8")
    readme_text = README.read_text(encoding="utf-8")

    summary = load_json("cleaning_summary.json")
    ports_summary = load_json("ports_summary.json")
    distance = load_json("distance_validation.json")
    baseline = load_json("baseline_results.json")
    assumptions = load_json("disruption_assumptions.json")
    metrics = metrics_all_rows()
    m0_crude = next(r for r in metrics if r["avoidance"] == "calibrated"
                    and r["product"] == "crude" and r["bypass_case"] == "2.6"
                    and r["model"] == "M0")
    best_crude_26 = next(r for r in metrics if r["avoidance"] == "calibrated"
                         and r["product"] == "crude" and r["bypass_case"] == "2.6"
                         and r["model"] == "M3_theta100")

    def flat(text: str) -> str:
        return " ".join(text.split())
    mys_attribution_delta = baseline["mys_attribution_effect_2024"]["chokepoints"][
        "hormuz"
    ]["delta_gulf_minus_malaysia_mbd"]
    channels = {
        "README": flat(readme_text),
        "data": flat(data_text),
        "01": flat(routes_text),
        "02": flat(doc2),
        "03": flat(doc3),
        "04": flat(doc4),
        "api": flat(api_text),
    }
    checks = [
        ("README", "0.716", "M1 crude 2.6 MAE"),
        ("README", "0.480", "M1 crude 2.6 ratio"),
        ("README", "0.709", "M1 crude 4.7 MAE"),
        ("README", "0.475", "M1 crude 4.7 ratio"),
        ("README", "0.851", "M2 LNG MAE"),
        ("README", "0.580", "M2 LNG ratio"),
        ("03", "1.492", "M0 crude MAE"),
        ("README", "Jamnagar, Le Havre and Ningbo", "p=3 hubs"),
        ("README", "Kaohsiung, New York and Sohar", "p-center hubs"),
        ("README", "10969", "quickstart route km"),
        ("README", "35.3 % and 7.20 x 10^12 tonne-km", "Malacca extra distance"),
        ("README", "7.2 trillion tonne-km", "Malacca extra distance trillion"),
        ("README", "Suez Canal and SUMED pipeline", "SUMED label"),
        ("README", "ratio 0.48", "first-screen crude ratio"),
        ("README", "0.58 to 0.67", "first-screen LNG ratio range"),
        ("03", "3.21 x 10^12 tonne-km", "Malacca crude tonne-km"),
        ("03", "0.1257 x 10^12 tonne-km", "Malacca LNG tonne-km"),
        ("03", "7.20 x 10^12 tonne-km", "Malacca all tonne-km"),
        ("03", "7.2 trillion tonne-km", "Malacca all tonne-km trillion"),
        ("03", "0.683 x 10^12 tonne-km", "Malacca all LNG tonne-km"),
        ("README", "USA shares exclude overland Canadian crude", "USA note"),
        ("README", "3 March 2026", "4.7 date"),
        ("README", "June 2025", "2.6 date"),
        ("README", "conditional", "conditional test"),
        ("README", "full closure, no bypass", "full closure wording"),
        ("README", "Frozen trade (M1) is used", "Danish/Turkish M1 wording"),
        ("data", f"{summary['replaced_rows_listed_over_1mt']} replaced rows",
         "corrections count"),
        ("data", f"{summary['replaced_rows_all']} replaced rows in total",
         "total replaced rows"),
        ("data", f"{mys_attribution_delta:.2f} mb/d", "Malaysia attribution delta"),
        ("data", f"{summary['lng_excluded_rows']} excluded rows", "LNG exclusions count"),
        ("data", f"{summary['malaysia_own_export_cap_mt']:.1f} Mt", "Malaysia cap"),
        ("data", f"{baseline['mys_attribution_effect_2024']['mys_chn_2024_mt']:.2f} Mt",
         "Malaysia-China 2024 flow"),
        ("data", f"{baseline['mys_attribution_effect_2024']['extra_mt_2024']:.2f} Mt",
         "unattributed extra"),
        ("data", f"{baseline['sau_hormuz_2024']['modeled_mbd']:.2f} mb/d",
         "SAU Hormuz modeled level"),
        ("data", "Today in Energy 65504", "SAU share basis"),
        ("data", f"{baseline['meta']['panama_crude_eia_reference_mbd']:.1f} mb/d",
         "Panama crude EIA reference"),
        ("01", f"{distance['median_abs_error_pct']:.2f} %", "median distance error"),
        ("01", f"{abs(distance['worst_pair']['relative_error_pct']):.1f} %",
         "worst distance error"),
        ("01", f"{ports_summary['loading_ports']} loading", "loading port count"),
        ("01", f"{ports_summary['discharge_ports']} discharge", "discharge port count"),
        ("data", "4.84 Mt", "Turkey 2024 crude imports"),
        ("01", "1.28 mb/d", "Hormuz crude gap"),
        ("01", "1.22 Bcf/d", "Hormuz LNG gap"),
        ("01", "1.21 mb/d", "Malacca crude gap"),
        ("01", "15.26 mb/d", "Malacca Gulf case"),
        ("01", "0.78 mb/d", "Suez crude gap"),
        ("01", "2.70 mb/d", "Bab crude target"),
        ("01", "0.87 mb/d", "Danish crude gap"),
        ("01", "+0.09", "Dardanelles crude error"),
        ("01", "+0.19", "Bosporus crude error"),
        ("01", "1.71 Bcf/d", "Cape LNG gap"),
        ("01", "0.30 Bcf/d", "Panama LNG level"),
        ("01", "0.871", "2024 crude avoidance share"),
        ("01", "1.000", "2024 LNG avoidance share"),
        ("01", "upper bound", "calibrated share bound"),
        ("01", "shallow for laden VLCCs", "Sunda assumption"),
        ("01", "48.60 Mt", "Malaysia-China flow"),
        ("01", "28.60 Mt", "unattributed excess"),
        ("02", "2.6 mb/d", "pre-crisis bypass"),
        ("02", "4.7 mb/d", "after-the-fact bypass"),
        ("02", "3 March 2026", "after-the-fact date"),
        ("02", "June 2025", "pre-crisis date"),
        ("02", "full closure, no bypass", "full closure note"),
        ("02", "EU has banned most seaborne Russian crude imports", "Danish/Turkish note"),
        ("02", "Use **Frozen trade (M1)** for the Danish Straits", "M1 choice"),
        ("03", "conditional", "conditional wording"),
        ("03", "2026 EIA numbers were known to the author", "retrospective"),
        ("03", "not a blind forecast", "blind forecast"),
        ("03", "not an independent check", "not independent"),
        ("03", "2Q26 and 3Q26 are not independent", "quarters not independent"),
        ("03", "Bab el-Mandeb depends mainly on the bypass input",
         "Bab bypass dependence"),
        ("03", "follows largely by arithmetic from the Hormuz input",
         "Malacca arithmetic"),
        ("03", "consistent with Asian buyers replacing Gulf LNG with Atlantic cargoes",
         "Cape LNG wording"),
        ("03", "which M1 excludes by design and M2/M3 miss",
         "Cape LNG M1 M2 M3"),
        ("03", "M0 matches or beats every model at Danish Straits crude",
         "M0 Danish win"),
        ("03", "leave-one-chokepoint-out range", "leave-one-chokepoint-out wording"),
        ("03", "full closure, no bypass", "full closure wording"),
        ("03", "4.7 mb/d crude pipeline bypass", "Hormuz bypass row"),
        ("03", "USA shares exclude overland Canadian crude", "USA note"),
        ("03", "EU has banned most seaborne Russian crude imports since December 2022",
         "Danish M2 note"),
        ("03", "Use Frozen trade (M1) for the Danish and Turkish Straits",
         "M1 choice"),
        ("03", "extra distance", "Malacca extra distance"),
        ("03", "tonne-km", "tonne-km"),
        ("03", "Demand response and stock draws", "reasons"),
        ("03", "Higher non-Gulf output", "reasons"),
        ("03", "Sanctions and trade-policy changes", "reasons"),
        ("03", "AIS gaps and measurement", "reasons"),
        ("03", "no single EU-27", "EU days cover"),
        ("03", "includes commercial stocks", "China stocks"),
        ("04", "Jamnagar", "p3 hub"),
        ("04", "Kaohsiung", "p-center hub"),
        ("04", "Natural Earth coastline", "hub map coastline"),
        ("04", "distance only", "distance only"),
        ("04", "not probabilities", "average weight note"),
        ("04", "40,000 km", "penalty"),
        ("api", "load_trade_matrix", "API matrix"),
        ("api", "route(", "API route"),
        ("api", "route_for_product", "API product route"),
        ("api", "PRECOMPUTED_CLOSED_SETS", "API precomputed"),
        ("api", "bab_el_mandeb", "API chokepoint"),
        ("api", "danish_straits", "API chokepoint"),
    ]
    for channel, token, label in checks:
        if token not in channels[channel]:
            raise AssertionError(
                f"missing checked value in {channel} for {label}: {token!r}"
            )

    # Conversion constants and worked numbers in basics.
    basics_flat = flat(basics_text)
    for token in ("7.33", "48.0", "366", "0.498", "0.131"):
        if token not in basics_flat:
            raise AssertionError(f"basics page is missing {token!r}")

    # Key figure and hub figure exist.
    for rel in ("img/disruption_2026_predicted_vs_observed.png",
                "img/scenario_exposure_heatmap.png", "img/reserve_hubs.png",
                "img/baseline_2024.png"):
        if not (DOCS / rel).exists():
            raise AssertionError(f"figure is missing: {rel}")

    # Required public wording for the test was corrected and key result files
    # agree with the claims above.
    public_text = " ".join(
        (readme_text + doc2 + doc3 + (DOCS / "01_sea_routes.md").read_text(encoding="utf-8")
         + (DOCS / "api.md").read_text(encoding="utf-8")).split()
    )
    if "Suez Canal (summed)" in public_text:
        raise AssertionError("stale Suez Canal (summed) label remains")
    if "pre-2026 sources" in " ".join((doc2 + doc3 + readme_text).split()):
        raise AssertionError("stale pre-2026 sources wording remains")
    if assumptions.get("retrospective_warning", "").find("2.6 mb/d") < 0:
        raise AssertionError("assumptions warning is missing the 2.6 mb/d case")
    if "3 March 2026" not in assumptions.get("retrospective_warning", ""):
        raise AssertionError("assumptions warning is missing the 4.7 mb/d date")
    if m0_crude["mae"] == "" or best_crude_26["mae"] == "":
        raise AssertionError("metrics rows are incomplete")
    # Check headline ratio arithmetic from the result files.
    ratio = float(best_crude_26["mae"]) / float(best_crude_26["m0_mae"])
    if abs(ratio - float(best_crude_26["ratio_to_m0"])) > 1e-6:
        raise AssertionError("headline ratio is inconsistent with metrics")


def main() -> None:
    check_marked_tables()
    check_docs()
    print("Documented tables and headline numbers match results/.")


if __name__ == "__main__":
    main()
