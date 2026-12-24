"""Run the 2022-2024 chokepoint baseline and draw the 2024 comparison figure."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from supplyroutes.baseline import CHOKEPOINT_ORDER, run_baseline
from supplyroutes.constants import DOCS_DIR, RESULTS_DIR


CHOKEPOINT_LABELS = {
    "malacca": "Strait of Malacca",
    "hormuz": "Strait of Hormuz",
    "suez_sumed": "Suez Canal and SUMED pipeline",
    "bab_el_mandeb": "Bab el-Mandeb",
    "cape_good_hope": "Cape of Good Hope",
    "danish_straits": "Danish Straits",
    "dardanelles": "Dardanelles",
    "bosporus": "Bosporus",
    "panama": "Panama Canal",
    "sunda": "Sunda Strait",
    "lombok": "Lombok Strait",
    "gibraltar": "Strait of Gibraltar",
}


def plot_baseline(results: dict, path) -> None:
    """Horizontal grouped bars of 2024 EIA and modelled chokepoint flows."""
    fig, axes = plt.subplots(2, 1, figsize=(7.6, 6.8))
    for ax, product, xlabel in (
        (axes[0], "crude", "Crude flow (million b/d)"),
        (axes[1], "lng", "LNG flow (Bcf/d)"),
    ):
        rows = results["comparisons"]["2024"]["malaysia"][product]
        by_name = {row["chokepoint"]: row for row in rows}
        # Drop model-only rows that have no EIA reference value.
        chokepoints = [
            name for name, _internal in CHOKEPOINT_ORDER
            if by_name.get(name, {}).get("eia_value") is not None
        ]
        y_positions = list(range(len(chokepoints)))[::-1]
        gulf_vals = {
            row["chokepoint"]: row["modeled_native"]
            for row in results["comparisons"]["2024"]["gulf"][product]
        }
        height = 0.25 if product == "crude" else 0.34
        for idx, ch in enumerate(chokepoints):
            y = y_positions[idx]
            eia_val = by_name[ch]["eia_value"]
            model_val = by_name[ch]["modeled_native"]
            if eia_val is not None:
                ax.barh(
                    y + height,
                    eia_val,
                    height=height,
                    color="#0072B2",
                    label="EIA 2024" if idx == 0 else None,
                )
            model_label = (
                "Model (excess Malaysia-China crude loaded in Malaysia)"
                if product == "crude" else "Model"
            )
            ax.barh(
                y,
                model_val,
                height=height,
                color="#D55E00",
                label=model_label if idx == 0 else None,
            )
            if product == "crude":
                ax.barh(
                    y - height,
                    gulf_vals[ch],
                    height=height,
                    color="#009E73",
                    label=(
                        "Model (excess Malaysia-China crude loaded in the Gulf)"
                        if idx == 0 else None
                    ),
                )
        ax.set_yticks(y_positions)
        ax.set_yticklabels(
            [CHOKEPOINT_LABELS[name] for name in chokepoints], fontsize=7.5
        )
        ax.set_xlabel(xlabel, fontsize=8.5)
        ax.tick_params(axis="x", labelsize=7.5)
        ax.grid(axis="x", alpha=0.2, linewidth=0.5)
        ax.set_axisbelow(True)
        ax.set_title(
            "Crude oil" if product == "crude" else "LNG", fontsize=10
        )
        ax.legend(loc="lower right", fontsize=7, frameon=False)
    fig.suptitle(
        "2024 chokepoint flows: EIA reference versus open-data baseline\n"
        "Bab el-Mandeb and Panama LNG shares calibrated on 2024;\n"
        "crude closes Panama and Sunda; long-haul crude avoids Suez",
        fontsize=9.0,
    )
    fig.text(
        0.01,
        0.01,
        "EIA has no value for Panama Canal, Sunda Strait, Lombok Strait or "
        "Strait of Gibraltar; not shown.",
        fontsize=7,
        ha="left",
        va="bottom",
    )
    fig.subplots_adjust(
        left=0.255, right=0.985, top=0.875, bottom=0.105, hspace=0.30
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=170)
    plt.close(fig)

def main() -> None:
    results = run_baseline()
    figure_path = DOCS_DIR / "img" / "baseline_2024.png"
    plot_baseline(results, figure_path)
    print("2024 baseline (Malaysia origin case):")
    for product, unit in (("crude", "mbd"), ("lng", "Bcf/d")):
        print(f"  {product} ({unit})")
        for row in results["comparisons"]["2024"]["malaysia"][product]:
            if row["eia_value"] is None and row["modeled_native"] < 0.01:
                continue
            eia = "n/a" if row["eia_value"] is None else f"{row['eia_value']:.2f}"
            err = (
                "n/a"
                if row["error_native"] is None
                else f"{row['error_native']:+.2f}"
            )
            print(
                f"    {row['chokepoint']:16s} model={row['modeled_native']:6.2f} "
                f"eia={eia:>5s} err={err}"
            )
    print(f"Saved figure: {figure_path}")
    print(f"Saved results: {RESULTS_DIR / 'baseline_results.json'}")


if __name__ == "__main__":
    main()
