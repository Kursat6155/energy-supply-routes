import csv
import math

from supplyroutes import disruption as d
from supplyroutes import exposure as ex
from supplyroutes import scenarios as sc
from supplyroutes.constants import RESULTS_DIR


def test_stock_loading_and_eu_notes():
    stocks = ex.load_strategic_stocks()
    assert stocks["CHN"]["million_barrels"] == 1397.0
    assert stocks["USA"]["million_barrels"] == 413.0
    assert stocks["JPN"]["million_barrels"] == 263.0
    assert stocks["KOR"]["million_barrels"] == 79.0
    assert stocks["IND"]["million_barrels"] == 21.0
    # No single EU27 entry exists in the source table.
    assert "EU27" not in stocks
    assert "EU-27" in ex.DAYS_COVER_NOTES["EU27"]
    assert "commercial" in ex.DAYS_COVER_NOTES["CHN"]


def test_eu27_excludes_intra_eu_trade():
    eu_flow = {
        "product": "crude",
        "exporter": "NLD",
        "importer": "DEU",
        "loading_port": "Rotterdam",
        "discharge_port": "Hamburg",
        "q_mt": 1.0,
    }
    assert not ex.region_includes_flow(eu_flow, "EU27", ex.EU27_ISO3)
    non_eu = dict(eu_flow, exporter="SAU")
    assert ex.region_includes_flow(non_eu, "EU27", ex.EU27_ISO3)
    cn_flow = dict(eu_flow, exporter="NLD", importer="CHN")
    assert ex.region_includes_flow(cn_flow, "CHN", frozenset({"CHN"}))
    # Check the baseline EU27 number equals external-only sum.
    base_eu = 0.0
    for leg in d.base_legs("crude"):
        if leg["importer"] in ex.EU27_ISO3 and leg["exporter"] not in ex.EU27_ISO3:
            base_eu += float(leg["q_mt"])
    for leg in d.base_legs("lng"):
        if leg["importer"] in ex.EU27_ISO3 and leg["exporter"] not in ex.EU27_ISO3:
            base_eu += float(leg["q_mt"])
    rows = sc.run_scenarios()["exposure"]
    eu_row = next(
        r
        for r in rows
        if r["scenario"] == "hormuz"
        and r["model"] == "M1"
        and r["region"] == "EU27"
        and r["product"] == "both"
    )
    assert math.isclose(eu_row["baseline_imports_mt"], base_eu, rel_tol=1e-9, abs_tol=1e-6)


def test_exposure_rows_have_expected_metrics_and_flags():
    rows = sc.run_scenarios()["exposure"]
    assert rows
    assert {r["region"] for r in rows} == {"EU27", "CHN", "USA", "IND", "JPN", "KOR"}
    assert {r["model"] for r in rows} == {"M1", "M2"}
    assert {r["product"] for r in rows} == {"crude", "lng", "both"}
    for row in rows:
        assert row["baseline_imports_mt"] >= 0
        if row["exposed_share"] is not None:
            assert 0.0 <= row["exposed_share"] <= 1.0 + 1e-9
        for key in ("supplier_hhi_baseline", "supplier_hhi_scenario"):
            if row[key] is not None:
                assert 0.0 <= row[key] <= 1.0 + 1e-12
        assert row["volume_lost_mt"] >= -1e-6
        if row["product"] == "crude":
            if row["region"] == "EU27":
                assert row["days_of_cover_4q25"] is None
                assert "EU-27" in row["days_of_cover_note"]
            elif row["region"] == "CHN":
                assert "commercial" in row["days_of_cover_note"]
        else:
            assert row["days_of_cover_4q25"] is None
    hormuz = next(
        r
        for r in rows
        if r["scenario"] == "hormuz"
        and r["model"] == "M1"
        and r["region"] == "JPN"
        and r["product"] == "crude"
    )
    assert hormuz["days_of_cover_4q25"] is not None
    assert hormuz["days_of_cover_4q25"] > 0
    # Japan's 4Q25 stock is 263 million barrels; days must equal stock / mb/d.
    lost_mbd = hormuz["volume_lost_mt"] * 7.33 / 366.0
    assert math.isclose(
        hormuz["days_of_cover_4q25"], 263.0 / lost_mbd, rel_tol=1e-9
    )


def test_exposure_written_file_and_metadata():
    results = sc.run_scenarios()
    path = RESULTS_DIR / "exposure_by_country.csv"
    if not path.exists():
        sc.write_scenario_files(results)
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(sc.SCENARIOS) * 2 * 6 * 3
    assert "days_of_cover_4q25" in rows[0]
    assert "model_label" in rows[0]
    assert {r["model_label"] for r in rows} == {"Frozen trade (M1)", "Shared shortage (M2)"}
    assert any(r["days_of_cover_note"].startswith("n/a: EIA publishes no single") for r in rows)
    assert (RESULTS_DIR / "exposure_metadata.json").exists()
    # Heatmap figure exists after example run (or was committed).
    assert (RESULTS_DIR.parent / "docs" / "img" / "scenario_exposure_heatmap.png").exists()
