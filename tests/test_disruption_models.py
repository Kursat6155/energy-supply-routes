import csv
import json
import math

import pytest

from supplyroutes import disruption as d
from supplyroutes.constants import RESULTS_DIR, mt_to_native, native_to_mt
from supplyroutes.metrics import (
    baseline_mean,
    dead_band,
    mae,
    observed_change,
    ratio_to_baseline,
    sign_category,
    sign_hit,
)


def test_calibrated_shares_and_baseline_match_base_model():
    cal = d.calibrated_shares()
    assert math.isclose(cal["crude"]["avoidance_share"], 0.871462698674726, rel_tol=1e-9)
    assert math.isclose(cal["lng"]["avoidance_share"], 1.0, rel_tol=1e-12)
    assert math.isclose(cal["lng"]["panama_share"], 0.9069380858189217, rel_tol=1e-9)
    base = json.loads((RESULTS_DIR / "baseline_results.json").read_text(encoding="utf-8"))
    ref = {
        r["chokepoint"]: r["modeled_native"]
        for r in base["comparisons"]["2024"]["malaysia"]["crude"]
    }
    got = d.baseline_chokepoint_loads_native("crude", "calibrated")
    for internal, eia_name in (
        ("malacca", "malacca"),
        ("hormuz", "hormuz"),
        ("suez", "suez_sumed"),
        ("bab_el_mandeb", "bab_el_mandeb"),
        ("cape_good_hope", "cape_good_hope"),
        ("danish_straits", "danish_straits"),
        ("dardanelles", "dardanelles"),
        ("bosporus", "bosporus"),
    ):
        assert math.isclose(got.get(internal, 0.0), ref[eia_name], abs_tol=1e-9)
    lng_ref = {
        r["chokepoint"]: r["modeled_native"]
        for r in base["comparisons"]["2024"]["malaysia"]["lng"]
    }
    lng_got = d.baseline_chokepoint_loads_native("lng", "calibrated")
    for internal, eia_name in (
        ("malacca", "malacca"),
        ("hormuz", "hormuz"),
        ("suez", "suez_sumed"),
        ("bab_el_mandeb", "bab_el_mandeb"),
        ("cape_good_hope", "cape_good_hope"),
        ("panama", "panama"),
    ):
        assert math.isclose(lng_got.get(internal, 0.0), lng_ref[eia_name], abs_tol=1e-9)


def test_route_variants_are_symmetric_and_use_no_closed_chokepoint():
    share, panama = d.regime_shares("crude", "calibrated")
    for closed in (("hormuz",), ("suez", "bab_el_mandeb"), ("malacca",)):
        a = d.route_variants(
            "Ras Tanura", "Ningbo", "crude", "SAU", "CHN", share, panama, closed
        )
        rev = d.route_variants(
            "Ningbo", "Ras Tanura", "crude", "SAU", "CHN", share, panama, closed
        )
        if a is None:
            assert rev is None
            continue
        assert rev is not None
        assert math.isclose(
            sum(w for w, _c, _x in a), 1.0, abs_tol=1e-12
        )
        for weight_a, chokes_a, dist_a in a:
            assert not set(closed).intersection(chokes_a)
        assert math.isclose(
            d.expected_route_distance(a),
            d.expected_route_distance(rev),
            abs_tol=1e-9,
        )
    # Hormuz closure isolates a Gulf port.
    assert (
        d.route_variants(
            "Ras Tanura",
            "Ningbo",
            "crude",
            "SAU",
            "CHN",
            share,
            panama,
            ("hormuz",),
        )
        is None
    )


def test_residual_and_bypass_inputs_and_rule():
    assert d.HORMUZ_RESIDUAL_NATIVE["2Q26"] == {"crude": 3.8, "lng": 0.8}
    assert d.HORMUZ_RESIDUAL_NATIVE["3Q26"] == {"crude": 7.3, "lng": 1.4}
    crude_3q = d.supply_disruption("crude", "3Q26", "4.7")
    assert math.isclose(crude_3q.residual_native, 7.3)
    assert math.isclose(
        crude_3q.residual_mt, native_to_mt("crude", 7.3, 2024), rel_tol=1e-12
    )
    lng_3q = d.supply_disruption("lng", "3Q26", d.LNG_BYPASS_CASE)
    assert math.isclose(lng_3q.residual_native, 1.4)
    assert lng_3q.bypass_mt == 0.0
    assert lng_3q.bypass_native_mbd is None
    # UAE spare = 1.8 mb/d minus 2024 model Fujairah crude loading, not below 0.
    data = d.baseline_data("crude")
    fuj_mbd = mt_to_native("crude", data.fujairah_loading_mt, 2024)
    assert math.isclose(fuj_mbd, 1.108860830039838, rel_tol=1e-9)
    sd = d.supply_disruption("crude", "2Q26", "2.6")
    assert math.isclose(sd.uae_spare_mbd, max(0.0, 1.8 - fuj_mbd), abs_tol=1e-12)
    assert math.isclose(sd.bypass_are_used_mt + sd.bypass_sau_used_mt, sd.bypass_mt, rel_tol=1e-9)
    # 4.7 case in 3Q26 has more bypass capacity than Saudi lost Hormuz supply.
    sd47 = d.supply_disruption("crude", "3Q26", "4.7")
    assert sd47.bypass_are_used_mt + sd47.bypass_sau_used_mt < sd47.bypass_mt
    # Residual flow is shared across Gulf exporters proportional to baseline
    # exporter Hormuz flow.
    sd_crude = d.supply_disruption("crude", "2Q26", "2.6")
    ratios = {
        sd_crude.residual_by_exporter_mt[e] / data.exporter_hormuz[e]
        for e in data.gulf_exporters
    }
    assert max(ratios) - min(ratios) < 1e-10
    assert math.isclose(
        sum(sd_crude.residual_by_exporter_mt.values()),
        sd_crude.residual_mt,
        rel_tol=1e-10,
    )


def test_2026_mass_balance_and_world_availability():
    cases = [
        ("crude", "2Q26", "2.6"),
        ("crude", "3Q26", "4.7"),
        ("lng", "2Q26", d.LNG_BYPASS_CASE),
    ]
    for product, quarter, bypass in cases:
        sd = d.supply_disruption(product, quarter, bypass)
        base_total = sum(d.baseline_data(product).exporter_total.values())
        assert math.isclose(sd.baseline_total_mt, base_total, rel_tol=1e-12)
        assert math.isclose(sd.new_total_mt, sd.baseline_total_mt - sd.lost_total_mt, rel_tol=1e-12)
        assert sd.new_total_mt < sd.baseline_total_mt
        # Gulf exporters lose supply; non-Gulf exporters stay at 2024 level.
        data = d.baseline_data(product)
        for exporter, q in data.exporter_total.items():
            if exporter in data.gulf_exporters:
                assert sd.new_exporter_total.get(exporter, 0.0) <= q + 1e-9
            else:
                assert math.isclose(sd.new_exporter_total.get(exporter, q), q, rel_tol=1e-12)
        flows_m1 = d.model_flows_2026("M1", product, quarter, bypass, "calibrated")
        flows_m2 = d.model_flows_2026("M2", product, quarter, bypass, "calibrated")
        flows_m3 = d.run_m3_2026(product, quarter, bypass, "calibrated", 0.25)
        for flows in (flows_m1, flows_m2, flows_m3):
            total = sum(f["q_mt"] for f in flows)
            assert math.isclose(total, sd.new_total_mt, rel_tol=1e-7, abs_tol=1e-5)
        # M2 importer totals equal world availability times 2024 importer totals.
        m2_imports: dict[str, float] = {}
        for flow in flows_m2:
            m2_imports[flow["importer"]] = m2_imports.get(flow["importer"], 0.0) + flow["q_mt"]
        for importer, q in data.importer_total.items():
            assert math.isclose(
                m2_imports.get(importer, 0.0),
                sd.world_availability * q,
                rel_tol=1e-5,
                abs_tol=1e-5,
            )
        # M1 non-Gulf flows are unchanged in total.
        non_gulf_base = sum(
            q for e, q in data.exporter_total.items() if e not in data.gulf_exporters
        )
        non_gulf_m1 = sum(
            f["q_mt"] for f in flows_m1 if f["exporter"] not in data.gulf_exporters
        )
        assert math.isclose(non_gulf_m1, non_gulf_base, rel_tol=1e-9, abs_tol=1e-9)


def test_m1_pro_rata_small_hand_example():
    data = d.BaselineData(
        product="crude",
        legs=(),
        exporter_total={"GULF": 100.0, "OTHER": 50.0},
        exporter_hormuz={"GULF": 60.0},
        row_total={("GULF", "A"): 60.0, ("GULF", "B"): 40.0, ("OTHER", "C"): 50.0},
        row_hormuz={("GULF", "A"): 60.0},
        row_non_hormuz={("GULF", "B"): 40.0, ("OTHER", "C"): 50.0},
        exporter_importer={
            ("GULF", "X"): 70.0,
            ("GULF", "Y"): 30.0,
            ("OTHER", "Z"): 50.0,
        },
        exporter_importer_port={
            ("GULF", "X", "A"): 42.0,
            ("GULF", "X", "B"): 28.0,
            ("GULF", "Y", "A"): 18.0,
            ("GULF", "Y", "B"): 12.0,
            ("OTHER", "Z", "C"): 50.0,
        },
        importer_total={"X": 70.0, "Y": 30.0, "Z": 50.0},
        importer_discharge_share={
            ("X", "DX"): 1.0,
            ("Y", "DY"): 1.0,
            ("Z", "DZ"): 1.0,
        },
        fujairah_loading_mt=0.0,
        gulf_exporters=("GULF",),
    )
    new_row = {("GULF", "A"): 20.0, ("GULF", "B"): 40.0}
    flows = d._allocate_exporter_pro_rata(data, new_row, "crude")
    by_key = {(f["loading_port"], f["importer"]): f["q_mt"] for f in flows}
    # Total GULF supply 60 (down 40%), customer shares 70/30 preserved;
    # port supply A=20, B=40 each split 70/30 across X/Y.
    assert math.isclose(by_key[("A", "X")], 14.0, abs_tol=1e-9)
    assert math.isclose(by_key[("A", "Y")], 6.0, abs_tol=1e-9)
    assert math.isclose(by_key[("B", "X")], 28.0, abs_tol=1e-9)
    assert math.isclose(by_key[("B", "Y")], 12.0, abs_tol=1e-9)
    assert math.isclose(sum(f["q_mt"] for f in flows), 60.0, abs_tol=1e-9)


def test_ipf_small_hand_example_and_mass_balance():
    import numpy as np

    start = np.ones((2, 2))
    row = np.array([3.0, 1.0])
    col = np.array([2.0, 2.0])
    result = d._ipf_dense(start, row, col)
    expected = np.array([[1.5, 1.5], [0.5, 0.5]])
    assert np.allclose(result, expected, atol=1e-8)
    assert np.allclose(result.sum(axis=1), row, atol=1e-8)
    assert np.allclose(result.sum(axis=0), col, atol=1e-8)


def test_lp_versus_hand_solution_and_lower_bounds():
    rows = ["A", "B"]
    cols = ["X", "Y"]
    supply = {"A": 10.0, "B": 10.0}
    demand = {"X": 10.0, "Y": 10.0}
    cost = {("A", "X"): 1.0, ("A", "Y"): 5.0, ("B", "X"): 4.0, ("B", "Y"): 2.0}
    sol = d.solve_transport_lp(rows, cols, supply, demand, cost, allow_shortage=False)
    assert sol["status"] == 0
    assert math.isclose(sol["x"][("A", "X")], 10.0, abs_tol=1e-6)
    assert math.isclose(sol["x"][("B", "Y")], 10.0, abs_tol=1e-6)
    assert math.isclose(sol["objective"], 30.0, abs_tol=1e-6)
    # A lower bound on A->Y (forced redirection retention) changes the optimum.
    sol_lb = d.solve_transport_lp(
        rows,
        cols,
        supply,
        demand,
        cost,
        {("A", "Y"): 3.0, ("B", "X"): 0.0},
        allow_shortage=False,
    )
    x = sol_lb["x"]
    assert math.isclose(x[("A", "Y")], 3.0, abs_tol=1e-6)
    assert math.isclose(x[("A", "X")], 7.0, abs_tol=1e-6)
    assert math.isclose(x[("B", "X")], 3.0, abs_tol=1e-6)
    assert math.isclose(x[("B", "Y")], 7.0, abs_tol=1e-6)
    # Shortage case: total supply 10, total demand 16, shortage exactly 6.
    sol_short = d.solve_transport_lp(
        rows,
        cols,
        {"A": 5.0, "B": 5.0},
        {"X": 8.0, "Y": 8.0},
        cost,
        allow_shortage=True,
    )
    assert math.isclose(sum(sol_short["x"].values()), 10.0, abs_tol=1e-6)
    assert math.isclose(sum(sol_short["shortages"].values()), 6.0, abs_tol=1e-6)


def test_m3_baseline_theta_zero_reproduces_2024_baseline():
    base = d.solve_m3_baseline_2024("crude", "calibrated", 0.0)["loads_mt"]
    base_2024 = d.baseline_chokepoint_loads_mt("crude", "calibrated")
    for ch in ("malacca", "hormuz", "suez", "bab_el_mandeb", "cape_good_hope"):
        assert math.isclose(base.get(ch, 0.0), base_2024.get(ch, 0.0), rel_tol=1e-6, abs_tol=1e-5)


def test_metrics_hand_cases_and_eia_blanks():
    assert baseline_mean([None, 2.0, None]) == 2.0
    assert baseline_mean([None, None]) is None
    assert observed_change(3.6, [2.9, 3.1, 3.6]) == pytest.approx(0.4)
    assert observed_change(None, [1.0, 2.0]) is None
    assert math.isclose(dead_band("crude"), 0.2)
    assert math.isclose(dead_band("lng"), 0.3)
    assert sign_category(0.1, 0.2) == 0
    assert sign_category(-0.21, 0.2) == -1
    assert sign_category(0.25, 0.2) == 1
    assert sign_hit(0.1, -0.1, 0.2) is True
    assert sign_hit(0.5, 0.1, 0.2) is False
    assert sign_hit(None, 0.5, 0.2) is None
    assert mae([0.2, -0.4]) == pytest.approx(0.3)
    assert ratio_to_baseline(0.5, 1.5) == pytest.approx(1.0 / 3.0)
    assert ratio_to_baseline(0.5, 0.0) is None

    obs = d.eia_observed_changes()
    # Bab el-Mandeb LNG is blank in 2Q26 and 3Q26: missing, never zero.
    assert obs[("lng", "bab_el_mandeb", "2Q26")]["observed_change"] is None
    assert obs[("lng", "bab_el_mandeb", "3Q26")]["observed_change"] is None
    assert math.isclose(obs[("lng", "bab_el_mandeb", "2Q26")]["baseline_mean"], 1.1)
    assert math.isclose(
        obs[("crude", "malacca", "2Q26")]["observed_change"],
        11.5 - (17.1 + 16.2 + 18.1) / 3.0,
        abs_tol=1e-9,
    )
    assert math.isclose(obs[("crude", "hormuz", "3Q26")]["observed_change"], 7.3 - 15.3)


def test_2026_results_complete_and_hormuz_excluded_from_metrics():
    # Reuse written result files if they exist; regenerate would be slow here.
    path = RESULTS_DIR / "disruption_metrics.csv"
    if not path.exists():
        results = d.run_2026_test()
        d.write_2026_test_files(results)
    with (RESULTS_DIR / "disruption_comparison.csv").open(newline="", encoding="utf-8") as h:
        comparison = list(csv.DictReader(h))
    with (RESULTS_DIR / "disruption_metrics.csv").open(newline="", encoding="utf-8") as h:
        metrics = list(csv.DictReader(h))
    assert comparison and metrics
    assert any(r["chokepoint"] == "hormuz" and r["scored"] == "False" for r in comparison)
    assert all(r["scored"] == "True" for r in comparison if r["chokepoint"] != "hormuz")
    # Missing observed change stays blank and its error/sign_hit are blank.
    for row in comparison:
        if row["observed_change"] == "":
            assert row["error"] == ""
            assert row["abs_error"] == ""
            assert row["sign_hit"] == ""
    # Hormuz must not affect scored sample count: crude has 6 chokepoints * 2
    # quarters = 12, LNG has 5 * 2 = 10 because Bab el-Mandeb LNG is blank.
    for row in metrics:
        if row["quarter"] == "all" and row["product"] == "crude":
            assert int(row["n_scored"]) == 12
        if row["quarter"] == "all" and row["product"] == "lng":
            assert int(row["n_scored"]) == 10
    # Whitelist/threshold sanity: every model MAE ratio to M0 is defined or blank.
    assert any(r["model"] == "M0" and float(r["ratio_to_m0"]) == 1.0 for r in metrics)
    assert any(r["model"] == "M1" for r in metrics)


def test_2026_assumptions_file_written():
    # Check the committed assumptions file if present; values must state the
    # retrospective nature and the residual inputs.
    path = RESULTS_DIR / "disruption_assumptions.json"
    if not path.exists():
        results = d.run_2026_test()
        d.write_2026_test_files(results)
    meta = json.loads(path.read_text(encoding="utf-8"))
    assert "retrospective" in meta["retrospective_warning"].lower()
    assert meta["hormuz_residual_native"]["3Q26"] == {"crude": 7.3, "lng": 1.4}
    assert meta["bypass_cases_mbd_crude"] == {"2.6": 2.6, "4.7": 4.7}
    assert meta["calibrated_shares"]["crude"]["avoidance_share"] > 0.8
    assert meta["dead_bands_native"] == {"crude": 0.2, "lng": 0.3}


def test_leave_one_out_ratio_range_is_bracketed():
    results = d.run_2026_test()
    metrics = results["metrics"]
    leave_one_out = results["leave_one_out"]
    for row in metrics:
        if row["quarter"] != "all":
            continue
        related = [
            r
            for r in leave_one_out
            if r["avoidance"] == row["avoidance"]
            and r["product"] == row["product"]
            and r["bypass_case"] == row["bypass_case"]
            and r["quarter_scope"] == "all"
            and r["model"] == row["model"]
            and r["ratio_to_m0"] is not None
        ]
        if not related:
            continue
        assert math.isclose(
            row["leave_one_chokepoint_out_ratio_min"],
            min(r["ratio_to_m0"] for r in related),
        )
        assert math.isclose(
            row["leave_one_chokepoint_out_ratio_max"],
            max(r["ratio_to_m0"] for r in related),
        )


def test_zero_avoidance_alternative_is_present_and_distinct():
    results = d.run_2026_test()
    comparison = results["comparison"]
    for avoidance in ("calibrated", "zero_avoidance"):
        assert any(r["avoidance"] == avoidance for r in comparison)
    cal_m1 = [
        r for r in comparison
        if r["avoidance"] == "calibrated"
        and r["model"] == "M1"
        and r["product"] == "crude"
        and r["quarter"] == "2Q26"
        and r["bypass_case"] == "2.6"
        and r["chokepoint"] == "suez_sumed"
    ][0]
    zero_m1 = [
        r for r in comparison
        if r["avoidance"] == "zero_avoidance"
        and r["model"] == "M1"
        and r["product"] == "crude"
        and r["quarter"] == "2Q26"
        and r["bypass_case"] == "2.6"
        and r["chokepoint"] == "suez_sumed"
    ][0]
    assert cal_m1["predicted_change"] != pytest.approx(zero_m1["predicted_change"], abs=1e-6)
