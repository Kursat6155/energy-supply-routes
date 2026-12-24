"""Run the retrospective 2026 disruption test and draw the key figure."""

from __future__ import annotations

import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from supplyroutes.constants import DOCS_DIR, RESULTS_DIR
from supplyroutes.disruption import (
    MODEL_LABELS,
    run_2026_test,
    write_2026_test_files,
)

PANEL_ORDER = (
    ("malacca", "Strait of Malacca"),
    ("suez_sumed", "Suez Canal and SUMED pipeline"),
    ("bab_el_mandeb", "Bab el-Mandeb"),
    ("danish_straits", "Danish Straits"),
    ("dardanelles", "Dardanelles"),
    ("cape_good_hope", "Cape of Good Hope"),
)

TITLE = (
    "Hormuz disruption, 2Q26: models get the direction right at Malacca and "
    "Bab el-Mandeb, but miss LNG at the Cape"
)
NOTE = (
    "Crude: the two linked points are the 2.6 and 4.7 mb/d pipeline bypass "
    "cases. EIA gives no LNG value for Bab el-Mandeb."
)

COLORS = {
    "M1": "#0072B2",
    "M2": "#E69F00",
    "band": "#56B4E9",
}


def _lookup(comparison_rows: list[dict]) -> dict[tuple, dict]:
    return {
        (
            row["avoidance"],
            row["product"],
            row["bypass_case"],
            row["quarter"],
            row["chokepoint"],
            row["model"],
        ): row
        for row in comparison_rows
    }


def plot_key_figure(results: dict, path) -> None:
    """2Q26 crude and LNG observed versus predicted changes, horizontal."""
    lookup = _lookup(results["comparison"])
    fig, axes = plt.subplots(2, 1, figsize=(7.4, 7.4))
    y_positions = list(range(len(PANEL_ORDER)))[::-1]
    for ax, product, unit, panel_title in (
        (axes[0], "crude", "mb/d", "Crude oil, 2Q26"),
        (axes[1], "lng", "Bcf/d", "LNG, 2Q26"),
    ):
        ax.axvline(0.0, color="#777777", lw=1.0, zorder=1,
                   label="Persistence (M0)")
        bypass_cases = ("2.6", "4.7") if product == "crude" else ("no_bypass",)
        for y, (ch, _proper) in zip(y_positions, PANEL_ORDER):
            # M3 band min-max over theta (and both bypass cases for crude).
            m3_vals = []
            for bypass in bypass_cases:
                for model in (
                    "M3_theta0", "M3_theta025", "M3_theta050", "M3_theta100"
                ):
                    val = lookup[("calibrated", product, bypass, "2Q26", ch, model)][
                        "predicted_change"
                    ]
                    m3_vals.append(val)
            ax.fill_betweenx(
                [y - 0.28, y + 0.28],
                min(m3_vals),
                max(m3_vals),
                color=COLORS["band"],
                alpha=0.28,
                lw=0,
                zorder=2,
                label=(
                    "Least-distance reallocation (M3)"
                    if y == y_positions[0] else None
                ),
            )
            # M1 and M2 points, with crude line joining 2.6 and 4.7 cases.
            for model, marker in (("M1", "o"), ("M2", "s")):
                xs = [
                    lookup[("calibrated", product, bypass, "2Q26", ch, model)][
                        "predicted_change"
                    ]
                    for bypass in bypass_cases
                ]
                if product == "crude":
                    ax.plot(
                        xs,
                        [y, y],
                        color=COLORS[model],
                        lw=1.4,
                        alpha=0.7,
                        zorder=3,
                    )
                ax.scatter(
                    xs,
                    [y] * len(xs),
                    color=COLORS[model],
                    marker=marker,
                    s=34,
                    zorder=4,
                    edgecolor="white",
                    linewidth=0.4,
                    label=(
                        MODEL_LABELS[model]
                        if y == y_positions[0] else None
                    ),
                )
            # Observed EIA change: black diamond.
            obs = lookup[("calibrated", product, bypass_cases[0], "2Q26", ch, "M1")][
                "observed_change"
            ]
            if obs is None:
                ax.text(
                    0.02,
                    y,
                    "EIA: no value",
                    transform=ax.get_yaxis_transform(),
                    fontsize=7.5,
                    color="#333333",
                    ha="left",
                    va="center",
                )
            else:
                ax.scatter(
                    [obs],
                    [y],
                    color="black",
                    marker="D",
                    s=42,
                    zorder=5,
                    label="EIA observed" if y == y_positions[0] else None,
                )
        ax.set_yticks(y_positions)
        ax.set_yticklabels([proper for _ch, proper in PANEL_ORDER], fontsize=8.2)
        ax.set_xlabel(f"Change vs 2Q25-4Q25 average ({unit})", fontsize=8.5)
        ax.tick_params(axis="x", labelsize=8)
        ax.grid(axis="x", alpha=0.2, linewidth=0.5)
        ax.set_axisbelow(True)
        ax.set_ylim(-0.6, len(PANEL_ORDER) - 0.35)
        ax.set_title(panel_title, fontsize=10)
    handles, labels = axes[0].get_legend_handles_labels()
    handles2, labels2 = axes[1].get_legend_handles_labels()
    for handle, label in zip(handles2, labels2):
        if label not in labels:
            handles.append(handle)
            labels.append(label)
    preferred = [
        "Persistence (M0)",
        "Frozen trade (M1)",
        "Shared shortage (M2)",
        "Least-distance reallocation (M3)",
        "EIA observed",
    ]
    by_label = dict(zip(labels, handles))
    labels = [label for label in preferred if label in by_label]
    handles = [by_label[label] for label in labels]
    fig.legend(
        handles,
        labels,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.075),
        ncol=2,
        fontsize=7.4,
        frameon=False,
        columnspacing=1.2,
        handletextpad=0.5,
    )
    fig.suptitle(TITLE, fontsize=8.8, y=0.985)
    fig.text(0.5, 0.012, NOTE, ha="center", va="bottom", fontsize=7.2)
    fig.subplots_adjust(
        left=0.30, right=0.985, top=0.94, bottom=0.20, hspace=0.32
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=170)
    plt.close(fig)

def main() -> None:
    t0 = time.time()
    print("Running the retrospective 2026 disruption test...")
    results = run_2026_test()
    write_2026_test_files(results)
    figure_path = DOCS_DIR / "img" / "disruption_2026_predicted_vs_observed.png"
    plot_key_figure(results, figure_path)
    print(f"Wrote results/disruption_* and {figure_path}")
    for avoidance in ("calibrated", "zero_avoidance"):
        for product in ("crude", "lng"):
            bypasses = ("2.6", "4.7") if product == "crude" else ("no_bypass",)
            for bypass in bypasses:
                rows = [
                    r
                    for r in results["metrics"]
                    if r["avoidance"] == avoidance
                    and r["product"] == product
                    and r["bypass_case"] == bypass
                    and r["quarter"] == "all"
                ]
                print(f"\n{avoidance} {product} bypass={bypass} (MAE excluding Hormuz):")
                for r in rows:
                    mae_text = "n/a" if r["mae"] is None else f"{r['mae']:.3f}"
                    ratio_text = (
                        "n/a"
                        if r["ratio_to_m0"] is None
                        else f"{r['ratio_to_m0']:.3f}"
                    )
                    print(
                        f"  {r['model']:11s} mae={mae_text:>6s} ratio={ratio_text:>6s} "
                        f"sign={r['sign_hits']}/{r['sign_scored']}"
                    )
    print(f"\nCompleted in {time.time() - t0:.1f} s; results in {RESULTS_DIR}")


if __name__ == "__main__":
    main()
