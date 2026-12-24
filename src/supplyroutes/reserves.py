"""Shared crude-reserve hub location: p-median and p-center models.

The model chooses ``p`` ports from every port in ``supplyroutes.ports.PORTS``
to hold shared crude reserves. Demand is 2024 seaborne crude imports at each
discharge port, so a customer weight ``w_j`` is measured in Mt/yr. Sailing
distances obey the crude product rules of :mod:`supplyroutes.api`.

For a hub set ``S`` and scenario ``s``, let ``d_s(i, j)`` be the shortest
crude-rule sea distance from hub ``i`` to customer ``j``. The scenario costs
are

* p-median: ``sum_j w_j * min_{i in S} d_s(i, j)`` (Mt km/yr);
* import-weighted p-center: ``max_j w_j * min_{i in S} d_s(i, j)``
  (Mt km/yr).

An unreachable pair is replaced by a finite penalty distance (40,000 km by
default) for optimisation and counted separately as unreachable volume. The
three policy bases are normal routes, the equal-weighted average over the
nine scenarios, and the worst scenario. All methods share one distance table
loaded from ``results/reserves_route_matrix.npz`` so the example runs fast.
"""

from __future__ import annotations

import itertools
import math
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Iterable

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from . import api
from .constants import RESULTS_DIR
from .ports import PORTS

SCENARIOS: dict[str, tuple[str, ...]] = {
    "none": (),
    "hormuz": ("hormuz",),
    "malacca": ("malacca",),
    "malacca_sunda_lombok": ("lombok", "malacca", "sunda"),
    "suez_bab": ("bab_el_mandeb", "suez"),
    "hormuz_suez_bab": ("bab_el_mandeb", "hormuz", "suez"),
    "bosporus_dardanelles": ("bosporus", "dardanelles"),
    "danish": ("danish_straits",),
    "panama": ("panama",),
}
SCENARIO_NAMES: tuple[str, ...] = tuple(SCENARIOS)
SCENARIO_EQUAL_WEIGHT = 1.0 / len(SCENARIO_NAMES)
UNREACHABLE_PENALTY_KM = 40000.0
P_VALUES: tuple[int, ...] = (1, 2, 3, 4, 5)
OBJECTIVES: dict[str, tuple[str, str]] = {
    "median_normal": ("median", "normal"),
    "median_average": ("median", "average"),
    "median_worst": ("median", "worst"),
    "center_normal": ("center", "normal"),
}
OBJECTIVE_NAMES: tuple[str, ...] = tuple(OBJECTIVES)
ROUTE_MATRIX_PATH = RESULTS_DIR / "reserves_route_matrix.npz"


@dataclass(frozen=True)
class LocationProblem:
    """A p-median / p-center instance with penalised finite distances.

    ``raw_distances_km`` keeps the true sea distance and infinity for an
    unreachable pair. ``distances_km`` replaces every unreachable pair by
    ``penalty_km``. ``reachable`` has shape (scenarios, hubs, customers).
    """

    hubs: tuple[str, ...]
    customers: tuple[str, ...]
    scenarios: tuple[str, ...]
    weights: np.ndarray
    raw_distances_km: np.ndarray
    distances_km: np.ndarray
    reachable: np.ndarray
    penalty_km: float

    @property
    def total_weight_mt(self) -> float:
        return float(self.weights.sum())

    def with_penalty(self, penalty_km: float) -> LocationProblem:
        if penalty_km <= 0 or not math.isfinite(penalty_km):
            raise ValueError("penalty_km must be a finite positive distance")
        finite = np.where(self.reachable, self.raw_distances_km, float(penalty_km))
        return replace(
            self,
            distances_km=finite.astype(float, copy=False),
            penalty_km=float(penalty_km),
        )


def demand_weights(year: int = 2024) -> tuple[tuple[str, ...], np.ndarray]:
    """Return discharge ports and 2024 seaborne crude import weights (Mt/yr)."""
    matrix = api.load_trade_matrix(year, "crude", unattributed_case="malaysia")
    weights = np.asarray(matrix.matrix_mt.sum(axis=0), dtype=float)
    return tuple(matrix.discharge_ports), weights


def build_route_matrix(
    path: Path | None = None,
    *,
    n_jobs: int = 4,
    year: int = 2024,
) -> Path:
    """Compute the hub-to-customer route table through ``supplyroutes.api``.

    Every pair is routed with ``api.route_for_product(..., "crude",
    exporter=hub_country, importer=customer_country, closed=scenario)``.
    Unreachable pairs are stored as NaN in ``distances_km`` and marked in
    ``reachable``. The table is cached so examples and tests do not repeat
    the searches.
    """
    target = path if path is not None else ROUTE_MATRIX_PATH
    customers, weights = demand_weights(year)
    hubs = tuple(sorted(PORTS))
    height, width, depth = len(SCENARIOS), len(hubs), len(customers)
    dist = np.full((height, depth, width), np.nan)
    reach = np.zeros((height, depth, width), dtype=bool)
    tasks = []
    chunk = 4
    for si, (scenario, closed) in enumerate(SCENARIOS.items()):
        for start in range(0, len(hubs), chunk):
            selected = [(i, hubs[i]) for i in range(start, min(start + chunk, len(hubs)))]
            tasks.append((si, closed, customers, selected))
    with ProcessPoolExecutor(max(1, min(4, int(n_jobs)))) as pool:
        for si, start, block, block_reach in pool.map(_route_block, tasks):
            dist[si, start : start + len(block), :] = block
            reach[si, start : start + len(block), :] = block_reach
    target.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        target,
        distances_km=dist,
        reachable=reach,
        weights=weights,
        hubs=np.array(hubs, dtype=str),
        customers=np.array(customers, dtype=str),
        scenarios=np.array(SCENARIO_NAMES, dtype=str),
    )
    return target


def _route_block(task: tuple) -> tuple[int, int, np.ndarray, np.ndarray]:
    si, closed, customers, selected = task
    out = np.full((len(selected), len(customers)), np.nan)
    reach = np.zeros_like(out, dtype=bool)
    for row, (_hub_index, hub) in enumerate(selected):
        exporter = PORTS[hub].country
        for col, customer in enumerate(customers):
            importer = PORTS[customer].country
            route = api.route_for_product(
                hub,
                customer,
                "crude",
                exporter=exporter,
                importer=importer,
                closed=closed,
            )
            if route.reachable:
                out[row, col] = route.distance_km
                reach[row, col] = True
    return si, selected[0][0], out, reach


def load_problem(
    penalty_km: float = UNREACHABLE_PENALTY_KM,
    *,
    path: Path | None = None,
    year: int = 2024,
    rebuild: bool = False,
) -> LocationProblem:
    """Load the cached route table and return a penalised location problem."""
    target = path if path is not None else ROUTE_MATRIX_PATH
    if rebuild or not target.exists():
        build_route_matrix(target, year=year)
    with np.load(target, allow_pickle=True) as data:
        raw = np.asarray(data["distances_km"], dtype=float)
        reach = np.asarray(data["reachable"], dtype=bool)
        weights = np.asarray(data["weights"], dtype=float)
        hubs = tuple(str(x) for x in data["hubs"].tolist())
        customers = tuple(str(x) for x in data["customers"].tolist())
        scenarios = tuple(str(x) for x in data["scenarios"].tolist())
    raw = np.where(reach, raw, np.inf)
    base = LocationProblem(
        hubs=hubs,
        customers=customers,
        scenarios=scenarios,
        weights=weights,
        raw_distances_km=raw,
        distances_km=raw,
        reachable=reach,
        penalty_km=float(penalty_km),
    )
    return base.with_penalty(penalty_km)


def _parse_objective(objective: str) -> tuple[str, str]:
    try:
        family, basis = OBJECTIVES[objective]
    except KeyError as exc:  # pragma: no cover - defensive guard
        raise ValueError(f"unknown objective {objective!r}") from exc
    return family, basis


def evaluate_designs(
    problem: LocationProblem, designs: Iterable[Iterable[int]], objective: str
) -> np.ndarray:
    """Evaluate one or many hub designs (index arrays) in a vectorised call."""
    family, basis = _parse_objective(objective)
    arr = np.asarray(list(designs) if not isinstance(designs, np.ndarray) else designs, dtype=int)
    if arr.ndim == 1:
        arr = arr[None, :]
    if arr.ndim != 2 or arr.shape[1] == 0:
        raise ValueError("designs must have shape (n, p) with p >= 1")
    out = np.empty(arr.shape[0], dtype=float)
    chunk = max(1, min(512, int(4_000_000 // max(1, arr.shape[1] * len(problem.customers)))))
    for start in range(0, arr.shape[0], chunk):
        block = arr[start : start + chunk]
        dist = np.take(problem.distances_km, block, axis=1)  # S, n, p, J
        nearest = dist.min(axis=2)
        weighted = nearest * problem.weights[None, None, :]
        if family == "median":
            per_scenario = weighted.sum(axis=2)
        else:
            per_scenario = weighted.max(axis=2)
        if basis == "normal":
            out[start : start + len(block)] = per_scenario[0]
        elif basis == "average":
            out[start : start + len(block)] = per_scenario.mean(axis=0)
        else:
            out[start : start + len(block)] = per_scenario.max(axis=0)
    return out


def evaluate_design(problem: LocationProblem, hubs: Iterable[int], objective: str) -> float:
    """Evaluate one hub design."""
    return float(evaluate_designs(problem, np.asarray([list(hubs)], dtype=int), objective)[0])


def scenario_costs_equivalent_km(
    problem: LocationProblem, hubs: Iterable[int], family: str = "median"
) -> np.ndarray:
    """Return per-scenario cost divided by total demand, in equivalent km."""
    idx = np.asarray(list(hubs), dtype=int)
    if family not in ("median", "center"):
        raise ValueError("family must be 'median' or 'center'")
    dist = problem.distances_km[:, idx, :]
    nearest = dist.min(axis=1)
    weighted = nearest * problem.weights[None, :]
    if family == "median":
        values = weighted.sum(axis=1)
    else:
        values = weighted.max(axis=1)
    return values / problem.total_weight_mt


def unreachable_volume(problem: LocationProblem, hubs: Iterable[int]) -> np.ndarray:
    """Return unreachable import volume (Mt/yr) per scenario for a design."""
    idx = np.asarray(list(hubs), dtype=int)
    reach = problem.reachable[:, idx, :].any(axis=1)  # S, J
    return np.where(~reach, problem.weights[None, :], 0.0).sum(axis=1)


def _chosen_hubs(solution: np.ndarray, p: int) -> tuple[int, ...]:
    x = np.asarray(solution, dtype=float)
    if len(x) == 0:
        raise RuntimeError("solver returned no solution")
    chosen = np.flatnonzero(x > 0.5).tolist()
    if len(chosen) < p:
        order = np.argsort(-x)
        for idx in order:
            if int(idx) not in chosen:
                chosen.append(int(idx))
            if len(chosen) == p:
                break
    return tuple(sorted(chosen[:p]))


def _objective_for_basis(basis: str, family: str) -> str:
    return f"{family}_{basis}"


def solve_p_median(
    problem: LocationProblem,
    p: int,
    basis: str = "average",
    *,
    time_limit: float | None = None,
    mip_rel_gap: float = 0.0,
) -> dict:
    """Exact p-median MILP solved by HiGHS through ``scipy.optimize.milp``."""
    if basis not in ("normal", "average", "worst"):
        raise ValueError("basis must be normal, average or worst")
    if not 1 <= p <= len(problem.hubs):
        raise ValueError("p is outside the number of hubs")
    started = time.perf_counter()
    n_scen_all, height, width = problem.distances_km.shape
    s_idx = [0] if basis == "normal" else list(range(n_scen_all))
    cost = problem.distances_km[s_idx] * problem.weights[None, None, :]
    ns = len(s_idx)
    n_x = height
    n_y = ns * height * width
    has_t = basis == "worst"
    n_vars = n_x + n_y + (1 if has_t else 0)
    t_col = n_vars - 1 if has_t else -1

    c = np.zeros(n_vars)
    if basis == "normal":
        c[n_x : n_x + n_y] = cost[0].ravel()
    elif basis == "average":
        c[n_x : n_x + n_y] = cost.ravel() / ns
    else:
        c[t_col] = 1.0

    integrality = np.zeros(n_vars, dtype=int)
    integrality[:n_x] = 1
    lower = np.zeros(n_vars)
    upper = np.ones(n_vars)
    if has_t:
        upper[t_col] = np.inf

    rows: list[np.ndarray] = []
    cols: list[np.ndarray] = []
    vals: list[np.ndarray] = []
    c_lower: list[float] = []
    c_upper: list[float] = []
    row = 0
    hub_arange = np.arange(height)
    for s in range(ns):
        base = n_x + s * height * width
        for j in range(width):
            idx = base + hub_arange * width + j
            rows.append(np.full(height, row, dtype=int))
            cols.append(idx)
            vals.append(np.ones(height))
            c_lower.append(1.0)
            c_upper.append(1.0)
            row += 1
    for s in range(ns):
        base = n_x + s * height * width
        for i in range(height):
            idx = base + i * width + np.arange(width)
            rr = np.arange(row, row + width)
            rows.append(rr)
            cols.append(idx)
            vals.append(np.ones(width))
            rows.append(rr)
            cols.append(np.full(width, i, dtype=int))
            vals.append(-np.ones(width))
            c_lower.extend([-np.inf] * width)
            c_upper.extend([0.0] * width)
            row += width
    rows.append(np.full(height, row, dtype=int))
    cols.append(np.arange(height, dtype=int))
    vals.append(np.ones(height))
    c_lower.append(float(p))
    c_upper.append(float(p))
    row += 1
    if has_t:
        for s in range(ns):
            base = n_x + s * height * width
            rows.append(np.full(height * width, row, dtype=int))
            cols.append(np.arange(base, base + height * width, dtype=int))
            vals.append(cost[s].ravel())
            rows.append(np.array([row], dtype=int))
            cols.append(np.array([t_col], dtype=int))
            vals.append(np.array([-1.0]))
            c_lower.append(-np.inf)
            c_upper.append(0.0)
            row += 1
    matrix = coo_matrix(
        (np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
        shape=(row, n_vars),
    ).tocsr()
    options: dict = {"mip_rel_gap": float(mip_rel_gap), "disp": False}
    if time_limit is not None:
        options["time_limit"] = float(time_limit)
    result = milp(
        c,
        integrality=integrality,
        bounds=Bounds(lower, upper),
        constraints=LinearConstraint(matrix, np.asarray(c_lower), np.asarray(c_upper)),
        options=options,
    )
    elapsed = time.perf_counter() - started
    objective = _objective_for_basis(basis, "median")
    if result.x is None:
        return {
            "objective": objective,
            "p": p,
            "hubs_idx": (),
            "hubs": (),
            "cost": math.nan,
            "solver_objective": math.nan,
            "status": int(result.status),
            "message": str(result.message),
            "time_s": elapsed,
            "nodes": int(getattr(result, "mip_node_count", 0) or 0),
            "mip_gap": float(getattr(result, "mip_gap", math.nan)),
            "dual_bound": float(getattr(result, "mip_dual_bound", math.nan)),
        }
    hubs_idx = _chosen_hubs(result.x[: n_x + n_y], p)
    exact_cost = evaluate_design(problem, hubs_idx, objective)
    return {
        "objective": objective,
        "p": p,
        "hubs_idx": hubs_idx,
        "hubs": tuple(problem.hubs[i] for i in hubs_idx),
        "cost": exact_cost,
        "solver_objective": float(result.fun),
        "status": int(result.status),
        "message": str(result.message),
        "time_s": elapsed,
        "nodes": int(getattr(result, "mip_node_count", 0) or 0),
        "mip_gap": float(getattr(result, "mip_gap", math.nan)),
        "dual_bound": float(getattr(result, "mip_dual_bound", math.nan)),
    }


def solve_p_center(
    problem: LocationProblem,
    p: int,
    *,
    time_limit: float | None = None,
) -> dict:
    """Exact import-weighted p-center on normal routes.

    The optimum is one of the finitely many weighted hub-customer distances.
    A binary search over those values calls a small set-cover MILP (choose at
    most p hubs covering every customer at that threshold) until the smallest
    feasible value is found.
    """
    if not 1 <= p <= len(problem.hubs):
        raise ValueError("p is outside the number of hubs")
    started = time.perf_counter()
    height = len(problem.hubs)
    weighted = problem.distances_km[0] * problem.weights[None, :]  # H, J
    candidates = np.unique(weighted)
    solves = 0

    def cover(threshold: float) -> tuple[bool, np.ndarray | None]:
        nonlocal solves
        solves += 1
        allowed = weighted <= threshold + 1e-9
        if not allowed.any(axis=0).all():
            return False, None
        rr: list[np.ndarray] = []
        cc: list[np.ndarray] = []
        vv: list[np.ndarray] = []
        lo_b: list[float] = []
        hi_b: list[float] = []
        row = 0
        for j in range(len(problem.customers)):
            idx = np.flatnonzero(allowed[:, j])
            rr.append(np.full(len(idx), row, dtype=int))
            cc.append(idx)
            vv.append(np.ones(len(idx)))
            lo_b.append(1.0)
            hi_b.append(np.inf)
            row += 1
        rr.append(np.full(height, row, dtype=int))
        cc.append(np.arange(height, dtype=int))
        vv.append(np.ones(height))
        lo_b.append(-np.inf)
        hi_b.append(float(p))
        matrix = coo_matrix(
            (np.concatenate(vv), (np.concatenate(rr), np.concatenate(cc))),
            shape=(row + 1, height),
        ).tocsr()
        options: dict = {"disp": False}
        if time_limit is not None:
            options["time_limit"] = max(0.05, float(time_limit) / 20.0)
        result = milp(
            np.ones(height),
            integrality=np.ones(height, dtype=int),
            bounds=Bounds(np.zeros(height), np.ones(height)),
            constraints=LinearConstraint(matrix, np.asarray(lo_b), np.asarray(hi_b)),
            options=options,
        )
        if result.x is None:
            return False, None
        return True, result.x

    low, high = 0, len(candidates) - 1
    while low < high:
        mid = (low + high) // 2
        feasible, _solution = cover(float(candidates[mid]))
        if feasible:
            high = mid
        else:
            low = mid + 1
    feasible, solution = cover(float(candidates[low]))
    if not feasible or solution is None:
        raise RuntimeError("p-center cover MILP found no feasible design")
    chosen = np.flatnonzero(solution > 0.5).tolist()
    if len(chosen) < p:
        for idx in range(height):
            if idx not in chosen:
                chosen.append(idx)
            if len(chosen) == p:
                break
    hubs_idx = tuple(sorted(chosen[:p]))
    elapsed = time.perf_counter() - started
    cost = evaluate_design(problem, hubs_idx, "center_normal")
    return {
        "objective": "center_normal",
        "p": p,
        "hubs_idx": hubs_idx,
        "hubs": tuple(problem.hubs[i] for i in hubs_idx),
        "cost": cost,
        "solver_objective": float(candidates[low]),
        "status": 0,
        "message": "optimal via threshold set-cover MILP",
        "time_s": elapsed,
        "nodes": solves,
        "mip_gap": 0.0,
        "dual_bound": cost,
    }


def brute_force(
    problem: LocationProblem,
    p: int,
    objectives: Iterable[str] = OBJECTIVE_NAMES,
) -> dict[str, dict]:
    """Enumerate every p-hub design and return the best cost per objective."""
    objectives = tuple(objectives)
    height = len(problem.hubs)
    if not 1 <= p <= height:
        raise ValueError("p is outside the number of hubs")
    combos = np.asarray(list(itertools.combinations(range(height), p)), dtype=int)
    best: dict[str, dict] = {
        obj: {"cost": math.inf, "hubs_idx": ()} for obj in objectives
    }
    chunk = 512
    for start in range(0, len(combos), chunk):
        block = combos[start : start + chunk]
        dist = np.take(problem.distances_km, block, axis=1)  # S, n, p, J
        nearest = dist.min(axis=2)
        weighted = nearest * problem.weights[None, None, :]
        per_scenario_median = weighted.sum(axis=2)
        per_scenario_center = weighted.max(axis=2)
        for obj in objectives:
            family, basis = _parse_objective(obj)
            per = per_scenario_median if family == "median" else per_scenario_center
            if basis == "normal":
                values = per[0]
            elif basis == "average":
                values = per.mean(axis=0)
            else:
                values = per.max(axis=0)
            arg = int(np.argmin(values))
            value = float(values[arg])
            if value < best[obj]["cost"] - 1e-9:
                best[obj] = {
                    "cost": value,
                    "hubs_idx": tuple(int(x) for x in block[arg]),
                }
    for obj in objectives:
        best[obj]["hubs"] = tuple(problem.hubs[i] for i in best[obj]["hubs_idx"])
    return best


# ---------------------------------------------------------------------------
# Heuristics
# ---------------------------------------------------------------------------


def _neighbor_designs(
    selected: tuple[int, ...], height: int
) -> tuple[np.ndarray, list[tuple[int, int]]]:
    selected_set = set(selected)
    unselected = [i for i in range(height) if i not in selected_set]
    designs: list[list[int]] = []
    moves: list[tuple[int, int]] = []
    p = len(selected)
    for pos in range(p):
        base = list(selected)
        removed = base[pos]
        for add in unselected:
            candidate = base.copy()
            candidate[pos] = add
            designs.append(sorted(candidate))
            moves.append((removed, add))
    return np.asarray(designs, dtype=int), moves


def greedy(problem: LocationProblem, p: int, objective: str) -> dict:
    """Deterministic greedy addition of one hub at a time."""
    started = time.perf_counter()
    height = len(problem.hubs)
    selected: list[int] = []
    evaluations = 0
    for _ in range(p):
        candidates = [i for i in range(height) if i not in selected]
        designs = np.asarray([sorted(selected + [i]) for i in candidates], dtype=int)
        costs = evaluate_designs(problem, designs, objective)
        evaluations += len(candidates)
        best_pos = int(np.argmin(costs))
        selected = designs[best_pos].tolist()
    selected_tuple = tuple(sorted(selected))
    return {
        "hubs_idx": selected_tuple,
        "cost": evaluate_design(problem, selected_tuple, objective),
        "evaluations": evaluations,
        "iterations": p,
        "time_s": time.perf_counter() - started,
    }


def greedy_swap(problem: LocationProblem, p: int, objective: str) -> dict:
    """Greedy construction followed by best-improvement 1-swap local search."""
    started = time.perf_counter()
    height = len(problem.hubs)
    start = greedy(problem, p, objective)
    selected = tuple(start["hubs_idx"])
    evaluations = int(start["evaluations"])
    cost = float(start["cost"])
    iterations = 0
    while True:
        designs, _moves = _neighbor_designs(selected, height)
        costs = evaluate_designs(problem, designs, objective)
        evaluations += len(designs)
        iterations += 1
        best_pos = int(np.argmin(costs))
        if float(costs[best_pos]) < cost - 1e-9:
            selected = tuple(int(x) for x in designs[best_pos])
            cost = float(costs[best_pos])
        else:
            break
    return {
        "hubs_idx": selected,
        "cost": evaluate_design(problem, selected, objective),
        "evaluations": evaluations,
        "iterations": iterations,
        "time_s": time.perf_counter() - started,
    }


def tabu_search(
    problem: LocationProblem,
    p: int,
    objective: str,
    seed: int,
    *,
    max_iterations: int = 24,
    patience: int = 8,
    tenure: int = 7,
) -> dict:
    """Tabu search over 1-swap moves from a random p-hub start."""
    started = time.perf_counter()
    height = len(problem.hubs)
    rng = np.random.default_rng(seed)
    selected = tuple(sorted(int(x) for x in rng.choice(height, p, replace=False)))
    current_cost = evaluate_design(problem, selected, objective)
    best_hubs = selected
    best_cost = current_cost
    evaluations = 1
    tabu_until: dict[int, int] = {}
    iterations = 0
    no_improve = 0
    for iteration in range(max_iterations):
        designs, moves = _neighbor_designs(selected, height)
        costs = evaluate_designs(problem, designs, objective)
        evaluations += len(designs)
        iterations += 1
        allowed = []
        for pos, (removed, added) in enumerate(moves):
            expiry = tabu_until.get(added, -1)
            aspirational = float(costs[pos]) < best_cost - 1e-9
            if expiry <= iteration or aspirational:
                allowed.append(pos)
        pool = allowed if allowed else list(range(len(costs)))
        best_pos = min(pool, key=lambda q: float(costs[q]))
        removed, added = moves[best_pos]
        selected = tuple(int(x) for x in designs[best_pos])
        current_cost = float(costs[best_pos])
        tabu_until[removed] = iteration + tenure
        if current_cost < best_cost - 1e-9:
            best_cost = current_cost
            best_hubs = selected
            no_improve = 0
        else:
            no_improve += 1
            if no_improve >= patience:
                break
    return {
        "hubs_idx": best_hubs,
        "cost": evaluate_design(problem, best_hubs, objective),
        "evaluations": evaluations,
        "iterations": iterations,
        "time_s": time.perf_counter() - started,
    }


def genetic_algorithm(
    problem: LocationProblem,
    p: int,
    objective: str,
    seed: int,
    *,
    population_size: int = 30,
    generations: int = 40,
    mutation_rate: float = 0.25,
    elitism: int = 2,
    patience: int = 10,
) -> dict:
    """Steady-pool genetic search on p-hub sets with tournament selection."""
    started = time.perf_counter()
    height = len(problem.hubs)
    rng = np.random.default_rng(seed)
    population: list[tuple[int, ...]] = []
    seen: set[tuple[int, ...]] = set()
    attempts = 0
    while len(population) < population_size and attempts < population_size * 50:
        attempts += 1
        design = tuple(sorted(int(x) for x in rng.choice(height, p, replace=False)))
        if design not in seen:
            seen.add(design)
            population.append(design)
    while len(population) < population_size:
        design = tuple(sorted(int(x) for x in rng.choice(height, p, replace=False)))
        population.append(design)
    costs = evaluate_designs(problem, np.asarray(population, dtype=int), objective)
    evaluations = len(population)
    order = np.argsort(costs)
    best_pos = int(order[0])
    best_hubs = population[best_pos]
    best_cost = float(costs[best_pos])
    no_improve = 0
    generations_run = 0

    def tournament() -> tuple[int, ...]:
        picks = rng.integers(0, len(population), size=3)
        return population[int(picks[np.argmin(costs[picks])])]

    for _ in range(generations):
        generations_run += 1
        next_pop: list[tuple[int, ...]] = [population[int(i)] for i in order[:elitism]]
        while len(next_pop) < population_size:
            parent_a = tournament()
            parent_b = tournament()
            union = sorted(set(parent_a) | set(parent_b))
            if len(union) >= p:
                child = tuple(sorted(int(x) for x in rng.choice(union, p, replace=False)))
            else:
                remaining = [i for i in range(height) if i not in union]
                extra = rng.choice(remaining, p - len(union), replace=False).tolist()
                child = tuple(sorted(union + extra))
            if rng.random() < mutation_rate:
                not_selected = [i for i in range(height) if i not in child]
                if not_selected:
                    list_child = list(child)
                    list_child[int(rng.integers(0, p))] = int(
                        rng.choice(not_selected)
                    )
                    child = tuple(sorted(list_child))
            next_pop.append(child)
        child_designs = np.asarray(next_pop[elitism:], dtype=int)
        child_costs = evaluate_designs(problem, child_designs, objective)
        evaluations += len(child_costs)
        costs = np.concatenate([costs[order[:elitism]], child_costs])
        population = next_pop
        order = np.argsort(costs)
        if float(costs[order[0]]) < best_cost - 1e-9:
            best_cost = float(costs[order[0]])
            best_hubs = population[int(order[0])]
            no_improve = 0
        else:
            no_improve += 1
            if no_improve >= patience:
                break
    return {
        "hubs_idx": best_hubs,
        "cost": evaluate_design(problem, best_hubs, objective),
        "evaluations": evaluations,
        "iterations": generations_run,
        "time_s": time.perf_counter() - started,
    }


def _exact_job(job: tuple) -> dict:
    problem, objective, p, time_limit = job
    if objective == "center_normal":
        return solve_p_center(problem, p, time_limit=time_limit)
    basis = objective.split("_", 1)[1]
    return solve_p_median(problem, p, basis, time_limit=time_limit)


def solve_exact_jobs(jobs: list[tuple], n_jobs: int = 4) -> list[dict]:
    """Solve independent exact jobs side by side (at most four processes)."""
    if n_jobs <= 1 or len(jobs) <= 1:
        return [_exact_job(job) for job in jobs]
    with ProcessPoolExecutor(max(1, min(4, int(n_jobs)))) as pool:
        return list(pool.map(_exact_job, jobs))


def solve_exact_grid(
    problem: LocationProblem,
    objectives: Iterable[str] = OBJECTIVE_NAMES,
    p_values: Iterable[int] = P_VALUES,
    *,
    n_jobs: int = 4,
    time_limit: float | None = None,
) -> list[dict]:
    """Exact MILP solutions for the full objective x p grid."""
    jobs = [
        (problem, objective, int(p), time_limit)
        for objective in objectives
        for p in p_values
    ]
    return solve_exact_jobs(jobs, n_jobs=n_jobs)


def run_heuristics(
    problem: LocationProblem,
    objectives: Iterable[str] = OBJECTIVE_NAMES,
    p_values: Iterable[int] = P_VALUES,
    *,
    seeds: Iterable[int] = tuple(range(20)),
    optimum: dict[tuple[str, int], float] | None = None,
) -> list[dict]:
    """Run greedy, greedy+swap, tabu and a genetic algorithm on a grid."""
    seeds = tuple(seeds)
    rows: list[dict] = []
    for objective in objectives:
        for p in p_values:
            reference = (
                optimum[(objective, p)]
                if optimum is not None
                else evaluate_design(problem, list(range(p)), objective)
            )
            for name, runner in (("greedy", greedy), ("greedy_swap", greedy_swap)):
                result = runner(problem, p, objective)
                rows.append(
                    _heuristic_row(objective, p, name, None, result, reference)
                )
            for name, runner in (
                ("tabu", tabu_search),
                ("genetic", genetic_algorithm),
            ):
                for seed in seeds:
                    result = runner(problem, p, objective, seed)
                    rows.append(
                        _heuristic_row(objective, p, name, seed, result, reference)
                    )
    return rows


def _heuristic_row(
    objective: str,
    p: int,
    heuristic: str,
    seed: int | None,
    result: dict,
    optimum: float,
) -> dict:
    gap = (
        100.0 * (result["cost"] - optimum) / optimum
        if optimum > 0
        else 0.0
    )
    return {
        "objective": objective,
        "p": p,
        "heuristic": heuristic,
        "seed": "" if seed is None else int(seed),
        "hubs_idx": result["hubs_idx"],
        "cost": float(result["cost"]),
        "optimum": float(optimum),
        "gap_pct": float(gap),
        "evaluations": int(result["evaluations"]),
        "iterations": int(result["iterations"]),
        "time_s": float(result["time_s"]),
    }


def summarise_heuristics(rows: list[dict]) -> list[dict]:
    """Aggregate per-seed heuristic rows to mean/worst gap and mean effort."""
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        key = (row["objective"], row["p"], row["heuristic"])
        groups.setdefault(key, []).append(row)
    out: list[dict] = []
    for (objective, p, heuristic), items in sorted(groups.items()):
        gaps = [r["gap_pct"] for r in items]
        out.append(
            {
                "objective": objective,
                "p": p,
                "heuristic": heuristic,
                "runs": len(items),
                "best_gap_pct": min(gaps),
                "mean_gap_pct": float(np.mean(gaps)),
                "worst_gap_pct": max(gaps),
                "optimum": items[0]["optimum"],
                "best_cost": min(r["cost"] for r in items),
                "mean_evaluations": float(np.mean([r["evaluations"] for r in items])),
                "mean_time_s": float(np.mean([r["time_s"] for r in items])),
            }
        )
    return out


def robustness_table(
    problem: LocationProblem,
    optimum_designs: dict[tuple[str, int], tuple[int, ...]],
    p_values: Iterable[int] = P_VALUES,
) -> list[dict]:
    """Cross-evaluate normal/average/worst p-median designs on every basis."""
    rows: list[dict] = []
    for p in p_values:
        for basis in ("normal", "average", "worst"):
            design = optimum_designs[("median_" + basis, p)]
            costs_km = {}
            regrets = {}
            for target_basis in ("normal", "average", "worst"):
                target_obj = "median_" + target_basis
                value = evaluate_design(problem, design, target_obj)
                costs_km[target_basis] = value / problem.total_weight_mt
                ref_design = optimum_designs[(target_obj, p)]
                ref_value = evaluate_design(problem, ref_design, target_obj)
                regrets[target_basis] = (
                    100.0 * (value - ref_value) / ref_value if ref_value > 0 else 0.0
                )
            rows.append(
                {
                    "objective_family": "median",
                    "p": p,
                    "design_basis": basis,
                    "hubs": "; ".join(problem.hubs[i] for i in design),
                    "normal_cost_km": costs_km["normal"],
                    "average_cost_km": costs_km["average"],
                    "worst_cost_km": costs_km["worst"],
                    "normal_regret_pct": regrets["normal"],
                    "average_regret_pct": regrets["average"],
                    "worst_regret_pct": regrets["worst"],
                }
            )
    return rows


def make_synthetic_problem(
    seed: int = 202612,
    *,
    n_hubs: int = 100,
    n_customers: int = 60,
    n_scenarios: int = 9,
    penalty_km: float = 30000.0,
) -> LocationProblem:
    """Create a clearly labelled seeded synthetic instance for scaling tests."""
    rng = np.random.default_rng(seed)
    hub_points = rng.random((n_hubs, 2))
    customer_points = rng.random((n_customers, 2))
    weights = rng.lognormal(mean=0.0, sigma=0.7, size=n_customers)
    weights *= 2000.0 / weights.sum()
    base = np.sqrt(
        ((hub_points[:, None, :] - customer_points[None, :, :]) ** 2).sum(axis=2)
    )
    distances = np.empty((n_scenarios, n_hubs, n_customers))
    for s in range(n_scenarios):
        scale = 1500.0 + 15000.0 * base
        if s > 0:
            affected = rng.random(n_hubs) < 0.35
            scale[affected, :] *= rng.uniform(1.8, 3.2)
            blocked_hubs = rng.random(n_hubs) < 0.05
            blocked_customers = rng.random(n_customers) < 0.05
            if blocked_hubs.any() and blocked_customers.any():
                scale[np.ix_(blocked_hubs, blocked_customers)] = penalty_km
        distances[s] = np.minimum(scale, penalty_km)
    reachable = distances < penalty_km - 1e-9
    raw = np.where(reachable, distances, np.inf)
    hubs = tuple(f"syn_hub_{i:03d}" for i in range(n_hubs))
    customers = tuple(f"syn_customer_{j:03d}" for j in range(n_customers))
    scenarios = tuple(f"synthetic_{s}" for s in range(n_scenarios))
    return LocationProblem(
        hubs=hubs,
        customers=customers,
        scenarios=scenarios,
        weights=weights,
        raw_distances_km=raw,
        distances_km=np.where(reachable, distances, penalty_km),
        reachable=reachable,
        penalty_km=penalty_km,
    )
