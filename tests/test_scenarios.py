import csv
import math

from supplyroutes import disruption as d
from supplyroutes import scenarios as sc
from supplyroutes.constants import RESULTS_DIR


def test_scenario_definitions_and_required_closures():
    assert set(sc.SCENARIOS) == {
        "hormuz",
        "malacca_open",
        "malacca_all_closed",
        "suez_bab",
        "hormuz_bab",
        "turkish_straits",
        "danish_straits",
        "panama",
    }
    for spec in sc.SCENARIOS.values():
        assert spec["closed"]
        assert spec["description"]


def test_scenario_route_cache_covers_all_queried_sets():
    raw = d._load_raw_routes()
    loading, discharge = sc._scenario_ports()
    missing = []
    for closed in sc.required_scenario_closure_sets():
        for origin in loading:
            for destination in discharge:
                key = d.cache_key(origin, destination, closed)
                if key not in raw:
                    missing.append(key)
    assert not missing[:10], f"missing scenario route keys: {missing[:5]}"


def test_scenario_models_conserve_mass_and_report_loss():
    results = sc.run_scenarios()
    for row in results["summary"]:
        assert math.isclose(
            row["lost_mt"],
            row["baseline_total_mt"] - row["scenario_total_mt"],
            rel_tol=1e-9,
            abs_tol=1e-7,
        )
        if row["world_availability"] is not None:
            assert math.isclose(
                row["world_availability"],
                row["scenario_total_mt"] / row["baseline_total_mt"],
                rel_tol=1e-9,
                abs_tol=1e-9,
            )
    # M1 and M2 have the same global lost supply when component trapping is
    # handled? They can differ because shared shortage reallocates across
    # components; every row must still have non-negative lost volume.
    for row in results["summary"]:
        assert row["lost_mt"] >= -1e-7
        assert row["scenario_total_mt"] <= row["baseline_total_mt"] + 1e-7
    by_key = {
        (r["scenario"], r["model"], r["product"]): r for r in results["summary"]
    }
    # Hormuz fully closes inside-Gulf loading ports.
    assert abs(by_key[("hormuz", "M1", "crude")]["lost_share"] - 0.339) < 0.01
    assert by_key[("hormuz", "M2", "crude")]["lost_share"] > 0.3
    # Malacca alternatives keep world sea trade reachable in this graph
    # (unnamed Indonesian passages remain represented).
    assert by_key[("malacca_open", "M1", "crude")]["lost_mt"] == 0.0
    assert by_key[("malacca_all_closed", "M1", "lng")]["lost_mt"] == 0.0
    # Suez+Bab el-Mandeb closes inside-Red-Sea Yanbu; shared shortage cannot
    # conjure the lost loading rows.
    assert by_key[("suez_bab", "M1", "crude")]["lost_mt"] > 20.0
    assert by_key[("hormuz_bab", "M1", "crude")]["lost_mt"] > by_key[
        ("hormuz", "M1", "crude")
    ]["lost_mt"]


def test_closed_chokepoint_never_carries_flow_in_scenario_results():
    results = sc.run_scenarios()
    for row in results["chokepoints"]:
        closed = set(row["closed_chokepoints"].split(";"))
        if row["chokepoint"] in closed:
            assert row["load_mt"] <= 1e-9, row
    # Also check the written table if present.
    path = RESULTS_DIR / "scenario_chokepoint_loads.csv"
    if path.exists():
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                closed = set(row["closed_chokepoints"].split(";"))
                if row["chokepoint"] in closed:
                    assert float(row["load_mt"]) <= 1e-9


def test_turkish_and_danish_straits_have_local_components():
    turkish = tuple(sorted(sc.SCENARIOS["turkish_straits"]["closed"]))
    comp = sc.sea_components(turkish)
    # Novorossiysk can still reach Constanta inside the Black Sea, but not
    # Antwerp or Rotterdam; all other loading ports can reach each other.
    assert comp["Novorossiysk"] == comp["Constanta"]
    assert comp["Novorossiysk"] != comp["Rotterdam"]
    assert comp["Antwerp"] == comp["Rotterdam"] == comp["Ras Tanura"]
    danish = tuple(sorted(sc.SCENARIOS["danish_straits"]["closed"]))
    comp_d = sc.sea_components(danish)
    assert comp_d["Primorsk"] == comp_d["Gdansk"]
    assert comp_d["Primorsk"] == comp_d["Klaipeda"]
    assert comp_d["Primorsk"] != comp_d["Rotterdam"]
    # Turkish/Danish M1 loses more than M2 because shared shortage can
    # reallocate remaining supply around the closure.
    results = sc.run_scenarios()
    by_key = {
        (r["scenario"], r["model"], r["product"]): r for r in results["summary"]
    }
    assert by_key[("turkish_straits", "M1", "crude")]["lost_mt"] > by_key[
        ("turkish_straits", "M2", "crude")
    ]["lost_mt"]
    assert by_key[("danish_straits", "M1", "crude")]["lost_mt"] > by_key[
        ("danish_straits", "M2", "crude")
    ]["lost_mt"]


def test_scenario_written_tables_match_results():
    results = sc.run_scenarios()
    path = RESULTS_DIR / "scenario_summary.csv"
    if not path.exists():
        sc.write_scenario_files(results)
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(sc.SCENARIOS) * len(sc.SCENARIO_MODELS) * 2 + 2
    main_scenarios = set(sc.SCENARIOS)
    assert {r["scenario"] for r in rows} == main_scenarios | {"hormuz_bypass47"}
    assert {r["model"] for r in rows} == {"M1", "M2"}
    assert {r["product"] for r in rows} == {"crude", "lng"}
    assert all(r["model_label"] in ("Frozen trade (M1)", "Shared shortage (M2)")
               for r in rows)
    # All main rows are full closure, no bypass; one supplementary Hormuz row
    # carries a 4.7 mb/d crude bypass with zero residual flow.
    definitions = list(csv.DictReader((RESULTS_DIR / "scenario_definitions.csv").open(
        newline="", encoding="utf-8")))
    main_defs = [r for r in definitions if r["scenario"] in main_scenarios]
    assert all("full closure, no bypass" in r["description"] for r in main_defs)
    assert all(r["full_closure_no_bypass"] == "yes" for r in main_defs)
    supp = next(r for r in rows if r["scenario"] == "hormuz_bypass47")
    supp_def = next(r for r in definitions if r["scenario"] == "hormuz_bypass47")
    assert supp["product"] == "crude" and supp_def["bypass_case_mbd_crude"] == "4.7"
    full = next(r for r in rows if r["scenario"] == "hormuz"
                and r["model"] == "M1" and r["product"] == "crude")
    assert float(supp["lost_mt"]) < float(full["lost_mt"]) - 200.0
    # M1 and M2 flows for a non-disrupting reroute scenario are baseline flows.
    flows = sc.scenario_model_flows("panama", "M2", "crude")
    assert flows
    assert all(f["q_mt"] > 0 for f in flows)


def test_malacca_closures_report_extra_distance_not_lost_volume():
    results = sc.run_scenarios()
    by_key = {(r["scenario"], r["model"], r["product"]): r
              for r in results["summary"]}
    for scenario, min_pct in (("malacca_open", 10.0), ("malacca_all_closed", 30.0)):
        row = by_key[(scenario, "M1", "crude")]
        assert row["lost_mt"] == 0.0
        assert row["extra_distance_pct"] > min_pct
        assert row["extra_tonne_km"] > 1e11
        assert row["extra_distance_pct"] > 0
    # The variant uses a crude bypass with zero residual flow.
    sd = d.supply_disruption_full_closure("crude", "4.7")
    assert sd.residual_native == 0.0
    assert sd.bypass_mt > 200.0
    baseline = d.baseline_data("crude")
    no_bypass_total = sum(baseline.exporter_total.values()) - sum(
        baseline.exporter_hormuz.values()
    )
    assert sd.new_total_mt > no_bypass_total + 200.0
    meta = __import__("json").loads((RESULTS_DIR / "exposure_metadata.json").read_text())
    assert "USA shares cover seaborne imports only" in meta["usa_note"]
    assert "EU has banned most seaborne Russian crude imports" in meta["danish_turkish_m2_note"]
    assert "full closure, no bypass" in meta["scenario_treatment"]
