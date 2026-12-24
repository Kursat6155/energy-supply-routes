"""Run BACI cleaning, write correction/exclusion tables and routing assumptions."""

from __future__ import annotations

import json

from supplyroutes.constants import RESULTS_DIR
from supplyroutes.data import clean_all_years, write_cleaning_outputs
from supplyroutes.ports import DISCHARGE_PORTS, LOADING_PORTS, PORTS
from supplyroutes.routing import write_routing_assumptions_csv


def main() -> None:
    cleaning = clean_all_years()
    summary = write_cleaning_outputs(cleaning, RESULTS_DIR)
    n_rows = write_routing_assumptions_csv(RESULTS_DIR / "routing_assumptions.csv")
    summary["routing_assumptions_rows"] = n_rows
    (RESULTS_DIR / "cleaning_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
    )
    ports_summary = {
        "total_ports": len(PORTS),
        "loading_ports": len(LOADING_PORTS),
        "discharge_ports": len(DISCHARGE_PORTS),
        "loading_port_names": [p.name for p in LOADING_PORTS],
        "discharge_port_names": [p.name for p in DISCHARGE_PORTS],
    }
    (RESULTS_DIR / "ports_summary.json").write_text(
        json.dumps(ports_summary, indent=2, sort_keys=True), encoding="utf-8"
    )
    print("Cleaning summary")
    for year in summary["years"]:
        y = str(year)
        print(
            f"  {year}: replaced rows {summary['replaced_rows_total'][y]}, "
            f"blank/non-positive rows {summary['blank_or_nonpositive_rows'][y]}"
        )
    print(f"  replaced rows listed over 1 Mt: {summary['replaced_rows_listed_over_1mt']}")
    print(f"  LNG excluded rows: {summary['lng_excluded_rows']}")
    print(f"  routing assumptions rows: {n_rows}")
    print(f"  outputs: {RESULTS_DIR}")


if __name__ == "__main__":
    main()
