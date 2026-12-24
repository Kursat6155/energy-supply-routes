"""Tests for the shared crude-reserve hub models."""

from __future__ import annotations

import csv
import math
import numpy as np
import pytest

from supplyroutes import reserves
from supplyroutes.constants import DOCS_DIR, RESULTS_DIR
from supplyroutes.ports import PORTS


def _five_node_problem() -> reserves.LocationProblem:
    labels = ("A", "B", "C", "D", "E")
    weights = np.array([4.0, 3.0, 2.0, 1.0, 2.0])
    x1 = np.array([0.0, 2.0, 5.0, 9.0, 10.0])
    x2 = np.array([0.0, 3.0, 4.0, 8.0, 11.0])
    dist1 = np.abs(x1[:, None] - x1[None, :])
    dist2 = np.abs(x2[:, None] - x2[None, :])
    raw = np.stack([dist1, dist2]).astype(float)
    reach = np.ones_like(raw, dtype=bool)
    return reserves.LocationProblem(
        hubs=labels,
        customers=labels,
        scenarios=("normal", "other"),
        weights=weights,
        raw_distances_km=raw,
        distances_km=raw,
        reachable=reach,
        penalty_km=1000.0,
    )


def test_five_node_hand_solution():
    problem = _five_node_problem()
    # By hand on the line, p = 2 at hubs B and E:
    # A: 4*2, B: 3*0, C: 2*3, D: 1*1, E: 2*0 -> cost 15.
    idx = (problem.hubs.index("B"), problem.hubs.index("E"))
    assert reserves.evaluate_design(problem, idx, "median_normal") == pytest.approx(15.0)
    # The next best pair A-D and B-D cost 16; A-E costs 17.
    for pair in (("A", "D"), ("B", "D")):
        pidx = tuple(problem.hubs.index(name) for name in pair)
        assert reserves.evaluate_design(problem, pidx, "median_normal") == pytest.approx(16.0)
    pidx = (problem.hubs.index("A"), problem.hubs.index("E"))
    assert reserves.evaluate_design(problem, pidx, "median_normal") == pytest.approx(17.0)
    # Weighted p-center p = 2: min max_j w_j * nearest distance = 8.
    center_idx = (problem.hubs.index("B"), problem.hubs.index("D"))
    assert reserves.evaluate_design(problem, center_idx, "center_normal") == pytest.approx(8.0)

    bf = reserves.brute_force(problem, 2)
    assert bf["median_normal"]["cost"] == pytest.approx(15.0)
    assert bf["median_average"]["cost"] == pytest.approx(16.0)
    assert bf["median_worst"]["cost"] == pytest.approx(17.0)
    assert bf["center_normal"]["cost"] == pytest.approx(8.0)

    for objective in reserves.OBJECTIVE_NAMES:
        if objective == "center_normal":
            result = reserves.solve_p_center(problem, 2)
        else:
            result = reserves.solve_p_median(problem, 2, objective.split("_")[1])
        assert result["cost"] == pytest.approx(bf[objective]["cost"], rel=1e-9)

    assert reserves.greedy(problem, 2, "median_normal")["hubs_idx"] == idx
    assert reserves.greedy_swap(problem, 2, "median_normal")["cost"] == pytest.approx(15.0)
    assert reserves.tabu_search(problem, 2, "median_normal", 0)["cost"] == pytest.approx(15.0)
    assert reserves.genetic_algorithm(problem, 2, "median_normal", 0)["cost"] == pytest.approx(15.0)


def test_route_matrix_matches_demand_weights_and_penalty():
    problem = reserves.load_problem(reserves.UNREACHABLE_PENALTY_KM)
    customers, weights = reserves.demand_weights(2024)
    assert problem.customers == customers
    assert np.allclose(problem.weights, weights)
    assert problem.total_weight_mt == pytest.approx(1962.404, abs=0.1)
    assert problem.distances_km.shape == (9, len(PORTS), len(customers))
    assert problem.hubs == tuple(sorted(PORTS))
    assert np.all(np.isfinite(problem.distances_km))
    assert np.all(problem.distances_km[~problem.reachable] == problem.penalty_km)
    assert np.all(problem.raw_distances_km[~problem.reachable] == np.inf)
    assert problem.reachable.sum() < problem.reachable.size

    lower = problem.with_penalty(20000.0)
    assert np.all(lower.distances_km[~problem.reachable] == 20000.0)
    assert np.array_equal(lower.reachable, problem.reachable)
    with pytest.raises(ValueError):
        problem.with_penalty(0.0)


def test_closed_hormuz_makes_gulf_hub_unreachable_and_counts_volume():
    problem = reserves.load_problem()
    rt = problem.hubs.index("Ras Tanura")
    s_hormuz = problem.scenarios.index("hormuz")
    s_none = problem.scenarios.index("none")
    ningbo = problem.customers.index("Ningbo")
    assert not problem.reachable[s_hormuz, rt, ningbo]
    assert math.isinf(problem.raw_distances_km[s_hormuz, rt, ningbo])
    assert problem.reachable[s_none, rt, ningbo]
    assert problem.distances_km[s_hormuz, rt, ningbo] == problem.penalty_km

    volume = reserves.unreachable_volume(problem, [rt])
    assert volume[s_none] == pytest.approx(0.0)
    assert volume[s_hormuz] == pytest.approx(problem.total_weight_mt)


def test_real_instance_milp_equals_bruteforce_p_le_2():
    problem = reserves.load_problem()
    for p in (1, 2):
        bf = reserves.brute_force(problem, p)
        for objective in reserves.OBJECTIVE_NAMES:
            if objective == "center_normal":
                result = reserves.solve_p_center(problem, p)
            else:
                result = reserves.solve_p_median(problem, p, objective.split("_")[1])
            target = bf[objective]["cost"]
            assert result["cost"] == pytest.approx(target, rel=1e-7), (objective, p)
            assert result["solver_objective"] == pytest.approx(
                result["cost"], rel=1e-5
            ) or objective == "center_normal"


def test_real_instance_p3_bruteforce_matches_for_normal_and_center():
    problem = reserves.load_problem()
    bf = reserves.brute_force(problem, 3, ("median_normal", "center_normal"))
    median = reserves.solve_p_median(problem, 3, "normal")
    center = reserves.solve_p_center(problem, 3)
    assert median["cost"] == pytest.approx(bf["median_normal"]["cost"], rel=1e-7)
    assert center["cost"] == pytest.approx(bf["center_normal"]["cost"], rel=1e-7)


def test_synthetic_instance_is_seeded_and_labelled():
    a = reserves.make_synthetic_problem(seed=7)
    b = reserves.make_synthetic_problem(seed=7)
    assert a.hubs[0].startswith("syn_hub_")
    assert a.customers[0].startswith("syn_customer_")
    assert a.distances_km.shape == (9, len(a.hubs), len(a.customers))
    assert np.array_equal(a.distances_km, b.distances_km)
    assert np.array_equal(a.weights, b.weights)


def test_results_and_docs_files_exist():
    required = [
        "reserves_route_matrix.npz",
        "reserves_designs.csv",
        "reserves_unreachable.csv",
        "reserves_bruteforce.csv",
        "reserves_robustness.csv",
        "reserves_penalty_sensitivity.csv",
        "reserves_heuristics.csv",
        "reserves_heuristics_seeds.csv",
        "reserves_synthetic.csv",
        "reserves_summary.json",
    ]
    for name in required:
        assert (RESULTS_DIR / name).exists(), name
    assert (DOCS_DIR / "04_reserve_hubs.md").exists()
    assert (DOCS_DIR / "img" / "reserve_hubs.png").exists()
    with (RESULTS_DIR / "reserves_designs.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 20
    objectives = {row["objective"] for row in rows}
    assert objectives == set(reserves.OBJECTIVE_NAMES)
    with (RESULTS_DIR / "reserves_heuristics_seeds.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        seeds = list(csv.DictReader(handle))
    for heuristic in ("tabu", "genetic"):
        seeds_used = {
            row["seed"] for row in seeds if row["heuristic"] == heuristic
        }
        assert len(seeds_used) == 20


def test_docs_have_exercises_and_answers():
    text = (DOCS_DIR / "04_reserve_hubs.md").read_text(encoding="utf-8")
    assert "## Exercises" in text
    assert "<summary>Short answers</summary>" in text
    assert "not probabilities" in text
    assert "40,000 km" in text or "40 000 km" in text or "40000" in text
