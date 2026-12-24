"""Baseline chokepoint loads for 2022-2024 and Red Sea avoidance calibration."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

from .constants import (
    DATA_DIR,
    RESULTS_DIR,
    days_in_year,
    mt_to_native,
    native_to_mt,
)
from .data import clean_year, routed_legs
from .ports import PORTS
from .routing import (
    LONG_HAUL_SUEZ_RULE_BASIS,
    LONG_HAUL_SUEZ_RULE_REASON,
    crude_long_haul_avoids_suez,
    trade_region,
)
from .seagraph import (
    SeaGraph,
    cache_key,
    fill_route_cache,
    get_graph,
    load_route_cache,
)

EIA_FILES = ("eia_chokepoints_2020_1h25.csv", "eia_chokepoints_2q25_3q26.csv")

# Display order: (EIA name, internal graph name).
CHOKEPOINT_ORDER = [
    ("malacca", "malacca"),
    ("hormuz", "hormuz"),
    ("suez_sumed", "suez"),
    ("bab_el_mandeb", "bab_el_mandeb"),
    ("cape_good_hope", "cape_good_hope"),
    ("danish_straits", "danish_straits"),
    ("dardanelles", "dardanelles"),
    ("bosporus", "bosporus"),
    ("panama", "panama"),
    ("sunda", "sunda"),
    ("lombok", "lombok"),
    ("gibraltar", "gibraltar"),
]

AVOIDANCE_CLOSURE = ("bab_el_mandeb", "suez")

# Closure sets whose port-to-port routes are precomputed for the public API
# and the closure scenario names used by the public API.
API_PRECOMPUTED_CLOSED_SETS: tuple[tuple[str, ...], ...] = (
    (),
    ("hormuz",),
    ("malacca",),
    ("lombok", "malacca", "sunda"),
    ("bab_el_mandeb", "suez"),
    ("bab_el_mandeb", "hormuz", "suez"),
    ("bosporus", "dardanelles"),
    ("danish_straits",),
    ("panama",),
)

# Product-specific routing rules and calibrated constants (baseline rules).
PRODUCT_BASE_CLOSED: dict[str, tuple[str, ...]] = {
    # Laden VLCCs do not fit through Panama and find Sunda too shallow.
    "crude": ("panama", "sunda"),
    # LNG carriers may use Sunda; Panama is handled by a calibrated share.
    "lng": (),
}
PANAMA_LNG_TARGET_BCFD = 0.3
PANAMA_LNG_TARGET_BASIS = (
    "EIA reports about 0.3 Bcf/d of LNG through Panama in 2025 "
    "(0.3 Bcf/d in 2Q25 and 4Q25 in the transcribed EIA table)"
)
PANAMA_CRUDE_EIA_REFERENCE_MBD = 0.1
PANAMA_CRUDE_RULE_BASIS = (
    "EIA Table 7 reports 0.1 mb/d crude through Panama in every year; "
    "large laden crude tankers do not fit through the canal"
)
SUNDA_CRUDE_ASSUMPTION = (
    "Sunda Strait is shallow for laden VLCCs; crude default routes exclude "
    "Sunda while Lombok stays open. LNG carriers may use Sunda. In the "
    "Malacca scenario crude goes via Lombok."
)
RED_SEA_ELIGIBILITY_RULE = (
    "Avoidance applies only to non-Russian through traffic whose default "
    "route uses BOTH bab_el_mandeb and suez after the long-haul Suez rule. "
    "Cargo loaded inside the Red Sea (Yanbu) going east uses bab_el_mandeb "
    "only and has no reasonable alternative; cargo from Yanbu going north "
    "uses suez only. Russian exports are exempt. The share is calibrated on "
    "EIA Bab el-Mandeb 2024."
)

# Closed-set combinations that must exist in the port-pair route cache.
def closure_sets() -> tuple[tuple[str, ...], ...]:
    crude_base = tuple(sorted(PRODUCT_BASE_CLOSED["crude"]))
    cape_lng = tuple(
        sorted(set(AVOIDANCE_CLOSURE) | {"panama"})
    )
    cape_crude = tuple(sorted(set(crude_base) | set(cape_lng)))
    long_haul_crude = tuple(sorted(set(crude_base) | {"suez"}))
    baseline_sets = {(), crude_base, cape_lng, cape_crude, long_haul_crude}
    all_sets = baseline_sets | {tuple(sorted(closed)) for closed in API_PRECOMPUTED_CLOSED_SETS}
    return tuple(sorted(all_sets, key=lambda item: (len(item), item)))


def load_eia(raw_dir: Path | None = None) -> dict[tuple[str, str, str], float | None]:
    """Load EIA chokepoint table. Blank values are stored as None."""
    raw_dir = raw_dir if raw_dir is not None else DATA_DIR
    data: dict[tuple[str, str, str], float | None] = {}
    for name in EIA_FILES:
        path = raw_dir / name
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                raw = row["value"].strip()
                value = None if raw == "" else float(raw)
                data[(row["chokepoint"], row["measure"], row["period"])] = value
    return data


def eia_value(
    eia: dict[tuple[str, str, str], float | None],
    chokepoint_eia: str,
    product: str,
    period: str,
) -> float | None:
    measure = "crude_mbd" if product == "crude" else "lng_bcfd"
    return eia.get((chokepoint_eia, measure, str(period)))


def _route_from_memory(
    origin: str,
    destination: str,
    closed: tuple[str, ...],
    cache: dict[str, dict],
    graph: SeaGraph | None,
) -> tuple[float, frozenset[str], bool]:
    key = cache_key(origin, destination, closed)
    item = cache.get(key)
    if item is not None:
        if not item.get("reachable", True):
            return math.inf, frozenset(), False
        return float(item["distance_km"]), frozenset(item["chokepoints"]), True
    if graph is None:
        raise KeyError(f"route cache missing {key}")
    route = graph.route(origin, destination, closed)
    cache[key] = route.to_json()
    return route.distance_km, route.chokepoints, route.reachable


def _leg_quantity_by_route(
    year: int,
    case: str,
    *,
    raw_dir: Path | None = None,
    cache: dict[str, dict] | None = None,
    graph: SeaGraph | None = None,
    are_inside_share: float | None = None,
    panama_share_override: float | None = None,
) -> dict:
    """Compute base and calibrated chokepoint loads for a year and case.

    Crude closes Panama and Sunda by rule; LNG may use both, with a single
    Panama share calibrated on 0.3 Bcf/d in 2024 and carried to 2022-2023.
    Red Sea avoidance applies only to non-Russian through traffic whose
    default route uses BOTH Bab el-Mandeb and Suez and is calibrated on EIA
    Bab el-Mandeb 2024 only; it is zero in 2022 and 2023.
    """
    cache = {} if cache is None else cache
    cleaning = clean_year(year, raw_dir)
    all_cases: dict[str, dict] = {}
    for product in ("crude", "lng"):
        base_closed = PRODUCT_BASE_CLOSED[product]
        # Both Red Sea avoidance and the Panama alternative use the Cape route:
        # close Bab el-Mandeb, Suez and Panama together so neither rerouting
        # leaks into the other chokepoint calibration.
        avoid_closed = tuple(
            sorted(set(base_closed) | set(AVOIDANCE_CLOSURE) | {"panama"})
        )
        panama_closed = avoid_closed
        legs = [
            leg
            for leg in routed_legs(
                cleaning,
                unattributed_case=case,
                are_inside_share=are_inside_share,
            )
            if leg["product"] == product
        ]
        base_loads_mt: dict[str, float] = {}
        default_bab_mt = 0.0
        eligible_bab_mt = 0.0
        eligible_bab: list[dict] = []
        default_panama_mt = 0.0
        eligible_panama_mt = 0.0
        eligible_panama: list[dict] = []
        total_seaborne = 0.0
        total_overland = 0.0
        sau_hormuz_mt = 0.0
        long_haul_rule_mt = 0.0
        long_haul_rerouted_mt = 0.0
        for leg in legs:
            q = leg["q_mt"]
            if leg["overland"]:
                total_overland += q
                continue
            total_seaborne += q
            origin = leg["loading_port"]
            destination = leg["discharge_port"]
            leg_base_closed = base_closed
            if product == "crude" and crude_long_haul_avoids_suez(
                leg["exporter"], leg["importer"]
            ):
                long_haul_rule_mt += q
                leg_base_closed = tuple(sorted(set(base_closed) | {"suez"}))
            _dist0, chokes0, reach0 = _route_from_memory(
                origin, destination, leg_base_closed, cache, graph
            )
            if not reach0:
                raise RuntimeError(
                    f"no base route for {origin}->{destination} ({year} {product})"
                )
            if leg_base_closed != base_closed:
                _d, chokes_no_rule, reach_no_rule = _route_from_memory(
                    origin, destination, base_closed, cache, graph
                )
                if reach_no_rule and "suez" in chokes_no_rule:
                    long_haul_rerouted_mt += q
            for ch in chokes0:
                base_loads_mt[ch] = base_loads_mt.get(ch, 0.0) + q
            if product == "crude" and leg["exporter"] == "SAU" and "hormuz" in chokes0:
                sau_hormuz_mt += q
            if "bab_el_mandeb" in chokes0:
                default_bab_mt += q
                if leg["exporter"] != "RUS" and "suez" in chokes0:
                    _dist1, chokes1, reach1 = _route_from_memory(
                        origin, destination, avoid_closed, cache, graph
                    )
                    if reach1:
                        eligible_bab_mt += q
                        eligible_bab.append(
                            {"q": q, "c0": chokes0, "c1": chokes1}
                        )
            if product == "lng" and "panama" in chokes0:
                default_panama_mt += q
                _dist2, chokes2, reach2 = _route_from_memory(
                    origin, destination, panama_closed, cache, graph
                )
                if reach2:
                    eligible_panama_mt += q
                    eligible_panama.append(
                        {"q": q, "c0": chokes0, "c1": chokes2}
                    )
        # A route cannot realistically use both Panama and Bab+Suez; guard
        # against double counting if the geometry ever produces such a path.
        bab_keys = {(tuple(sorted(item["c0"])), item["q"]) for item in eligible_bab}
        for item in eligible_panama:
            if (tuple(sorted(item["c0"])), item["q"]) in bab_keys:
                raise RuntimeError("flow is eligible for both Bab and Panama moves")

        eia = load_eia(raw_dir) if year == 2024 else {}
        avoidance_share = 0.0
        avoidance_unclamped = 0.0
        avoidance_bound_hit = False
        target_bab_mt: float | None = None
        if year == 2024:
            bab_eia = eia_value(eia, "bab_el_mandeb", product, "2024")
            if bab_eia is not None:
                target_bab_mt = native_to_mt(product, bab_eia, year)
                if eligible_bab_mt > 0:
                    avoidance_unclamped = (
                        default_bab_mt - target_bab_mt
                    ) / eligible_bab_mt
                    avoidance_share = min(1.0, max(0.0, avoidance_unclamped))
                    avoidance_bound_hit = (
                        avoidance_unclamped <= 0.0 or avoidance_unclamped >= 1.0
                    )
                else:
                    avoidance_bound_hit = target_bab_mt < default_bab_mt

        panama_share = 0.0
        panama_unclamped = 0.0
        panama_bound_hit = False
        panama_target_mt: float | None = None
        panama_target_bcfd: float | None = None
        panama_calibration_year: int | None = None
        panama_is_calibration = False
        if product == "lng":
            if year == 2024:
                panama_target_bcfd = PANAMA_LNG_TARGET_BCFD
                panama_target_mt = native_to_mt("lng", PANAMA_LNG_TARGET_BCFD, year)
                panama_calibration_year = 2024
                panama_is_calibration = True
                if eligible_panama_mt > 0:
                    panama_unclamped = (
                        default_panama_mt - panama_target_mt
                    ) / eligible_panama_mt
                    panama_share = min(1.0, max(0.0, panama_unclamped))
                    panama_bound_hit = (
                        panama_unclamped <= 0.0 or panama_unclamped >= 1.0
                    )
                else:
                    panama_bound_hit = panama_target_mt < default_panama_mt
            elif panama_share_override is not None:
                panama_share = panama_share_override
                panama_calibration_year = 2024
                panama_is_calibration = False

        model_loads_mt = dict(base_loads_mt)
        for item in eligible_bab:
            moved = item["q"] * avoidance_share
            for ch in item["c0"]:
                model_loads_mt[ch] = model_loads_mt.get(ch, 0.0) - moved
            for ch in item["c1"]:
                model_loads_mt[ch] = model_loads_mt.get(ch, 0.0) + moved
        for item in eligible_panama:
            moved = item["q"] * panama_share
            for ch in item["c0"]:
                model_loads_mt[ch] = model_loads_mt.get(ch, 0.0) - moved
            for ch in item["c1"]:
                model_loads_mt[ch] = model_loads_mt.get(ch, 0.0) + moved
        # Clean tiny numerical residues.
        model_loads_mt = {
            ch: (0.0 if abs(q) < 1e-9 else q) for ch, q in model_loads_mt.items()
        }
        all_cases[product] = {
            "year": year,
            "case": case,
            "product": product,
            "base_closed": list(base_closed),
            "avoidance_closure": list(avoid_closed),
            "avoidance_share": avoidance_share,
            "avoidance_unclamped_share": avoidance_unclamped,
            "avoidance_bound_hit": avoidance_bound_hit,
            "calibration_year": 2024 if year == 2024 else None,
            "eligible_non_russian_bab_mt": eligible_bab_mt,
            "default_bab_mt": default_bab_mt,
            "target_bab_mt": target_bab_mt,
            "panama_avoidance_share": panama_share,
            "panama_unclamped_share": panama_unclamped,
            "panama_bound_hit": panama_bound_hit,
            "panama_default_mt": default_panama_mt,
            "panama_eligible_mt": eligible_panama_mt,
            "panama_target_mt": panama_target_mt,
            "panama_target_bcfd": panama_target_bcfd,
            "panama_calibration_year": panama_calibration_year,
            "panama_share_is_calibration": panama_is_calibration,
            "long_haul_rule_mt": long_haul_rule_mt,
            "long_haul_rerouted_mt": long_haul_rerouted_mt,
            "sau_hormuz_mt": sau_hormuz_mt,
            "base_loads_mt": base_loads_mt,
            "loads_mt": model_loads_mt,
            "loads_native": {
                ch: mt_to_native(product, q, year)
                for ch, q in model_loads_mt.items()
            },
            "total_seaborne_mt": total_seaborne,
            "total_overland_mt": total_overland,
            "total_clean_mt": total_seaborne + total_overland,
        }
    return all_cases


def suez_bab_decomposition(
    years: tuple[int, ...] = (2022, 2023),
    *,
    raw_dir: Path | None = None,
    cache: dict[str, dict] | None = None,
    graph: SeaGraph | None = None,
    product: str = "crude",
) -> list[dict]:
    """Decompose default Suez and Bab el-Mandeb loads by origin x destination region.

    Uses the base product rules (Panama and Sunda closed for crude) without the
    long-haul Suez rule and without Red Sea avoidance, so the table shows why
    the long-haul crude rule is needed.
    """
    raw_dir = raw_dir if raw_dir is not None else DATA_DIR
    if cache is None:
        cache = load_route_cache()
    totals: dict[tuple[int, str, str, str, str], float] = {}
    for year in years:
        cleaning = clean_year(year, raw_dir)
        legs = routed_legs(cleaning, unattributed_case="malaysia")
        base_closed = PRODUCT_BASE_CLOSED[product]
        for leg in legs:
            if leg["overland"] or leg["product"] != product:
                continue
            origin = leg["loading_port"]
            destination = leg["discharge_port"]
            _dist, chokes, reach = _route_from_memory(
                origin, destination, base_closed, cache, graph
            )
            if not reach:
                continue
            for ch in ("suez", "bab_el_mandeb"):
                if ch in chokes:
                    key = (
                        year,
                        ch,
                        trade_region(leg["exporter"]),
                        trade_region(leg["importer"]),
                        product,
                    )
                    totals[key] = totals.get(key, 0.0) + leg["q_mt"]
    rows: list[dict] = []
    for (year, ch, origin_region, dest_region, prod), q_mt in sorted(totals.items()):
        native = mt_to_native(prod, q_mt, year)
        rows.append(
            {
                "year": year,
                "product": prod,
                "chokepoint": ch,
                "origin_region": origin_region,
                "destination_region": dest_region,
                "q_mt": q_mt,
                "native_value": native,
                "native_unit": "mbd" if prod == "crude" else "bcfd",
            }
        )
    return rows


def _write_suez_bab_decomposition(path: Path, rows: list[dict]) -> None:
    fields = [
        "year",
        "product",
        "chokepoint",
        "origin_region",
        "destination_region",
        "q_mt",
        "native_value",
        "native_unit",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row[k] for k in fields})


def _comparison_rows(
    year: int,
    product: str,
    case_results: dict,
    eia: dict[tuple[str, str, str], float | None],
) -> list[dict]:
    rows: list[dict] = []
    loads_mt = case_results["loads_mt"]
    for eia_name, internal in CHOKEPOINT_ORDER:
        modeled_mt = loads_mt.get(internal, 0.0)
        modeled_native = mt_to_native(product, modeled_mt, year)
        eia_val = eia_value(eia, eia_name, product, str(year))
        error = None if eia_val is None else modeled_native - eia_val
        error_pct = (
            None
            if eia_val is None or eia_val == 0
            else (modeled_native - eia_val) / eia_val * 100.0
        )
        rows.append(
            {
                "year": year,
                "case": case_results["case"],
                "product": product,
                "chokepoint": eia_name,
                "internal_chokepoint": internal,
                "eia_metric": "mbd" if product == "crude" else "bcfd",
                "modeled_mt": modeled_mt,
                "modeled_native": modeled_native,
                "eia_value": eia_val,
                "error_native": error,
                "error_pct": error_pct,
                "abs_error_native": None if error is None else abs(error),
                "matched_to_eia": eia_val is not None,
            }
        )
    return rows


def collect_ports_for_cache(
    years: tuple[int, ...] = (2022, 2023, 2024),
    raw_dir: Path | None = None,
) -> tuple[list[str], list[str]]:
    loading: set[str] = set()
    discharge: set[str] = set()
    for year in years:
        cleaning = clean_year(year, raw_dir)
        for case in ("malaysia", "gulf"):
            for leg in routed_legs(cleaning, unattributed_case=case):
                if leg["overland"]:
                    continue
                loading.add(leg["loading_port"])
                discharge.add(leg["discharge_port"])
    return sorted(loading), sorted(discharge)


def ensure_route_cache(
    years: tuple[int, ...] = (2022, 2023, 2024),
    raw_dir: Path | None = None,
    cache_path: Path | None = None,
    *,
    graph: SeaGraph | None = None,
) -> dict[str, dict]:
    """Populate the route cache for all product and calibration closures."""
    cache_path = cache_path if cache_path is not None else RESULTS_DIR / "route_cache.json"
    cache = load_route_cache(cache_path)
    port_names = sorted(PORTS)
    api_sets = tuple(
        tuple(sorted(closed)) for closed in API_PRECOMPUTED_CLOSED_SETS
    )
    all_sets = closure_sets()
    base_sets = tuple(closed for closed in all_sets if closed not in set(api_sets))
    loading, discharge = collect_ports_for_cache(years, raw_dir)
    missing_api = any(
        cache_key(origin, destination, closed) not in cache
        or cache_key(destination, origin, closed) not in cache
        for closed in api_sets
        for origin in port_names
        for destination in port_names
    )
    missing_base = any(
        cache_key(origin, destination, closed) not in cache
        or cache_key(destination, origin, closed) not in cache
        for closed in base_sets
        for origin in loading
        for destination in discharge
    )
    if missing_api or missing_base:
        if graph is None:
            graph = get_graph()
        if missing_api:
            cache = fill_route_cache(
                graph,
                port_names,
                port_names,
                closed_sets=api_sets,
                cache_path=cache_path,
            )
        if missing_base:
            cache = fill_route_cache(
                graph,
                loading,
                discharge,
                closed_sets=base_sets,
                cache_path=cache_path,
            )
    return cache


def run_baseline(
    years: tuple[int, ...] = (2022, 2023, 2024),
    raw_dir: Path | None = None,
    out_dir: Path | None = None,
    *,
    graph: SeaGraph | None = None,
    cache: dict[str, dict] | None = None,
) -> dict:
    """Run the 2022-2024 baseline and return the results dictionary."""
    raw_dir = raw_dir if raw_dir is not None else DATA_DIR
    out_dir = out_dir if out_dir is not None else RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_path = out_dir / "route_cache.json"
    if cache is None:
        cache = ensure_route_cache(years, raw_dir, cache_path, graph=graph)
    eia = load_eia(raw_dir)
    decomposition_rows = suez_bab_decomposition(
        years=(2022, 2023), raw_dir=raw_dir, cache=cache, graph=graph
    )
    _write_suez_bab_decomposition(out_dir / "suez_bab_decomposition.csv", decomposition_rows)

    results: dict = {
        "meta": {
            "years": list(years),
            "calibration_year": 2024,
            "calibration_chokepoint": "bab_el_mandeb",
            "panama_calibration_year": 2024,
            "avoidance_closure": list(AVOIDANCE_CLOSURE),
            "product_base_closed": {
                product: list(closed) for product, closed in PRODUCT_BASE_CLOSED.items()
            },
            "avoidance_rule": RED_SEA_ELIGIBILITY_RULE,
            "panama_lng_target_bcfd": PANAMA_LNG_TARGET_BCFD,
            "panama_lng_target_basis": PANAMA_LNG_TARGET_BASIS,
            "panama_crude_eia_reference_mbd": PANAMA_CRUDE_EIA_REFERENCE_MBD,
            "panama_crude_rule_basis": PANAMA_CRUDE_RULE_BASIS,
            "sunda_crude_assumption": SUNDA_CRUDE_ASSUMPTION,
            "long_haul_suez_rule_basis": LONG_HAUL_SUEZ_RULE_BASIS,
            "long_haul_suez_rule_reason": LONG_HAUL_SUEZ_RULE_REASON,
            "main_unattributed_case": "malaysia",
            "alternative_unattributed_case": "gulf",
            "days_per_year": {str(year): days_in_year(year) for year in years},
        },
        "years": {},
        "comparisons": {},
        "avoidance": {},
    }

    # Calibrate the LNG Panama share on 2024 first so 2022-2023 can show the
    # same share (they have no matching annual Panama value in the data).
    cal_2024: dict[str, dict] = {}
    if 2024 in years:
        for case in ("malaysia", "gulf"):
            cal_2024[case] = _leg_quantity_by_route(
                2024, case, raw_dir=raw_dir, cache=cache
            )
        panama_share_2024 = cal_2024["malaysia"]["lng"]["panama_avoidance_share"]
    else:
        probe = _leg_quantity_by_route(2024, "malaysia", raw_dir=raw_dir, cache=cache)
        panama_share_2024 = probe["lng"]["panama_avoidance_share"]

    for year in years:
        case_names = ("malaysia", "gulf") if year == 2024 else ("malaysia",)
        results["years"][str(year)] = {}
        results["comparisons"][str(year)] = {}
        results["avoidance"][str(year)] = {}
        for case in case_names:
            if year == 2024:
                year_case = cal_2024.get(case)
                if year_case is None:
                    year_case = _leg_quantity_by_route(
                        2024, case, raw_dir=raw_dir, cache=cache
                    )
            else:
                year_case = _leg_quantity_by_route(
                    year,
                    case,
                    raw_dir=raw_dir,
                    cache=cache,
                    panama_share_override=panama_share_2024,
                )
            results["years"][str(year)][case] = year_case
            results["comparisons"][str(year)][case] = {}
            for product in ("crude", "lng"):
                results["comparisons"][str(year)][case][product] = _comparison_rows(
                    year, product, year_case[product], eia
                )
            for product in ("crude", "lng"):
                cr = year_case[product]
                results["avoidance"][str(year)][f"{case}_{product}"] = {
                    "case": case,
                    "product": product,
                    "avoidance_share": cr["avoidance_share"],
                    "avoidance_unclamped_share": cr["avoidance_unclamped_share"],
                    "avoidance_bound_hit": cr["avoidance_bound_hit"],
                    "default_bab_mt": cr["default_bab_mt"],
                    "target_bab_mt": cr["target_bab_mt"],
                    "eligible_non_russian_bab_mt": cr["eligible_non_russian_bab_mt"],
                    "modeled_bab_native": mt_to_native(
                        product, cr["loads_mt"].get("bab_el_mandeb", 0.0), year
                    ),
                    "panama_avoidance_share": cr["panama_avoidance_share"],
                    "panama_unclamped_share": cr["panama_unclamped_share"],
                    "panama_bound_hit": cr["panama_bound_hit"],
                    "panama_default_mt": cr["panama_default_mt"],
                    "panama_eligible_mt": cr["panama_eligible_mt"],
                    "panama_target_mt": cr["panama_target_mt"],
                    "panama_target_bcfd": cr["panama_target_bcfd"],
                    "panama_calibration_year": cr["panama_calibration_year"],
                    "panama_share_is_calibration": cr["panama_share_is_calibration"],
                    "modeled_panama_native": mt_to_native(
                        product, cr["loads_mt"].get("panama", 0.0), year
                    ),
                }

    # Malaysia unattributed-origin effect in 2024.
    mal = results["years"]["2024"]["malaysia"]["crude"]
    gulf = results["years"]["2024"]["gulf"]["crude"]
    effect: dict = {"chokepoints": {}}
    mys_chn = next(
        (
            f["q_mt"]
            for f in clean_year(2024, raw_dir).flows
            if f["product"] == "crude" and f["exporter"] == "MYS" and f["importer"] == "CHN"
        ),
        0.0,
    )
    effect["mys_chn_2024_mt"] = mys_chn
    effect["own_cap_mt"] = 20.0
    effect["extra_mt_2024"] = max(mys_chn - 20.0, 0.0)
    for ch_eia, internal in CHOKEPOINT_ORDER:
        mal_native = mt_to_native("crude", mal["loads_mt"].get(internal, 0.0), 2024)
        gulf_native = mt_to_native("crude", gulf["loads_mt"].get(internal, 0.0), 2024)
        eia_val = eia_value(eia, ch_eia, "crude", "2024")
        effect["chokepoints"][ch_eia] = {
            "malaysia_mbd": mal_native,
            "gulf_mbd": gulf_native,
            "delta_gulf_minus_malaysia_mbd": gulf_native - mal_native,
            "eia_mbd": eia_val,
        }
    results["mys_attribution_effect_2024"] = effect

    # UAE inside-Gulf share sensitivity on the 2024 Hormuz crude total.
    sensitivity: list[dict] = []
    eia_hormuz = eia_value(eia, "hormuz", "crude", "2024")
    for share in (0.5, 0.7, 0.9):
        case_res = _leg_quantity_by_route(
            2024,
            "malaysia",
            raw_dir=raw_dir,
            cache=cache,
            are_inside_share=share,
        )
        hormuz_mbd = mt_to_native(
            "crude", case_res["crude"]["loads_mt"].get("hormuz", 0.0), 2024
        )
        sensitivity.append(
            {
                "are_inside_gulf_share": share,
                "hormuz_model_mbd": hormuz_mbd,
                "eia_mbd": eia_hormuz,
                "error_mbd": None
                if eia_hormuz is None
                else hormuz_mbd - eia_hormuz,
            }
        )
    results["are_inside_gulf_sensitivity"] = sensitivity

    sau_mbd = mt_to_native(
        "crude", results["years"]["2024"]["malaysia"]["crude"]["sau_hormuz_mt"], 2024
    )
    results["sau_hormuz_2024"] = {
        "modeled_mbd": sau_mbd,
        "eia_tei65504_mbd": 5.5,
        "basis": "EIA Today in Energy 65504 (June 2025): 5.5 mb/d Saudi crude "
        "through Hormuz in 2024",
    }

    _write_baseline_files(results, out_dir)
    return results


def _cell(value):
    return "" if value is None else value


def _write_baseline_files(results: dict, out_dir: Path) -> None:
    # Main JSON.
    (out_dir / "baseline_results.json").write_text(
        json.dumps(results, indent=2, sort_keys=True), encoding="utf-8"
    )
    # Flat table for all years/cases/products/chokepoints. Explicitly convert
    # None to empty cells so columns never shift when an EIA value is absent.
    rows: list[dict] = []
    for year_str, cases in results["comparisons"].items():
        for case, products in cases.items():
            for product, product_rows in products.items():
                rows.extend(product_rows)
    fields = [
        "year",
        "case",
        "product",
        "chokepoint",
        "internal_chokepoint",
        "eia_metric",
        "modeled_mt",
        "modeled_native",
        "eia_value",
        "error_native",
        "error_pct",
        "abs_error_native",
        "matched_to_eia",
    ]
    with (out_dir / "baseline_table.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(fields)
        for row in rows:
            writer.writerow([_cell(row.get(field)) for field in fields])
    # Avoidance and Panama calibration table.
    avoid_fields = [
        "year",
        "case",
        "product",
        "avoidance_share",
        "avoidance_unclamped_share",
        "avoidance_bound_hit",
        "default_bab_mt",
        "target_bab_mt",
        "eligible_non_russian_bab_mt",
        "modeled_bab_native",
        "panama_avoidance_share",
        "panama_unclamped_share",
        "panama_bound_hit",
        "panama_default_mt",
        "panama_eligible_mt",
        "panama_target_mt",
        "panama_target_bcfd",
        "panama_calibration_year",
        "panama_share_is_calibration",
        "modeled_panama_native",
    ]
    with (out_dir / "avoidance_calibration.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.writer(handle)
        writer.writerow(avoid_fields)
        for year_str, entries in results["avoidance"].items():
            for _key, entry in entries.items():
                row = {"year": year_str, **entry}
                writer.writerow([_cell(row.get(field)) for field in avoid_fields])
    # Malaysia attribution effect table.
    effect = results["mys_attribution_effect_2024"]
    with (out_dir / "mys_attribution_effect.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "chokepoint",
                "malaysia_mbd",
                "gulf_mbd",
                "delta_gulf_minus_malaysia_mbd",
                "eia_mbd",
            ],
        )
        writer.writeheader()
        for ch, entry in effect["chokepoints"].items():
            writer.writerow({"chokepoint": ch, **entry})
    # UAE inside-Gulf share sensitivity on Hormuz.
    with (out_dir / "hormuz_are_sensitivity.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ["are_inside_gulf_share", "hormuz_model_mbd", "eia_mbd", "error_mbd"]
        )
        for row in results["are_inside_gulf_sensitivity"]:
            writer.writerow(
                [
                    f"{row['are_inside_gulf_share']:g}",
                    row["hormuz_model_mbd"],
                    _cell(row["eia_mbd"]),
                    _cell(row["error_mbd"]),
                ]
            )
    # Chokepoint/product rules with bases and reasons.
    rules = _chokepoint_rule_rows(results)
    rule_fields = [
        "rule_id",
        "product",
        "exporter",
        "importer",
        "chokepoint",
        "setting",
        "value",
        "basis",
        "reason",
    ]
    with (out_dir / "chokepoint_rules.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.writer(handle)
        writer.writerow(rule_fields)
        for row in rules:
            writer.writerow([_cell(row.get(field)) for field in rule_fields])


def _chokepoint_rule_rows(results: dict) -> list[dict]:
    crude_avoid = results["avoidance"].get("2024", {}).get("malaysia_crude", {})
    lng_avoid = results["avoidance"].get("2024", {}).get("malaysia_lng", {})
    panama_share = lng_avoid.get("panama_avoidance_share", 0.0)
    sau = results.get("sau_hormuz_2024", {})
    rows = [
        {
            "rule_id": "crude_long_haul_suez_excluded",
            "product": "crude",
            "exporter": "Americas|West Africa|Gulf",
            "importer": "Asia|Americas",
            "chokepoint": "suez",
            "setting": "closed_for_long_haul",
            "value": "",
            "basis": LONG_HAUL_SUEZ_RULE_BASIS,
            "reason": LONG_HAUL_SUEZ_RULE_REASON,
        },
        {
            "rule_id": "sunda_crude_excluded",
            "product": "crude",
            "exporter": "*",
            "importer": "*",
            "chokepoint": "sunda",
            "setting": "excluded_from_default",
            "value": "",
            "basis": "assumption",
            "reason": SUNDA_CRUDE_ASSUMPTION,
        },
        {
            "rule_id": "panama_crude_closed",
            "product": "crude",
            "exporter": "*",
            "importer": "*",
            "chokepoint": "panama",
            "setting": "closed",
            "value": "",
            "basis": PANAMA_CRUDE_RULE_BASIS,
            "reason": (
                "Crude default routes close Panama by rule; modeled Panama crude "
                f"load is 0.0 mb/d while EIA Table 7 reports "
                f"{PANAMA_CRUDE_EIA_REFERENCE_MBD:.1f} mb/d each year."
            ),
        },
        {
            "rule_id": "panama_lng_share_2024",
            "product": "lng",
            "exporter": "*",
            "importer": "*",
            "chokepoint": "panama",
            "setting": "calibrated_share",
            "value": f"{panama_share:.6f}",
            "basis": PANAMA_LNG_TARGET_BASIS,
            "reason": (
                "One share of eligible Panama LNG traffic is moved to the "
                "shortest route avoiding Panama and calibrated only on 0.3 Bcf/d "
                "in 2024. Applied to 2024; 2022-2023 have no matching annual "
                "Panama value in our data and use the same share (not a check)."
            ),
        },
        {
            "rule_id": "bab_suez_avoidance_eligibility",
            "product": "*",
            "exporter": "*",
            "importer": "*",
            "chokepoint": "bab_el_mandeb+suez",
            "setting": "eligibility_rule",
            "value": "",
            "basis": "assumption",
            "reason": RED_SEA_ELIGIBILITY_RULE,
        },
        {
            "rule_id": "bab_suez_avoidance_share_crude_2024",
            "product": "crude",
            "exporter": "*",
            "importer": "*",
            "chokepoint": "bab_el_mandeb+suez",
            "setting": "calibrated_share",
            "value": f"{crude_avoid.get('avoidance_share', 0.0):.6f}",
            "basis": "calibrated on EIA Bab el-Mandeb 2024",
            "reason": (
                "Share of eligible non-Russian through traffic using both "
                "Bab el-Mandeb and Suez moved to the Cape route."
            ),
        },
        {
            "rule_id": "bab_suez_avoidance_share_lng_2024",
            "product": "lng",
            "exporter": "*",
            "importer": "*",
            "chokepoint": "bab_el_mandeb+suez",
            "setting": "calibrated_share",
            "value": f"{lng_avoid.get('avoidance_share', 0.0):.6f}",
            "basis": "calibrated on EIA Bab el-Mandeb 2024",
            "reason": (
                "Share of eligible non-Russian through traffic using both "
                "Bab el-Mandeb and Suez moved to the Cape route."
            ),
        },
        {
            "rule_id": "sau_ras_tanura_share",
            "product": "crude",
            "exporter": "SAU",
            "importer": "*",
            "chokepoint": "hormuz",
            "setting": "loading_share",
            "value": "0.9",
            "basis": "EIA Today in Energy 65504 (June 2025): 5.5 mb/d Saudi crude "
            "through Hormuz in 2024",
            "reason": (
                "Ras Tanura inside-Gulf share 0.9, Yanbu outside-Hormuz 0.1; "
                f"model gives {sau.get('modeled_mbd', 0.0):.2f} mb/d Saudi crude "
                "through Hormuz in 2024 versus 5.5 mb/d EIA."
            ),
        },
    ]
    return rows
