"""Exposure metrics for scenario closures on the 2024 baseline.

Regions: EU-27, China, United States, India, Japan and South Korea. EU-27
imports exclude intra-EU trade (flows with both exporter and importer in the
EU-27 are omitted from EU-27 totals, exposure, lost volume, extra tonne-miles
and supplier HHI). The other regions are single countries.

Definitions
-----------
- baseline imports: 2024 seaborne imports (Mt/yr), overland excluded.
- exposed share: share of baseline imports whose baseline modelled route uses
  at least one chokepoint closed by the scenario, weighting avoidance/Panama
  route variants by their calibrated shares.
- volume lost: baseline imports minus model scenario imports for the region.
- extra tonne-miles: sum over scenario flows of q * (scenario distance -
  baseline distance for the same route query), with q in Mt and distance in
  km, converted to tonne-miles.
- supplier HHI: sum of squared exporter shares of the region's seaborne
  imports (range 0 to 1).
- days of cover: EIA 4Q25 strategic stocks (million barrels) divided by lost
  crude imports in mb/d. EIA lists no single EU-27 figure, so it is n/a for
  EU-27; the China figure includes commercial stocks (EIA's own label), so
  countries are not directly comparable.
- USA shares cover seaborne imports only and exclude overland Canadian crude.
"""

from __future__ import annotations

import csv
import math
from collections import defaultdict
from pathlib import Path
from typing import Iterable, Mapping

from .constants import DATA_DIR, RESULTS_DIR, mt_to_native
from .disruption import (
    MODEL_LABELS,
    YEAR,
    Flow,
    base_legs,
    regime_shares,
    route_variants,
)

EU27_ISO3 = frozenset(
    {
        "AUT",
        "BEL",
        "BGR",
        "HRV",
        "CYP",
        "CZE",
        "DNK",
        "EST",
        "FIN",
        "FRA",
        "DEU",
        "GRC",
        "HUN",
        "IRL",
        "ITA",
        "LVA",
        "LTU",
        "LUX",
        "MLT",
        "NLD",
        "POL",
        "PRT",
        "ROU",
        "SVK",
        "SVN",
        "ESP",
        "SWE",
    }
)

TARGET_REGIONS: tuple[tuple[str, frozenset[str] | None], ...] = (
    ("EU27", EU27_ISO3),
    ("CHN", frozenset({"CHN"})),
    ("USA", frozenset({"USA"})),
    ("IND", frozenset({"IND"})),
    ("JPN", frozenset({"JPN"})),
    ("KOR", frozenset({"KOR"})),
)

STOCK_COUNTRY_TO_ISO3 = {
    "China": "CHN",
    "United States": "USA",
    "Japan": "JPN",
    "South Korea": "KOR",
    "India": "IND",
    "France": "FRA",
    "Spain": "ESP",
    "Other OECD Europe": "OTHER_OECD_EUROPE",
    "Saudi Arabia": "SAU",
    "Iran": "IRN",
    "UAE": "ARE",
}

DAYS_COVER_NOTES = {
    "EU27": "n/a: EIA publishes no single EU-27 strategic stock figure",
    "CHN": "EIA 4Q25 figure includes commercial stocks; not directly comparable",
    "USA": "EIA 4Q25 strategic stock / lost crude imports",
    "IND": "EIA 4Q25 strategic stock / lost crude imports",
    "JPN": "EIA 4Q25 strategic stock / lost crude imports",
    "KOR": "EIA 4Q25 strategic stock / lost crude imports",
}


def load_strategic_stocks(
    period: str = "4Q25", raw_dir: Path | None = None
) -> dict[str, dict]:
    """Load EIA strategic inventories for a period, mapped to ISO3 codes."""
    raw_dir = raw_dir if raw_dir is not None else DATA_DIR
    path = raw_dir / "eia_strategic_inventories.csv"
    out: dict[str, dict] = {}
    if not path.exists():
        return out
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["period"].strip() != period:
                continue
            iso = STOCK_COUNTRY_TO_ISO3.get(row["country"].strip())
            if iso is None:
                continue
            value = row["million_barrels"].strip()
            if value == "":
                continue
            out[iso] = {
                "country": row["country"].strip(),
                "million_barrels": float(value),
                "source": row.get("source", ""),
            }
    return out


def region_includes_flow(flow: Mapping, region: str, members: frozenset[str]) -> bool:
    """True when a flow belongs to a region's seaborne imports.

    EU-27 excludes intra-EU trade: if both exporter and importer are in EU-27,
    the flow is omitted from EU-27 totals.
    """
    importer = flow["importer"]
    if importer not in members:
        return False
    if region == "EU27" and flow["exporter"] in EU27_ISO3:
        return False
    return True


def _baseline_flows(product: str) -> list[Flow]:
    return [
        {
            "product": product,
            "exporter": leg["exporter"],
            "importer": leg["importer"],
            "loading_port": leg["loading_port"],
            "discharge_port": leg["discharge_port"],
            "q_mt": float(leg["q_mt"]),
        }
        for leg in base_legs(product)
    ]


def _exposed_share(
    flows: Iterable[Flow],
    region: str,
    members: frozenset[str],
    product: str,
    closed: frozenset[str],
    avoidance_regime: str,
) -> tuple[float, float]:
    share, panama_share = regime_shares(product, avoidance_regime)
    total = 0.0
    exposed = 0.0
    for flow in flows:
        if not region_includes_flow(flow, region, members):
            continue
        q = float(flow["q_mt"])
        total += q
        variants = route_variants(
            flow["loading_port"],
            flow["discharge_port"],
            product,
            flow["exporter"],
            flow["importer"],
            share,
            panama_share,
        )
        fraction = 0.0
        if variants is not None:
            for weight, chokes, _distance in variants:
                if closed.intersection(chokes):
                    fraction += weight
        exposed += q * fraction
    return (exposed / total if total > 0 else None, total)


def _hhi(export_mt: Mapping[str, float]) -> float | None:
    total = sum(export_mt.values())
    if total <= 0:
        return None
    return float(sum((q / total) ** 2 for q in export_mt.values()))


def _extra_tonne_miles(
    flows: Iterable[Flow],
    region: str,
    members: frozenset[str],
    product: str,
    closed: frozenset[str],
    avoidance_regime: str,
) -> float:
    share, panama_share = regime_shares(product, avoidance_regime)
    total_tm = 0.0
    for flow in flows:
        if not region_includes_flow(flow, region, members):
            continue
        q = float(flow["q_mt"])
        scenario_variants = route_variants(
            flow["loading_port"],
            flow["discharge_port"],
            product,
            flow["exporter"],
            flow["importer"],
            share,
            panama_share,
            closed,
        )
        baseline_variants = route_variants(
            flow["loading_port"],
            flow["discharge_port"],
            product,
            flow["exporter"],
            flow["importer"],
            share,
            panama_share,
        )
        if scenario_variants is None or baseline_variants is None:
            continue
        d_scenario = sum(weight * distance for weight, _ch, distance in scenario_variants)
        d_baseline = sum(weight * distance for weight, _ch, distance in baseline_variants)
        delta_km = d_scenario - d_baseline
        if delta_km <= 0:
            continue
        # q in Mt = q * 1e6 tonnes; 1 km = 0.621371192 miles.
        total_tm += q * 1e6 * delta_km * 0.621371192237334
    return total_tm


def _imports_by_exporter(
    flows: Iterable[Flow],
    region: str,
    members: frozenset[str],
) -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    for flow in flows:
        if region_includes_flow(flow, region, members):
            out[flow["exporter"]] += float(flow["q_mt"])
    return out


def exposure_rows_for_case(
    scenario: str,
    model: str,
    closed: Iterable[str],
    scenario_flows_by_product: Mapping[str, list[Flow]],
    *,
    avoidance_regime: str = "calibrated",
    stocks: Mapping[str, dict] | None = None,
) -> list[dict]:
    """Compute exposure rows for all regions and products for one scenario/model."""
    closed_frozen = frozenset(closed)
    stocks = load_strategic_stocks() if stocks is None else stocks
    baseline_by_product = {
        "crude": _baseline_flows("crude"),
        "lng": _baseline_flows("lng"),
    }
    rows: list[dict] = []
    for region, members in TARGET_REGIONS:
        assert members is not None
        product_metrics: dict[str, dict] = {}
        for product in ("crude", "lng"):
            base_flows = baseline_by_product[product]
            scen_flows = list(scenario_flows_by_product.get(product, []))
            exposed_share, base_total = _exposed_share(
                base_flows, region, members, product, closed_frozen, avoidance_regime
            )
            base_by_exp = _imports_by_exporter(base_flows, region, members)
            scen_by_exp = _imports_by_exporter(scen_flows, region, members)
            scen_total = sum(scen_by_exp.values())
            lost = base_total - scen_total
            if abs(lost) < 1e-9:
                lost = 0.0
            extra = _extra_tonne_miles(
                scen_flows, region, members, product, closed_frozen, avoidance_regime
            )
            product_metrics[product] = {
                "baseline_imports_mt": base_total,
                "exposed_share": exposed_share,
                "scenario_imports_mt": scen_total,
                "volume_lost_mt": lost,
                "lost_share": lost / base_total if base_total > 0 else None,
                "extra_tonne_miles": extra,
                "supplier_hhi_baseline": _hhi(base_by_exp),
                "supplier_hhi_scenario": _hhi(scen_by_exp),
                "baseline_exporter_count": len(base_by_exp),
                "scenario_exporter_count": len(scen_by_exp),
                "exposed_mt": (
                    exposed_share * base_total if exposed_share is not None else None
                ),
            }
        # Combined crude + LNG tonnes row.
        combined = {}
        for key in (
            "baseline_imports_mt",
            "scenario_imports_mt",
            "volume_lost_mt",
            "extra_tonne_miles",
            "exposed_mt",
        ):
            combined[key] = product_metrics["crude"][key] + product_metrics["lng"][key]
        base_c = product_metrics["crude"]["baseline_imports_mt"]
        base_l = product_metrics["lng"]["baseline_imports_mt"]
        base_total = base_c + base_l
        combined["exposed_share"] = (
            combined["exposed_mt"] / base_total if base_total > 0 else None
        )
        combined["lost_share"] = (
            combined["volume_lost_mt"] / base_total if base_total > 0 else None
        )
        # Combined HHI uses exporter shares over both products.
        base_exp_all: dict[str, float] = defaultdict(float)
        scen_exp_all: dict[str, float] = defaultdict(float)
        for product in ("crude", "lng"):
            for exporter, q in _imports_by_exporter(
                baseline_by_product[product], region, members
            ).items():
                base_exp_all[exporter] += q
            for exporter, q in _imports_by_exporter(
                scenario_flows_by_product.get(product, []), region, members
            ).items():
                scen_exp_all[exporter] += q
        combined["supplier_hhi_baseline"] = _hhi(base_exp_all)
        combined["supplier_hhi_scenario"] = _hhi(scen_exp_all)
        combined["baseline_exporter_count"] = len(base_exp_all)
        combined["scenario_exporter_count"] = len(scen_exp_all)
        product_metrics["both"] = combined

        for product in ("crude", "lng", "both"):
            metrics = product_metrics[product]
            days_cover = None
            note = ""
            if product == "crude":
                if region == "EU27":
                    note = DAYS_COVER_NOTES["EU27"]
                else:
                    stock_entry = stocks.get(region)
                    lost = metrics["volume_lost_mt"]
                    if stock_entry is None:
                        note = "n/a: no EIA 4Q25 strategic stock entry for this region"
                    elif lost <= 1e-6:
                        note = "no lost crude imports in this scenario/model"
                        if region == "CHN":
                            note += "; " + DAYS_COVER_NOTES["CHN"]
                    else:
                        lost_mbd = mt_to_native("crude", lost, YEAR)
                        if lost_mbd > 0:
                            days_cover = stock_entry["million_barrels"] / lost_mbd
                        note = DAYS_COVER_NOTES.get(region, "")
            elif product == "lng":
                note = "n/a: EIA stocks are in crude oil barrels; no LNG stock figure"
            else:
                note = "see crude row for days of cover (stock is crude barrels)"
            rows.append(
                {
                    "scenario": scenario,
                    "model": model,
                    "model_label": MODEL_LABELS[model],
                    "region": region,
                    "product": product,
                    "baseline_imports_mt": metrics["baseline_imports_mt"],
                    "exposed_share": metrics["exposed_share"],
                    "exposed_mt": metrics.get("exposed_mt"),
                    "scenario_imports_mt": metrics["scenario_imports_mt"],
                    "volume_lost_mt": metrics["volume_lost_mt"],
                    "lost_share": metrics["lost_share"],
                    "extra_tonne_miles": metrics["extra_tonne_miles"],
                    "supplier_hhi_baseline": metrics["supplier_hhi_baseline"],
                    "supplier_hhi_scenario": metrics["supplier_hhi_scenario"],
                    "baseline_exporter_count": metrics["baseline_exporter_count"],
                    "scenario_exporter_count": metrics["scenario_exporter_count"],
                    "days_of_cover_4q25": days_cover,
                    "days_of_cover_note": note,
                }
            )
    return rows


EXPOSURE_FIELDS = [
    "scenario",
    "model",
    "model_label",
    "region",
    "product",
    "baseline_imports_mt",
    "exposed_share",
    "exposed_mt",
    "scenario_imports_mt",
    "volume_lost_mt",
    "lost_share",
    "extra_tonne_miles",
    "supplier_hhi_baseline",
    "supplier_hhi_scenario",
    "baseline_exporter_count",
    "scenario_exporter_count",
    "days_of_cover_4q25",
    "days_of_cover_note",
]


def write_exposure_rows(rows: list[dict], path: Path | None = None) -> None:
    path = path if path is not None else RESULTS_DIR / "exposure_by_country.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=EXPOSURE_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: ("" if row.get(k) is None else row.get(k))
                    for k in EXPOSURE_FIELDS
                }
            )


def format_exposure_number(value: float | None, digits: int = 3) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "n/a"
    return f"{value:.{digits}f}"
