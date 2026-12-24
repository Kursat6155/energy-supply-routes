"""Chokepoint closure scenarios on the 2024 baseline and exposure outputs.

Scenarios are illustrative closures on top of the 2024 baseline model with the
calibrated Red Sea avoidance and Panama LNG shares. Each scenario is evaluated
with M1 (frozen trade: reroute what can move, lose what cannot) and M2 (shared
shortage: IPF from the 2024 exporter-by-importer matrix to the remaining
supply and importer totals scaled by world availability).
"""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from .constants import RESULTS_DIR, mt_to_native
from .disruption import (
    YEAR,
    FLOOR_DROP_MT,
    IPF_FLOOR_MT,
    Flow,
    _allocate_exporter_pro_rata,
    _ipf_dense,
    _load_raw_routes,
    aggregate_flows,
    base_legs,
    baseline_chokepoint_loads_mt,
    baseline_data,
    expected_route_distance,
    flows_chokepoint_loads_mt,
    m1_flows_from_supply,
    m2_flows_from_supply,
    product_base_closed,
    regime_shares,
    route_cached,
    route_variants,
    supply_disruption_full_closure,
)
from .exposure import (
    exposure_rows_for_case,
    load_strategic_stocks,
    write_exposure_rows,
)
from .seagraph import Route, cache_key

SCENARIOS: dict[str, dict] = {
    "hormuz": {
        "closed": ("hormuz",),
        "description": (
            "Strait of Hormuz closed: full closure, no bypass "
            "(all Gulf loading ports isolated)"
        ),
    },
    "malacca_open": {
        "closed": ("malacca",),
        "description": (
            "Strait of Malacca closed: full closure, no bypass; Sunda and "
            "Lombok open (crude still avoids Sunda by rule)"
        ),
    },
    "malacca_all_closed": {
        "closed": ("lombok", "malacca", "sunda"),
        "description": "Strait of Malacca, Sunda and Lombok closed: full closure, no bypass",
    },
    "suez_bab": {
        "closed": ("bab_el_mandeb", "suez"),
        "description": (
            "Suez Canal and SUMED pipeline, Bab el-Mandeb closed: "
            "full closure, no bypass"
        ),
    },
    "hormuz_bab": {
        "closed": ("hormuz", "bab_el_mandeb"),
        "description": (
            "Strait of Hormuz and Bab el-Mandeb closed: full closure, no "
            "bypass (Suez Canal and SUMED pipeline open)"
        ),
    },
    "turkish_straits": {
        "closed": ("bosporus", "dardanelles"),
        "description": "Bosporus and Dardanelles (Turkish Straits) closed: full closure, no bypass",
    },
    "danish_straits": {
        "closed": ("danish_straits",),
        "description": "Danish Straits closed: full closure, no bypass",
    },
    "panama": {
        "closed": ("panama",),
        "description": "Panama Canal closed: full closure, no bypass",
    },
}

SUPPLEMENTARY_SCENARIOS: dict[str, dict] = {
    "hormuz_bypass47": {
        "closed": ("hormuz",),
        "bypass_case": "4.7",
        "product": "crude",
        "description": (
            "Strait of Hormuz closed with a 4.7 mb/d crude pipeline bypass and "
            "zero residual Hormuz flow (crude only; LNG has no bypass)"
        ),
    },
}

SCENARIO_ORDER = tuple(SCENARIOS)
MODEL_LABELS = {"M1": "Frozen trade (M1)", "M2": "Shared shortage (M2)"}
SCENARIO_MODELS = ("M1", "M2")
AVOIDANCE_REGIME = "calibrated"

CHOKEPOINT_ORDER = (
    "malacca",
    "hormuz",
    "suez",
    "bab_el_mandeb",
    "cape_good_hope",
    "danish_straits",
    "dardanelles",
    "bosporus",
    "panama",
    "sunda",
    "lombok",
    "gibraltar",
)


def _scenario_ports() -> tuple[tuple[str, ...], tuple[str, ...]]:
    loading: set[str] = set()
    discharge: set[str] = set()
    for product in ("crude", "lng"):
        for leg in base_legs(product):
            loading.add(leg["loading_port"])
            discharge.add(leg["discharge_port"])
    return tuple(sorted(loading)), tuple(sorted(discharge))


def required_scenario_closure_sets() -> tuple[tuple[str, ...], ...]:
    """All chokepoint closure sets queried for the scenario runs."""
    sets: set[tuple[str, ...]] = set()
    crude_base = set(product_base_closed("crude"))
    lng_base = set(product_base_closed("lng"))
    cape = {"bab_el_mandeb", "suez", "panama"}
    for spec in SCENARIOS.values():
        closed = set(spec["closed"])
        sets.add(tuple(sorted(closed)))
        sets.add(tuple(sorted(closed | cape)))
        sets.add(tuple(sorted(closed | lng_base)))
        sets.add(tuple(sorted(closed | lng_base | cape)))
        sets.add(tuple(sorted(closed | crude_base)))
        sets.add(tuple(sorted(closed | crude_base | {"suez"})))
        sets.add(tuple(sorted(closed | crude_base | cape)))
    sets.discard(())
    return tuple(sorted(sets, key=lambda item: (len(item), item)))


def _scenario_route_task(
    args: tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]
) -> dict[str, dict]:
    closed, loading, discharge = args
    from .seagraph import get_graph

    graph = get_graph()
    all_ports = sorted(
        set(loading) | set(discharge), key=lambda p: graph.port_node[p]
    )
    out: dict[str, dict] = {}
    for port in all_ports:
        out[cache_key(port, port, closed)] = Route(
            0.0, frozenset(), True
        ).to_json()
    for i, origin in enumerate(all_ports):
        destinations = all_ports[i + 1 :]
        if not destinations:
            continue
        routes = graph.routes_from_port(origin, destinations, closed)
        for destination, route in routes.items():
            payload = route.to_json()
            out[cache_key(origin, destination, closed)] = payload
            out[cache_key(destination, origin, closed)] = payload
    return out


def ensure_scenario_route_cache(
    path: Path | None = None,
    *,
    max_processes: int = 4,
    verbose: bool = False,
) -> dict[str, dict]:
    """Make sure results/scenario_route_cache.json covers scenario routes.

    Reads the existing main and scenario caches first; only missing closure
    sets are computed, side by side with at most four processes.
    """
    path = path if path is not None else RESULTS_DIR / "scenario_route_cache.json"
    loading, discharge = _scenario_ports()
    raw = _load_raw_routes()
    missing_sets: list[tuple[str, ...]] = []
    for closed in required_scenario_closure_sets():
        missing = any(
            cache_key(origin, destination, closed) not in raw
            for origin in loading
            for destination in discharge
        )
        if missing:
            missing_sets.append(closed)
    if not missing_sets:
        return raw
    existing: dict[str, dict] = {}
    if path.exists():
        existing.update(json.loads(path.read_text(encoding="utf-8")))
    tasks = [(closed, loading, discharge) for closed in missing_sets]
    if verbose:
        print(f"computing {len(tasks)} scenario route closure sets...")
    new_entries: dict[str, dict] = {}
    if max_processes <= 1 or len(tasks) == 1:
        for task in tasks:
            new_entries.update(_scenario_route_task(task))
    else:
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor

        processes = min(4, max_processes, len(tasks))
        context = (
            multiprocessing.get_context("fork")
            if "fork" in multiprocessing.get_all_start_methods()
            else None
        )
        with ProcessPoolExecutor(processes, mp_context=context) as pool:
            for result in pool.map(_scenario_route_task, tasks):
                new_entries.update(result)
    existing.update(new_entries)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(existing, separators=(",", ":"), sort_keys=True), encoding="utf-8"
    )
    # Refresh in-process raw cache.
    raw.update(new_entries)
    return raw


@lru_cache(maxsize=None)
def sea_components(closed: tuple[str, ...]) -> dict[str, int]:
    """Connected sea components of 2024 loading and discharge ports.

    Two ports share a component when a sea route exists between them under the
    closure set. This exposes the fact that closing the Turkish or Danish
    straits leaves local sea components (Black Sea; Baltic) with their own
    loading or discharge ports.
    """
    loading, discharge = _scenario_ports()
    ports = list(loading) + [p for p in discharge if p not in loading]
    parent = {p: p for p in ports}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    # Bipartite reachability loading -> discharge is symmetric in the graph
    # and enough to recover connected components; it uses the cached port
    # pairs without querying discharge-to-loading or same-role pairs.
    for origin in loading:
        for destination in discharge:
            if route_cached(origin, destination, closed).reachable:
                union(origin, destination)
    roots: dict[str, int] = {}
    comp: dict[str, int] = {}
    for p in ports:
        root = find(p)
        if root not in roots:
            roots[root] = len(roots)
        comp[p] = roots[root]
    return comp


@lru_cache(maxsize=None)
def reachable_loading_ports(closed: tuple[str, ...]) -> frozenset[str]:
    """Loading ports that can reach at least one discharge port."""
    loading, discharge = _scenario_ports()
    comp = sea_components(closed)
    discharge_components = {comp[d] for d in discharge}
    return frozenset(p for p in loading if comp[p] in discharge_components)


@lru_cache(maxsize=2)
def _baseline_port_cells(product: str) -> dict:
    """Baseline 2024 trade by (exporter, loading port) x (importer, discharge)."""
    data = baseline_data(product)
    row_supply: dict[tuple[str, str], float] = dict(data.row_total)
    col_demand: dict[tuple[str, str], float] = defaultdict(float)
    cells: dict[tuple[tuple[str, str], tuple[str, str]], float] = defaultdict(float)
    for leg in data.legs:
        row = (leg["exporter"], leg["loading_port"])
        col = (leg["importer"], leg["discharge_port"])
        q = float(leg["q_mt"])
        col_demand[col] += q
        cells[(row, col)] += q
    return {
        "rows": tuple(sorted(row_supply)),
        "cols": tuple(sorted(col_demand)),
        "row_supply": row_supply,
        "col_demand": dict(col_demand),
        "cells": dict(cells),
    }


def _component_ipf_products_flows(
    scenario_closed: tuple[str, ...], product: str
) -> list[Flow]:
    """M2 scenario allocation with connected-component reachability.

    IPF is run inside each connected sea component from the 2024 internal
    trade cells to new row totals and column (importer, discharge port)
    totals scaled by that component's availability min(1, supply/demand).
    Surplus supply in a component with more supply than demand is trapped and
    counted as lost; a component with no supply cannot meet its demand.
    """
    import numpy as np

    base = _baseline_port_cells(product)
    comp = sea_components(scenario_closed)
    rows = base["rows"]
    cols = base["cols"]
    row_supply = base["row_supply"]
    col_demand = base["col_demand"]
    cells = base["cells"]
    rows_by_comp: dict[int, list[tuple[str, str]]] = defaultdict(list)
    cols_by_comp: dict[int, list[tuple[str, str]]] = defaultdict(list)
    for row in rows:
        rows_by_comp[comp[row[1]]].append(row)
    for col in cols:
        cols_by_comp[comp[col[1]]].append(col)
    flows: list[Flow] = []
    for comp_id in sorted(rows_by_comp):
        comp_rows = rows_by_comp[comp_id]
        comp_cols = cols_by_comp.get(comp_id, [])
        if not comp_cols:
            continue
        supply_total = sum(row_supply[r] for r in comp_rows)
        demand_total = sum(col_demand[c] for c in comp_cols)
        if supply_total <= 0 or demand_total <= 0:
            continue
        internal_total = sum(
            cells.get((row, col), 0.0)
            for row in comp_rows
            for col in comp_cols
        )
        # If every baseline flow of this component is internal and supply
        # equals demand, no reallocation is needed; return the 2024 cells
        # exactly (avoids floor noise on closures that only reroute).
        if (
            abs(supply_total - demand_total) <= 1e-9
            and abs(internal_total - supply_total) <= 1e-9
        ):
            for row in comp_rows:
                exporter, loading_port = row
                for col in comp_cols:
                    q = float(cells.get((row, col), 0.0))
                    if q <= FLOOR_DROP_MT:
                        continue
                    importer, discharge_port = col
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
            continue
        availability = min(1.0, supply_total / demand_total)
        total_target = availability * demand_total
        row_targets = np.array(
            [
                row_supply[r] * total_target / supply_total
                for r in comp_rows
            ],
            dtype=float,
        )
        col_targets = np.array(
            [availability * col_demand[c] for c in comp_cols], dtype=float
        )
        start = np.full((len(comp_rows), len(comp_cols)), IPF_FLOOR_MT)
        for i, row in enumerate(comp_rows):
            for j, col in enumerate(comp_cols):
                q = cells.get((row, col), 0.0)
                if q > 0:
                    start[i, j] += q
        matrix = _ipf_dense(start, row_targets, col_targets)
        for i, row in enumerate(comp_rows):
            exporter, loading_port = row
            for j, col in enumerate(comp_cols):
                q = float(matrix[i, j])
                if q <= FLOOR_DROP_MT:
                    continue
                importer, discharge_port = col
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
    return aggregate_flows(flows)


@lru_cache(maxsize=None)
def scenario_new_row_supply(
    scenario: str, product: str
) -> tuple[dict[tuple[str, str], float], frozenset[str]]:
    """2024 row supply kept under a scenario closure (isolated rows lost)."""
    spec = SCENARIOS[scenario]
    closed = tuple(sorted(spec["closed"]))
    data = baseline_data(product)
    reachable = reachable_loading_ports(closed)
    new_row = {
        (exporter, port): (q if port in reachable else 0.0)
        for (exporter, port), q in data.row_total.items()
    }
    return new_row, reachable


@lru_cache(maxsize=None)
def scenario_model_flows(scenario: str, model: str, product: str) -> tuple[Flow, ...]:
    """Flows shipped under a scenario closure for M1 or M2."""
    if model not in SCENARIO_MODELS:
        raise ValueError(f"unknown scenario model {model!r}")
    if scenario in SUPPLEMENTARY_SCENARIOS:
        spec = SUPPLEMENTARY_SCENARIOS[scenario]
        closed = tuple(sorted(spec["closed"]))
        bypass_case = spec["bypass_case"] if product == spec["product"] else "no_bypass"
        disruption = supply_disruption_full_closure(product, bypass_case)
        if model == "M1":
            flows = m1_flows_from_supply(
                product, disruption, closed, AVOIDANCE_REGIME
            )
        else:
            flows = m2_flows_from_supply(
                product, disruption, closed, AVOIDANCE_REGIME
            )
        return tuple(flows)
    spec = SCENARIOS[scenario]
    closed = tuple(sorted(spec["closed"]))
    data = baseline_data(product)
    new_row, _reachable = scenario_new_row_supply(scenario, product)
    if model == "M1":
        flows: list[Flow] = []
        gulf = set(data.gulf_exporters)
        share, panama_share = regime_shares(product, AVOIDANCE_REGIME)
        allocation = _allocate_exporter_pro_rata(data, new_row, product)
        for flow in allocation:
            if (
                route_variants(
                    flow["loading_port"],
                    flow["discharge_port"],
                    product,
                    flow["exporter"],
                    flow["importer"],
                    share,
                    panama_share,
                    closed,
                )
                is not None
            ):
                flows.append(flow)
        for leg in data.legs:
            if leg["exporter"] in gulf:
                continue
            variants = route_variants(
                leg["loading_port"],
                leg["discharge_port"],
                product,
                leg["exporter"],
                leg["importer"],
                share,
                panama_share,
                closed,
            )
            if variants is None:
                continue
            flows.append(
                {
                    "product": product,
                    "exporter": leg["exporter"],
                    "importer": leg["importer"],
                    "loading_port": leg["loading_port"],
                    "discharge_port": leg["discharge_port"],
                    "q_mt": float(leg["q_mt"]),
                }
            )
        return tuple(aggregate_flows(flows))
    flows = _component_ipf_products_flows(closed, product)
    share, panama_share = regime_shares(product, AVOIDANCE_REGIME)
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
            closed,
        )
        is not None
    ]
    return tuple(aggregate_flows(kept))


def scenario_extra_distance(
    flows: list[Flow], product: str, closed: tuple[str, ...]
) -> tuple[float, float | None]:
    """Return (extra tonne-km, percentage over baseline tonne-km) for flows."""
    share, panama_share = regime_shares(product, AVOIDANCE_REGIME)
    base_tonne_km = 0.0
    extra_tonne_km = 0.0
    for flow in flows:
        q = float(flow["q_mt"])
        base_variants = route_variants(
            flow["loading_port"],
            flow["discharge_port"],
            product,
            flow["exporter"],
            flow["importer"],
            share,
            panama_share,
        )
        scen_variants = route_variants(
            flow["loading_port"],
            flow["discharge_port"],
            product,
            flow["exporter"],
            flow["importer"],
            share,
            panama_share,
            closed,
        )
        base_km = expected_route_distance(base_variants)
        scen_km = expected_route_distance(scen_variants)
        if base_km is None or scen_km is None:
            continue
        base_tonne_km += q * 1.0e6 * base_km
        extra_tonne_km += q * 1.0e6 * (scen_km - base_km)
    pct = (100.0 * extra_tonne_km / base_tonne_km) if base_tonne_km > 0 else None
    return extra_tonne_km, pct


@lru_cache(maxsize=1)
def run_scenarios() -> dict:
    """Run all baseline scenarios with M1 and M2 and build output tables."""
    stocks = load_strategic_stocks()
    chokepoint_rows: list[dict] = []
    summary_rows: list[dict] = []
    exposure_rows: list[dict] = []
    definitions_rows: list[dict] = []
    for scenario in SCENARIO_ORDER:
        spec = SCENARIOS[scenario]
        closed = tuple(sorted(spec["closed"]))
        definitions_rows.append(
            {
                "scenario": scenario,
                "closed_chokepoints": ";".join(closed),
                "description": spec["description"],
                "full_closure_no_bypass": "yes",
                "bypass_case_mbd_crude": "0",
            }
        )
        for model in SCENARIO_MODELS:
            flows_by_product: dict[str, list[Flow]] = {}
            for product in ("crude", "lng"):
                data = baseline_data(product)
                flows = list(scenario_model_flows(scenario, model, product))
                flows_by_product[product] = flows
                loads_mt = flows_chokepoint_loads_mt(
                    flows, product, AVOIDANCE_REGIME, closed=closed
                )
                baseline_mt = baseline_chokepoint_loads_mt(product, AVOIDANCE_REGIME)
                for ch in CHOKEPOINT_ORDER:
                    load_native = mt_to_native(product, loads_mt.get(ch, 0.0), YEAR)
                    base_native = mt_to_native(product, baseline_mt.get(ch, 0.0), YEAR)
                    chokepoint_rows.append(
                        {
                            "scenario": scenario,
                            "closed_chokepoints": ";".join(closed),
                            "model": model,
                            "model_label": MODEL_LABELS[model],
                            "product": product,
                            "unit": "mbd" if product == "crude" else "bcfd",
                            "chokepoint": ch,
                            "load_mt": loads_mt.get(ch, 0.0),
                            "load_native": load_native,
                            "baseline_native": base_native,
                            "change_native": load_native - base_native,
                        }
                    )
                baseline_total = sum(data.exporter_total.values())
                scenario_total = sum(float(f["q_mt"]) for f in flows)
                lost_total = baseline_total - scenario_total
                if abs(lost_total) < 1e-9:
                    lost_total = 0.0
                isolated = sorted(
                    {
                        port
                        for (_exporter, port) in data.row_total
                        if port not in reachable_loading_ports(closed)
                    }
                )
                extra_tonne_km, extra_pct = scenario_extra_distance(
                    flows, product, closed
                )
                summary_rows.append(
                    {
                        "scenario": scenario,
                        "closed_chokepoints": ";".join(closed),
                        "model": model,
                        "model_label": MODEL_LABELS[model],
                        "product": product,
                        "baseline_total_mt": baseline_total,
                        "scenario_total_mt": scenario_total,
                        "lost_mt": lost_total,
                        "lost_share": (
                            lost_total / baseline_total if baseline_total > 0 else None
                        ),
                        "world_availability": (
                            scenario_total / baseline_total if baseline_total > 0 else None
                        ),
                        "extra_tonne_km": extra_tonne_km,
                        "extra_distance_pct": extra_pct,
                        "isolated_loading_ports": ";".join(isolated),
                    }
                )
            exposure_rows.extend(
                exposure_rows_for_case(
                    scenario,
                    model,
                    closed,
                    flows_by_product,
                    avoidance_regime=AVOIDANCE_REGIME,
                    stocks=stocks,
                )
            )
    # One supplementary row set: Hormuz full closure plus 4.7 mb/d crude bypass.
    for scenario, spec in SUPPLEMENTARY_SCENARIOS.items():
        closed = tuple(sorted(spec["closed"]))
        definitions_rows.append(
            {
                "scenario": scenario,
                "closed_chokepoints": ";".join(closed),
                "description": spec["description"],
                "full_closure_no_bypass": "no",
                "bypass_case_mbd_crude": spec["bypass_case"],
            }
        )
        product = spec["product"]
        data = baseline_data(product)
        for model in SCENARIO_MODELS:
            flows = list(scenario_model_flows(scenario, model, product))
            loads_mt = flows_chokepoint_loads_mt(
                flows, product, AVOIDANCE_REGIME, closed=closed
            )
            baseline_mt = baseline_chokepoint_loads_mt(product, AVOIDANCE_REGIME)
            for ch in CHOKEPOINT_ORDER:
                load_native = mt_to_native(product, loads_mt.get(ch, 0.0), YEAR)
                base_native = mt_to_native(product, baseline_mt.get(ch, 0.0), YEAR)
                chokepoint_rows.append(
                    {
                        "scenario": scenario,
                        "closed_chokepoints": ";".join(closed),
                        "model": model,
                        "model_label": MODEL_LABELS[model],
                        "product": product,
                        "unit": "mbd",
                        "chokepoint": ch,
                        "load_mt": loads_mt.get(ch, 0.0),
                        "load_native": load_native,
                        "baseline_native": base_native,
                        "change_native": load_native - base_native,
                    }
                )
            baseline_total = sum(data.exporter_total.values())
            scenario_total = sum(float(f["q_mt"]) for f in flows)
            lost_total = baseline_total - scenario_total
            if abs(lost_total) < 1e-9:
                lost_total = 0.0
            isolated = sorted(
                {
                    port
                    for (_exporter, port) in data.row_total
                    if port not in reachable_loading_ports(closed)
                }
            )
            extra_tonne_km, extra_pct = scenario_extra_distance(
                flows, product, closed
            )
            summary_rows.append(
                {
                    "scenario": scenario,
                    "closed_chokepoints": ";".join(closed),
                    "model": model,
                    "model_label": MODEL_LABELS[model],
                    "product": product,
                    "baseline_total_mt": baseline_total,
                    "scenario_total_mt": scenario_total,
                    "lost_mt": lost_total,
                    "lost_share": (
                        lost_total / baseline_total if baseline_total > 0 else None
                    ),
                    "world_availability": (
                        scenario_total / baseline_total if baseline_total > 0 else None
                    ),
                    "extra_tonne_km": extra_tonne_km,
                    "extra_distance_pct": extra_pct,
                    "isolated_loading_ports": ";".join(isolated),
                }
            )
    return {
        "chokepoints": chokepoint_rows,
        "exposure": exposure_rows,
        "summary": summary_rows,
        "definitions": definitions_rows,
    }

def write_scenario_files(results: dict, out_dir: Path | None = None) -> None:
    """Write scenario_* and exposure_* result files."""
    out_dir = out_dir if out_dir is not None else RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    cp_fields = [
        "scenario",
        "closed_chokepoints",
        "model",
        "model_label",
        "product",
        "unit",
        "chokepoint",
        "load_mt",
        "load_native",
        "baseline_native",
        "change_native",
    ]
    with (out_dir / "scenario_chokepoint_loads.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=cp_fields)
        writer.writeheader()
        for row in results["chokepoints"]:
            writer.writerow({k: _cell(row.get(k)) for k in cp_fields})
    summary_fields = [
        "scenario",
        "closed_chokepoints",
        "model",
        "model_label",
        "product",
        "baseline_total_mt",
        "scenario_total_mt",
        "lost_mt",
        "lost_share",
        "world_availability",
        "extra_tonne_km",
        "extra_distance_pct",
        "isolated_loading_ports",
    ]
    with (out_dir / "scenario_summary.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=summary_fields)
        writer.writeheader()
        for row in results["summary"]:
            writer.writerow({k: _cell(row.get(k)) for k in summary_fields})
    definition_fields = [
        "scenario",
        "closed_chokepoints",
        "description",
        "full_closure_no_bypass",
        "bypass_case_mbd_crude",
    ]
    with (out_dir / "scenario_definitions.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=definition_fields)
        writer.writeheader()
        writer.writerows(results["definitions"])
    write_exposure_rows(results["exposure"], out_dir / "exposure_by_country.csv")
    metadata = {
        "avoidance_regime": AVOIDANCE_REGIME,
        "models": list(SCENARIO_MODELS),
        "model_labels": MODEL_LABELS,
        "scenario_treatment": (
            "Main closure scenarios are full closure, no bypass, with zero residual flow. "
            "One supplementary Hormuz row uses a 4.7 mb/d crude pipeline "
            "bypass and zero residual flow."
        ),
        "normalisation": "2024 seaborne trade, Mt/yr; overland excluded",
        "usa_note": (
            "USA shares cover seaborne imports only and exclude overland Canadian crude."
        ),
        "eu_note": "EU-27 excludes intra-EU trade.",
        "danish_turkish_m2_note": (
            "M2 for the Danish Straits and Turkish Straits assumes Baltic/Black Sea EU buyers "
            "take Russian crude trapped inside the strait; the EU has banned most seaborne "
            "Russian crude imports since December 2022, so use M1 for these two scenarios."
        ),
        "extra_distance": (
            "extra_tonne_km = sum q_mt * 1e6 * (scenario expected route distance - baseline "
            "expected route distance) for the same flow query; extra_distance_pct is relative "
            "to baseline tonne-km of the same scenario flows."
        ),
        "exposure_definitions": {
            "exposed_share": (
                "share of 2024 baseline imports whose baseline modelled route "
                "uses at least one chokepoint closed by the scenario"
            ),
            "volume_lost_mt": "baseline imports minus scenario model imports",
            "extra_tonne_miles": (
                "quantity times (scenario route distance - baseline route distance) "
                "for the same product/loading/discharge query, converted to tonne-miles"
            ),
            "supplier_hhi": "sum of squared exporter shares (0 to 1)",
            "days_of_cover_4q25": (
                "EIA 4Q25 strategic stocks (million barrels) / lost crude imports "
                "(mb/d); EU-27 has no single EIA figure; China includes commercial stocks"
            ),
        },
        "eu_intra_trade": (
            "excluded from EU-27 totals, exposure, lost volume, extra tonne-miles and HHI"
        ),
        "stock_countries_loaded": sorted(load_strategic_stocks()),
    }
    (out_dir / "exposure_metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True), encoding="utf-8"
    )


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        return f"{value:.10g}"
    return value
