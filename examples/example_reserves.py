"""Run the shared crude-reserve hub location models and draw the hub map."""

from __future__ import annotations

import csv
import json
import math
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection

from supplyroutes import reserves
from supplyroutes.constants import DATA_DIR, DOCS_DIR, RESULTS_DIR
from supplyroutes.ports import PORTS
from supplyroutes.seagraph import parse_land_polygons_from_zip


def write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    if fieldnames is None:
        fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _coastline_segments() -> list[list[tuple[float, float]]]:
    """Natural Earth coastline segments, split at the antimeridian."""
    polygons = parse_land_polygons_from_zip(DATA_DIR / "ne_50m_land.zip")
    segments: list[list[tuple[float, float]]] = []
    for polygon in polygons:
        for ring in polygon:
            run: list[tuple[float, float]] = []
            for lon, lat in ring:
                if run and abs(lon - run[-1][0]) > 180.0:
                    if len(run) > 1:
                        segments.append(run)
                    run = [(lon, lat)]
                else:
                    run.append((lon, lat))
            if len(run) > 1:
                segments.append(run)
    return segments


def plot_hubs(
    problem: reserves.LocationProblem, designs: dict[str, tuple[int, ...]], path: Path
) -> None:
    """One map of the p = 3 hubs with the Natural Earth coastline."""
    median_design = designs["median_normal"]
    if not (designs["median_average"] == median_design == designs["median_worst"]):
        raise RuntimeError("p = 3 p-median design differs across objectives; "
                           "redraw with separate panels")
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    ax.add_collection(
        LineCollection(
            _coastline_segments(), colors="#8c8c8c", linewidths=0.35, zorder=1
        )
    )
    ax.scatter(
        [port.lon for port in PORTS.values()],
        [port.lat for port in PORTS.values()],
        s=8,
        color="#b8bcc2",
        zorder=2,
        label="all candidate ports",
    )
    median_ports = [PORTS[problem.hubs[i]] for i in median_design]
    center_ports = [PORTS[problem.hubs[i]] for i in designs["center_normal"]]
    ax.scatter(
        [port.lon for port in median_ports],
        [port.lat for port in median_ports],
        s=110,
        marker="o",
        color="#D55E00",
        edgecolor="white",
        linewidth=0.8,
        zorder=4,
        label="p-median, p = 3 (normal, average, worst)",
    )
    ax.scatter(
        [port.lon for port in center_ports],
        [port.lat for port in center_ports],
        s=110,
        marker="^",
        color="#0072B2",
        edgecolor="white",
        linewidth=0.8,
        zorder=4,
        label="p-center (import-weighted), p = 3",
    )
    offsets = {
        "Jamnagar": (5, 4, "left", "baseline"),
        "Le Havre": (5, 4, "left", "baseline"),
        "Ningbo": (5, 4, "left", "baseline"),
        "Kaohsiung": (5, -10, "left", "baseline"),
        "New York": (5, 4, "left", "baseline"),
        "Sohar": (-6, 0, "right", "center"),
    }
    for port in median_ports + center_ports:
        xoff, yoff, ha, va = offsets.get(port.name, (5, 4, "left", "baseline"))
        ax.annotate(
            port.name,
            (port.lon, port.lat),
            textcoords="offset points",
            xytext=(xoff, yoff),
            ha=ha,
            va=va,
            fontsize=8,
        )
    ax.set_xlim(-180, 180)
    ax.set_ylim(-58, 80)
    ax.set_xlabel("Longitude (degrees)")
    ax.set_ylabel("Latitude (degrees)")
    ax.grid(alpha=0.2, linewidth=0.4)
    ax.legend(loc="lower left", fontsize=8, frameon=True, framealpha=0.9)
    ax.set_title(
        "Shared crude-reserve hubs for p = 3, 2024 seaborne crude imports "
        "(distance only)",
        fontsize=10,
    )
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180)
    plt.close(fig)

def main() -> None:
    started = time.perf_counter()
    results_dir = RESULTS_DIR
    results_dir.mkdir(parents=True, exist_ok=True)

    problem = reserves.load_problem(reserves.UNREACHABLE_PENALTY_KM)
    print(
        f"Loaded {len(problem.hubs)} hubs, {len(problem.customers)} customers, "
        f"{len(problem.scenarios)} scenarios; demand {problem.total_weight_mt:.1f} Mt/yr"
    )

    # Exact MILP grid, run up to four independent jobs in parallel.
    t0 = time.perf_counter()
    exact = reserves.solve_exact_grid(problem, n_jobs=4)
    exact_time = time.perf_counter() - t0
    exact_by = {(row["objective"], row["p"]): row for row in exact}

    design_rows: list[dict] = []
    unreachable_rows: list[dict] = []
    print("\nExact results (cost in Mt km/yr and equivalent import-weighted km):")
    for row in exact:
        idx = row["hubs_idx"]
        equiv = row["cost"] / problem.total_weight_mt
        unreach = reserves.unreachable_volume(problem, idx)
        for sname, value in zip(problem.scenarios, unreach):
            unreachable_rows.append(
                {
                    "objective": row["objective"],
                    "p": row["p"],
                    "hubs": "; ".join(row["hubs"]),
                    "scenario": sname,
                    "unreachable_mt_per_yr": f"{value:.4f}",
                    "share_of_imports": f"{value / problem.total_weight_mt:.4f}",
                }
            )
        design_rows.append(
            {
                "objective": row["objective"],
                "p": row["p"],
                "hubs": "; ".join(row["hubs"]),
                "cost_mt_km": f"{row['cost']:.3f}",
                "equivalent_km": f"{equiv:.2f}",
                "status": row["status"],
                "mip_gap": f"{row['mip_gap']:.6g}",
                "nodes": row["nodes"],
                "time_s": f"{row['time_s']:.3f}",
            }
        )
        print(
            f"  {row['objective']:15s} p={row['p']} cost={equiv:8.2f} km "
            f"hubs={', '.join(row['hubs'])}"
        )
    write_csv(results_dir / "reserves_designs.csv", design_rows)
    print(f"Exact MILP grid in {exact_time:.2f} s")
    write_csv(results_dir / "reserves_unreachable.csv", unreachable_rows)

    # Brute-force verification for p = 1..3 (p = 3 is kept only if fast).
    brute_rows: list[dict] = []
    for p in (1, 2, 3):
        t0 = time.perf_counter()
        brute = reserves.brute_force(problem, p)
        elapsed = time.perf_counter() - t0
        if p == 3 and elapsed > 30.0:
            print(f"Brute force p=3 took {elapsed:.1f} s; skipped from results.")
            break
        for objective in reserves.OBJECTIVE_NAMES:
            milp_cost = exact_by[(objective, p)]["cost"]
            brute_cost = brute[objective]["cost"]
            diff = abs(milp_cost - brute_cost)
            brute_rows.append(
                {
                    "objective": objective,
                    "p": p,
                    "cost_milp": f"{milp_cost:.4f}",
                    "cost_bruteforce": f"{brute_cost:.4f}",
                    "abs_diff": f"{diff:.6g}",
                    "rel_diff": f"{(diff / brute_cost if brute_cost else 0.0):.6g}",
                    "bruteforce_time_s": f"{elapsed:.3f}",
                    "bruteforce_hubs": "; ".join(brute[objective]["hubs"]),
                }
            )
        print(f"Brute force p={p}: {len(brute)} objective checks in {elapsed:.3f} s")
    write_csv(results_dir / "reserves_bruteforce.csv", brute_rows)

    # Robustness cost: cross-evaluate the p-median designs.
    optimum_designs = {
        (row["objective"], row["p"]): row["hubs_idx"] for row in exact
    }
    robustness = reserves.robustness_table(problem, optimum_designs)
    write_csv(results_dir / "reserves_robustness.csv", robustness)

    # Penalty sensitivity: p = 1 average (design can switch) and p = 2 worst.
    sensitivity_specs = (("median_average", 1), ("median_worst", 2))
    penalties = (1000.0, 5000.0, 20000.0, 40000.0, 80000.0)
    sens_jobs = []
    for penalty in penalties:
        if penalty == reserves.UNREACHABLE_PENALTY_KM:
            continue
        alt = problem.with_penalty(penalty)
        for objective, p in sensitivity_specs:
            sens_jobs.append((alt, objective, p, None))
    t0 = time.perf_counter()
    sens_results = reserves.solve_exact_jobs(sens_jobs, n_jobs=4)
    sens_time = time.perf_counter() - t0
    sens_rows: list[dict] = []
    sens_lookup = {
        (row["objective"], row["p"], reserves.UNREACHABLE_PENALTY_KM): row for row in exact
    }
    for (alt, objective, p, _limit), row in zip(sens_jobs, sens_results):
        sens_lookup[(objective, p, alt.penalty_km)] = row
    for penalty in penalties:
        for objective, p in sensitivity_specs:
            row = sens_lookup[(objective, p, penalty)]
            alt_problem = problem.with_penalty(penalty)
            unreach = reserves.unreachable_volume(alt_problem, row["hubs_idx"])
            sens_rows.append(
                {
                    "penalty_km": f"{penalty:.0f}",
                    "objective": objective,
                    "p": p,
                    "hubs": "; ".join(row["hubs"]),
                    "cost_mt_km": f"{row['cost']:.3f}",
                    "equivalent_km": f"{row['cost'] / problem.total_weight_mt:.2f}",
                    "unreachable_mt_max_scenario": f"{float(unreach.max()):.3f}",
                    "unreachable_mt_total": f"{float(unreach.sum()):.3f}",
                    "time_s": f"{row['time_s']:.3f}",
                }
            )
    write_csv(results_dir / "reserves_penalty_sensitivity.csv", sens_rows)
    print(f"Penalty sensitivity: {len(sens_jobs)} extra MILPs in {sens_time:.2f} s")

    # Heuristics grid, 20 seeds for the two random heuristics.
    t0 = time.perf_counter()
    optimum = {(row["objective"], row["p"]): row["cost"] for row in exact}
    heuristic_rows = reserves.run_heuristics(problem, optimum=optimum, seeds=tuple(range(20)))
    heuristic_time = time.perf_counter() - t0
    summary = reserves.summarise_heuristics(heuristic_rows)
    write_csv(
        results_dir / "reserves_heuristics_seeds.csv",
        [
            {
                **row,
                "hubs_idx": ";".join(str(i) for i in row["hubs_idx"]),
                "hubs": "; ".join(problem.hubs[i] for i in row["hubs_idx"]),
                "cost": f"{row['cost']:.3f}",
                "optimum": f"{row['optimum']:.3f}",
                "gap_pct": f"{row['gap_pct']:.5f}",
                "time_s": f"{row['time_s']:.5f}",
            }
            for row in heuristic_rows
        ],
    )
    write_csv(
        results_dir / "reserves_heuristics.csv",
        [
            {
                **row,
                "best_gap_pct": f"{row['best_gap_pct']:.5f}",
                "mean_gap_pct": f"{row['mean_gap_pct']:.5f}",
                "worst_gap_pct": f"{row['worst_gap_pct']:.5f}",
                "optimum": f"{row['optimum']:.3f}",
                "best_cost": f"{row['best_cost']:.3f}",
                "mean_evaluations": f"{row['mean_evaluations']:.1f}",
                "mean_time_s": f"{row['mean_time_s']:.5f}",
            }
            for row in summary
        ],
    )
    print(f"Heuristics grid ({len(heuristic_rows)} rows) in {heuristic_time:.2f} s")
    print("  Summary at p = 3 (mean gap %, mean evaluations):")
    for row in summary:
        if row["p"] == 3:
            print(
                f"    {row['objective']:15s} {row['heuristic']:12s} "
                f"gap={row['mean_gap_pct']:6.2f}% evals={row['mean_evaluations']:7.1f} "
                f"time={row['mean_time_s'] * 1000:6.2f} ms"
            )

    # One larger seeded synthetic instance with a MILP time limit and bound.
    synthetic = reserves.make_synthetic_problem()
    t0 = time.perf_counter()
    syn_milp = reserves.solve_p_median(synthetic, 3, "average", time_limit=4.0)
    syn_milp_wall = time.perf_counter() - t0
    syn_heur = {
        "greedy": reserves.greedy(synthetic, 3, "median_average"),
        "greedy_swap": reserves.greedy_swap(synthetic, 3, "median_average"),
        "tabu": reserves.tabu_search(synthetic, 3, "median_average", 0),
        "genetic": reserves.genetic_algorithm(synthetic, 3, "median_average", 0),
    }
    syn_rows: list[dict] = []
    bound = float(syn_milp["dual_bound"])
    incumbent = float(syn_milp["cost"])
    syn_rows.append(
        {
            "method": "milp_time_limited",
            "cost": "" if math.isnan(incumbent) else f"{incumbent:.3f}",
            "dual_bound": f"{bound:.3f}" if math.isfinite(bound) else "",
            "gap_to_bound_pct": ""
            if math.isnan(incumbent) or not math.isfinite(bound) or bound <= 0
            else f"{100.0 * (incumbent - bound) / bound:.4f}",
            "evaluations": "",
            "time_s": f"{syn_milp_wall:.3f}",
            "solver_status": syn_milp["status"],
            "solver_mip_gap": f"{syn_milp['mip_gap']:.6g}",
            "time_limit_s": "4.0",
        }
    )
    for name, result in syn_heur.items():
        gap_bound = (
            100.0 * (result["cost"] - bound) / bound
            if math.isfinite(bound) and bound > 0
            else float("nan")
        )
        syn_rows.append(
            {
                "method": name,
                "cost": f"{result['cost']:.3f}",
                "dual_bound": f"{bound:.3f}" if math.isfinite(bound) else "",
                "gap_to_bound_pct": f"{gap_bound:.4f}" if math.isfinite(gap_bound) else "",
                "evaluations": result["evaluations"],
                "time_s": f"{result['time_s']:.4f}",
                "solver_status": "",
                "solver_mip_gap": "",
                "time_limit_s": "",
            }
        )
    write_csv(results_dir / "reserves_synthetic.csv", syn_rows)
    print(
        f"Synthetic {len(synthetic.hubs)}x{len(synthetic.customers)}: "
        f"MILP cost={incumbent:.3g}, dual bound={bound:.3g}, "
        f"gap={syn_milp['mip_gap']:.3f}, wall={syn_milp_wall:.2f} s"
    )

    # Figure: chosen hubs at p = 3 for the four objectives.
    p = 3
    figure_designs = {
        objective: optimum_designs[(objective, p)] for objective in reserves.OBJECTIVE_NAMES
    }
    figure_path = DOCS_DIR / "img" / "reserve_hubs.png"
    plot_hubs(problem, figure_designs, figure_path)

    total_time = time.perf_counter() - started
    summary_payload = {
        "year": 2024,
        "product": "crude",
        "demand_source": (
            "seaborne crude imports from "
            "supplyroutes.api load_trade_matrix(2024, 'crude')"
        ),
        "n_hubs_candidates": len(problem.hubs),
        "n_customers": len(problem.customers),
        "total_demand_mt_per_yr": problem.total_weight_mt,
        "scenarios": {name: list(closed) for name, closed in reserves.SCENARIOS.items()},
        "scenario_weight": reserves.SCENARIO_EQUAL_WEIGHT,
        "scenario_weight_note": "equal weights; not probabilities",
        "default_penalty_km": problem.penalty_km,
        "unreachable_pairs": int((~problem.reachable).sum()),
        "route_rules": (
            "api.route_for_product(product='crude', "
            "exporter=hub country, importer=customer country)"
        ),
        "timings_s": {
            "exact_grid": exact_time,
            "penalty_sensitivity": sens_time,
            "heuristics": heuristic_time,
            "total_example": total_time,
        },
        "synthetic": {
            "seed": 202612,
            "n_hubs": len(synthetic.hubs),
            "n_customers": len(synthetic.customers),
            "n_scenarios": len(synthetic.scenarios),
            "p": 3,
            "objective": "median_average",
            "time_limit_s": 4.0,
            "milp_cost": None if math.isnan(incumbent) else incumbent,
            "milp_dual_bound": bound if math.isfinite(bound) else None,
            "milp_gap": syn_milp["mip_gap"],
            "milp_status": syn_milp["status"],
            "wall_s": syn_milp_wall,
            "heuristics": {
                name: {
                    "cost": res["cost"],
                    "evaluations": res["evaluations"],
                    "time_s": res["time_s"],
                }
                for name, res in syn_heur.items()
            },
        },
        "figure": "docs/img/reserve_hubs.png",
    }
    (results_dir / "reserves_summary.json").write_text(
        json.dumps(summary_payload, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(f"Saved figure: {figure_path}")
    print(f"Total example time: {total_time:.2f} s")


if __name__ == "__main__":
    main()
