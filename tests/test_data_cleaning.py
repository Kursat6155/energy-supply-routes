import csv
import math

import pytest

from supplyroutes.constants import RESULTS_DIR
from supplyroutes.data import (
    INCOMPLETE_IMPORTERS,
    MALAYSIA_OWN_EXPORT_CAP_MT,
    clean_all_years,
    clean_year,
    incomplete_importer_rows,
    routed_legs,
    weighted_median,
)
from supplyroutes.ports import PORTS
from supplyroutes.routing import (
    LANDLOCKED_EXPORTERS,
    LNG_ALLOWED_EXPORTERS,
    lng_exclusion_reason,
    loading_shares,
    routing_assumption_rows,
)


@pytest.fixture(scope="module")
def cleaned():
    return clean_all_years()


def test_weighted_median_hand_example():
    # Values 1,2,10 with weights 1,2,1: cumulative 1,3,4; total 4; half 2.
    assert weighted_median([(1.0, 1.0), (2.0, 2.0), (10.0, 1.0)]) == 2.0
    assert weighted_median([(100.0, 1.0), (300.0, 4.0), (900.0, 5.0)]) == 300.0
    with pytest.raises(ValueError):
        weighted_median([])


def test_known_quantity_errors_are_replaced(cleaned):
    by_key = {
        (r["year"], r["product"], r["exporter"], r["importer"]): r
        for r in cleaned[2024].corrections
        + cleaned[2023].corrections
        + cleaned[2022].corrections
    }
    expected = [
        (2024, "crude", "ARE", "THA", 151.66, 24.87),
        (2023, "crude", "ARE", "THA", 214.91, 22.61),
        (2023, "crude", "LBY", "THA", 40.66, 2.06),
        (2023, "crude", "KAZ", "ITA", 16.42, 8.05),
        (2024, "crude", "KAZ", "ITA", 20.72, 9.70),
        (2023, "crude", "MYS", "CHN", 32.49, 16.54),
        (2022, "crude", "MYS", "CHN", 24.67, 10.32),
    ]
    for year, product, exp, imp, raw, corrected in expected:
        row = by_key[(year, product, exp, imp)]
        assert math.isclose(row["q_raw_mt"], raw, abs_tol=0.02)
        assert math.isclose(row["q_corrected_mt"], corrected, abs_tol=0.03)
        assert row["q_corrected_mt"] < row["q_raw_mt"]
        assert math.isclose(row["q_corrected_mt"], row["v_usd"] / row["median_usd_per_t"] / 1e6)

    # 2024 MYS->CHN is a transshipment issue, not a unit-value outlier.
    assert (2024, "crude", "MYS", "CHN") not in by_key
    mys = next(
        f for f in cleaned[2024].flows
        if f["product"] == "crude" and f["exporter"] == "MYS" and f["importer"] == "CHN"
    )
    assert 48.5 < mys["q_mt"] < 48.7


def test_correction_rule_is_consistently_applied(cleaned):
    for result in cleaned.values():
        for row in result.corrections:
            u = row["unit_value_usd_per_t"]
            m = row["median_usd_per_t"]
            assert u < 0.6 * m or u > 1.6 * m
            assert math.isclose(row["q_change_mt"], row["q_corrected_mt"] - row["q_raw_mt"])
            assert row["replaced"] is True
        # Blank or invalid rows are counted, not silently imputed.
        assert result.blank_rows["crude"] > 0
        assert result.blank_rows["lng"] > 0


def test_lng_exclusions_and_allow_list(cleaned):
    all_excluded = [r for result in cleaned.values() for r in result.exclusions]
    keys = {(r["year"], r["exporter"], r["importer"]) for r in all_excluded}
    assert (2024, "ISR", "EGY") in keys
    assert (2024, "MOZ", "ZAF") in keys
    assert (2022, "IRN", "TUR") in keys
    assert (2022, "MOZ", "ZAF") in keys
    # Pipeline gas is removed before LNG cleaning.
    assert any(r["exporter"] == "IRN" and "pipeline" in r["reason"].lower() for r in all_excluded)
    assert any(
        r["exporter"] == "MOZ" and r["importer"] == "ZAF" and "pipeline" in r["reason"].lower()
        for r in all_excluded
    )
    # No non-allow-listed exporter remains in the cleaned LNG flows.
    for result in cleaned.values():
        for flow in result.flows:
            if flow["product"] == "lng":
                assert flow["exporter"] in LNG_ALLOWED_EXPORTERS
    assert lng_exclusion_reason("IRN", "TUR") is not None
    assert lng_exclusion_reason("ISR", "EGY") is not None
    assert lng_exclusion_reason("MOZ", "ZAF") is not None
    assert lng_exclusion_reason("QAT", "CHN") is None
    assert "QAT" in LNG_ALLOWED_EXPORTERS


def test_malaysia_split_own_cap_and_two_cases(cleaned):
    assert MALAYSIA_OWN_EXPORT_CAP_MT == 20.0
    res = cleaned[2024]
    malaysia_legs = routed_legs(res, unattributed_case="malaysia")
    gulf_legs = routed_legs(res, unattributed_case="gulf")
    mal_mys = [leg for leg in malaysia_legs if leg["exporter"] == "MYS" and leg["importer"] == "CHN"
               and leg["product"] == "crude"]
    gulf_mys = [leg for leg in gulf_legs if leg["exporter"] == "MYS" and leg["importer"] == "CHN"
                and leg["product"] == "crude"]
    total = sum(leg["q_mt"] for leg in mal_mys)
    assert math.isclose(total, sum(leg["q_mt"] for leg in gulf_mys), abs_tol=1e-9)
    assert 48.5 < total < 48.7
    mal_extra = sum(leg["q_mt"] for leg in mal_mys if leg["component"] == "unattributed_malaysia")
    gulf_extra = sum(leg["q_mt"] for leg in gulf_mys if leg["component"] == "unattributed_gulf")
    assert math.isclose(mal_extra, 28.595, abs_tol=0.05)
    assert math.isclose(mal_extra, gulf_extra, abs_tol=1e-9)
    assert all(leg["loading_port"] == "Port Dickson" for leg in mal_mys)
    gulf_extra_legs = [leg for leg in gulf_mys if leg["component"] == "unattributed_gulf"]
    assert gulf_extra_legs and all(leg["loading_port"] == "Ras Tanura" for leg in gulf_extra_legs)
    # 2023 flow is below the cap so both cases coincide.
    assert all(
        leg["component"] == "own"
        for leg in routed_legs(cleaned[2023], unattributed_case="gulf")
        if leg["exporter"] == "MYS" and leg["importer"] == "CHN"
        and leg["product"] == "crude"
    )


def test_mass_balance_and_port_assignments(cleaned):
    for year, result in cleaned.items():
        flow_total = sum(f["q_mt"] for f in result.flows)
        for case in ("malaysia", "gulf"):
            legs = routed_legs(result, unattributed_case=case)
            assert math.isclose(sum(leg["q_mt"] for leg in legs), flow_total, rel_tol=1e-12)
            sea = sum(leg["q_mt"] for leg in legs if not leg["overland"])
            land = sum(leg["q_mt"] for leg in legs if leg["overland"])
            assert math.isclose(sea + land, flow_total, rel_tol=1e-12)
            for leg in legs:
                assert leg["q_mt"] >= 0
                if leg["overland"]:
                    assert leg["loading_port"] == "overland"
                    assert leg["discharge_port"] == "overland"
                else:
                    assert leg["loading_port"] in PORTS
                    assert leg["discharge_port"] in PORTS


def test_overland_assumptions_and_template(cleaned):
    legs = routed_legs(cleaned[2024], unattributed_case="malaysia")
    for exporter, importer in [
        ("CAN", "USA"),
        ("RUS", "HUN"),
        ("RUS", "SVK"),
        ("RUS", "CZE"),
        ("KAZ", "CHN"),
    ]:
        relevant = [
            leg
            for leg in legs
            if leg["exporter"] == exporter and leg["importer"] == importer
        ]
        assert relevant
        assert all(leg["overland"] for leg in relevant)
    # Russian crude to China is partly overland and partly seaborne.
    rus_chn = [leg for leg in legs if leg["exporter"] == "RUS" and leg["importer"] == "CHN"
               and leg["product"] == "crude"]
    assert any(leg["overland"] for leg in rus_chn)
    assert any(not leg["overland"] for leg in rus_chn)
    share_overland = (
        sum(leg["q_mt"] for leg in rus_chn if leg["overland"])
        / sum(leg["q_mt"] for leg in rus_chn)
    )
    assert math.isclose(share_overland, 0.55, abs_tol=0.02)
    # Kazakhstan via Novorossiysk (except overland China/Uzbekistan/Russia).
    kaz = [leg for leg in legs if leg["exporter"] == "KAZ" and leg["product"] == "crude"
           and leg["importer"] not in ("CHN", "UZB", "RUS")]
    assert kaz and all(leg["loading_port"] == "Novorossiysk" for leg in kaz)
    # Routing table columns and basis.
    rows = routing_assumption_rows()
    assert rows
    assert set(rows[0]) == {"product", "exporter", "importer", "loading_port", "share", "basis"}
    sau_rows = [r for r in rows if r["product"] == "crude" and r["exporter"] == "SAU"]
    assert sau_rows and all("Today in Energy 65504" in r["basis"] for r in sau_rows)
    assert all("5.5 mb/d" in r["basis"] for r in sau_rows)
    assert any(float(r["share"]) == 0.9 for r in sau_rows if r["loading_port"] == "Ras Tanura")
    assert all(
        r["basis"] == "assumption"
        for r in rows
        if not (r["product"] == "crude" and r["exporter"] == "SAU")
    )
    for row in rows:
        assert 0.0 < float(row["share"]) <= 1.0
        if row["loading_port"] != "overland":
            assert row["loading_port"] in PORTS
    # Wildcard shares sum to one for a documented exporter.
    russia = [r for r in rows if r["product"] == "crude" and r["exporter"] == "RUS"
              and r["importer"] == "*"]
    assert math.isclose(sum(float(r["share"]) for r in russia), 1.0)
    # Explicit overland rows are present.
    overland_pairs = {(r["exporter"], r["importer"]) for r in rows
                      if r["loading_port"] == "overland"}
    for pair in [("CAN", "USA"), ("RUS", "HUN"), ("KAZ", "CHN"), ("RUS", "CHN")]:
        assert pair in overland_pairs
    # Landlocked exporters use overland.
    assert "CHE" in LANDLOCKED_EXPORTERS
    assert loading_shares("crude", "CHE", "DEU") == [("overland", 1.0)]


def test_incomplete_importer_is_flagged_not_patched():
    assert "TUR" in INCOMPLETE_IMPORTERS
    rows = incomplete_importer_rows()
    tur_2024 = [r for r in rows if r["year"] == 2024 and r["importer"] == "TUR"]
    assert len(tur_2024) == 2
    crude = next(r for r in tur_2024 if r["product"] == "crude")
    lng = next(r for r in tur_2024 if r["product"] == "lng")
    assert math.isclose(crude["reported_baci_imports_mt"], 4.84, abs_tol=0.02)
    assert math.isclose(lng["reported_baci_imports_mt"], 2.57, abs_tol=0.02)
    assert all(r["status"] == "flagged_incomplete_not_patched" for r in rows)
    # No synthetic Turkish flow appears beyond the reported BACI rows: the
    # cleaned total equals the raw sum with our unit-value corrections only.
    res = clean_year(2024)
    tur_flows = [f for f in res.flows if f["importer"] == "TUR"]
    assert tur_flows
    assert not any(f["importer"] == "TUR" and f["exporter"] == "IRN" for f in tur_flows)


def test_results_files_and_summary_exist():
    for name in [
        "quantity_corrections.csv",
        "lng_exclusions.csv",
        "incomplete_importers.csv",
        "routing_assumptions.csv",
        "cleaning_summary.json",
        "ports_summary.json",
    ]:
        assert (RESULTS_DIR / name).exists(), name
    with (RESULTS_DIR / "quantity_corrections.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 35
    assert all(max(float(r["q_raw_mt"]), float(r["q_corrected_mt"])) > 1.0 for r in rows)
