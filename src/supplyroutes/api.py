"""Stable public API for the disruption and reserve-hub models.

This module freezes the interfaces that the disruption scenarios and
facility-location models may rely on:

- :func:`load_trade_matrix` / :func:`load_trade_legs`: cleaned BACI year routed
  to loading-port x discharge-port flows, with overland volumes kept separate;
- :func:`route`: cached shortest sea route for any port pair and any named set
  of closed chokepoints, returning distance and traversed chokepoints;
- :func:`route_for_product`: the same query with the product-specific routing
  rules (crude closes Panama and Sunda; long-haul crude excludes Suez);
- :func:`product_rules` / :data:`PRODUCT_RULES`: the rules in machine-readable
  form with their bases;
- :data:`PRECOMPUTED_CLOSED_SETS`: the closure sets present in the committed
  ``results/route_cache.json``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np

from .baseline import (
    API_PRECOMPUTED_CLOSED_SETS,
    PANAMA_CRUDE_RULE_BASIS,
    PANAMA_LNG_TARGET_BASIS,
    PANAMA_LNG_TARGET_BCFD,
    PRODUCT_BASE_CLOSED,
    RED_SEA_ELIGIBILITY_RULE,
    SUNDA_CRUDE_ASSUMPTION,
)
from .constants import DATA_DIR, mt_to_native
from .data import clean_year, routed_legs
from .ports import PORTS
from .routing import (
    LONG_HAUL_SUEZ_RULE_BASIS,
    LONG_HAUL_SUEZ_RULE_REASON,
    crude_long_haul_avoids_suez,
)
from .seagraph import (
    Route,
    get_graph,
    load_route_cache,
    route_from_cache,
)

PRECOMPUTED_CLOSED_SETS: tuple[tuple[str, ...], ...] = tuple(
    dict.fromkeys(tuple(sorted(closed)) for closed in API_PRECOMPUTED_CLOSED_SETS)
)

PRODUCT_RULES: dict[str, dict] = {
    "crude": {
        "base_closed": tuple(sorted(PRODUCT_BASE_CLOSED["crude"])),
        "suez_long_haul_excluded": True,
        "suez_long_haul_basis": LONG_HAUL_SUEZ_RULE_BASIS,
        "suez_long_haul_reason": LONG_HAUL_SUEZ_RULE_REASON,
        "sunda_note": SUNDA_CRUDE_ASSUMPTION,
        "panama_note": PANAMA_CRUDE_RULE_BASIS,
        "red_sea_avoidance_eligibility": RED_SEA_ELIGIBILITY_RULE,
    },
    "lng": {
        "base_closed": tuple(sorted(PRODUCT_BASE_CLOSED["lng"])),
        "suez_long_haul_excluded": False,
        "panama_lng_target_bcfd_2024": PANAMA_LNG_TARGET_BCFD,
        "panama_lng_target_basis": PANAMA_LNG_TARGET_BASIS,
        "red_sea_avoidance_eligibility": RED_SEA_ELIGIBILITY_RULE,
    },
}


@dataclass(frozen=True)
class TradeMatrix:
    """Cleaned seaborne trade aggregated by loading port x discharge port.

    ``matrix_mt[i, j]`` is million tonnes per year from ``loading_ports[i]``
    to ``discharge_ports[j]``. Overland flows are not in the matrix; their
    total is ``overland_mt``. The sum of the matrix is ``total_seaborne_mt``
    and ``total_seaborne_mt + overland_mt`` equals the cleaned product total.
    """

    year: int
    product: str
    unattributed_case: str
    loading_ports: tuple[str, ...]
    discharge_ports: tuple[str, ...]
    matrix_mt: np.ndarray
    overland_mt: float
    total_seaborne_mt: float
    total_overland_mt: float

    def as_dict(self) -> dict[str, dict[str, float]]:
        """Return ``{loading_port: {discharge_port: Mt}}`` with zeros kept."""
        return {
            loading: {
                discharge: float(self.matrix_mt[i, j])
                for j, discharge in enumerate(self.discharge_ports)
            }
            for i, loading in enumerate(self.loading_ports)
        }

    def rows(self) -> list[dict]:
        """Return nonzero matrix cells as a flat list of dictionaries."""
        out: list[dict] = []
        for i, loading in enumerate(self.loading_ports):
            for j, discharge in enumerate(self.discharge_ports):
                q = float(self.matrix_mt[i, j])
                if q != 0.0:
                    out.append(
                        {
                            "year": self.year,
                            "product": self.product,
                            "unattributed_case": self.unattributed_case,
                            "loading_port": loading,
                            "discharge_port": discharge,
                            "q_mt": q,
                        }
                    )
        return out


def load_trade_legs(
    year: int,
    product: str | None = None,
    *,
    unattributed_case: str = "malaysia",
    are_inside_share: float | None = None,
    raw_dir: Path | None = None,
) -> list[dict]:
    """Return cleaned routed legs for one year, optionally filtered by product."""
    if product not in (None, "crude", "lng"):
        raise ValueError(f"unknown product {product!r}")
    cleaning = clean_year(year, raw_dir if raw_dir is not None else DATA_DIR)
    legs = routed_legs(
        cleaning,
        unattributed_case=unattributed_case,
        are_inside_share=are_inside_share,
    )
    if product is not None:
        legs = [leg for leg in legs if leg["product"] == product]
    return legs


def load_trade_matrix(
    year: int,
    product: str,
    *,
    unattributed_case: str = "malaysia",
    are_inside_share: float | None = None,
    raw_dir: Path | None = None,
) -> TradeMatrix:
    """Load the cleaned product trade matrix by loading port x discharge port."""
    if product not in ("crude", "lng"):
        raise ValueError(f"unknown product {product!r}")
    if unattributed_case not in ("malaysia", "gulf"):
        raise ValueError("unattributed_case must be 'malaysia' or 'gulf'")
    legs = load_trade_legs(
        year,
        product,
        unattributed_case=unattributed_case,
        are_inside_share=are_inside_share,
        raw_dir=raw_dir,
    )
    seaborne = [leg for leg in legs if not leg["overland"]]
    loading_ports = tuple(sorted({leg["loading_port"] for leg in seaborne}))
    discharge_ports = tuple(sorted({leg["discharge_port"] for leg in seaborne}))
    load_index = {port: i for i, port in enumerate(loading_ports)}
    disch_index = {port: j for j, port in enumerate(discharge_ports)}
    matrix = np.zeros((len(loading_ports), len(discharge_ports)), dtype=float)
    for leg in seaborne:
        matrix[load_index[leg["loading_port"]], disch_index[leg["discharge_port"]]] += leg[
            "q_mt"
        ]
    overland_mt = float(sum(leg["q_mt"] for leg in legs if leg["overland"]))
    total_seaborne_mt = float(matrix.sum())
    return TradeMatrix(
        year=year,
        product=product,
        unattributed_case=unattributed_case,
        loading_ports=loading_ports,
        discharge_ports=discharge_ports,
        matrix_mt=matrix,
        overland_mt=overland_mt,
        total_seaborne_mt=total_seaborne_mt,
        total_overland_mt=overland_mt,
    )


load_cleaned_trade_matrix = load_trade_matrix


_ROUTE_CACHE: dict[str, dict] | None = None


def _get_route_cache() -> dict[str, dict]:
    global _ROUTE_CACHE
    if _ROUTE_CACHE is None:
        _ROUTE_CACHE = load_route_cache()
    return _ROUTE_CACHE


def reload_route_cache() -> dict[str, dict]:
    """Clear the in-memory route cache and reload ``results/route_cache.json``."""
    global _ROUTE_CACHE
    _ROUTE_CACHE = load_route_cache()
    return _ROUTE_CACHE


def route(origin: str, destination: str, closed: Iterable[str] = ()) -> Route:
    """Shortest sea route between two ports avoiding ``closed`` chokepoints.

    The nine closure sets listed in :data:`PRECOMPUTED_CLOSED_SETS` are in the
    committed route cache. Any other closure set is computed on demand and
    cached in memory. The result is exactly symmetric between origin and
    destination and carries ``distance_km`` (alias ``distance``) and
    ``chokepoints``.
    """
    if origin not in PORTS or destination not in PORTS:
        raise KeyError(f"unknown port: {origin!r} or {destination!r}")
    closed_tuple = tuple(sorted(set(closed)))
    return route_from_cache(
        get_graph(),
        origin,
        destination,
        closed_tuple,
        cache=_get_route_cache(),
    )


def route_for_product(
    origin: str,
    destination: str,
    product: str,
    *,
    exporter: str | None = None,
    importer: str | None = None,
    closed: Iterable[str] = (),
) -> Route:
    """Route with the product rules applied before any user closure set.

    Crude closes Panama and Sunda by default; LNG closes neither. For crude,
    when ``exporter`` and ``importer`` ISO3 codes are supplied, the long-haul
    rule also closes Suez for hauls between the Americas or West Africa and
    Asia, and from the Gulf to the Americas. User ``closed`` chokepoints are
    added to the product closures.
    """
    if product not in PRODUCT_BASE_CLOSED:
        raise ValueError(f"unknown product {product!r}")
    closed_set = set(PRODUCT_BASE_CLOSED[product]) | set(closed)
    if (
        product == "crude"
        and exporter is not None
        and importer is not None
        and crude_long_haul_avoids_suez(exporter, importer)
    ):
        closed_set.add("suez")
    return route(origin, destination, closed_set)


def closed_set_for_product(
    product: str,
    *,
    exporter: str | None = None,
    importer: str | None = None,
    closed: Iterable[str] = (),
) -> frozenset[str]:
    """Return the effective chokepoint closure set for a product flow."""
    if product not in PRODUCT_BASE_CLOSED:
        raise ValueError(f"unknown product {product!r}")
    result = set(PRODUCT_BASE_CLOSED[product]) | set(closed)
    if (
        product == "crude"
        and exporter is not None
        and importer is not None
        and crude_long_haul_avoids_suez(exporter, importer)
    ):
        result.add("suez")
    return frozenset(result)


def product_rules() -> dict[str, dict]:
    """Return a copy of the product routing rules and their bases."""
    return {product: dict(rule) for product, rule in PRODUCT_RULES.items()}


def native_value(product: str, q_mt: float, year: int) -> float:
    """Convert million tonnes per year to EIA native units for a year."""
    return mt_to_native(product, q_mt, year)


__all__ = [
    "PRECOMPUTED_CLOSED_SETS",
    "PRODUCT_RULES",
    "TradeMatrix",
    "closed_set_for_product",
    "load_cleaned_trade_matrix",
    "load_trade_legs",
    "load_trade_matrix",
    "native_value",
    "product_rules",
    "reload_route_cache",
    "route",
    "route_for_product",
]
