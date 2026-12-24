"""Run baseline chokepoint scenarios, exposure metrics and the heatmap."""

from __future__ import annotations

import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from supplyroutes.constants import DOCS_DIR, RESULTS_DIR
from supplyroutes.scenarios import (
    SCENARIO_MODELS,
    SCENARIO_ORDER,
    ensure_scenario_route_cache,
    run_scenarios,
    write_scenario_files,
)


SCENARIO_LABELS = {
    "hormuz": "Strait of Hormuz",
    "malacca_open": "Strait of Malacca",
    "malacca_all_closed": "Malacca + Sunda + Lombok",
    "suez_bab": "Suez Canal and SUMED pipeline + Bab el-Mandeb",
    "hormuz_bab": "Strait of Hormuz + Bab el-Mandeb",
    "turkish_straits": "Turkish Straits (Bosporus + Dardanelles)",
    "danish_straits": "Danish Straits",
    "panama": "Panama Canal",
}
REGION_LABELS = {
    "EU27": "EU-27",
    "CHN": "China",
    "USA": "United States",
    "IND": "India",
    "JPN": "Japan",
    "KOR": "South Korea",
}
MODEL_LABELS = {"M1": "Frozen trade (M1)", "M2": "Shared shortage (M2)"}


def plot_exposure_heatmap(results: dict, path) -> None:
    """Heat map of share of seaborne imports lost, crude and LNG separate."""
    import textwrap

    rows = results["exposure"]
    regions = ["EU27", "CHN", "USA", "IND", "JPN", "KOR"]
    scenarios = list(SCENARIO_ORDER)
    products = (("crude", "Crude oil"), ("lng", "LNG"))
    values: dict[tuple, float] = {}
    for product, _title in products:
        for model in SCENARIO_MODELS:
            for scenario in scenarios:
                for region in regions:
                    match = [
                        r
                        for r in rows
                        if r["scenario"] == scenario
                        and r["model"] == model
                        and r["region"] == region
                        and r["product"] == product
                    ]
                    if match and match[0]["lost_share"] is not None:
                        values[(product, model, scenario, region)] = (
                            100.0 * match[0]["lost_share"]
                        )
    excluded_m2 = {"danish_straits", "turkish_straits"}
    vmax = max(
        value
        for key, value in values.items()
        if not (key[1] == "M2" and key[2] in excluded_m2)
    ) if values else 1.0
    cmap = plt.get_cmap("cividis").copy()
    cmap.set_bad("#d9d9d9")
    fig, axes = plt.subplots(2, 2, figsize=(8.0, 7.0))
    omitted: dict[str, list[str]] = {}
    image = None
    for row_index, (product, product_title) in enumerate(products):
        active = [
            scenario
            for scenario in scenarios
            if any(
                values.get((product, model, scenario, region), 0.0) > 1e-3
                for model in SCENARIO_MODELS
                for region in regions
            )
        ]
        omitted[product_title] = [
            SCENARIO_LABELS[s] for s in scenarios if s not in active
        ]
        for col_index, model in enumerate(SCENARIO_MODELS):
            ax = axes[row_index, col_index]
            grid = np.array(
                [
                    [
                        float("nan")
                        if (model == "M2" and scenario in excluded_m2)
                        else values.get((product, model, scenario, region), 0.0)
                        for region in regions
                    ]
                    for scenario in active
                ],
                dtype=float,
            )
            if grid.size == 0:
                grid = np.zeros((1, len(regions)))
                active_labels = ["(no lost-volume rows)"]
            else:
                active_labels = [SCENARIO_LABELS[s] for s in active]
            image = ax.imshow(
                np.ma.masked_invalid(grid),
                cmap=cmap,
                vmin=0.0,
                vmax=vmax,
                aspect="auto",
            )
            ax.set_xticks(range(len(regions)))
            ax.set_xticklabels(
                [REGION_LABELS[r] for r in regions],
                rotation=30,
                ha="right",
                fontsize=7.5,
            )
            ax.set_yticks(range(len(active_labels)))
            if col_index == 0:
                ax.set_yticklabels(active_labels, fontsize=7.5)
            else:
                ax.set_yticklabels([])
            ax.set_title(
                f"{product_title}: {MODEL_LABELS[model]}", fontsize=9.5
            )
            for i in range(grid.shape[0]):
                for j in range(grid.shape[1]):
                    value = grid[i, j]
                    if np.isnan(value):
                        text = "n/a"
                        color = "black"
                    else:
                        text = "0%" if abs(value) < 0.5 else f"{value:.0f}%"
                        color = "white" if value < 0.55 * vmax else "black"
                    ax.text(
                        j, i, text, ha="center", va="center",
                        fontsize=7.2, color=color
                    )
    cax = fig.add_axes([0.90, 0.27, 0.025, 0.55])
    cbar = fig.colorbar(image, cax=cax, orientation="vertical")
    cbar.set_label(
        "Share of baseline seaborne imports lost (%)", fontsize=8.5
    )
    cbar.ax.tick_params(labelsize=7.5)
    note_lines = [
        "All scenarios are full closure, no bypass, with zero residual Hormuz flow.",
        "Region shares are product-specific; crude and LNG tonnes are not added.",
        "USA shares exclude overland Canadian crude; EU-27 excludes intra-EU trade.",
        "M2 rows for Danish Straits and Turkish Straits are marked n/a and not used: M2 "
        "assumes EU buyers take Russian crude trapped inside the strait, but the EU "
        "has banned most seaborne Russian crude imports since December 2022. Use M1.",
    ]
    for product_title, labels in omitted.items():
        if labels:
            note_lines.append(
                f"Omitted all-zero rows (below 0.001% share) for "
                f"{product_title}: " + ", ".join(labels) + "."
            )
    wrapped = []
    for line in note_lines:
        wrapped.extend(textwrap.wrap(line, width=105))
    fig.text(
        0.02, 0.015, "\n".join(wrapped), fontsize=7.2, va="bottom", ha="left"
    )
    fig.suptitle(
        "2024 scenario exposure: share of seaborne imports lost by region\n"
        "(full closure, no bypass; colour scale to the maximum)",
        fontsize=9.5,
    )
    fig.subplots_adjust(
        left=0.40, right=0.88, top=0.86, bottom=0.27, wspace=0.10, hspace=0.55
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=170)
    plt.close(fig)

def main() -> None:
    t0 = time.time()
    print("Ensuring scenario route cache...")
    ensure_scenario_route_cache(verbose=True)
    results = run_scenarios()
    write_scenario_files(results)
    figure_path = DOCS_DIR / "img" / "scenario_exposure_heatmap.png"
    plot_exposure_heatmap(results, figure_path)
    print(f"Wrote results/scenario_*, results/exposure_* and {figure_path}")
    print("\nSelected scenario losses (combined crude + LNG, M1/M2):")
    for scenario in SCENARIO_ORDER:
        for model in SCENARIO_MODELS:
            cells = []
            for region in ("EU27", "CHN", "USA", "IND", "JPN", "KOR"):
                match = [
                    r
                    for r in results["exposure"]
                    if r["scenario"] == scenario
                    and r["model"] == model
                    and r["region"] == region
                    and r["product"] == "both"
                ]
                if match:
                    share = match[0]["lost_share"]
                    cells.append(f"{region}:{0 if share is None else 100 * share:4.1f}%")
            print(f"  {scenario:18s} {model}: " + " ".join(cells))
    print(f"\nCompleted in {time.time() - t0:.1f} s; results in {RESULTS_DIR}")


if __name__ == "__main__":
    main()
