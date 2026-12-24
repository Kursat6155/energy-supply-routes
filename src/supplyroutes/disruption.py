"""Disruption models and the conditional 2Q26/3Q26 retrospective test.

The models are fixed in advance and all reported:

- M0 persistence: every chokepoint stays at its 2025 average, so the
  predicted change is zero.
- M1 frozen trade: Gulf exporters lose what cannot pass or bypass, pro rata
  over their customers; nobody finds a replacement; ships only re-route.
- M2 shared shortage: iterative proportional fitting (IPF) from the 2024
  exporter-by-importer trade matrix to new exporter supplies and importer
  totals scaled by world availability.
- M3 least-distance reallocation: a linear programme (HiGHS via scipy)
  minimising tonne-miles plus a large shortage penalty, with at most a share
  theta of each undisrupted 2024 flow redirected (theta = 0, 0.25, 0.5, 1).

All quantities are million tonnes per year on the 2024 day basis (366 days).
Native EIA flows (mb/d crude, Bcf/d LNG) are converted with the same stated
conversions used in the baseline. The 2026 test is conditional: residual
Hormuz flows are observed 2026 inputs, the 2.6 mb/d bypass is the EIA
June 2025 pre-crisis figure, and the 4.7 mb/d bypass is the EIA figure from
the page updated 3 March 2026, after the disruption began.
"""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Mapping, Sequence

import numpy as np

from . import api
from .baseline import eia_value, load_eia
from .constants import RESULTS_DIR, mt_to_native, native_to_mt
from .metrics import (
    baseline_mean,
    dead_band,
    mae,
    observed_change,
    ratio_to_baseline,
    sign_hit,
)
from .routing import crude_long_haul_avoids_suez
from .seagraph import Route, cache_key

YEAR = 2024
DAYS_BASIS = 2024  # 366 days

AVOIDANCE_REGIMES = ("calibrated", "zero_avoidance")
BYPASS_CASES = {"2.6": 2.6, "4.7": 4.7}
LNG_BYPASS_CASE = "no_bypass"
UAE_FUJAIRAH_PIPELINE_CAPACITY_MBD = 1.8
HORMUZ_RESIDUAL_NATIVE: dict[str, dict[str, float]] = {
    "2Q26": {"crude": 3.8, "lng": 0.8},
    "3Q26": {"crude": 7.3, "lng": 1.4},
}
TEST_QUARTERS = ("2Q26", "3Q26")
TEST_CHOKEPOINTS = (
    ("malacca", "malacca"),
    ("suez_sumed", "suez"),
    ("bab_el_mandeb", "bab_el_mandeb"),
    ("danish_straits", "danish_straits"),
    ("dardanelles", "dardanelles"),
    ("cape_good_hope", "cape_good_hope"),
)
SCORED_CHOKEPOINTS = tuple(eia for eia, _internal in TEST_CHOKEPOINTS)
MODEL_NAMES = ("M0", "M1", "M2", "M3_theta0", "M3_theta025", "M3_theta050", "M3_theta100")
MODEL_LABELS = {
    "M0": "Persistence (M0)",
    "M1": "Frozen trade (M1)",
    "M2": "Shared shortage (M2)",
    "M3_theta0": "Least-distance reallocation (M3), theta=0",
    "M3_theta025": "Least-distance reallocation (M3), theta=0.25",
    "M3_theta050": "Least-distance reallocation (M3), theta=0.5",
    "M3_theta100": "Least-distance reallocation (M3), theta=1",
}
THETAS = {"theta0": 0.0, "theta025": 0.25, "theta050": 0.5, "theta100": 1.0}
SHORTAGE_PENALTY = 1.0e9
IPF_FLOOR_MT = 1.0e-8
FLOOR_DROP_MT = 1.0e-12


# ---------------------------------------------------------------------------
# Route cache used by the disruption and reserve-hub models
# ---------------------------------------------------------------------------

_RAW_ROUTES: dict[str, dict] | None = None
_ROUTE_OBJECTS: dict[tuple[str, str, tuple[str, ...]], Route] = {}


def _load_raw_routes() -> dict[str, dict]:
    """Load results/route_cache.json plus results/scenario_route_cache.json."""
    global _RAW_ROUTES
    if _RAW_ROUTES is None:
        raw: dict[str, dict] = {}
        main_path = RESULTS_DIR / "route_cache.json"
        if main_path.exists():
            raw.update(json.loads(main_path.read_text(encoding="utf-8")))
        scenario_path = RESULTS_DIR / "scenario_route_cache.json"
        if scenario_path.exists():
            raw.update(json.loads(scenario_path.read_text(encoding="utf-8")))
        _RAW_ROUTES = raw
    return _RAW_ROUTES


def reset_route_memory() -> None:
    """Clear in-process route caches (used by tests after regenerating files)."""
    global _RAW_ROUTES
    _RAW_ROUTES = None
    _ROUTE_OBJECTS.clear()


def route_cached(origin: str, destination: str, closed: Iterable[str] = ()) -> Route:
    """Return a shortest sea route, reading the JSON caches without a graph.

    Falls back to ``api.route`` only when the key is absent from both caches.
    The result is symmetric in origin and destination.
    """
    closed_tuple = tuple(sorted(set(closed)))
    key = (origin, destination, closed_tuple)
    cached = _ROUTE_OBJECTS.get(key)
    if cached is not None:
        return cached
    raw = _load_raw_routes()
    item = raw.get(cache_key(origin, destination, closed_tuple))
    if item is None:
        swapped = raw.get(cache_key(destination, origin, closed_tuple))
        if swapped is not None:
            item = swapped
    if item is None:
        route = api.route(origin, destination, closed=closed_tuple)
        raw[cache_key(origin, destination, closed_tuple)] = route.to_json()
    elif not item.get("reachable", True):
        route = Route(math.inf, frozenset(), False)
    else:
        route = Route(
            float(item["distance_km"]), frozenset(item.get("chokepoints", [])), True
        )
    _ROUTE_OBJECTS[key] = route
    return route


def product_base_closed(product: str) -> frozenset[str]:
    """Base closed chokepoints for a product (cached copy)."""
    if product not in api.PRODUCT_RULES:
        raise ValueError(f"unknown product {product!r}")
    return frozenset(api.PRODUCT_RULES[product]["base_closed"])


def product_closed_set(
    product: str,
    exporter: str | None,
    importer: str | None,
    closed: Iterable[str] = (),
) -> tuple[str, ...]:
    """Effective closure set for a product flow, matching api.route_for_product."""
    closed_set = set(product_base_closed(product)) | set(closed)
    if (
        product == "crude"
        and exporter is not None
        and importer is not None
        and crude_long_haul_avoids_suez(exporter, importer)
    ):
        closed_set.add("suez")
    return tuple(sorted(closed_set))


def product_route(
    origin: str,
    destination: str,
    product: str,
    exporter: str | None,
    importer: str | None,
    closed: Iterable[str] = (),
) -> Route:
    """Shortest route with the product rules and user closures applied."""
    return route_cached(
        origin,
        destination,
        product_closed_set(product, exporter, importer, closed),
    )


def avoidance_closed_set(product: str, closed: Iterable[str] = ()) -> tuple[str, ...]:
    """Closure set for the Cape alternative (also closes Panama)."""
    return tuple(
        sorted(
            set(product_base_closed(product))
            | set(closed)
            | {"bab_el_mandeb", "suez", "panama"}
        )
    )


# ---------------------------------------------------------------------------
# Calibrated 2024 shares
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def calibrated_shares() -> dict[str, dict[str, float]]:
    """Return the 2024 calibrated Red Sea avoidance and Panama LNG shares.

    Red Sea avoidance is calibrated on EIA Bab el-Mandeb 2024 only, like the
    baseline. The Panama LNG share is calibrated on EIA's 0.3 Bcf/d for 2024,
    also like the baseline.
    """
    eia = load_eia()
    shares: dict[str, dict[str, float]] = {}
    for product in ("crude", "lng"):
        legs = [leg for leg in base_legs(product) if not leg["overland"]]
        default_bab_mt = 0.0
        eligible_bab_mt = 0.0
        default_panama_mt = 0.0
        eligible_panama_mt = 0.0
        avoid_closed = avoidance_closed_set(product)
        for leg in legs:
            origin = leg["loading_port"]
            destination = leg["discharge_port"]
            exporter = leg["exporter"]
            importer = leg["importer"]
            route = product_route(origin, destination, product, exporter, importer)
            if not route.reachable:
                continue
            chokes = set(route.chokepoints)
            q = leg["q_mt"]
            if "bab_el_mandeb" in chokes:
                default_bab_mt += q
                if exporter != "RUS" and "suez" in chokes:
                    alt = route_cached(origin, destination, avoid_closed)
                    if alt.reachable:
                        eligible_bab_mt += q
            if product == "lng" and "panama" in chokes:
                default_panama_mt += q
                alt = route_cached(origin, destination, avoid_closed)
                if alt.reachable:
                    eligible_panama_mt += q
        bab_target = eia_value(eia, "bab_el_mandeb", product, "2024")
        bab_share = 0.0
        if bab_target is not None and eligible_bab_mt > 0:
            target_mt = native_to_mt(product, bab_target, YEAR)
            bab_share = min(1.0, max(0.0, (default_bab_mt - target_mt) / eligible_bab_mt))
        panama_share = 0.0
        if product == "lng" and eligible_panama_mt > 0:
            panama_target_mt = native_to_mt("lng", 0.3, YEAR)
            panama_share = min(
                1.0,
                max(0.0, (default_panama_mt - panama_target_mt) / eligible_panama_mt),
            )
        shares[product] = {
            "avoidance_share": bab_share,
            "panama_share": panama_share,
            "default_bab_mt": default_bab_mt,
            "eligible_bab_mt": eligible_bab_mt,
            "default_panama_mt": default_panama_mt,
            "eligible_panama_mt": eligible_panama_mt,
        }
    return shares


def regime_shares(product: str, avoidance_regime: str) -> tuple[float, float]:
    """Return (Red Sea avoidance share, Panama share) for a regime."""
    if avoidance_regime not in AVOIDANCE_REGIMES:
        raise ValueError(f"unknown avoidance regime {avoidance_regime!r}")
    cal = calibrated_shares()[product]
    if avoidance_regime == "calibrated":
        return float(cal["avoidance_share"]), float(cal["panama_share"])
    return 0.0, float(cal["panama_share"])


# ---------------------------------------------------------------------------
# Route variants with avoidance and Panama shares
# ---------------------------------------------------------------------------


@lru_cache(maxsize=None)
def _route_variants_cached(
    origin: str,
    destination: str,
    product: str,
    long_haul: bool,
    is_rus: bool,
    avoidance_share: float,
    panama_share: float,
    closed_tuple: tuple[str, ...],
) -> tuple[tuple[float, frozenset[str], float], ...] | None:
    """Return weighted route variants as (weight, chokepoints, distance_km).

    ``None`` means no sea route exists under the closure set.
    """
    base = set(product_base_closed(product)) | set(closed_tuple)
    if product == "crude" and long_haul:
        base.add("suez")
    default = route_cached(origin, destination, tuple(sorted(base)))
    if not default.reachable:
        return None
    chokes = set(default.chokepoints)
    alt = None
    if not is_rus and "bab_el_mandeb" in chokes and "suez" in chokes:
        alt = route_cached(origin, destination, avoidance_closed_set(product, closed_tuple))
        share = avoidance_share
    elif product == "lng" and "panama" in chokes and panama_share > 0:
        alt = route_cached(origin, destination, avoidance_closed_set(product, closed_tuple))
        share = panama_share
    else:
        share = 0.0
    if alt is not None and alt.reachable and share > 0:
        components: list[tuple[float, frozenset[str], float]] = []
        if share < 1.0:
            components.append((1.0 - share, frozenset(default.chokepoints), default.distance_km))
        components.append((share, frozenset(alt.chokepoints), alt.distance_km))
        return tuple(components)
    return ((1.0, frozenset(default.chokepoints), default.distance_km),)


def route_variants(
    origin: str,
    destination: str,
    product: str,
    exporter: str | None,
    importer: str | None,
    avoidance_share: float,
    panama_share: float,
    closed: Iterable[str] = (),
) -> tuple[tuple[float, frozenset[str], float], ...] | None:
    """Weighted route variants for one flow under a product and closure set."""
    long_haul = bool(
        product == "crude"
        and exporter is not None
        and importer is not None
        and crude_long_haul_avoids_suez(exporter, importer)
    )
    return _route_variants_cached(
        origin,
        destination,
        product,
        long_haul,
        exporter == "RUS",
        float(avoidance_share),
        float(panama_share),
        tuple(sorted(set(closed))),
    )


def expected_route_distance(
    variants: tuple[tuple[float, frozenset[str], float], ...] | None,
) -> float | None:
    if variants is None:
        return None
    return float(sum(weight * distance for weight, _chokes, distance in variants))


# ---------------------------------------------------------------------------
# Baseline 2024 trade data
# ---------------------------------------------------------------------------


@lru_cache(maxsize=2)
def base_legs(product: str) -> tuple[dict, ...]:
    """Cached cleaned seaborne legs for 2024, product-filtered."""
    if product not in ("crude", "lng"):
        raise ValueError(f"unknown product {product!r}")
    legs = api.load_trade_legs(YEAR, product)
    return tuple(leg for leg in legs if not leg["overland"])


@dataclass(frozen=True)
class BaselineData:
    product: str
    legs: tuple[dict, ...]
    exporter_total: dict[str, float]
    exporter_hormuz: dict[str, float]
    row_total: dict[tuple[str, str], float]
    row_hormuz: dict[tuple[str, str], float]
    row_non_hormuz: dict[tuple[str, str], float]
    exporter_importer: dict[tuple[str, str], float]
    exporter_importer_port: dict[tuple[str, str, str], float]
    importer_total: dict[str, float]
    importer_discharge_share: dict[tuple[str, str], float]
    fujairah_loading_mt: float
    gulf_exporters: tuple[str, ...]


@lru_cache(maxsize=2)
def baseline_data(product: str) -> BaselineData:
    """Aggregate 2024 trade and classify each loading row by Hormuz use."""
    legs = base_legs(product)
    exporter_total: dict[str, float] = defaultdict(float)
    exporter_hormuz: dict[str, float] = defaultdict(float)
    row_total: dict[tuple[str, str], float] = defaultdict(float)
    row_hormuz: dict[tuple[str, str], float] = defaultdict(float)
    row_non_hormuz: dict[tuple[str, str], float] = defaultdict(float)
    exporter_importer: dict[tuple[str, str], float] = defaultdict(float)
    exporter_importer_port: dict[tuple[str, str, str], float] = defaultdict(float)
    importer_total: dict[str, float] = defaultdict(float)
    imp_disch: dict[tuple[str, str], float] = defaultdict(float)
    fujairah_mt = 0.0

    for leg in legs:
        exporter = leg["exporter"]
        importer = leg["importer"]
        origin = leg["loading_port"]
        destination = leg["discharge_port"]
        q = float(leg["q_mt"])
        exporter_total[exporter] += q
        row_total[(exporter, origin)] += q
        exporter_importer[(exporter, importer)] += q
        exporter_importer_port[(exporter, importer, origin)] += q
        importer_total[importer] += q
        imp_disch[(importer, destination)] += q
        if origin == "Fujairah":
            fujairah_mt += q
        route = product_route(origin, destination, product, exporter, importer)
        if route.reachable and "hormuz" in route.chokepoints:
            exporter_hormuz[exporter] += q
            row_hormuz[(exporter, origin)] += q
        else:
            row_non_hormuz[(exporter, origin)] += q

    importer_discharge_share: dict[tuple[str, str], float] = {}
    for (importer, destination), q in imp_disch.items():
        total = importer_total[importer]
        if total > 0:
            importer_discharge_share[(importer, destination)] = q / total

    gulf = tuple(sorted(exporter for exporter, q in exporter_hormuz.items() if q > 0))
    return BaselineData(
        product=product,
        legs=legs,
        exporter_total=dict(exporter_total),
        exporter_hormuz=dict(exporter_hormuz),
        row_total=dict(row_total),
        row_hormuz=dict(row_hormuz),
        row_non_hormuz=dict(row_non_hormuz),
        exporter_importer=dict(exporter_importer),
        exporter_importer_port=dict(exporter_importer_port),
        importer_total=dict(importer_total),
        importer_discharge_share=importer_discharge_share,
        fujairah_loading_mt=fujairah_mt,
        gulf_exporters=gulf,
    )


@lru_cache(maxsize=8)
def baseline_chokepoint_loads_mt(
    product: str, avoidance_regime: str
) -> dict[str, float]:
    """2024 model chokepoint loads in Mt/yr for one product and regime."""
    share, panama_share = regime_shares(product, avoidance_regime)
    loads: dict[str, float] = defaultdict(float)
    for leg in base_legs(product):
        variants = route_variants(
            leg["loading_port"],
            leg["discharge_port"],
            product,
            leg["exporter"],
            leg["importer"],
            share,
            panama_share,
        )
        if variants is None:
            continue
        for weight, chokes, _distance in variants:
            q = leg["q_mt"] * weight
            for ch in chokes:
                loads[ch] += q
    return dict(loads)


def baseline_chokepoint_loads_native(product: str, avoidance_regime: str) -> dict[str, float]:
    loads = baseline_chokepoint_loads_mt(product, avoidance_regime)
    return {ch: mt_to_native(product, q, YEAR) for ch, q in loads.items()}


# ---------------------------------------------------------------------------
# 2026 disruption inputs: residual Hormuz flow and pipeline bypass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SupplyDisruption:
    product: str
    quarter: str
    bypass_case: str
    residual_native: float
    residual_mt: float
    bypass_native_mbd: float | None
    bypass_mt: float
    uae_spare_mbd: float
    uae_spare_mt: float
    bypass_are_cap_mt: float
    bypass_sau_cap_mt: float
    bypass_are_used_mt: float
    bypass_sau_used_mt: float
    new_row_supply: dict[tuple[str, str], float]
    residual_by_exporter_mt: dict[str, float]
    lost_by_exporter_mt: dict[str, float]
    new_exporter_total: dict[str, float]
    baseline_total_mt: float
    new_total_mt: float
    lost_total_mt: float
    world_availability: float


@lru_cache(maxsize=256)
def _supply_disruption_core(
    product: str, quarter: str, bypass_case: str, residual_native: float
) -> SupplyDisruption:
    """Apply a residual Hormuz flow and bypass rule to 2024 supply."""
    if product not in ("crude", "lng"):
        raise ValueError(f"unknown product {product!r}")
    if product == "lng" and bypass_case not in (LNG_BYPASS_CASE, "2.6", "4.7"):
        raise ValueError(f"unknown bypass case {bypass_case!r}")
    if product == "crude" and bypass_case not in BYPASS_CASES:
        raise ValueError(f"unknown bypass case {bypass_case!r}")

    data = baseline_data(product)
    residual_mt = native_to_mt(product, residual_native, YEAR)
    h_total = sum(data.exporter_hormuz.values())
    residual_by_exporter: dict[str, float] = {}
    for exporter in data.gulf_exporters:
        residual_by_exporter[exporter] = residual_mt * data.exporter_hormuz[exporter] / h_total

    new_row = dict(data.row_total)
    for exporter in data.gulf_exporters:
        residual_e = residual_by_exporter[exporter]
        h_e = data.exporter_hormuz[exporter]
        for (row_exporter, port), h_row in data.row_hormuz.items():
            if row_exporter == exporter:
                non_hormuz = data.row_non_hormuz.get((exporter, port), 0.0)
                new_row[(exporter, port)] = non_hormuz + h_row * residual_e / h_e

    bypass_mbd = None if product == "lng" else float(BYPASS_CASES[bypass_case])
    if product == "crude":
        bypass_mt = native_to_mt("crude", bypass_mbd, YEAR)
        fujairah_mbd = mt_to_native("crude", data.fujairah_loading_mt, YEAR)
        uae_spare_mbd = max(0.0, UAE_FUJAIRAH_PIPELINE_CAPACITY_MBD - fujairah_mbd)
        uae_spare_mt = native_to_mt("crude", uae_spare_mbd, YEAR)
        are_cap = min(uae_spare_mt, bypass_mt)
        sau_cap = bypass_mt - are_cap
        are_lost = max(
            0.0,
            data.exporter_hormuz.get("ARE", 0.0) - residual_by_exporter.get("ARE", 0.0),
        )
        sau_lost = max(
            0.0,
            data.exporter_hormuz.get("SAU", 0.0) - residual_by_exporter.get("SAU", 0.0),
        )
        are_used = min(are_cap, are_lost)
        sau_used = min(sau_cap, sau_lost)
        if are_used > 0:
            new_row[("ARE", "Fujairah")] = new_row.get(("ARE", "Fujairah"), 0.0) + are_used
        if sau_used > 0:
            new_row[("SAU", "Yanbu")] = new_row.get(("SAU", "Yanbu"), 0.0) + sau_used
    else:
        bypass_mt = 0.0
        uae_spare_mbd = 0.0
        uae_spare_mt = 0.0
        are_cap = 0.0
        sau_cap = 0.0
        are_used = 0.0
        sau_used = 0.0

    new_exporter_total: dict[str, float] = defaultdict(float)
    for (exporter, _port), q in new_row.items():
        new_exporter_total[exporter] += q
    lost_by_exporter = {
        exporter: data.exporter_total[exporter] - new_exporter_total.get(exporter, 0.0)
        for exporter in data.exporter_total
    }
    baseline_total = sum(data.exporter_total.values())
    new_total = sum(new_exporter_total.values())
    return SupplyDisruption(
        product=product,
        quarter=quarter,
        bypass_case=bypass_case,
        residual_native=residual_native,
        residual_mt=residual_mt,
        bypass_native_mbd=bypass_mbd,
        bypass_mt=bypass_mt,
        uae_spare_mbd=uae_spare_mbd,
        uae_spare_mt=uae_spare_mt,
        bypass_are_cap_mt=are_cap,
        bypass_sau_cap_mt=sau_cap,
        bypass_are_used_mt=are_used,
        bypass_sau_used_mt=sau_used,
        new_row_supply=dict(new_row),
        residual_by_exporter_mt=dict(residual_by_exporter),
        lost_by_exporter_mt=lost_by_exporter,
        new_exporter_total=dict(new_exporter_total),
        baseline_total_mt=baseline_total,
        new_total_mt=new_total,
        lost_total_mt=baseline_total - new_total,
        world_availability=(new_total / baseline_total if baseline_total > 0 else 1.0),
    )


@lru_cache(maxsize=64)
def supply_disruption(product: str, quarter: str, bypass_case: str) -> SupplyDisruption:
    """Apply the 2026 observed residual Hormuz flow and bypass case to 2024 supply."""
    if quarter not in HORMUZ_RESIDUAL_NATIVE:
        raise ValueError(f"unknown quarter {quarter!r}")
    residual_native = float(HORMUZ_RESIDUAL_NATIVE[quarter][product])
    return _supply_disruption_core(product, quarter, bypass_case, residual_native)


@lru_cache(maxsize=16)
def supply_disruption_full_closure(
    product: str, bypass_case: str
) -> SupplyDisruption:
    """Full closure with no residual Hormuz flow and an optional crude bypass."""
    return _supply_disruption_core(product, "full_closure", bypass_case, 0.0)


# ---------------------------------------------------------------------------
# Flow helpers and chokepoint loads
# ---------------------------------------------------------------------------

Flow = dict  # keys: product, exporter, importer, loading_port, discharge_port, q_mt


def aggregate_flows(flows: Iterable[Flow]) -> list[Flow]:
    """Sum flow quantities by product/exporter/importer/loading/discharge port."""
    totals: dict[tuple[str, str, str, str, str], float] = defaultdict(float)
    for flow in flows:
        q = float(flow.get("q_mt", 0.0))
        if q <= 0:
            continue
        key = (
            flow["product"],
            flow["exporter"],
            flow["importer"],
            flow["loading_port"],
            flow["discharge_port"],
        )
        totals[key] += q
    return [
        {
            "product": product,
            "exporter": exporter,
            "importer": importer,
            "loading_port": origin,
            "discharge_port": destination,
            "q_mt": q,
        }
        for (product, exporter, importer, origin, destination), q in sorted(totals.items())
        if q > FLOOR_DROP_MT
    ]


def split_flow_to_discharge(
    product: str,
    exporter: str,
    importer: str,
    loading_port: str,
    q_mt: float,
    importer_shares: Mapping[tuple[str, str], float],
) -> list[Flow]:
    """Split one exporter-importer-port flow over the importer discharge ports."""
    flows: list[Flow] = []
    if q_mt <= 0:
        return flows
    for (imp, discharge_port), share in importer_shares.items():
        if imp != importer or share <= 0:
            continue
        q = q_mt * share
        if q <= 0:
            continue
        flows.append(
            {
                "product": product,
                "exporter": exporter,
                "importer": importer,
                "loading_port": loading_port,
                "discharge_port": discharge_port,
                "q_mt": q,
            }
        )
    return flows


def flows_chokepoint_loads_mt(
    flows: Iterable[Flow],
    product: str,
    avoidance_regime: str,
    closed: Iterable[str] = (),
) -> dict[str, float]:
    """Chokepoint loads (Mt/yr) from a list of seaborne flows."""
    share, panama_share = regime_shares(product, avoidance_regime)
    closed_tuple = tuple(sorted(set(closed)))
    loads: dict[str, float] = defaultdict(float)
    for flow in flows:
        if flow.get("product", product) != product:
            continue
        q = float(flow["q_mt"])
        if q <= 0:
            continue
        variants = route_variants(
            flow["loading_port"],
            flow["discharge_port"],
            product,
            flow["exporter"],
            flow["importer"],
            share,
            panama_share,
            closed_tuple,
        )
        if variants is None:
            continue
        for weight, chokes, _distance in variants:
            q_weighted = q * weight
            for ch in chokes:
                loads[ch] += q_weighted
    return dict(loads)


def flows_lost_mt(
    flows: Iterable[Flow],
    product: str,
    avoidance_regime: str,
    closed: Iterable[str] = (),
) -> float:
    """Return flow mass whose route is unreachable under a closure set."""
    share, panama_share = regime_shares(product, avoidance_regime)
    closed_tuple = tuple(sorted(set(closed)))
    lost = 0.0
    for flow in flows:
        if flow.get("product", product) != product:
            continue
        variants = route_variants(
            flow["loading_port"],
            flow["discharge_port"],
            product,
            flow["exporter"],
            flow["importer"],
            share,
            panama_share,
            closed_tuple,
        )
        if variants is None:
            lost += float(flow["q_mt"])
    return lost


# ---------------------------------------------------------------------------
# M1 frozen trade
# ---------------------------------------------------------------------------


def _allocate_exporter_pro_rata(
    data: BaselineData,
    row_supply: Mapping[tuple[str, str], float],
    product: str,
) -> list[Flow]:
    """Allocate new port supply of each Gulf exporter pro rata to customers."""
    flows: list[Flow] = []
    for exporter in data.gulf_exporters:
        total = sum(
            q for (row_exporter, _port), q in row_supply.items() if row_exporter == exporter
        )
        baseline_total = data.exporter_total[exporter]
        if total <= 0 or baseline_total <= 0:
            continue
        port_supply = {
            port: q
            for (row_exporter, port), q in row_supply.items()
            if row_exporter == exporter and q > 0
        }
        customers = {
            importer: q
            for (row_exporter, importer), q in data.exporter_importer.items()
            if row_exporter == exporter and q > 0
        }
        for port, s_port in port_supply.items():
            for importer, q_customer in customers.items():
                q_imp = s_port * q_customer / baseline_total
                flows.extend(
                    split_flow_to_discharge(
                        product,
                        exporter,
                        importer,
                        port,
                        q_imp,
                        data.importer_discharge_share,
                    )
                )
    return flows


def m1_flows_from_supply(
    product: str,
    disruption: SupplyDisruption,
    closed: Iterable[str] = (),
    avoidance_regime: str = "calibrated",
) -> list[Flow]:
    """M1 frozen trade allocation from any supply disruption."""
    data = baseline_data(product)
    closed_tuple = tuple(sorted(set(closed)))
    share, panama_share = regime_shares(product, avoidance_regime)
    flows: list[Flow] = _allocate_exporter_pro_rata(
        data, disruption.new_row_supply, product
    )
    kept: list[Flow] = []
    for flow in flows:
        if (
            route_variants(
                flow["loading_port"],
                flow["discharge_port"],
                product,
                flow["exporter"],
                flow["importer"],
                share,
                panama_share,
                closed_tuple,
            )
            is not None
        ):
            kept.append(flow)
    gulf = set(data.gulf_exporters)
    for leg in data.legs:
        if leg["exporter"] in gulf:
            continue
        if (
            route_variants(
                leg["loading_port"],
                leg["discharge_port"],
                product,
                leg["exporter"],
                leg["importer"],
                share,
                panama_share,
                closed_tuple,
            )
            is None
        ):
            continue
        kept.append(
            {
                "product": product,
                "exporter": leg["exporter"],
                "importer": leg["importer"],
                "loading_port": leg["loading_port"],
                "discharge_port": leg["discharge_port"],
                "q_mt": float(leg["q_mt"]),
            }
        )
    return aggregate_flows(kept)


def run_m1_2026(
    product: str, quarter: str, bypass_case: str, avoidance_regime: str
) -> list[Flow]:
    """M1 frozen trade under the 2026 Hormuz disruption."""
    disruption = supply_disruption(product, quarter, bypass_case)
    return m1_flows_from_supply(
        product, disruption, avoidance_regime=avoidance_regime
    )


# ---------------------------------------------------------------------------
# M2 shared shortage via IPF
# ---------------------------------------------------------------------------


def _ipf_dense(
    start: np.ndarray,
    row_targets: np.ndarray,
    col_targets: np.ndarray,
    *,
    tol_rel: float = 1e-10,
    max_iter: int = 5000,
) -> np.ndarray:
    """Iterative proportional fitting on a dense matrix."""
    mat = np.asarray(start, dtype=float).copy()
    total = float(row_targets.sum())
    if total <= 0:
        return mat * 0.0
    target_tol = max(1e-9, tol_rel * total)
    for iteration in range(max_iter):
        row_sums = mat.sum(axis=1)
        factors = np.divide(
            row_targets, row_sums, out=np.zeros_like(row_sums), where=row_sums > 0
        )
        mat *= factors[:, None]
        col_sums = mat.sum(axis=0)
        factors = np.divide(
            col_targets, col_sums, out=np.zeros_like(col_sums), where=col_sums > 0
        )
        mat *= factors[None, :]
        if iteration % 5 == 0:
            err = max(
                float(np.max(np.abs(mat.sum(axis=1) - row_targets))),
                float(np.max(np.abs(mat.sum(axis=0) - col_targets))),
            )
            if err <= target_tol:
                return mat
    return mat


@lru_cache(maxsize=2)
def _baseline_matrix(product: str) -> tuple[tuple[str, ...], tuple[str, ...], np.ndarray]:
    data = baseline_data(product)
    exporters = tuple(sorted(data.exporter_total))
    importers = tuple(sorted(data.importer_total))
    e_index = {e: i for i, e in enumerate(exporters)}
    i_index = {i: j for j, i in enumerate(importers)}
    matrix = np.zeros((len(exporters), len(importers)))
    for (exporter, importer), q in data.exporter_importer.items():
        matrix[e_index[exporter], i_index[importer]] = q
    return exporters, importers, matrix


def _ipf_exporter_importer(
    data: BaselineData,
    new_exporter_total: Mapping[str, float],
) -> tuple[dict[tuple[str, str], float], float]:
    """IPF from the 2024 exporter x importer matrix to new supply totals."""
    exporters, importers, base_matrix = _baseline_matrix(data.product)
    row_targets = np.array(
        [new_exporter_total.get(exporter, 0.0) for exporter in exporters], dtype=float
    )
    baseline_total = float(base_matrix.sum())
    new_total = float(row_targets.sum())
    lam = new_total / baseline_total if baseline_total > 0 else 1.0
    col_base = base_matrix.sum(axis=0)
    col_targets = lam * col_base
    if np.allclose(row_targets, base_matrix.sum(axis=1), rtol=0, atol=1e-12) and (
        abs(lam - 1.0) < 1e-15
    ):
        result = base_matrix
    else:
        start = base_matrix + IPF_FLOOR_MT
        # Rows that are zero in the target are kept zero; a tiny floor is
        # used only to let structurally blocked rows redistribute small flows.
        result = _ipf_dense(start, row_targets, col_targets)
        result[row_targets <= 0, :] = 0.0
    values: dict[tuple[str, str], float] = {}
    for i, exporter in enumerate(exporters):
        for j, importer in enumerate(importers):
            q = float(result[i, j])
            if q > FLOOR_DROP_MT:
                values[(exporter, importer)] = q
    return values, lam


def output_rows_from_exporter_importer(
    data: BaselineData,
    exporter_importer: Mapping[tuple[str, str], float],
    row_supply: Mapping[tuple[str, str], float],
) -> list[Flow]:
    """Split exporter-importer totals over each exporter's available ports.

    Gulf exporters use the new port supply mix (residual Hormuz ports plus
    bypass ports). Non-Gulf exporters keep their baseline exporter-importer
    port mix for reachable ports; if that mix disappears they fall back to the
    exporter's available port mix. This preserves the 2024 baseline exactly
    when there is no disruption.
    """
    flows: list[Flow] = []
    available_ports: dict[str, dict[str, float]] = defaultdict(dict)
    for (exporter, port), q in row_supply.items():
        if q > 0:
            available_ports[exporter][port] = q
    gulf = set(data.gulf_exporters)
    for (exporter, importer), q_total in exporter_importer.items():
        if q_total <= 0:
            continue
        ports = available_ports.get(exporter, {})
        if not ports:
            continue
        if exporter in gulf:
            weights = dict(ports)
        else:
            pair_ports: dict[str, float] = {}
            for port, q_port in ports.items():
                base_q = data.exporter_importer_port.get((exporter, importer, port), 0.0)
                if base_q > 0:
                    pair_ports[port] = base_q
            total_pair = sum(pair_ports.values())
            if total_pair > 0:
                weights = {port: q / total_pair for port, q in pair_ports.items()}
            else:
                total_avail = sum(ports.values())
                weights = {port: q / total_avail for port, q in ports.items()}
        total_weight = sum(weights.values())
        if total_weight <= 0:
            continue
        for port, weight in weights.items():
            q = q_total * weight / total_weight
            flows.extend(
                split_flow_to_discharge(
                    data.product,
                    exporter,
                    importer,
                    port,
                    q,
                    data.importer_discharge_share,
                )
            )
    return aggregate_flows(flows)


def m2_flows_from_supply(
    product: str,
    disruption: SupplyDisruption,
    closed: Iterable[str] = (),
    avoidance_regime: str = "calibrated",
) -> list[Flow]:
    """M2 shared-shortage allocation from any supply disruption."""
    data = baseline_data(product)
    closed_tuple = tuple(sorted(set(closed)))
    share, panama_share = regime_shares(product, avoidance_regime)
    exporter_importer, _lam = _ipf_exporter_importer(
        data, disruption.new_exporter_total
    )
    flows = output_rows_from_exporter_importer(
        data, exporter_importer, disruption.new_row_supply
    )
    kept = [
        flow
        for flow in flows
        if route_variants(
            flow["loading_port"],
            flow["discharge_port"],
            product,
            flow["exporter"],
            flow["importer"],
            share,
            panama_share,
            closed_tuple,
        )
        is not None
    ]
    return aggregate_flows(kept)


def run_m2_2026(
    product: str, quarter: str, bypass_case: str, avoidance_regime: str
) -> list[Flow]:
    """M2 shared shortage under the 2026 Hormuz disruption."""
    disruption = supply_disruption(product, quarter, bypass_case)
    return m2_flows_from_supply(
        product, disruption, avoidance_regime=avoidance_regime
    )


# ---------------------------------------------------------------------------
# M3 least-distance reallocation LP
# ---------------------------------------------------------------------------


def solve_transport_lp(
    rows: Sequence[str],
    cols: Sequence[str],
    supply: Mapping[str, float],
    demand: Mapping[str, float],
    cost: Mapping[tuple[str, str], float],
    lower_bounds: Mapping[tuple[str, str], float] | None = None,
    *,
    shortage_penalty: float = SHORTAGE_PENALTY,
    allow_shortage: bool = True,
) -> dict:
    """Solve a transport LP with scipy's HiGHS.

    Minimise sum cost[i,j] * x[i,j] + P * sum_j shortage[j] subject to
    row sums equal supply, column sums plus shortage equal demand.
    Lower bounds allow a minimum share of baseline flows to stay put.
    Returns x, shortages, objective and solver status.
    """
    from scipy.optimize import linprog
    from scipy.sparse import csr_matrix

    lower_bounds = {} if lower_bounds is None else lower_bounds
    n_r = len(rows)
    n_c = len(cols)
    n_x = n_r * n_c
    n_var = n_x + (n_c if allow_shortage else 0)
    c_obj = np.zeros(n_var, dtype=float)
    r_index = {r: i for i, r in enumerate(rows)}
    c_index = {c: j for j, c in enumerate(cols)}
    bounds: list[tuple[float | None, float | None]] = []
    for r in rows:
        for c in cols:
            idx = r_index[r] * n_c + c_index[c]
            c_val = cost.get((r, c))
            if c_val is None or not math.isfinite(c_val):
                c_obj[idx] = 1e12
            else:
                c_obj[idx] = float(c_val)
            lb = max(0.0, float(lower_bounds.get((r, c), 0.0)))
            bounds.append((lb, None))
    if allow_shortage:
        c_obj[n_x:] = float(shortage_penalty)
        bounds.extend([(0.0, None) for _ in cols])

    # Equality rows: row supplies first, then column demands (with shortage).
    erows: list[int] = []
    ecols: list[int] = []
    edata: list[float] = []
    b_eq = np.zeros(n_r + n_c, dtype=float)
    for r in rows:
        i = r_index[r]
        b_eq[i] = float(supply.get(r, 0.0))
        row_start = i * n_c
        for j in range(n_c):
            erows.append(i)
            ecols.append(row_start + j)
            edata.append(1.0)
    for c in cols:
        j = c_index[c]
        b_eq[n_r + j] = float(demand.get(c, 0.0))
        for i in range(n_r):
            erows.append(n_r + j)
            ecols.append(i * n_c + j)
            edata.append(1.0)
        if allow_shortage:
            erows.append(n_r + j)
            ecols.append(n_x + j)
            edata.append(1.0)
    a_eq = csr_matrix((edata, (erows, ecols)), shape=(n_r + n_c, n_var))
    result = linprog(
        c_obj,
        A_eq=a_eq,
        b_eq=b_eq,
        bounds=bounds,
        method="highs",
    )
    if not result.success:
        raise RuntimeError(f"transport LP failed: {result.message}")
    x: dict[tuple[str, str], float] = {}
    for i, r in enumerate(rows):
        for j, c in enumerate(cols):
            value = float(result.x[i * n_c + j])
            if value > FLOOR_DROP_MT:
                x[(r, c)] = value
    shortages = {
        c: float(result.x[n_x + c_index[c]]) for c in cols
    } if allow_shortage else {c: 0.0 for c in cols}
    return {
        "x": x,
        "shortages": shortages,
        "objective": float(result.fun),
        "status": int(result.status),
    }


@lru_cache(maxsize=8)
def _m3_cost_matrix(
    product: str, avoidance_regime: str
) -> tuple[
    tuple[str, ...],
    tuple[str, ...],
    dict[tuple[str, str], float],
    dict[tuple[str, str], float],
]:
    """Importer-level cost (km) and baseline cell matrix for M3 rows.

    Rows are (exporter, loading_port) encoded as 'exporter|port'. Columns are
    importer ISO3 codes. Cost is the discharge-port-share weighted expected
    route distance under the 2024 baseline rules.
    """
    data = baseline_data(product)
    share, panama_share = regime_shares(product, avoidance_regime)
    rows = sorted({f"{exporter}|{port}" for (exporter, port) in data.row_total})
    cols = sorted(data.importer_total)
    cost: dict[tuple[str, str], float] = {}
    cell: dict[tuple[str, str], float] = defaultdict(float)
    for leg in data.legs:
        row = f"{leg['exporter']}|{leg['loading_port']}"
        importer = leg["importer"]
        cell[(row, importer)] += float(leg["q_mt"])
    for row in rows:
        exporter, port = row.rsplit("|", 1)
        for importer in cols:
            dist_sum = 0.0
            share_sum = 0.0
            for (imp, discharge_port), discharge_share in data.importer_discharge_share.items():
                if imp != importer or discharge_share <= 0:
                    continue
                variants = route_variants(
                    port,
                    discharge_port,
                    product,
                    exporter,
                    importer,
                    share,
                    panama_share,
                )
                distance = expected_route_distance(variants)
                if distance is not None and math.isfinite(distance):
                    dist_sum += discharge_share * distance
                    share_sum += discharge_share
            if share_sum > 0:
                cost[(row, importer)] = dist_sum / share_sum
    return tuple(rows), tuple(cols), dict(cost), dict(cell)


def _m3_flows(
    product: str,
    x: Mapping[tuple[str, str], float],
    data: BaselineData,
) -> list[Flow]:
    flows: list[Flow] = []
    for (row, importer), q in x.items():
        if q <= FLOOR_DROP_MT:
            continue
        exporter, port = row.rsplit("|", 1)
        flows.extend(
            split_flow_to_discharge(
                product,
                exporter,
                importer,
                port,
                q,
                data.importer_discharge_share,
            )
        )
    return aggregate_flows(flows)


@lru_cache(maxsize=64)
def solve_m3_baseline_2024(product: str, avoidance_regime: str, theta: float) -> dict:
    """M3's own 2024 baseline: least-distance LP with theta redirection cap."""
    data = baseline_data(product)
    rows, cols, cost, cell = _m3_cost_matrix(product, avoidance_regime)
    supply = {row: sum(cell.get((row, c), 0.0) for c in cols) for row in rows}
    demand = {c: sum(cell.get((row, c), 0.0) for row in rows) for c in cols}
    lower_bounds = {
        (row, c): (1.0 - theta) * q for (row, c), q in cell.items() if q > 0
    }
    solution = solve_transport_lp(
        rows,
        cols,
        supply,
        demand,
        cost,
        lower_bounds,
        allow_shortage=False,
    )
    return {
        "x": solution["x"],
        "loads_mt": flows_chokepoint_loads_mt(
            _m3_flows(product, solution["x"], data), product, avoidance_regime
        ),
    }


@lru_cache(maxsize=64)
def run_m3_2026(
    product: str,
    quarter: str,
    bypass_case: str,
    avoidance_regime: str,
    theta: float,
) -> list[Flow]:
    """M3 least-distance reallocation under the 2026 Hormuz disruption."""
    data = baseline_data(product)
    disruption = supply_disruption(product, quarter, bypass_case)
    rows, cols, cost, cell = _m3_cost_matrix(product, avoidance_regime)
    supply: dict[str, float] = {}
    for row in rows:
        exporter, port = row.rsplit("|", 1)
        supply[row] = disruption.new_row_supply.get((exporter, port), 0.0)
    demand = dict(data.importer_total)
    lower_bounds: dict[tuple[str, str], float] = {}
    for (row, importer), q in cell.items():
        if q <= 0:
            continue
        exporter, port = row.rsplit("|", 1)
        # Baseline flows whose loading row does not use Hormuz are undisrupted.
        if data.row_hormuz.get((exporter, port), 0.0) <= 0:
            lower_bounds[(row, importer)] = (1.0 - theta) * q
    solution = solve_transport_lp(
        rows,
        cols,
        supply,
        demand,
        cost,
        lower_bounds,
        allow_shortage=True,
    )
    return _m3_flows(product, solution["x"], data)


# ---------------------------------------------------------------------------
# Full 2026 retrospective test
# ---------------------------------------------------------------------------


def model_flows_2026(
    model: str,
    product: str,
    quarter: str,
    bypass_case: str,
    avoidance_regime: str,
) -> list[Flow] | None:
    """Return flows for a 2026 model, or None for M0 (persistence)."""
    if model == "M0":
        return None
    if model == "M1":
        return run_m1_2026(product, quarter, bypass_case, avoidance_regime)
    if model == "M2":
        return run_m2_2026(product, quarter, bypass_case, avoidance_regime)
    if model.startswith("M3_"):
        theta_key = model.removeprefix("M3_")
        if theta_key not in THETAS:
            raise ValueError(f"unknown model {model!r}")
        return run_m3_2026(
            product,
            quarter,
            bypass_case,
            avoidance_regime,
            THETAS[theta_key],
        )
    raise ValueError(f"unknown model {model!r}")


@lru_cache(maxsize=256)
def model_chokepoint_loads_2026(
    model: str,
    product: str,
    quarter: str,
    bypass_case: str,
    avoidance_regime: str,
) -> dict[str, float]:
    """Predicted 2026 chokepoint loads in native units for one model case."""
    if model == "M0":
        # M0 has no model level; it predicts zero change. Loads are set to the
        # model baseline so the change is zero.
        loads_mt = baseline_chokepoint_loads_mt(product, avoidance_regime)
        return {ch: mt_to_native(product, q, YEAR) for ch, q in loads_mt.items()}
    flows = model_flows_2026(model, product, quarter, bypass_case, avoidance_regime)
    assert flows is not None
    loads_mt = flows_chokepoint_loads_mt(flows, product, avoidance_regime)
    # Fill missing chokepoints with zero.
    return {ch: mt_to_native(product, q, YEAR) for ch, q in loads_mt.items()}


def model_chokepoint_change_2026(
    model: str,
    product: str,
    quarter: str,
    bypass_case: str,
    avoidance_regime: str,
) -> dict[str, float]:
    """Predicted change (model disrupted - model own 2024 baseline) native."""
    if model == "M0":
        return {}
    disrupted = model_chokepoint_loads_2026(
        model, product, quarter, bypass_case, avoidance_regime
    )
    if model.startswith("M3_"):
        theta_key = model.removeprefix("M3_")
        baseline = solve_m3_baseline_2024(
            product, avoidance_regime, THETAS[theta_key]
        )["loads_mt"]
    else:
        baseline = baseline_chokepoint_loads_mt(product, avoidance_regime)
    baseline_native = {
        ch: mt_to_native(product, q, YEAR) for ch, q in baseline.items()
    }
    all_ch = set(disrupted) | set(baseline_native)
    return {
        ch: disrupted.get(ch, 0.0) - baseline_native.get(ch, 0.0) for ch in all_ch
    }


def eia_test_series() -> dict[str, dict[str, dict[str, float | None]]]:
    """Return EIA 2025-2026 native values for crude and LNG chokepoints."""
    eia = load_eia()
    out: dict[str, dict[str, dict[str, float | None]]] = {}
    periods = ("2Q25", "3Q25", "4Q25", "2Q26", "3Q26")
    chokepoints = [eia_name for eia_name, _internal in TEST_CHOKEPOINTS] + ["hormuz"]
    for product in ("crude", "lng"):
        out[product] = {}
        for ch in chokepoints:
            out[product][ch] = {
                period: eia_value(eia, ch, product, period) for period in periods
            }
    return out


def eia_observed_changes() -> dict[tuple[str, str, str], dict[str, float | None]]:
    """Observed EIA changes keyed by (product, eia_chokepoint, quarter)."""
    series = eia_test_series()
    out: dict[tuple[str, str, str], dict[str, float | None]] = {}
    for product in ("crude", "lng"):
        for ch, values in series[product].items():
            baseline_values = [values["2Q25"], values["3Q25"], values["4Q25"]]
            base = baseline_mean(baseline_values)
            for quarter in TEST_QUARTERS:
                out[(product, ch, quarter)] = {
                    "baseline_mean": base,
                    "observed_value": values[quarter],
                    "observed_change": observed_change(values[quarter], baseline_values),
                }
    return out


def _cases() -> list[dict]:
    cases: list[dict] = []
    for avoidance in AVOIDANCE_REGIMES:
        for product in ("crude", "lng"):
            bypass_cases = (
                tuple(BYPASS_CASES) if product == "crude" else (LNG_BYPASS_CASE,)
            )
            for bypass_case in bypass_cases:
                for quarter in TEST_QUARTERS:
                    cases.append(
                        {
                            "avoidance": avoidance,
                            "product": product,
                            "bypass_case": bypass_case,
                            "quarter": quarter,
                        }
                    )
    return cases


@lru_cache(maxsize=1)
def run_2026_test() -> dict:
    """Evaluate M0-M3 against EIA changes and return result tables."""
    observed = eia_observed_changes()
    comparison_rows: list[dict] = []

    for case in _cases():
        avoidance = case["avoidance"]
        product = case["product"]
        bypass = case["bypass_case"]
        quarter = case["quarter"]
        band = dead_band(product)
        unit = "mbd" if product == "crude" else "bcfd"
        predictions: dict[str, dict[str, float]] = {}
        for model in MODEL_NAMES:
            if model == "M0":
                predictions[model] = {eia: 0.0 for eia, _int in TEST_CHOKEPOINTS}
            else:
                changes = model_chokepoint_change_2026(
                    model, product, quarter, bypass, avoidance
                )
                predictions[model] = {
                    eia: float(changes.get(internal, 0.0))
                    for eia, internal in TEST_CHOKEPOINTS
                }
        for model in MODEL_NAMES:
            for eia_name, internal in TEST_CHOKEPOINTS:
                obs = observed[(product, eia_name, quarter)]["observed_change"]
                pred = predictions[model][eia_name]
                error = None if obs is None else pred - obs
                comparison_rows.append(
                    {
                        "avoidance": avoidance,
                        "product": product,
                        "bypass_case": bypass,
                        "quarter": quarter,
                        "unit": unit,
                        "model": model,
                        "model_label": MODEL_LABELS[model],
                        "chokepoint": eia_name,
                        "internal_chokepoint": internal,
                        "predicted_change": pred,
                        "observed_change": obs,
                        "error": error,
                        "abs_error": None if error is None else abs(error),
                        "dead_band": band,
                        "sign_hit": sign_hit(pred, obs, band),
                        "scored": True,
                    }
                )
            # Hormuz diagnostic row (never scored because residual is input).
            obs_h = observed[(product, "hormuz", quarter)]["observed_change"]
            if model == "M0":
                pred_h = 0.0
            else:
                pred_h = float(
                    model_chokepoint_change_2026(
                        model, product, quarter, bypass, avoidance
                    ).get("hormuz", 0.0)
                )
            comparison_rows.append(
                {
                    "avoidance": avoidance,
                    "product": product,
                    "bypass_case": bypass,
                    "quarter": quarter,
                    "unit": unit,
                    "model": model,
                    "model_label": MODEL_LABELS[model],
                    "chokepoint": "hormuz",
                    "internal_chokepoint": "hormuz",
                    "predicted_change": pred_h,
                    "observed_change": obs_h,
                    "error": None if obs_h is None else pred_h - obs_h,
                    "abs_error": None if obs_h is None else abs(pred_h - obs_h),
                    "dead_band": band,
                    "sign_hit": sign_hit(pred_h, obs_h, band),
                    "scored": False,
                }
            )

    metrics_rows: list[dict] = []
    leave_one_out_rows: list[dict] = []
    scored_rows = [row for row in comparison_rows if row["scored"]]
    for avoidance in AVOIDANCE_REGIMES:
        for product in ("crude", "lng"):
            bypass_cases = (
                tuple(BYPASS_CASES) if product == "crude" else (LNG_BYPASS_CASE,)
            )
            unit = "mbd" if product == "crude" else "bcfd"
            for bypass in bypass_cases:
                for quarter_scope in ("2Q26", "3Q26", "all"):
                    rows_scope = [
                        r
                        for r in scored_rows
                        if r["avoidance"] == avoidance
                        and r["product"] == product
                        and r["bypass_case"] == bypass
                        and (quarter_scope == "all" or r["quarter"] == quarter_scope)
                    ]
                    for model in MODEL_NAMES:
                        model_rows = [r for r in rows_scope if r["model"] == model]
                        scored = [
                            r for r in model_rows if r["observed_change"] is not None
                        ]
                        errors = [r["error"] for r in scored if r["error"] is not None]
                        obs_abs = [abs(r["observed_change"]) for r in scored]
                        hits = [
                            bool(r["sign_hit"])
                            for r in scored
                            if r["sign_hit"] is not None
                        ]
                        model_mae = mae(errors)
                        m0_mae = mae(obs_abs)
                        leave_one_out_ratios: list[float] = []
                        chokepoints = sorted({r["chokepoint"] for r in scored})
                        for dropped in chokepoints:
                            kept = [r for r in scored if r["chokepoint"] != dropped]
                            kept_errors = [
                                r["error"] for r in kept if r["error"] is not None
                            ]
                            kept_obs = [abs(r["observed_change"]) for r in kept]
                            kept_ratio = ratio_to_baseline(
                                mae(kept_errors), mae(kept_obs)
                            )
                            if kept_errors:
                                leave_one_out_rows.append(
                                    {
                                        "avoidance": avoidance,
                                        "product": product,
                                        "bypass_case": bypass,
                                        "quarter_scope": quarter_scope,
                                        "model": model,
                                        "model_label": MODEL_LABELS[model],
                                        "left_out_chokepoint": dropped,
                                        "n_scored": len(kept_errors),
                                        "mae_model": mae(kept_errors),
                                        "mae_m0": mae(kept_obs),
                                        "ratio_to_m0": kept_ratio,
                                    }
                                )
                            if kept_ratio is not None:
                                leave_one_out_ratios.append(kept_ratio)
                        metrics_rows.append(
                            {
                                "avoidance": avoidance,
                                "product": product,
                                "bypass_case": bypass,
                                "quarter": quarter_scope,
                                "unit": unit,
                                "model": model,
                                "model_label": MODEL_LABELS[model],
                                "n_scored": len(errors),
                                "mae": model_mae,
                                "m0_mae": m0_mae,
                                "ratio_to_m0": ratio_to_baseline(model_mae, m0_mae),
                                "sign_scored": len(hits),
                                "sign_hits": sum(1 for h in hits if h),
                                "sign_hit_rate": (
                                    sum(1 for h in hits if h) / len(hits)
                                    if hits
                                    else None
                                ),
                                "leave_one_chokepoint_out_ratio_min": (
                                    min(leave_one_out_ratios) if leave_one_out_ratios else None
                                ),
                                "leave_one_chokepoint_out_ratio_max": (
                                    max(leave_one_out_ratios) if leave_one_out_ratios else None
                                ),
                            }
                        )
    comparison_rows.sort(
        key=lambda r: (
            r["avoidance"],
            r["product"],
            r["bypass_case"],
            r["quarter"],
            r["chokepoint"],
            MODEL_NAMES.index(r["model"]),
        )
    )
    metrics_rows.sort(
        key=lambda r: (
            r["avoidance"],
            r["product"],
            r["bypass_case"],
            r["quarter"],
            MODEL_NAMES.index(r["model"]),
        )
    )
    leave_one_out_rows.sort(
        key=lambda r: (
            r["avoidance"],
            r["product"],
            r["bypass_case"],
            r["quarter_scope"],
            MODEL_NAMES.index(r["model"]),
            r["left_out_chokepoint"],
        )
    )
    return {
        "comparison": comparison_rows,
        "metrics": metrics_rows,
        "leave_one_out": leave_one_out_rows,
    }


def write_2026_test_files(results: dict, out_dir: Path | None = None) -> None:
    """Write disruption_* result files."""
    out_dir = out_dir if out_dir is not None else RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    fields = [
        "avoidance",
        "product",
        "bypass_case",
        "quarter",
        "unit",
        "model",
        "model_label",
        "chokepoint",
        "internal_chokepoint",
        "predicted_change",
        "observed_change",
        "error",
        "abs_error",
        "dead_band",
        "sign_hit",
        "scored",
    ]
    with (out_dir / "disruption_comparison.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in results["comparison"]:
            writer.writerow({k: _cell(row.get(k)) for k in fields})
    metric_fields = [
        "avoidance",
        "product",
        "bypass_case",
        "quarter",
        "unit",
        "model",
        "model_label",
        "n_scored",
        "mae",
        "m0_mae",
        "ratio_to_m0",
        "sign_scored",
        "sign_hits",
        "sign_hit_rate",
        "leave_one_chokepoint_out_ratio_min",
        "leave_one_chokepoint_out_ratio_max",
    ]
    with (out_dir / "disruption_metrics.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=metric_fields)
        writer.writeheader()
        for row in results["metrics"]:
            writer.writerow({k: _cell(row.get(k)) for k in metric_fields})
    leave_one_out_fields = [
        "avoidance",
        "product",
        "bypass_case",
        "quarter_scope",
        "model",
        "model_label",
        "left_out_chokepoint",
        "n_scored",
        "mae_model",
        "mae_m0",
        "ratio_to_m0",
    ]
    with (out_dir / "disruption_leave_one_out.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=leave_one_out_fields)
        writer.writeheader()
        for row in results["leave_one_out"]:
            writer.writerow({k: _cell(row.get(k)) for k in leave_one_out_fields})

    # Supply / disruption input table.
    supply_fields = [
        "avoidance",
        "product",
        "bypass_case",
        "quarter",
        "exporter",
        "baseline_supply_mt",
        "baseline_hormuz_mt",
        "residual_hormuz_mt",
        "bypass_mt",
        "new_supply_mt",
        "lost_supply_mt",
        "world_availability",
        "residual_native_input",
        "bypass_native_input_mbd",
        "uae_spare_mbd",
        "fujairah_loading_mbd",
    ]
    with (out_dir / "disruption_supply.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=supply_fields)
        writer.writeheader()
        for case in _cases():
            product = case["product"]
            bypass = case["bypass_case"]
            quarter = case["quarter"]
            avoidance = case["avoidance"]
            disruption = supply_disruption(product, quarter, bypass)
            data = baseline_data(product)
            fuj_mbd = mt_to_native(product, data.fujairah_loading_mt, YEAR)
            for exporter in sorted(data.exporter_total):
                if exporter not in data.gulf_exporters:
                    continue
                new_supply = disruption.new_exporter_total.get(exporter, 0.0)
                residual = disruption.residual_by_exporter_mt.get(exporter, 0.0)
                # Bypass by exporter for SAU/ARE from the used amounts.
                bypass_e = 0.0
                if exporter == "SAU":
                    bypass_e = disruption.bypass_sau_used_mt
                elif exporter == "ARE":
                    bypass_e = disruption.bypass_are_used_mt
                writer.writerow(
                    {
                        k: _cell(v)
                        for k, v in {
                            "avoidance": avoidance,
                            "product": product,
                            "bypass_case": bypass,
                            "quarter": quarter,
                            "exporter": exporter,
                            "baseline_supply_mt": data.exporter_total[exporter],
                            "baseline_hormuz_mt": data.exporter_hormuz[exporter],
                            "residual_hormuz_mt": residual,
                            "bypass_mt": bypass_e,
                            "new_supply_mt": new_supply,
                            "lost_supply_mt": disruption.lost_by_exporter_mt.get(
                                exporter, 0.0
                            ),
                            "world_availability": disruption.world_availability,
                            "residual_native_input": disruption.residual_native,
                            "bypass_native_input_mbd": (
                                ""
                                if disruption.bypass_native_mbd is None
                                else disruption.bypass_native_mbd
                            ),
                            "uae_spare_mbd": disruption.uae_spare_mbd,
                            "fujairah_loading_mbd": fuj_mbd,
                        }.items()
                    }
                )

    # Baseline model loads under both avoidance regimes.
    base_rows: list[dict] = []
    for avoidance in AVOIDANCE_REGIMES:
        for product in ("crude", "lng"):
            loads = baseline_chokepoint_loads_native(product, avoidance)
            for ch in sorted(set(loads) | {"hormuz", "malacca", "suez", "bab_el_mandeb"}):
                base_rows.append(
                    {
                        "avoidance": avoidance,
                        "product": product,
                        "unit": "mbd" if product == "crude" else "bcfd",
                        "chokepoint": ch,
                        "load_native": loads.get(ch, 0.0),
                    }
                )
    with (out_dir / "disruption_baseline_2024.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["avoidance", "product", "unit", "chokepoint", "load_native"],
        )
        writer.writeheader()
        writer.writerows(base_rows)

    # Assumptions / inputs JSON.
    cal = calibrated_shares()
    meta = {
        "year_basis": YEAR,
        "days_basis": DAYS_BASIS,
        "native_conversion": {
            "crude_bbl_per_tonne": 7.33,
            "lng_bcf_per_mt": 48.0,
        },
        "retrospective_warning": (
            "Conditional retrospective test: the 2026 EIA numbers were known "
            "when the models were written. Residual Hormuz flows are observed "
            "2026 inputs; the 2.6 mb/d bypass is from EIA June 2025 (pre-crisis), "
            "while the 4.7 mb/d bypass is from the EIA page updated 3 March 2026, "
            "after the disruption began. This is not a blind forecast."
        ),
        "test_question": (
            "Given how much crude and LNG still passes Hormuz and two bypass "
            "cases, where do the remaining flows go?"
        ),
        "hormuz_residual_native": HORMUZ_RESIDUAL_NATIVE,
        "bypass_cases_mbd_crude": BYPASS_CASES,
        "bypass_case_basis": {
            "2.6": "EIA, June 2025 (pre-crisis input)",
            "4.7": "EIA page updated 3 March 2026 (after-the-fact information)",
        },
        "bypass_note": (
            "No LNG bypass exists. UAE spare = max(0, 1.8 - 2024 Fujairah "
            "crude loading); rest Saudi."
        ),
        "uae_fujairah_pipeline_capacity_mbd": UAE_FUJAIRAH_PIPELINE_CAPACITY_MBD,
        "calibrated_shares": cal,
        "avoidance_regimes": list(AVOIDANCE_REGIMES),
        "dead_bands_native": {"crude": 0.2, "lng": 0.3},
        "ipf_floor_mt": IPF_FLOOR_MT,
        "shortage_penalty": SHORTAGE_PENALTY,
        "scored_chokepoints": list(SCORED_CHOKEPOINTS),
        "fuel_mix": "Hormuz excluded from MAE/ratios/sign hits because the residual is an input.",
    }
    (out_dir / "disruption_assumptions.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8"
    )


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        return f"{value:.10g}"
    return value


# Convenience alias for baseline exports used in docs/tests.
def baseline_model_loads_native(product: str, avoidance_regime: str) -> dict[str, float]:
    return baseline_chokepoint_loads_native(product, avoidance_regime)


# Keep lint quiet about unused helper exports.
_ = (Iterable, Route)
