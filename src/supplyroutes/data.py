"""BACI data loading, quantity cleaning, LNG exclusions and routed flows."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path

from .constants import DATA_DIR, PRODUCT_CODES
from .ports import discharge_port_shares
from .routing import (
    LNG_ALLOWED_EXPORTERS,
    lng_exclusion_reason,
    loading_shares,
)

# Stated own-export level for Malaysia crude. Malaysia's own crude production
# and export capability is well below the volume reported against China in
# 2024; the excess is treated as unattributed transshipped origin.
MALAYSIA_OWN_EXPORT_CAP_MT = 20.0
GULF_UNATTRIBUTED_PORT = "Ras Tanura"

# Importers whose BACI totals are visibly incomplete. The data are flagged, not
# patched. Values shown in results are the unmodified BACI totals.
INCOMPLETE_IMPORTERS: dict[str, str] = {
    "TUR": (
        "Reported crude and LNG imports are far below what a major refining "
        "country needs; BACI totals are visibly incomplete. Flagged, not patched."
    )
}


@dataclass
class CleaningResult:
    """Cleaned flows and audit tables for one BACI year."""

    year: int
    flows: list[dict]
    corrections: list[dict]
    exclusions: list[dict]
    blank_rows: dict[str, int]
    medians_usd_per_t: dict[str, float]
    flagged_rows_total: dict[str, int]


def load_country_codes(raw_dir: Path | None = None) -> dict[int, str]:
    """Load BACI numeric country codes mapped to ISO3."""
    raw_dir = raw_dir if raw_dir is not None else DATA_DIR
    mapping: dict[int, str] = {}
    with (raw_dir / "country_codes.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            mapping[int(row["country_code"])] = row["country_iso3"]
    return mapping


def weighted_median(values_and_weights: list[tuple[float, float]]) -> float:
    """Value-weighted median: first value where cumulative weight reaches half."""
    if not values_and_weights:
        raise ValueError("weighted median needs at least one value")
    ordered = sorted(values_and_weights)
    total = sum(weight for _value, weight in ordered)
    if total <= 0:
        raise ValueError("weights must sum to a positive number")
    cumulative = 0.0
    for value, weight in ordered:
        cumulative += weight
        if cumulative >= 0.5 * total:
            return value
    return ordered[-1][0]


def _read_energy_rows(year: int, raw_dir: Path) -> list[dict]:
    path = raw_dir / f"energy_{year}.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def clean_year(year: int, raw_dir: Path | None = None) -> CleaningResult:
    """Clean crude and LNG BACI rows for one year.

    Rows with missing or non-positive value/quantity are counted and dropped.
    For LNG, non-seaborne flows are removed first with reasons (so pipeline gas
    does not affect the LNG unit-value median). Unit values outside
    [0.6, 1.6] times the value-weighted median of the product-year are replaced
    by ``value / median``.
    """
    raw_dir = raw_dir if raw_dir is not None else DATA_DIR
    codes = load_country_codes(raw_dir)
    rows = _read_energy_rows(year, raw_dir)

    corrections: list[dict] = []
    exclusions: list[dict] = []
    blank_rows = {"crude": 0, "lng": 0}
    flagged_total = {"crude": 0, "lng": 0}
    medians: dict[str, float] = {}
    cleaned_by_product: dict[str, dict[tuple[str, str], dict]] = {"crude": {}, "lng": {}}

    for product, code in PRODUCT_CODES.items():
        selected: list[dict] = []
        for row in rows:
            if row["k"] != code:
                continue
            exporter = codes[int(row["i"])]
            importer = codes[int(row["j"])]
            q_raw = _to_float(row.get("q"))
            v_kusd = _to_float(row.get("v"))
            if product == "lng":
                reason = lng_exclusion_reason(exporter, importer)
                if reason is not None:
                    exclusions.append(
                        {
                            "year": year,
                            "product": product,
                            "exporter": exporter,
                            "importer": importer,
                            "q_mt": (q_raw or 0.0) / 1e6,
                            "v_usd": (v_kusd or 0.0) * 1000.0,
                            "reason": reason,
                        }
                    )
                    continue
            if q_raw is None or v_kusd is None or q_raw <= 0 or v_kusd <= 0:
                blank_rows[product] += 1
                continue
            v_usd = v_kusd * 1000.0
            selected.append(
                {
                    "product": product,
                    "exporter": exporter,
                    "importer": importer,
                    "v_usd": v_usd,
                    "q_raw_t": q_raw,
                    "unit_value": v_usd / q_raw,
                }
            )
        if not selected:
            medians[product] = math.nan
            continue
        median_uv = weighted_median([(r["unit_value"], r["v_usd"]) for r in selected])
        medians[product] = median_uv
        for rec in selected:
            q_t = rec["q_raw_t"]
            corrected = False
            uv = rec["unit_value"]
            if uv < 0.6 * median_uv or uv > 1.6 * median_uv:
                q_t = rec["v_usd"] / median_uv
                corrected = True
                flagged_total[product] += 1
                corrections.append(
                    {
                        "year": year,
                        "product": product,
                        "exporter": rec["exporter"],
                        "importer": rec["importer"],
                        "q_raw_mt": rec["q_raw_t"] / 1e6,
                        "v_usd": rec["v_usd"],
                        "unit_value_usd_per_t": uv,
                        "median_usd_per_t": median_uv,
                        "q_corrected_mt": q_t / 1e6,
                        "q_change_mt": (q_t - rec["q_raw_t"]) / 1e6,
                        "replaced": True,
                    }
                )
            key = (rec["exporter"], rec["importer"])
            bucket = cleaned_by_product[product].get(key)
            if bucket is None:
                bucket = {
                    "year": year,
                    "product": product,
                    "exporter": rec["exporter"],
                    "importer": rec["importer"],
                    "q_mt": 0.0,
                    "v_usd": 0.0,
                    "corrected": False,
                }
                cleaned_by_product[product][key] = bucket
            bucket["q_mt"] += q_t / 1e6
            bucket["v_usd"] += rec["v_usd"]
            bucket["corrected"] = bucket["corrected"] or corrected
    flows = [
        row
        for product in ("crude", "lng")
        for row in sorted(
            cleaned_by_product[product].values(),
            key=lambda r: (r["exporter"], r["importer"]),
        )
    ]
    return CleaningResult(
        year=year,
        flows=flows,
        corrections=corrections,
        exclusions=exclusions,
        blank_rows=blank_rows,
        medians_usd_per_t=medians,
        flagged_rows_total=flagged_total,
    )


def _to_float(value: str | None) -> float | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def clean_all_years(
    years: tuple[int, ...] = (2022, 2023, 2024), raw_dir: Path | None = None
) -> dict[int, CleaningResult]:
    """Clean all requested years."""
    return {year: clean_year(year, raw_dir) for year in years}


def routed_legs(
    cleaning: CleaningResult,
    *,
    unattributed_case: str = "malaysia",
    are_inside_share: float | None = None,
) -> list[dict]:
    """Split cleaned flows into port/overland legs with discharge shares.

    ``unattributed_case`` is either ``"malaysia"`` (excess MYS->CHN loaded at the
    Malaysian port) or ``"gulf"`` (excess loaded at the Gulf proxy port).
    ``are_inside_share`` optionally overrides the UAE inside-Gulf loading share
    for the sensitivity table.
    """
    if unattributed_case not in ("malaysia", "gulf"):
        raise ValueError("unattributed_case must be 'malaysia' or 'gulf'")
    legs: list[dict] = []
    for flow in cleaning.flows:
        product = flow["product"]
        exporter = flow["exporter"]
        importer = flow["importer"]
        total_q = flow["q_mt"]
        components: list[tuple[float, list[tuple[str, float]], str]] = []

        if product == "crude" and exporter == "MYS" and importer == "CHN":
            own = min(total_q, MALAYSIA_OWN_EXPORT_CAP_MT)
            extra = max(total_q - MALAYSIA_OWN_EXPORT_CAP_MT, 0.0)
            if own > 0:
                components.append((own, [("Port Dickson", 1.0)], "own"))
            if extra > 0:
                if unattributed_case == "malaysia":
                    components.append((extra, [("Port Dickson", 1.0)], "unattributed_malaysia"))
                else:
                    components.append(
                        (extra, [(GULF_UNATTRIBUTED_PORT, 1.0)], "unattributed_gulf")
                    )
        else:
            shares = loading_shares(
                product, exporter, importer, are_inside_share=are_inside_share
            )
            if shares is None:
                raise KeyError(
                    f"no loading rule for {product} {exporter}->{importer} in {cleaning.year}"
                )
            components.append((total_q, shares, "flow"))

        for q_component, load_shares, component_kind in components:
            if q_component <= 0:
                continue
            load_total = sum(share for _port, share in load_shares)
            if not math.isclose(load_total, 1.0, abs_tol=1e-9):
                raise ValueError(
                    f"loading shares for {product} {exporter}->{importer} sum to {load_total}"
                )
            for loading_port, load_share in load_shares:
                q_load = q_component * load_share
                if loading_port == "overland":
                    legs.append(
                        {
                            "year": cleaning.year,
                            "product": product,
                            "exporter": exporter,
                            "importer": importer,
                            "q_mt": q_load,
                            "overland": True,
                            "loading_port": "overland",
                            "discharge_port": "overland",
                            "component": component_kind,
                        }
                    )
                    continue
                if product == "lng":
                    disch_shares = discharge_port_shares(importer)
                else:
                    disch_shares = discharge_port_shares(importer)
                disch_total = sum(share for _port, share in disch_shares)
                if not math.isclose(disch_total, 1.0, abs_tol=1e-9):
                    raise ValueError(f"discharge shares for {importer} sum to {disch_total}")
                for discharge_port, disch_share in disch_shares:
                    legs.append(
                        {
                            "year": cleaning.year,
                            "product": product,
                            "exporter": exporter,
                            "importer": importer,
                            "q_mt": q_load * disch_share,
                            "overland": False,
                            "loading_port": loading_port,
                            "discharge_port": discharge_port,
                            "component": component_kind,
                        }
                    )
    return legs


def incomplete_importer_rows(
    years: tuple[int, ...] = (2022, 2023, 2024), raw_dir: Path | None = None
) -> list[dict]:
    """Return unmodified BACI totals for flagged incomplete importers."""
    raw_dir = raw_dir if raw_dir is not None else DATA_DIR
    codes = load_country_codes(raw_dir)
    totals: dict[tuple[int, str, str], float] = {}
    for year in years:
        for row in _read_energy_rows(year, raw_dir):
            if row["k"] not in PRODUCT_CODES.values():
                continue
            importer = codes[int(row["j"])]
            if importer not in INCOMPLETE_IMPORTERS:
                continue
            product = "crude" if row["k"] == PRODUCT_CODES["crude"] else "lng"
            q = _to_float(row.get("q")) or 0.0
            key = (year, importer, product)
            totals[key] = totals.get(key, 0.0) + q / 1e6
    rows = []
    for (year, importer, product), q_mt in sorted(totals.items()):
        rows.append(
            {
                "year": year,
                "importer": importer,
                "product": product,
                "reported_baci_imports_mt": q_mt,
                "status": "flagged_incomplete_not_patched",
                "reason": INCOMPLETE_IMPORTERS[importer],
            }
        )
    return rows


def write_cleaning_outputs(
    results: dict[int, CleaningResult],
    out_dir: Path,
    *,
    years: tuple[int, ...] = (2022, 2023, 2024),
) -> dict:
    """Write correction, exclusion and incomplete-importer CSV files."""
    out_dir.mkdir(parents=True, exist_ok=True)
    corrections_all = [row for year in years for row in results[year].corrections]
    corrections_big = [r for r in corrections_all if max(r["q_raw_mt"], r["q_corrected_mt"]) > 1.0]
    corrections_big.sort(key=lambda r: (r["year"], r["product"], -r["q_raw_mt"]))
    fields = [
        "year",
        "product",
        "exporter",
        "importer",
        "q_raw_mt",
        "v_usd",
        "unit_value_usd_per_t",
        "median_usd_per_t",
        "q_corrected_mt",
        "q_change_mt",
    ]
    with (out_dir / "quantity_corrections.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(corrections_big)
    corrections_sorted = sorted(
        corrections_all, key=lambda r: (r["year"], r["product"], -r["q_raw_mt"])
    )
    with (out_dir / "quantity_corrections_all.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(corrections_sorted)

    exclusions_all = [row for year in years for row in results[year].exclusions]
    with (out_dir / "lng_exclusions.csv").open("w", newline="", encoding="utf-8") as handle:
        fields = ["year", "product", "exporter", "importer", "q_mt", "v_usd", "reason"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(exclusions_all)

    incomplete = incomplete_importer_rows(years)
    with (out_dir / "incomplete_importers.csv").open("w", newline="", encoding="utf-8") as handle:
        fields = [
            "year",
            "importer",
            "product",
            "reported_baci_imports_mt",
            "status",
            "reason",
        ]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(incomplete)

    summary = {
        "years": list(years),
        "median_unit_value_usd_per_t": {
            str(year): results[year].medians_usd_per_t for year in years
        },
        "blank_or_nonpositive_rows": {
            str(year): results[year].blank_rows for year in years
        },
        "replaced_rows_total": {
            str(year): results[year].flagged_rows_total for year in years
        },
        "replaced_rows_listed_over_1mt": len(corrections_big),
        "replaced_rows_all": len(corrections_all),
        "lng_excluded_rows": len(exclusions_all),
        "lng_allowed_exporters": sorted(LNG_ALLOWED_EXPORTERS),
        "malaysia_own_export_cap_mt": MALAYSIA_OWN_EXPORT_CAP_MT,
        "gulf_unattributed_proxy_port": GULF_UNATTRIBUTED_PORT,
        "incomplete_importers": INCOMPLETE_IMPORTERS,
        "conversions": {
            "crude_bbl_per_tonne": 7.33,
            "lng_bcf_per_mt": 48.0,
            "days_2024": 366,
        },
    }
    return summary
