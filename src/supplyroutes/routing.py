"""Port, overland and exclusion rules used to turn trade values into routes.

Most port shares in this module are modelling assumptions because no
port-level share is in ``data/raw``. One exception is the Saudi crude
Ras Tanura/Yanbu split, whose 0.9 share is tied to the EIA Today in Energy
65504 figure of 5.5 mb/d Saudi crude through Hormuz in 2024. The generated
``results/routing_assumptions.csv`` records the basis on every row.
"""

from __future__ import annotations

import csv
from pathlib import Path

from .ports import COUNTRY_REF_COORDS, nearest_loading_port

# An exporter without a seaborne route (land-locked or river/rail re-export).
LANDLOCKED_EXPORTERS = {
    "AUT",
    "CHE",
    "CZE",
    "HUN",
    "LUX",
    "MKD",
    "MDA",
    "SRB",
    "SVK",
    "BIH",
    "MNE",
    "RWA",
    "BDI",
    "UGA",
    "ZMB",
    "ZWE",
    "BWA",
    "MWI",
    "BFA",
    "MLI",
    "NER",
    "TCD",
    "CAF",
    "SSD",
    "ETH",
    "ARM",
    "AZE",  # routed through Ceyhan below
    "KAZ",  # routed through Novorossiysk / overland below
    "UZB",
    "TKM",
    "KGZ",
    "TJK",
    "MNG",
    "LAO",
    "PRY",
    "BOL",
    "AFG",
    "NPL",
    "BTN",
}

# ---------------------------------------------------------------------------
# Crude port/overland rules
# ---------------------------------------------------------------------------

# Wildcard loading-port shares for crude exporters.
CRUDE_EXPORTER_PORTS: dict[str, list[tuple[str, float]]] = {
    "SAU": [("Ras Tanura", 0.90), ("Yanbu", 0.10)],
    "IRQ": [("Basrah", 1.0)],
    "IRN": [("Kharg Island", 1.0)],
    "TUN": [("Arzew", 1.0)],
    "PNG": [("Port Moresby", 1.0)],
    "ISR": [("Arzew", 1.0)],
    "YEM": [("Sohar", 1.0)],
    "BHR": [("Ras Tanura", 1.0)],
    "ARE": [("Jebel Dhanna", 0.70), ("Fujairah", 0.30)],
    "KWT": [("Mina al-Ahmadi", 1.0)],
    "QAT": [("Ras Laffan", 1.0)],
    "OMN": [("Sohar", 1.0)],
    "RUS": [("Primorsk", 0.50), ("Ust-Luga", 0.20), ("Novorossiysk", 0.30)],
    "CAN": [("Vancouver", 1.0)],
    "USA": [("Houston", 0.85), ("Los Angeles", 0.15)],
    "KAZ": [("Novorossiysk", 1.0)],
    "AZE": [("Ceyhan", 1.0)],
    "NOR": [("Mongstad", 1.0)],
    "GBR": [("Hound Point", 1.0)],
    "NLD": [("Rotterdam", 1.0)],
    "BEL": [("Antwerp", 1.0)],
    "MYS": [("Port Dickson", 1.0)],
    "BRA": [("Santos", 1.0)],
    "NGA": [("Bonny", 1.0)],
    "AGO": [("Soyo", 1.0)],
    "MEX": [("Cayo Arcas", 1.0)],
    "LBY": [("Es Sider", 1.0)],
    "VEN": [("Cartagena", 1.0)],
    "DZA": [("Arzew", 1.0)],
    "AUS": [("Dampier", 1.0)],
    "GUY": [("Cartagena", 1.0)],
    "ECU": [("Esmeraldas", 1.0)],
    "COL": [("Cartagena", 1.0)],
    "ARG": [("Santos", 1.0)],
    "COG": [("Soyo", 1.0)],
    "GAB": [("Soyo", 1.0)],
    "TCD": [("Bonny", 1.0)],
    "CMR": [("Bonny", 1.0)],
    "GNQ": [("Bonny", 1.0)],
    "GHA": [("Bonny", 1.0)],
    "CIV": [("Bonny", 1.0)],
    "SEN": [("Bonny", 1.0)],
    "LBR": [("Bonny", 1.0)],
    "IDN": [("Bontang", 1.0)],
    "BRN": [("Bintulu", 1.0)],
    "TTO": [("Cartagena", 1.0)],
    "VNM": [("Bintulu", 1.0)],
    "EGY": [("Arzew", 1.0)],
    "TUR": [("Ceyhan", 1.0)],
    "ITA": [("Arzew", 1.0)],
    "ESP": [("Hound Point", 1.0)],
    "DNK": [("Rotterdam", 1.0)],
    "HRV": [("Arzew", 1.0)],
    "CHN": [("Bintulu", 1.0)],
    "THA": [("Bintulu", 1.0)],
    "NZL": [("Kwinana", 1.0)],
    "FRA": [("Rotterdam", 1.0)],
    "SGP": [("Port Dickson", 1.0)],
    "PAK": [("Sohar", 1.0)],
    "PHL": [("Bintulu", 1.0)],
    "DEU": [("Rotterdam", 1.0)],
    "GRC": [("Arzew", 1.0)],
    "POL": [("Primorsk", 1.0)],
    "MLT": [("Arzew", 1.0)],
    "MOZ": [("Durban", 1.0)],
    "IND": [("Sohar", 1.0)],
    "SWE": [("Rotterdam", 1.0)],
    "KOR": [("Bintulu", 1.0)],
    "JPN": [("Bintulu", 1.0)],
    "ZAF": [("Durban", 1.0)],
    "CYP": [("Arzew", 1.0)],
    "PAN": [("Cartagena", 1.0)],
    "TLS": [("Dampier", 1.0)],
    "SDN": [("Yanbu", 1.0)],
    "COD": [("Soyo", 1.0)],
    "ALB": [("Arzew", 1.0)],
    "GTM": [("Cartagena", 1.0)],
    "NIC": [("Cartagena", 1.0)],
    "PER": [("Quintero", 1.0)],
    "CUB": [("Cartagena", 1.0)],
    "IRL": [("Hound Point", 1.0)],
    "URY": [("Santos", 1.0)],
    "GIB": [("Hound Point", 1.0)],
    "LTU": [("Primorsk", 1.0)],
    "EST": [("Primorsk", 1.0)],
    "LVA": [("Primorsk", 1.0)],
    "FIN": [("Primorsk", 1.0)],
    "KEN": [("Durban", 1.0)],
    "TZA": [("Durban", 1.0)],
    "NAM": [("Durban", 1.0)],
    "GEO": [("Novorossiysk", 1.0)],
    "UKR": [("Novorossiysk", 1.0)],
    "BGR": [("Novorossiysk", 1.0)],
    "LKA": [("Sohar", 1.0)],
    "BRB": [("Cartagena", 1.0)],
    "VGB": [("Cartagena", 1.0)],
    "BLZ": [("Cartagena", 1.0)],
    "FJI": [("Kwinana", 1.0)],
    "SVN": [("Arzew", 1.0)],
    "CHL": [("Quintero", 1.0)],
}

# Published basis for the one port split tied to an EIA observation.
SAU_PORT_SHARE_BASIS = (
    "EIA Today in Energy 65504 (June 2025): 5.5 mb/d Saudi crude through Hormuz in 2024"
)

# Specific (exporter, importer) overrides. ``overland`` means no sea route.
CRUDE_PAIR_PORTS: dict[tuple[str, str], list[tuple[str, float]]] = {
    # North America pipeline trade.
    ("CAN", "USA"): [("overland", 1.0)],
    ("USA", "CAN"): [("overland", 1.0)],
    # Russian pipeline exports to Central Europe and Asia.
    ("RUS", "HUN"): [("overland", 1.0)],
    ("RUS", "SVK"): [("overland", 1.0)],
    ("RUS", "CZE"): [("overland", 1.0)],
    ("RUS", "UZB"): [("overland", 1.0)],
    ("RUS", "AZE"): [("overland", 1.0)],
    ("RUS", "BLR"): [("overland", 1.0)],
    ("RUS", "CHN"): [
        ("overland", 0.55),
        ("Kozmino", 0.43),
        ("Primorsk", 0.01),
        ("Novorossiysk", 0.01),
    ],
    ("RUS", "IND"): [
        ("Primorsk", 0.45),
        ("Novorossiysk", 0.50),
        ("Murmansk", 0.05),
    ],
    # Kazakh and land-locked flows.
    ("KAZ", "CHN"): [("overland", 1.0)],
    ("KAZ", "UZB"): [("overland", 1.0)],
    ("KAZ", "RUS"): [("overland", 1.0)],
    # Argentina-Chile cross-Andes flow treated as overland.
    ("ARG", "CHL"): [("overland", 1.0)],
}

# ---------------------------------------------------------------------------
# LNG rules
# ---------------------------------------------------------------------------

LNG_ALLOWED_EXPORTERS = {
    "AUS",
    "USA",
    "QAT",
    "RUS",
    "MYS",
    "IDN",
    "NGA",
    "OMN",
    "DZA",
    "PNG",
    "TTO",
    "MOZ",
    "ARE",
    "NOR",
    "BRN",
    "PER",
    "AGO",
    "GNQ",
    "CMR",
    "EGY",
}

LNG_EXPORTER_PORTS: dict[str, list[tuple[str, float]]] = {
    "AUS": [("Dampier", 1.0)],
    "USA": [("Houston", 1.0)],
    "QAT": [("Ras Laffan", 1.0)],
    "RUS": [("Sabetta", 1.0)],
    "MYS": [("Bintulu", 1.0)],
    "IDN": [("Bontang", 1.0)],
    "NGA": [("Bonny", 1.0)],
    "OMN": [("Sohar", 1.0)],
    "DZA": [("Arzew", 1.0)],
    "PNG": [("Port Moresby", 1.0)],
    "TTO": [("Cartagena", 1.0)],
    "MOZ": [("Durban", 1.0)],
    "ARE": [("Das Island", 1.0)],
    "NOR": [("Mongstad", 1.0)],
    "BRN": [("Bintulu", 1.0)],
    "PER": [("Quintero", 1.0)],
    "AGO": [("Soyo", 1.0)],
    "GNQ": [("Bonny", 1.0)],
    "CMR": [("Bonny", 1.0)],
    "EGY": [("Arzew", 1.0)],
}

# ---------------------------------------------------------------------------
# Crude long-haul routing rule fixed by vessel/canal physics
# ---------------------------------------------------------------------------

# Regional groups used by the long-haul crude rule and by the Suez/Bab
# decomposition table. The rule is not fitted: laden VLCCs on these long
# hauls are too deep for the Suez Canal and go around the Cape of Good Hope.
AMERICAS_ISO3 = frozenset(
    {
        "USA",
        "CAN",
        "MEX",
        "BRA",
        "ARG",
        "COL",
        "VEN",
        "ECU",
        "PER",
        "TTO",
        "GUY",
        "BLZ",
        "CHL",
        "URY",
        "PRY",
        "BOL",
        "SUR",
        "CUB",
        "GTM",
        "NIC",
        "CRI",
        "PAN",
        "HND",
        "SLV",
        "JAM",
        "DOM",
        "HTI",
        "BHS",
        "BRB",
    }
)

WEST_AFRICA_ISO3 = frozenset(
    {
        "NGA",
        "AGO",
        "GAB",
        "COG",
        "GNQ",
        "CMR",
        "TCD",
        "CIV",
        "GHA",
        "SEN",
        "BEN",
        "TGO",
        "GIN",
        "SLE",
        "LBR",
        "MRT",
        "GMB",
        "GNB",
        "COD",
    }
)

ASIA_ISO3 = frozenset(
    {
        "CHN",
        "JPN",
        "KOR",
        "S19",
        "IND",
        "PAK",
        "BGD",
        "LKA",
        "NPL",
        "THA",
        "VNM",
        "MYS",
        "SGP",
        "IDN",
        "PHL",
        "MMR",
        "KHM",
        "LAO",
        "AUS",
        "NZL",
        "PNG",
    }
)

GULF_ISO3 = frozenset(
    {"SAU", "ARE", "IRQ", "KWT", "QAT", "OMN", "BHR", "IRN", "YEM"}
)

NORTH_AFRICA_ISO3 = frozenset({"LBY", "DZA", "EGY", "TUN", "MAR", "SDN", "SSD"})
EAST_SOUTH_AFRICA_ISO3 = frozenset(
    {
        "ZAF",
        "NAM",
        "BWA",
        "ZWE",
        "ZMB",
        "MWI",
        "MOZ",
        "TZA",
        "KEN",
        "UGA",
        "ETH",
        "SOM",
        "DJI",
        "ERI",
        "MDG",
        "MUS",
        "RWA",
        "BDI",
        "LSO",
        "SWZ",
        "COM",
        "SYC",
    }
)
RUSSIA_CASPIAN_ISO3 = frozenset(
    {"RUS", "KAZ", "AZE", "GEO", "TKM", "UZB", "KGZ", "TJK", "ARM", "BLR"}
)
EUROPE_MED_ISO3 = frozenset(
    {
        "NOR",
        "GBR",
        "NLD",
        "BEL",
        "DEU",
        "FRA",
        "ESP",
        "PRT",
        "ITA",
        "GRC",
        "TUR",
        "SWE",
        "FIN",
        "DNK",
        "POL",
        "LTU",
        "LVA",
        "EST",
        "ROU",
        "BGR",
        "HRV",
        "SVN",
        "AUT",
        "CZE",
        "HUN",
        "SVK",
        "SRB",
        "BIH",
        "MNE",
        "MKD",
        "ALB",
        "CYP",
        "MLT",
        "IRL",
        "CHE",
        "LUX",
        "UKR",
        "MDA",
        "ISL",
        "AND",
        "GIB",
    }
)

LONG_HAUL_SUEZ_RULE_BASIS = "assumption (vessel/canal draft physics)"
LONG_HAUL_SUEZ_RULE_REASON = (
    "Laden long-haul crude tankers are too deep for the Suez Canal, so crude "
    "between the Americas or West Africa and Asia, and from the Gulf to the "
    "Americas, goes round the Cape of Good Hope. Gulf -> Europe/Mediterranean "
    "and Russian exports keep the Suez route. Fixed by vessel/canal geometry, "
    "not fitted to EIA."
)


def crude_long_haul_avoids_suez(exporter: str, importer: str) -> bool:
    """True for the laden long-haul crude pairs that do not use Suez.

    The rule is fixed by vessel/canal geometry, not calibrated: laden VLCCs on
    hauls between the Americas or West Africa and Asia, and from the Gulf to
    the Americas, are too deep for the Suez Canal and take the Cape route.
    Russian exports and
    Gulf -> Europe/Mediterranean keep Suez.
    """
    if exporter in RUSSIA_CASPIAN_ISO3:
        return False
    return (
        (exporter in AMERICAS_ISO3 and importer in ASIA_ISO3)
        or (exporter in ASIA_ISO3 and importer in AMERICAS_ISO3)
        or (exporter in WEST_AFRICA_ISO3 and importer in ASIA_ISO3)
        or (exporter in ASIA_ISO3 and importer in WEST_AFRICA_ISO3)
        or (exporter in GULF_ISO3 and importer in AMERICAS_ISO3)
    )


def trade_region(iso3: str) -> str:
    """Coarse origin/destination region used in the Suez/Bab decomposition."""
    if iso3 in GULF_ISO3:
        return "Gulf"
    if iso3 in RUSSIA_CASPIAN_ISO3:
        return "Russia/Caspian"
    if iso3 in EUROPE_MED_ISO3:
        return "Europe/Mediterranean"
    if iso3 in NORTH_AFRICA_ISO3:
        return "North Africa"
    if iso3 in WEST_AFRICA_ISO3:
        return "West/Central Africa"
    if iso3 in EAST_SOUTH_AFRICA_ISO3:
        return "East/Southern Africa"
    if iso3 in AMERICAS_ISO3:
        return "Americas"
    if iso3 in ASIA_ISO3:
        return "Asia-Pacific"
    return "Other"


ASIA_LNG_IMPORTERS = {
    "CHN",
    "JPN",
    "KOR",
    "S19",
    "IND",
    "THA",
    "VNM",
    "PHL",
    "MYS",
    "SGP",
    "PAK",
    "BGD",
    "LKA",
}

LNG_PAIR_PORTS: dict[tuple[str, str], list[tuple[str, float]]] = {
    # Sakhalin serves Asia; Yamal serves Europe and the Atlantic.
    ("RUS", "CHN"): [("Prigorodnoye", 1.0)],
    ("RUS", "JPN"): [("Prigorodnoye", 1.0)],
    ("RUS", "KOR"): [("Prigorodnoye", 1.0)],
    ("RUS", "S19"): [("Prigorodnoye", 1.0)],
    ("RUS", "IND"): [("Prigorodnoye", 1.0)],
    ("RUS", "THA"): [("Prigorodnoye", 1.0)],
    ("RUS", "VNM"): [("Prigorodnoye", 1.0)],
    ("RUS", "PHL"): [("Prigorodnoye", 1.0)],
    ("RUS", "MYS"): [("Prigorodnoye", 1.0)],
    ("RUS", "SGP"): [("Prigorodnoye", 1.0)],
    ("RUS", "PAK"): [("Prigorodnoye", 1.0)],
    ("RUS", "BGD"): [("Prigorodnoye", 1.0)],
    ("RUS", "LKA"): [("Prigorodnoye", 1.0)],
}

# Explicit exclusion rules with reasons. Anything outside the allow-list is
# also excluded with the generic reason below.
LNG_EXCLUSION_RULES: dict[tuple[str, str], str] = {
    ("IRN", "*"): "Iranian pipeline gas to Turkey, Iraq and neighbours; no LNG export terminal.",
    ("ISR", "*"): "Israeli pipeline gas to Egypt (Leviathan/EMG); no LNG export terminal.",
    ("MOZ", "ZAF"): "Ressano Garcia pipeline gas to South Africa.",
    ("EGY", "JOR"): "Arab Gas Pipeline to Jordan.",
}
GENERIC_LNG_EXCLUSION = (
    "Exporter not in the seaborne LNG allow-list (re-export, small misclassified "
    "flow or pipeline gas)."
)


def lng_exclusion_reason(exporter: str, importer: str) -> str | None:
    """Return a reason if a 271111 flow is not seaborne LNG, else None."""
    if (exporter, "*") in LNG_EXCLUSION_RULES:
        return LNG_EXCLUSION_RULES[(exporter, "*")]
    if (exporter, importer) in LNG_EXCLUSION_RULES:
        return LNG_EXCLUSION_RULES[(exporter, importer)]
    if exporter not in LNG_ALLOWED_EXPORTERS:
        return GENERIC_LNG_EXCLUSION
    return None


def loading_shares(
    product: str,
    exporter: str,
    importer: str,
    *,
    are_inside_share: float | None = None,
) -> list[tuple[str, float]] | None:
    """Return loading-port shares for a flow, or None if no rule exists."""
    if product == "crude":
        if exporter == "ARE" and are_inside_share is not None:
            if not 0.0 <= are_inside_share <= 1.0:
                raise ValueError("are_inside_share must lie in [0, 1]")
            return [
                ("Jebel Dhanna", float(are_inside_share)),
                ("Fujairah", 1.0 - float(are_inside_share)),
            ]
        if (exporter, importer) in CRUDE_PAIR_PORTS:
            return CRUDE_PAIR_PORTS[(exporter, importer)]
        if exporter in CRUDE_EXPORTER_PORTS:
            return CRUDE_EXPORTER_PORTS[exporter]
        if exporter in LANDLOCKED_EXPORTERS:
            return [("overland", 1.0)]
        if exporter in COUNTRY_REF_COORDS:
            return [(nearest_loading_port(exporter), 1.0)]
        return None
    if product == "lng":
        if (exporter, importer) in LNG_PAIR_PORTS:
            return LNG_PAIR_PORTS[(exporter, importer)]
        if exporter in LNG_EXPORTER_PORTS:
            return LNG_EXPORTER_PORTS[exporter]
        return None
    raise ValueError(f"unknown product {product!r}")


def routing_assumption_rows() -> list[dict[str, str]]:
    """Flatten the routing rules into table rows for CSV export."""
    rows: list[dict[str, str]] = []
    for exporter, shares in sorted(CRUDE_EXPORTER_PORTS.items()):
        basis = SAU_PORT_SHARE_BASIS if exporter == "SAU" else "assumption"
        for port, share in shares:
            rows.append(
                {
                    "product": "crude",
                    "exporter": exporter,
                    "importer": "*",
                    "loading_port": port,
                    "share": f"{share:g}",
                    "basis": basis,
                }
            )
    for (exporter, importer), shares in sorted(CRUDE_PAIR_PORTS.items()):
        for port, share in shares:
            rows.append(
                {
                    "product": "crude",
                    "exporter": exporter,
                    "importer": importer,
                    "loading_port": port,
                    "share": f"{share:g}",
                    "basis": "assumption",
                }
            )
    for exporter in sorted(LANDLOCKED_EXPORTERS):
        if exporter not in CRUDE_EXPORTER_PORTS and not any(
            key[0] == exporter for key in CRUDE_PAIR_PORTS
        ):
            rows.append(
                {
                    "product": "crude",
                    "exporter": exporter,
                    "importer": "*",
                    "loading_port": "overland",
                    "share": "1",
                    "basis": "assumption",
                }
            )
    for exporter, shares in sorted(LNG_EXPORTER_PORTS.items()):
        for port, share in shares:
            rows.append(
                {
                    "product": "lng",
                    "exporter": exporter,
                    "importer": "*",
                    "loading_port": port,
                    "share": f"{share:g}",
                    "basis": "assumption",
                }
            )
    for (exporter, importer), shares in sorted(LNG_PAIR_PORTS.items()):
        for port, share in shares:
            rows.append(
                {
                    "product": "lng",
                    "exporter": exporter,
                    "importer": importer,
                    "loading_port": port,
                    "share": f"{share:g}",
                    "basis": "assumption",
                }
            )
    return rows


def write_routing_assumptions_csv(path: Path) -> int:
    """Write ``routing_assumptions.csv`` and return the number of rows."""
    rows = routing_assumption_rows()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["exporter", "importer", "loading_port", "share", "basis", "product"],
        )
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)
