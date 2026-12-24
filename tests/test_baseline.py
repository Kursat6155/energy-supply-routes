import csv
import json
import math
from pathlib import Path

import pytest

from supplyroutes.baseline import CHOKEPOINT_ORDER, load_eia, eia_value
from supplyroutes.constants import RESULTS_DIR, mt_to_native, native_to_mt
from supplyroutes.data import clean_all_years

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def results():
    return json.loads((RESULTS_DIR / "baseline_results.json").read_text(encoding="utf-8"))


def test_baseline_structure_and_years(results):
    assert results["meta"]["years"] == [2022, 2023, 2024]
    assert results["meta"]["calibration_year"] == 2024
    assert results["meta"]["calibration_chokepoint"] == "bab_el_mandeb"
    assert results["meta"]["main_unattributed_case"] == "malaysia"
    for year in ("2022", "2023", "2024"):
        assert year in results["years"]
        assert year in results["comparisons"]
    assert set(results["years"]["2022"]) == {"malaysia"}
    assert set(results["years"]["2023"]) == {"malaysia"}
    assert set(results["years"]["2024"]) == {"malaysia", "gulf"}
    for year in ("2022", "2023", "2024"):
        for case in results["years"][year]:
            for product in ("crude", "lng"):
                rows = results["comparisons"][year][case][product]
                assert len(rows) == len(CHOKEPOINT_ORDER)
                assert [r["chokepoint"] for r in rows] == [c[0] for c in CHOKEPOINT_ORDER]
                for row in rows:
                    if row["eia_value"] is not None:
                        assert math.isclose(
                            row["error_native"], row["modeled_native"] - row["eia_value"],
                            abs_tol=1e-9,
                        )
                    assert math.isclose(
                        row["modeled_native"],
                        mt_to_native(product, row["modeled_mt"], int(year)),
                        rel_tol=1e-12,
                        abs_tol=1e-12,
                    )


def test_eia_loading_and_blanks():
    eia = load_eia()
    assert eia_value(eia, "hormuz", "crude", "2024") == 14.6
    assert eia_value(eia, "bab_el_mandeb", "lng", "2024") == 0.0
    assert eia_value(eia, "panama", "crude", "2024") is None
    assert eia_value(eia, "bosporus", "lng", "2024") is None
    assert eia_value(eia, "cape_good_hope", "lng", "2024") == 7.8


def test_avoidance_calibration_and_zero_historical_share(results):
    avoid = results["avoidance"]
    for year in ("2022", "2023"):
        for product in ("crude", "lng"):
            entry = avoid[year][f"malaysia_{product}"]
            assert entry["avoidance_share"] == 0.0
    crude = avoid["2024"]["malaysia_crude"]
    assert 0.0 < crude["avoidance_share"] < 1.0
    assert math.isclose(crude["avoidance_share"], 0.871462698674726, rel_tol=1e-6)
    assert math.isclose(
        crude["avoidance_share"],
        (crude["default_bab_mt"] - crude["target_bab_mt"])
        / crude["eligible_non_russian_bab_mt"],
        rel_tol=1e-9,
    )
    assert crude["avoidance_bound_hit"] is False
    target = native_to_mt("crude", eia_value(load_eia(), "bab_el_mandeb", "crude", "2024"), 2024)
    assert math.isclose(crude["target_bab_mt"], target, rel_tol=1e-12)
    # The calibrated Bab value reproduces the EIA target (not a prediction).
    row = next(r for r in results["comparisons"]["2024"]["malaysia"]["crude"]
               if r["chokepoint"] == "bab_el_mandeb")
    assert math.isclose(row["modeled_native"], 2.7, abs_tol=1e-6)
    assert math.isclose(
        results["years"]["2024"]["malaysia"]["crude"]["loads_mt"]["bab_el_mandeb"],
        target,
        rel_tol=1e-9,
    )
    lng = avoid["2024"]["malaysia_lng"]
    assert lng["avoidance_share"] == 1.0
    assert lng["avoidance_bound_hit"] is True
    lng_row = next(r for r in results["comparisons"]["2024"]["malaysia"]["lng"]
                   if r["chokepoint"] == "bab_el_mandeb")
    assert lng_row["modeled_native"] == 0.0
    # Gulf and Malaysia cases have identical liquefied-natural-gas results in 2024.
    assert results["avoidance"]["2024"]["gulf_lng"]["avoidance_share"] == 1.0


def test_malaysia_attribution_effect(results):
    effect = results["mys_attribution_effect_2024"]
    assert math.isclose(effect["mys_chn_2024_mt"], 48.595, abs_tol=0.01)
    assert math.isclose(effect["extra_mt_2024"], effect["mys_chn_2024_mt"] - 20.0, abs_tol=1e-12)
    assert math.isclose(effect["extra_mt_2024"], 28.595, abs_tol=0.01)
    for ch in ("hormuz", "malacca"):
        entry = effect["chokepoints"][ch]
        assert math.isclose(
            entry["delta_gulf_minus_malaysia_mbd"],
            entry["gulf_mbd"] - entry["malaysia_mbd"],
            abs_tol=1e-9,
        )
        assert math.isclose(entry["delta_gulf_minus_malaysia_mbd"], 0.5727, abs_tol=0.002)
    # Only Hormuz and Malacca change.
    for ch, entry in effect["chokepoints"].items():
        if ch not in ("hormuz", "malacca"):
            assert math.isclose(entry["delta_gulf_minus_malaysia_mbd"], 0.0, abs_tol=1e-12)
    # Both cases are present in the 2024 comparison table.
    assert (
        results["comparisons"]["2024"]["malaysia"]["crude"]
        != results["comparisons"]["2024"]["gulf"]["crude"]
    )


def test_baseline_mass_balance(results):
    cleaned = clean_all_years()
    for year in ("2022", "2023", "2024"):
        flow_total = sum(f["q_mt"] for f in cleaned[int(year)].flows)
        for case, products in results["years"][year].items():
            for product, entry in products.items():
                assert math.isclose(
                    entry["total_clean_mt"],
                    entry["total_seaborne_mt"] + entry["total_overland_mt"],
                    rel_tol=1e-12,
                )
            crude = products["crude"]
            lng = products["lng"]
            assert math.isclose(
                crude["total_clean_mt"] + lng["total_clean_mt"], flow_total, rel_tol=1e-12
            )
    assert 2200 < results["years"]["2024"]["malaysia"]["crude"]["total_clean_mt"] < 2300
    assert 350 < results["years"]["2024"]["malaysia"]["lng"]["total_clean_mt"] < 375
    # Overland share includes Canada-USA pipeline and Russian pipeline exports.
    assert results["years"]["2024"]["malaysia"]["crude"]["total_overland_mt"] > 200


def test_baseline_csv_tables_match_json(results):
    with (RESULTS_DIR / "baseline_table.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 4 * 2 * 12  # 4 year-case combinations * 2 products * 12 links
    with (RESULTS_DIR / "avoidance_calibration.csv").open(newline="", encoding="utf-8") as handle:
        avoidance_rows = list(csv.DictReader(handle))
    assert len(avoidance_rows) == 8  # 2022-2024 malaysia + 2024 gulf, 2 products each
    with (RESULTS_DIR / "mys_attribution_effect.csv").open(newline="", encoding="utf-8") as handle:
        mys_rows = list(csv.DictReader(handle))
    assert len(mys_rows) == len(CHOKEPOINT_ORDER)
    assert (RESULTS_DIR / "route_cache.json").exists()
    cache = json.loads((RESULTS_DIR / "route_cache.json").read_text(encoding="utf-8"))
    assert len(cache) > 1000
    assert "Ras Tanura|Ningbo|-" in cache


def test_closed_chokepoint_route_cache_avoids_closed():
    cache = json.loads((RESULTS_DIR / "route_cache.json").read_text(encoding="utf-8"))
    key = "Ras Tanura|Rotterdam|bab_el_mandeb,suez"
    assert key in cache
    assert cache[key]["reachable"] is True
    assert "bab_el_mandeb" not in cache[key]["chokepoints"]
    assert "suez" not in cache[key]["chokepoints"]
    assert "cape_good_hope" in cache[key]["chokepoints"]


def test_long_haul_crude_suez_rule(results):
    from supplyroutes.routing import crude_long_haul_avoids_suez

    for exporter, importer in [
        ("USA", "CHN"),
        ("BRA", "IND"),
        ("CHN", "USA"),
        ("NGA", "IND"),
        ("SAU", "USA"),
    ]:
        assert crude_long_haul_avoids_suez(exporter, importer)
    for exporter, importer in [
        ("SAU", "NLD"),
        ("IRQ", "ITA"),
        ("RUS", "IND"),
        ("KAZ", "KOR"),
        ("USA", "DEU"),
        ("SAU", "CHN"),
    ]:
        assert not crude_long_haul_avoids_suez(exporter, importer)
    # 2022 and 2023 are now close to EIA after the rule, with zero avoidance.
    for year, eia_bab in (("2022", 4.0), ("2023", 4.7)):
        row = next(
            r for r in results["comparisons"][year]["malaysia"]["crude"]
            if r["chokepoint"] == "bab_el_mandeb"
        )
        assert abs(row["error_native"]) < 0.15
        assert math.isclose(row["eia_value"], eia_bab)


def test_suez_bab_decomposition_file():
    with (RESULTS_DIR / "suez_bab_decomposition.csv").open(newline="", encoding="utf-8") as h:
        rows = list(csv.DictReader(h))
    assert rows
    assert set(r["year"] for r in rows) == {"2022", "2023"}
    crude_suez = [
        r for r in rows
        if r["product"] == "crude" and r["chokepoint"] == "suez"
    ]
    assert crude_suez
    by_key = {
        (r["year"], r["origin_region"], r["destination_region"]): float(r["q_mt"])
        for r in crude_suez
    }
    assert by_key[("2022", "Americas", "Asia-Pacific")] > 90.0
    assert by_key[("2023", "Americas", "Asia-Pacific")] > 90.0
    assert by_key[("2022", "Gulf", "Americas")] > 25.0
    assert by_key[("2023", "Gulf", "Americas")] > 25.0
    # Gulf -> Europe keeps Suez and is a large share.
    assert by_key[("2022", "Gulf", "Europe/Mediterranean")] > 60.0


def test_baseline_table_has_no_shifted_blank_cells():
    with (RESULTS_DIR / "baseline_table.csv").open(newline="", encoding="utf-8") as h:
        reader = csv.reader(h)
        header = next(reader)
        rows = list(reader)
    assert header[-2:] == ["abs_error_native", "matched_to_eia"]
    assert "eia_metric" in header
    metric_col = header.index("eia_metric")
    eia_col = header.index("eia_value")
    matched_col = header.index("matched_to_eia")
    for row in rows:
        assert len(row) == len(header)
        assert row[metric_col] in ("mbd", "bcfd")
        assert row[matched_col] in ("True", "False")
        if row[eia_col] == "":
            assert row[matched_col] == "False"
            for col_name in ("error_native", "error_pct", "abs_error_native"):
                assert row[header.index(col_name)] == ""
        else:
            assert row[matched_col] == "True"
            assert float(row[header.index("error_native")]) is not None


def test_panama_and_sunda_product_rules(results):
    for year in ("2022", "2023", "2024"):
        crude_rows = {
            r["chokepoint"]: r
            for r in results["comparisons"][year]["malaysia"]["crude"]
        }
        assert crude_rows["panama"]["modeled_native"] == 0.0
        assert crude_rows["sunda"]["modeled_native"] == 0.0
        assert results["avoidance"][year]["malaysia_crude"]["panama_avoidance_share"] == 0.0
    lng_2024 = results["avoidance"]["2024"]["malaysia_lng"]
    assert lng_2024["panama_target_bcfd"] == 0.3
    assert lng_2024["panama_share_is_calibration"] is True
    assert math.isclose(lng_2024["modeled_panama_native"], 0.3, abs_tol=1e-9)
    share_2024 = lng_2024["panama_avoidance_share"]
    assert math.isclose(share_2024, 0.9069380858189217, rel_tol=1e-9)
    for year in ("2022", "2023"):
        elem = results["avoidance"][year]["malaysia_lng"]
        assert elem["panama_share_is_calibration"] is False
        assert math.isclose(elem["panama_avoidance_share"], share_2024, rel_tol=1e-12)
        assert elem["panama_target_bcfd"] is None


def test_are_sensitivity_and_sau_basis(results):
    rows = results["are_inside_gulf_sensitivity"]
    assert [r["are_inside_gulf_share"] for r in rows] == [0.5, 0.7, 0.9]
    assert all(r["eia_mbd"] == 14.6 for r in rows)
    assert rows[0]["hormuz_model_mbd"] < rows[1]["hormuz_model_mbd"] < rows[2]["hormuz_model_mbd"]
    sau = results["sau_hormuz_2024"]
    assert math.isclose(sau["modeled_mbd"], 5.57, abs_tol=0.01)
    assert "Today in Energy 65504" in sau["basis"]
    assert "5.5 mb/d" in sau["basis"]


def test_yanbu_red_sea_routes_use_one_side_only():
    from supplyroutes.seagraph import get_graph

    graph = get_graph()
    east = graph.route("Yanbu", "Ningbo")
    assert "bab_el_mandeb" in east.chokepoints
    assert "suez" not in east.chokepoints
    north = graph.route("Yanbu", "Rotterdam")
    assert "suez" in north.chokepoints
    assert "bab_el_mandeb" not in north.chokepoints
    through = graph.route("Ras Tanura", "Rotterdam")
    assert {"bab_el_mandeb", "suez"}.issubset(through.chokepoints)
