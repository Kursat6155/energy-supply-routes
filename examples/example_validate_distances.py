"""Development-only distance check against the searoute package.

searoute is installed in the local virtual environment for this check only; it
is deliberately not a project dependency. The script writes
results/distance_validation.csv and results/distance_validation.json.
"""

from __future__ import annotations

import csv
import json
import statistics
from supplyroutes.constants import RESULTS_DIR
from supplyroutes.ports import PORTS
from supplyroutes.seagraph import get_graph

PAIRS = [
    ("Ras Tanura", "Ningbo"),
    ("Ras Tanura", "Rotterdam"),
    ("Ras Tanura", "New York"),
    ("Houston", "Ningbo"),
    ("Rotterdam", "New York"),
    ("Novorossiysk", "Trieste"),
    ("Primorsk", "Jamnagar"),
    ("Dampier", "Tokyo"),
    ("Ras Laffan", "Rotterdam"),
    ("Santos", "Ningbo"),
    ("Durban", "Rotterdam"),
    ("Vancouver", "Ningbo"),
]


def main() -> None:
    try:
        import searoute
    except ImportError as exc:  # pragma: no cover - development check only
        raise SystemExit(
            "searoute is needed for this development check: pip install searoute"
        ) from exc

    graph = get_graph()
    rows = []
    for origin, destination in PAIRS:
        p1, p2 = PORTS[origin], PORTS[destination]
        ours = graph.route(origin, destination)
        result = searoute.searoute(
            [p1.lon, p1.lat],
            [p2.lon, p2.lat],
            units="km",
            append_orig_dest=False,
        )
        sea_km = float(result["properties"]["length"])
        abs_km = ours.distance_km - sea_km
        rel_pct = abs_km / sea_km * 100.0
        rows.append(
            {
                "origin": origin,
                "destination": destination,
                "our_distance_km": ours.distance_km,
                "searoute_km": sea_km,
                "error_km": abs_km,
                "abs_error_pct": abs(rel_pct),
                "relative_error_pct": rel_pct,
                "chokepoints": ";".join(sorted(ours.chokepoints)),
            }
        )
    abs_errors = [r["abs_error_pct"] for r in rows]
    median_abs_pct = statistics.median(abs_errors)
    worst = max(rows, key=lambda r: r["abs_error_pct"])
    csv_path = RESULTS_DIR / "distance_validation.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    summary = {
        "method": (
            "our 1-degree graph Dijkstra with line-of-sight path smoothing vs "
            "searoute.searoute (units=km)"
        ),
        "searoute_version": getattr(searoute, "__version__", "unknown"),
        "n_pairs": len(rows),
        "median_abs_error_pct": median_abs_pct,
        "threshold_pct": 3.0,
        "passes_median_threshold": median_abs_pct < 3.0,
        "worst_pair": {
            "origin": worst["origin"],
            "destination": worst["destination"],
            "abs_error_pct": worst["abs_error_pct"],
            "relative_error_pct": worst["relative_error_pct"],
        },
        "pairs": rows,
    }
    (RESULTS_DIR / "distance_validation.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(
        f"Distance check: {len(rows)} pairs, median |error| = {median_abs_pct:.2f} %, "
        f"worst = {worst['origin']}->{worst['destination']} {worst['relative_error_pct']:+.1f} %"
    )
    for row in rows:
        print(
            f"  {row['origin']:15s}->{row['destination']:12s} "
            f"ours={row['our_distance_km']:8.0f} km  searoute={row['searoute_km']:8.0f} km  "
            f"{row['relative_error_pct']:+6.1f} %"
        )


if __name__ == "__main__":
    main()
