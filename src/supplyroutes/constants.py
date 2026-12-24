"""Constants, unit conversions and repository paths."""

from __future__ import annotations

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parents[1]
_SOURCE_DATA = REPO_ROOT / "data" / "raw"
_SOURCE_RESULTS = REPO_ROOT / "results"
if _SOURCE_DATA.is_dir():
    DATA_DIR = _SOURCE_DATA
    RESULTS_DIR = _SOURCE_RESULTS
else:
    # Wheel/git installs carry the raw data and runtime route caches inside
    # the package so that the public API works outside the repository.
    _PACKAGED = PACKAGE_DIR / "_data"
    DATA_DIR = _PACKAGED / "raw"
    RESULTS_DIR = _PACKAGED / "results"
DOCS_DIR = REPO_ROOT / "docs"

PRODUCT_CODES = {"crude": "270900", "lng": "271111"}
PRODUCT_TITLES = {"crude": "Crude oil", "lng": "LNG"}

# Stated conversion constants.
CRUDE_BBL_PER_TONNE = 7.33
LNG_BCF_PER_MT = 48.0

# EIA names versus the internal chokepoint names.
EIA_CHOKEPOINTS = {
    "malacca": "malacca",
    "hormuz": "hormuz",
    "suez_sumed": "suez",
    "bab_el_mandeb": "bab_el_mandeb",
    "cape_good_hope": "cape_good_hope",
    "danish_straits": "danish_straits",
    "dardanelles": "dardanelles",
    "bosporus": "bosporus",
    "panama": "panama",
}

INTERNAL_TO_EIA = {
    "malacca": "malacca",
    "hormuz": "hormuz",
    "suez": "suez_sumed",
    "bab_el_mandeb": "bab_el_mandeb",
    "cape_good_hope": "cape_good_hope",
    "danish_straits": "danish_straits",
    "dardanelles": "dardanelles",
    "bosporus": "bosporus",
    "panama": "panama",
    "sunda": "sunda",
    "lombok": "lombok",
    "gibraltar": "gibraltar",
}


def days_in_year(year: int) -> int:
    """Return 365 or 366."""
    if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0):
        return 366
    return 365


def crude_mt_to_mbd(mt_per_year: float, year: int) -> float:
    """Convert million tonnes per year of crude to million barrels per day."""
    return mt_per_year * 1_000_000.0 * CRUDE_BBL_PER_TONNE / days_in_year(year) / 1_000_000.0


def mbd_to_crude_mt(mbd: float, year: int) -> float:
    """Convert million barrels per day of crude to million tonnes per year."""
    return mbd * days_in_year(year) * 1_000_000.0 / CRUDE_BBL_PER_TONNE / 1_000_000.0


def lng_mt_to_bcfd(mt_per_year: float, year: int) -> float:
    """Convert million tonnes per year of LNG to billion cubic feet per day of gas."""
    return mt_per_year * LNG_BCF_PER_MT / days_in_year(year)


def bcfd_to_lng_mt(bcfd: float, year: int) -> float:
    """Convert billion cubic feet per day of gas to million tonnes per year of LNG."""
    return bcfd * days_in_year(year) / LNG_BCF_PER_MT


def mt_to_native(product: str, mt_per_year: float, year: int) -> float:
    """Convert Mt/yr to EIA native flow units (mb/d for crude, Bcf/d for LNG)."""
    if product == "crude":
        return crude_mt_to_mbd(mt_per_year, year)
    if product == "lng":
        return lng_mt_to_bcfd(mt_per_year, year)
    raise ValueError(f"unknown product {product!r}")


def native_to_mt(product: str, value: float, year: int) -> float:
    """Convert EIA native flow units to Mt/yr."""
    if product == "crude":
        return mbd_to_crude_mt(value, year)
    if product == "lng":
        return bcfd_to_lng_mt(value, year)
    raise ValueError(f"unknown product {product!r}")
