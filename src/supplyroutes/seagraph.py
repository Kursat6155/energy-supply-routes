"""Maritime grid graph built from Natural Earth 1:50m land polygons.

The package uses only the standard library for shapefile parsing. Nodes are
1-degree water-cell centres, edges connect neighbouring cells with great-circle
weights, and narrow chokepoints are represented by explicit link edges. Grid
edges crossing a chokepoint cut are removed so a route can only cross through
the named link. A southern-Africa crossing line detects Cape of Good Hope
routing without a link.
"""

from __future__ import annotations

import heapq
import json
import math
import struct
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable

import numpy as np

from .constants import DATA_DIR, RESULTS_DIR
from .ports import PORTS

EARTH_RADIUS_KM = 6371.0088
GRID_STEP = 1.0
NLAT = 180
NLON = 360
FINE_RES = 0.2  # degrees, used only to reject edges that cross coastal land

# Lines across straits. Grid edges intersecting a cut are removed and the
# named link below becomes the only crossing.
# Each entry: name -> ((lat1, lon1), (lat2, lon2))
CUTS: dict[str, tuple[tuple[float, float], tuple[float, float]]] = {
    "hormuz": ((27.4, 56.2), (24.7, 56.2)),
    "malacca": ((5.6, 100.3), (1.0, 101.6)),
    "sunda": ((-4.5, 105.0), (-22.0, 105.0)),
    "lombok": ((-7.0, 116.0), (-22.0, 116.0)),
    "bab_el_mandeb": ((14.0, 42.3), (11.8, 43.4)),
    "suez": ((31.0, 32.0), (29.0, 33.0)),
    "gibraltar": ((36.3, -6.0), (35.0, -5.2)),
    "bosporus": ((41.9, 28.4), (40.2, 29.6)),
    "dardanelles": ((40.7, 26.0), (39.6, 26.8)),
    "danish_straits": ((56.4, 9.6), (54.9, 12.2)),
    "panama": ((9.1, -82.0), (9.1, -76.5)),
}

# When both Malacca and Sunda are closed (the crude Malacca scenario), the
# shallow Bali Strait and southern Java bypass is also unavailable, so the
# route uses the Lombok link instead of leaking through coarse grid water.
BALI_BYPASS_LINE = ((-7.5, 112.5), (-8.5, 115.5))

# Named chokepoint links: name -> (endpoint A lat/lon grid cell, endpoint B,
# waypoints from A to B). Endpoints are snapped to the nearest water cell.
LINKS: dict[str, tuple[tuple[float, float], tuple[float, float], list[tuple[float, float]]]] = {
    "hormuz": ((26.5, 55.5), (25.5, 57.5), [(26.5, 55.5), (26.5, 56.5), (25.5, 57.5)]),
    "malacca": (
        (5.5, 99.5),
        (1.5, 104.5),
        [(5.5, 99.5), (4.5, 99.5), (2.5, 100.5), (1.5, 102.5), (1.5, 104.5)],
    ),
    "sunda": ((-7.5, 103.5), (-7.5, 106.5), [(-7.5, 103.5), (-7.0, 105.0), (-7.5, 106.5)]),
    "lombok": ((-9.5, 115.5), (-9.5, 118.5), [(-9.5, 115.5), (-8.7, 116.0), (-9.5, 118.5)]),
    "bab_el_mandeb": ((13.5, 42.5), (12.5, 43.5), [(13.5, 42.5), (12.6, 43.3), (12.5, 43.5)]),
    "suez": ((32.5, 32.5), (28.5, 34.5), [(32.5, 32.5), (31.3, 32.3), (29.9, 32.6), (28.5, 34.5)]),
    "gibraltar": ((35.5, -6.5), (36.5, -3.5), [(35.5, -6.5), (36.0, -5.4), (36.5, -3.5)]),
    "bosporus": ((40.5, 28.5), (41.5, 29.5), [(40.5, 28.5), (41.1, 29.1), (41.5, 29.5)]),
    "dardanelles": ((39.5, 25.5), (40.5, 27.5), [(39.5, 25.5), (40.2, 26.4), (40.5, 27.5)]),
    "danish_straits": (
        (57.5, 10.5),
        (55.5, 14.5),
        [(57.5, 10.5), (56.0, 10.8), (55.5, 12.5), (55.5, 14.5)],
    ),
    "panama": (
        (9.5, -78.5),
        (8.5, -79.5),
        [(9.5, -78.5), (9.35, -79.9), (8.98, -79.5), (8.5, -79.5)],
    ),
}

# Extra water connections that are not chokepoints: narrow internal seas that
# the 1-degree grid fragments. Each entry is (endpoint A, endpoint B, waypoints).
SEA_LINKS: list[tuple[tuple[float, float], tuple[float, float], list[tuple[float, float]]]] = [
    # Sea of Marmara connects the Dardanelles link to the Bosporus link.
    ((40.5, 27.5), (40.5, 28.5), [(40.5, 27.5), (40.5, 28.5)]),
    # Gulf of Finland connects Primorsk/Ust-Luga to the Baltic.
    ((59.5, 27.5), (59.5, 24.5), [(59.5, 27.5), (59.5, 24.5)]),
    # Vancouver exits through the Strait of Juan de Fuca.
    ((49.5, -124.5), (48.5, -125.5), [(49.5, -124.5), (48.5, -124.5), (48.5, -125.5)]),
    # Singapore Strait connects the Malacca side to the South China Sea.
    ((1.5, 102.5), (0.5, 103.5), [(1.5, 102.5), (1.0, 103.0), (0.5, 103.5)]),
]

# The southern-Africa crossing line for Cape of Good Hope detection.
CAPE_LINE = ((-34.0, 20.0), (-70.0, 20.0))

# Above this latitude only the Barents/Kara-west corridor is open, so there is
# no Northern Sea Route or Northwest Passage shortcut.
ARCTIC_LAT = 66.5
ARCTIC_LON_MIN = -20.0
ARCTIC_LON_MAX = 75.0


@dataclass(frozen=True)
class Route:
    """Result of a shortest maritime route query."""

    distance_km: float
    chokepoints: frozenset[str]
    reachable: bool = True

    @property
    def distance(self) -> float:
        """Alias for ``distance_km`` used by the public API."""
        return self.distance_km

    def to_json(self) -> dict:
        return {
            "distance_km": None if not self.reachable else round(self.distance_km, 3),
            "chokepoints": sorted(self.chokepoints),
            "reachable": self.reachable,
        }


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres, wrapping longitude across 180 degrees."""
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dphi = p2 - p1
    dlam = math.radians((lon2 - lon1 + 180.0) % 360.0 - 180.0)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlam / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def _orient(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def segments_intersect(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
    d: tuple[float, float],
    eps: float = 1e-12,
) -> bool:
    """Return True if closed segments ab and cd intersect (lat/lon plane)."""
    if (
        max(a[0], b[0]) < min(c[0], d[0]) - eps
        or max(c[0], d[0]) < min(a[0], b[0]) - eps
        or max(a[1], b[1]) < min(c[1], d[1]) - eps
        or max(c[1], d[1]) < min(a[1], b[1]) - eps
    ):
        return False
    o1 = _orient(a, b, c)
    o2 = _orient(a, b, d)
    o3 = _orient(c, d, a)
    o4 = _orient(c, d, b)
    if ((o1 > eps and o2 < -eps) or (o1 < -eps and o2 > eps)) and (
        (o3 > eps and o4 < -eps) or (o3 < -eps and o4 > eps)
    ):
        return True
    # Collinear / endpoint touches are treated as intersections too.
    return abs(o1) <= eps and _on_segment(a, b, c) or (
        abs(o2) <= eps and _on_segment(a, b, d)
    ) or (abs(o3) <= eps and _on_segment(c, d, a)) or (
        abs(o4) <= eps and _on_segment(c, d, b)
    )


def _on_segment(a: tuple[float, float], b: tuple[float, float], p: tuple[float, float]) -> bool:
    return (
        min(a[0], b[0]) - 1e-12 <= p[0] <= max(a[0], b[0]) + 1e-12
        and min(a[1], b[1]) - 1e-12 <= p[1] <= max(a[1], b[1]) + 1e-12
    )


def parse_land_polygons(shp_path: Path) -> list[list[list[tuple[float, float]]]]:
    """Parse polygon rings from an ESRI shapefile using the standard library."""
    raw = shp_path.read_bytes()
    if len(raw) < 100:
        raise ValueError("shapefile is too short")
    polygons: list[list[list[tuple[float, float]]]] = []
    offset = 100
    length = len(raw)
    while offset + 8 <= length:
        _recno, content_words = struct.unpack(">ii", raw[offset : offset + 8])
        offset += 8
        content = raw[offset : offset + content_words * 2]
        offset += content_words * 2
        if len(content) < 4:
            continue
        shape_type = struct.unpack("<i", content[:4])[0]
        if shape_type != 5:  # Polygon
            continue
        num_parts, num_points = struct.unpack("<ii", content[36:44])
        parts = struct.unpack(f"<{num_parts}i", content[44 : 44 + 4 * num_parts])
        coords_start = 44 + 4 * num_parts
        coords = struct.unpack(
            f"<{2 * num_points}d",
            content[coords_start : coords_start + 16 * num_points],
        )
        pts = [(coords[2 * k], coords[2 * k + 1]) for k in range(num_points)]
        rings: list[list[tuple[float, float]]] = []
        for part_idx in range(num_parts):
            start = parts[part_idx]
            end = parts[part_idx + 1] if part_idx + 1 < num_parts else num_points
            rings.append(pts[start:end])
        polygons.append(rings)
    return polygons


def load_shapefile_from_zip(zip_path: Path, member: str = "ne_50m_land.shp") -> Path | dict:
    """Read a shapefile member from a zip archive into memory (bytes)."""
    with zipfile.ZipFile(zip_path) as archive:
        return archive.read(member)


def parse_land_polygons_from_zip(zip_path: Path) -> list[list[list[tuple[float, float]]]]:
    """Parse land polygons directly from the zipped shapefile."""
    with zipfile.ZipFile(zip_path) as archive:
        raw = archive.read("ne_50m_land.shp")
    polygons: list[list[list[tuple[float, float]]]] = []
    offset = 100
    length = len(raw)
    while offset + 8 <= length:
        _recno, content_words = struct.unpack(">ii", raw[offset : offset + 8])
        offset += 8
        content = raw[offset : offset + content_words * 2]
        offset += content_words * 2
        if len(content) < 4:
            continue
        if struct.unpack("<i", content[:4])[0] != 5:
            continue
        num_parts, num_points = struct.unpack("<ii", content[36:44])
        parts = struct.unpack(f"<{num_parts}i", content[44 : 44 + 4 * num_parts])
        coords_start = 44 + 4 * num_parts
        coords = struct.unpack(
            f"<{2 * num_points}d",
            content[coords_start : coords_start + 16 * num_points],
        )
        pts = [(coords[2 * k], coords[2 * k + 1]) for k in range(num_points)]
        rings: list[list[tuple[float, float]]] = []
        for part_idx in range(num_parts):
            start = parts[part_idx]
            end = parts[part_idx + 1] if part_idx + 1 < num_parts else num_points
            rings.append(pts[start:end])
        polygons.append(rings)
    return polygons


def rasterize_land(polygons: list[list[list[tuple[float, float]]]]) -> list[list[bool]]:
    """Rasterize polygons onto 1-degree cell centres with even-odd scanline fill."""
    lats = [-89.5 + j for j in range(NLAT)]
    lons = [-179.5 + i for i in range(NLON)]
    land = [[False] * NLON for _ in range(NLAT)]
    for row_idx, lat in enumerate(lats):
        intersections: list[float] = []
        for rings in polygons:
            for ring in rings:
                n = len(ring)
                if n < 3:
                    continue
                for k in range(n):
                    x1, y1 = ring[k]
                    x2, y2 = ring[(k + 1) % n]
                    if (y1 <= lat < y2) or (y2 <= lat < y1):
                        intersections.append(x1 + (lat - y1) * (x2 - x1) / (y2 - y1))
        intersections.sort()
        j = 0
        row = land[row_idx]
        for col_idx, lon in enumerate(lons):
            while j < len(intersections) and intersections[j] < lon:
                j += 1
            row[col_idx] = (j % 2) == 1
    return land


def is_arctic_blocked(lat: float, lon: float) -> bool:
    """True inside the blocked Arctic sector (no NSR or NWP shortcut)."""
    if lat <= ARCTIC_LAT:
        return False
    lon_wrapped = (lon + 180.0) % 360.0 - 180.0
    return not (ARCTIC_LON_MIN <= lon_wrapped <= ARCTIC_LON_MAX)


@lru_cache(maxsize=4)
def load_fine_mask(zip_path: str | Path | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rasterize land at FINE_RES degrees for edge and port crossing checks.

    Returns ``(mask, lats, lons)`` where ``mask[i, j]`` is True on land and
    arrays contain cell-centre coordinates.
    """
    path = Path(zip_path) if zip_path is not None else DATA_DIR / "ne_50m_land.zip"
    polygons = parse_land_polygons_from_zip(path)
    rings: list[tuple[list[tuple[float, float]], float, float]] = []
    for polygon in polygons:
        for ring in polygon:
            ys = [p[1] for p in ring]
            rings.append((ring, min(ys), max(ys)))
    nlat = int(round(180.0 / FINE_RES))
    nlon = int(round(360.0 / FINE_RES))
    lats = -90.0 + (np.arange(nlat) + 0.5) * FINE_RES
    lons = -180.0 + (np.arange(nlon) + 0.5) * FINE_RES
    mask = np.zeros((nlat, nlon), dtype=bool)
    for i, lat in enumerate(lats):
        intersections: list[float] = []
        for ring, ymin, ymax in rings:
            if ymax <= lat or ymin > lat:
                continue
            n = len(ring)
            for k in range(n):
                x1, y1 = ring[k]
                x2, y2 = ring[(k + 1) % n]
                if (y1 <= lat < y2) or (y2 <= lat < y1):
                    intersections.append(x1 + (lat - y1) * (x2 - x1) / (y2 - y1))
        intersections.sort()
        row = mask[i]
        for left, right in zip(intersections[0::2], intersections[1::2]):
            lo = int(np.searchsorted(lons, left, side="right"))
            hi = int(np.searchsorted(lons, right, side="left"))
            if hi > lo:
                row[lo:hi] = True
    return mask, lats, lons


def _fine_is_land(mask: np.ndarray, lat: float, lon: float) -> bool:
    nlat, nlon = mask.shape
    i = int(math.floor((lat + 90.0) / FINE_RES))
    j = int(math.floor((((lon + 180.0) % 360.0) / FINE_RES)))
    if i < 0:
        i = 0
    elif i >= nlat:
        i = nlat - 1
    return bool(mask[i, j % nlon])


def _sample_edge(
    a: tuple[float, float], b: tuple[float, float], fractions: Iterable[float]
) -> list[tuple[float, float]]:
    dlat = b[0] - a[0]
    dlon = (b[1] - a[1] + 180.0) % 360.0 - 180.0
    points = []
    for f in fractions:
        lat = a[0] + f * dlat
        lon = (a[1] + f * dlon + 180.0) % 360.0 - 180.0
        points.append((lat, lon))
    return points


def _cell_lat(i: int) -> float:
    return -89.5 + i


def _cell_lon(j: int) -> float:
    return -179.5 + j


@lru_cache(maxsize=4)
def load_land_mask(zip_path: str | Path | None = None) -> tuple[list[list[bool]], list[list[bool]]]:
    """Return (land, water_allowed) masks at 1-degree grid centres."""
    path = Path(zip_path) if zip_path is not None else DATA_DIR / "ne_50m_land.zip"
    polygons = parse_land_polygons_from_zip(path)
    land = rasterize_land(polygons)
    allowed = [[False] * NLON for _ in range(NLAT)]
    for i in range(NLAT):
        lat = _cell_lat(i)
        for j in range(NLON):
            lon = _cell_lon(j)
            allowed[i][j] = (not land[i][j]) and (not is_arctic_blocked(lat, lon))
    return land, allowed


class SeaGraph:
    """Grid graph with named chokepoint links and port connections."""

    def __init__(
        self,
        zip_path: str | Path | None = None,
        *,
        cuts: dict[str, tuple[tuple[float, float], tuple[float, float]]] | None = None,
        links: dict[
            str, tuple[tuple[float, float], tuple[float, float], list[tuple[float, float]]]
        ]
        | None = None,
        include_ports: bool = True,
    ) -> None:
        self.land, self.allowed = load_land_mask(zip_path)
        self.fine_mask, _fine_lats, _fine_lons = load_fine_mask(zip_path)
        self.cuts = CUTS if cuts is None else cuts
        self.links = LINKS if links is None else links
        self.node_id: list[list[int]] = [[-1] * NLON for _ in range(NLAT)]
        self.lat: list[float] = []
        self.lon: list[float] = []
        self._grid_coords: list[tuple[int, int]] = []
        for i in range(NLAT):
            for j in range(NLON):
                if self.allowed[i][j]:
                    node = len(self.lat)
                    self.node_id[i][j] = node
                    self.lat.append(_cell_lat(i))
                    self.lon.append(_cell_lon(j))
                    self._grid_coords.append((i, j))
        self.adj: list[list[tuple[int, float, str | None]]] = [[] for _ in range(len(self.lat))]
        self._build_grid_edges()
        self._apply_cuts()
        self.bali_bypass_edges: set[tuple[int, int]] = set()
        for u, v, _w in self._edges:
            a = (self.lat[u], self.lon[u])
            b = (self.lat[v], self.lon[v])
            if segments_intersect(
                a, b, BALI_BYPASS_LINE[0], BALI_BYPASS_LINE[1]
            ):
                self.bali_bypass_edges.add((u, v))
                self.bali_bypass_edges.add((v, u))
        self._add_links()
        self._main_water = self._largest_water_component()
        self.cape_edges: set[tuple[int, int]] = set()
        self.port_node: dict[str, int] = {}
        if include_ports:
            self._add_ports()
        self._identify_cape_edges()
        self._route_cache: dict[tuple[str, str, tuple[str, ...]], Route] = {}
        self._base_clear_cache: dict[tuple[float, float, float, float], bool] = {}
        self._port_list = list(PORTS.values())

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------
    def _build_grid_edges(self) -> None:
        # Store undirected unique edges first, then append to adjacency.
        edges: list[tuple[int, int, float]] = []
        for i in range(NLAT):
            for j in range(NLON):
                u = self.node_id[i][j]
                if u < 0:
                    continue
                for di, dj in ((0, 1), (1, 0), (1, 1), (1, -1)):
                    ni = i + di
                    if ni < 0 or ni >= NLAT:
                        continue
                    nj = (j + dj) % NLON
                    v = self.node_id[ni][nj]
                    if v < 0:
                        continue
                    # Sample the straight cell-centre segment against the fine
                    # land mask; this blocks leaks across narrow peninsulas.
                    a = (_cell_lat(i), _cell_lon(j))
                    b = (_cell_lat(ni), _cell_lon(nj))
                    if self._segment_blocked(a, b):
                        continue
                    w = haversine_km(a[0], a[1], b[0], b[1])
                    edges.append((u, v, w))
        self._edges = edges
        for u, v, w in edges:
            self.adj[u].append((v, w, None))
            self.adj[v].append((u, w, None))

    def _segment_blocked(
        self,
        a: tuple[float, float],
        b: tuple[float, float],
        *,
        fractions: tuple[float, ...] = (0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875),
    ) -> bool:
        for lat, lon in _sample_edge(a, b, fractions):
            if is_arctic_blocked(lat, lon) or _fine_is_land(self.fine_mask, lat, lon):
                return True
        return False

    def _edge_crosses_any_cut(
        self, a: tuple[float, float], b: tuple[float, float], cuts: dict | None = None
    ) -> bool:
        cuts = self.cuts if cuts is None else cuts
        for seg in cuts.values():
            if segments_intersect(a, b, seg[0], seg[1]):
                return True
        return False

    def _apply_cuts(self) -> None:
        kept: list[tuple[int, int, float]] = []
        filtered_adj: list[list[tuple[int, float, str | None]]] = [
            [] for _ in range(len(self.lat))
        ]
        for u, v, w in self._edges:
            a = (self.lat[u], self.lon[u])
            b = (self.lat[v], self.lon[v])
            if self._edge_crosses_any_cut(a, b):
                continue
            kept.append((u, v, w))
            filtered_adj[u].append((v, w, None))
            filtered_adj[v].append((u, w, None))
        self._edges = kept
        self.adj = filtered_adj

    def _nearest_water_node(self, lat: float, lon: float, max_deg: float = 4.0) -> int:
        best: int | None = None
        best_d = (max_deg + 1.0) ** 2
        for i in range(NLAT):
            dlat = _cell_lat(i) - lat
            if abs(dlat) > max_deg:
                continue
            for j in range(NLON):
                if self.node_id[i][j] < 0:
                    continue
                dlon = (_cell_lon(j) - lon + 180.0) % 360.0 - 180.0
                if abs(dlon) > max_deg:
                    continue
                d = dlat * dlat + dlon * dlon
                if d < best_d:
                    best_d = d
                    best = self.node_id[i][j]
        if best is None:
            raise ValueError(f"no water node near ({lat}, {lon})")
        return best

    def _add_links(self) -> None:
        self.link_data: dict[tuple[int, int], tuple[str, list[tuple[float, float]]]] = {}
        self.link_labels: dict[tuple[int, int], str] = {}
        for name, (end_a, end_b, waypoints) in self.links.items():
            u = self._nearest_water_node(*end_a)
            v = self._nearest_water_node(*end_b)
            if u == v:
                raise ValueError(f"link {name} endpoints snapped to same node")
            pts = list(waypoints)
            # Snap the ends onto the actual grid-cell coordinates used by the graph.
            pts[0] = (self.lat[u], self.lon[u])
            pts[-1] = (self.lat[v], self.lon[v])
            dist = sum(
                haversine_km(pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1])
                for k in range(len(pts) - 1)
            )
            self.adj[u].append((v, dist, name))
            self.adj[v].append((u, dist, name))
            self.link_data[(u, v)] = (name, pts)
            self.link_data[(v, u)] = (name, list(reversed(pts)))
            self.link_labels[(u, v)] = name
            self.link_labels[(v, u)] = name
        for end_a, end_b, waypoints in SEA_LINKS:
            u = self._nearest_water_node(*end_a)
            v = self._nearest_water_node(*end_b)
            if u == v:
                continue
            pts = list(waypoints)
            pts[0] = (self.lat[u], self.lon[u])
            pts[-1] = (self.lat[v], self.lon[v])
            dist = sum(
                haversine_km(pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1])
                for k in range(len(pts) - 1)
            )
            self.adj[u].append((v, dist, None))
            self.adj[v].append((u, dist, None))
            self.link_data[(u, v)] = ("", pts)
            self.link_data[(v, u)] = ("", list(reversed(pts)))

    def _largest_water_component(self) -> set[int]:
        """Return the largest connected component of grid nodes (with links)."""
        n_grid = len(self._grid_coords)
        seen = [False] * n_grid
        best: set[int] = set()
        for start in range(n_grid):
            if seen[start]:
                continue
            stack = [start]
            seen[start] = True
            comp: set[int] = set()
            while stack:
                u = stack.pop()
                comp.add(u)
                for v, _w, _label in self.adj[u]:
                    if v < n_grid and not seen[v]:
                        seen[v] = True
                        stack.append(v)
            if len(comp) > len(best):
                best = comp
        return best

    def _add_ports(self) -> None:
        for port in PORTS.values():
            node = len(self.lat)
            self.lat.append(port.lat)
            self.lon.append(port.lon)
            self.adj.append([])
            self.node_id  # keep grid mapping untouched
            self.port_node[port.name] = node
            # Connect to up to three nearest allowed water cells within 3 degrees,
            # skipping any candidate whose connecting segment crosses a cut.
            candidates: list[tuple[float, int]] = []
            max_deg = 3.0
            for i in range(NLAT):
                dlat = _cell_lat(i) - port.lat
                if abs(dlat) > max_deg:
                    continue
                for j in range(NLON):
                    wnode = self.node_id[i][j]
                    if wnode < 0:
                        continue
                    dlon = (_cell_lon(j) - port.lon + 180.0) % 360.0 - 180.0
                    if abs(dlon) > max_deg:
                        continue
                    d2 = dlat * dlat + dlon * dlon
                    if d2 > max_deg * max_deg:
                        continue
                    a = (port.lat, port.lon)
                    b = (_cell_lat(i), _cell_lon(j))
                    if self._edge_crosses_any_cut(a, b):
                        continue
                    if wnode not in self._main_water:
                        continue
                    candidates.append((d2, wnode))
            if not candidates:
                wnode = self._nearest_water_node(port.lat, port.lon, max_deg=6.0)
                candidates.append(
                    (
                        (_cell_lat(0) - port.lat) ** 2,
                        wnode,
                    )
                )
            if not candidates:
                # Fall back to the nearest main-component water cell.
                best_node = min(
                    self._main_water,
                    key=lambda wn: (
                        (_cell_lat(0) - port.lat) ** 2 + (port.lon - self.lon[wn]) ** 2
                    ),
                )
                candidates.append((0.0, best_node))
            candidates.sort()
            # One harbour access leg: ports are terminal nodes and cannot be
            # used as transit shortcuts across a coast or peninsula.
            for _d2, wnode in candidates[:1]:
                dist = haversine_km(port.lat, port.lon, self.lat[wnode], self.lon[wnode])
                self.adj[node].append((wnode, dist, None))
                self.adj[wnode].append((node, dist, None))
        # Now that port nodes are added, attach grid coordinates arrays are extended.

    def _identify_cape_edges(self) -> None:
        line = CAPE_LINE
        for u in range(len(self._grid_coords)):
            a = (self.lat[u], self.lon[u])
            for v, _w, label in self.adj[u]:
                if v >= len(self._grid_coords) or label is not None:
                    continue
                if u < v:
                    b = (self.lat[v], self.lon[v])
                    if segments_intersect(a, b, line[0], line[1]):
                        self.cape_edges.add((u, v))
                        self.cape_edges.add((v, u))

    # ------------------------------------------------------------------
    # Routing
    # ------------------------------------------------------------------
    def _dijkstra_tree(
        self, source: int, closed: tuple[str, ...] = ()
    ) -> tuple[list[float], list[int], list[str | None]]:
        closed_set = set(closed)
        n = len(self.adj)
        dist = [math.inf] * n
        prev = [-1] * n
        prev_label: list[str | None] = [None] * n
        dist[source] = 0.0
        heap: list[tuple[float, int]] = [(0.0, source)]
        blocked_link = closed_set - {"cape_good_hope"}
        skip_cape = "cape_good_hope" in closed_set
        skip_bali = "malacca" in closed_set and "sunda" in closed_set
        while heap:
            d, u = heapq.heappop(heap)
            if d != dist[u]:
                continue
            for v, w, label in self.adj[u]:
                if label is not None and label in blocked_link:
                    continue
                if skip_cape and label is None and (u, v) in self.cape_edges:
                    continue
                if skip_bali and label is None and (u, v) in self.bali_bypass_edges:
                    continue
                nd = d + w
                if nd < dist[v]:
                    dist[v] = nd
                    prev[v] = u
                    prev_label[v] = label
                    heapq.heappush(heap, (nd, v))
        return dist, prev, prev_label

    def _chord_base_clear(
        self, a: tuple[float, float], b: tuple[float, float]
    ) -> bool:
        """Cached base line-of-sight check for land, cuts and Arctic blocking."""
        key = (a[0], a[1], b[0], b[1])
        cached = self._base_clear_cache.get(key)
        if cached is not None:
            return cached
        lat1, lon1 = a
        lat2, lon2 = b
        dlat = lat2 - lat1
        dlon = (lon2 - lon1 + 180.0) % 360.0 - 180.0
        span = max(abs(dlat), abs(dlon))
        n = max(2, int(math.ceil(span / 0.05)) + 1)
        t = np.linspace(0.0, 1.0, n)
        lats = lat1 + t * dlat
        lons = (lon1 + t * dlon + 180.0) % 360.0 - 180.0
        arctic_blocked = (lats > ARCTIC_LAT) & ~(
            (lons >= ARCTIC_LON_MIN) & (lons <= ARCTIC_LON_MAX)
        )
        result = not bool(arctic_blocked.any())
        if result:
            nlat, nlon = self.fine_mask.shape
            rows = np.floor((lats + 90.0) / FINE_RES).astype(int)
            rows = np.clip(rows, 0, nlat - 1)
            cols = np.floor(((lons + 180.0) % 360.0) / FINE_RES).astype(int) % nlon
            result = not bool(self.fine_mask[rows, cols].any())
        if result:
            for seg in self.cuts.values():
                if segments_intersect(a, b, seg[0], seg[1]):
                    result = False
                    break
        self._base_clear_cache[key] = result
        return result

    def _chord_clear(
        self,
        a: tuple[float, float],
        b: tuple[float, float],
        closed: tuple[str, ...] = (),
    ) -> bool:
        """Line-of-sight check: no land, no cut, no blocked Arctic, no closed Cape.

        The segment is sampled densely (0.05 degrees) against the 0.2-degree
        fine land mask, so narrow isthmuses and peninsulas cannot be jumped.
        """
        if not self._chord_base_clear(a, b):
            return False
        if "cape_good_hope" in closed and segments_intersect(
            a, b, CAPE_LINE[0], CAPE_LINE[1]
        ):
            return False
        if (
            "malacca" in closed
            and "sunda" in closed
            and segments_intersect(a, b, BALI_BYPASS_LINE[0], BALI_BYPASS_LINE[1])
        ):
            return False
        return True

    def _land_chord_clear(
        self, a: tuple[float, float], b: tuple[float, float]
    ) -> bool:
        """True if a straight segment between two water cells hits no land."""
        lat1, lon1 = a
        lat2, lon2 = b
        dlat = lat2 - lat1
        dlon = (lon2 - lon1 + 180.0) % 360.0 - 180.0
        span = max(abs(dlat), abs(dlon))
        n = max(2, int(math.ceil(span / 0.05)) + 1)
        t = np.linspace(0.0, 1.0, n)
        lats = lat1 + t * dlat
        lons = (lon1 + t * dlon + 180.0) % 360.0 - 180.0
        nlat, nlon = self.fine_mask.shape
        rows = np.clip(
            np.floor((lats + 90.0) / FINE_RES).astype(int), 0, nlat - 1
        )
        cols = np.floor(((lons + 180.0) % 360.0) / FINE_RES).astype(int) % nlon
        return not bool(self.fine_mask[rows, cols].any())

    def _smooth_grid_run(
        self, run: list[int], closed: tuple[str, ...]
    ) -> list[int]:
        """Greedy line-of-sight simplification of a run of grid nodes."""
        if len(run) <= 2:
            return run
        smoothed = [run[0]]
        i = 0
        last = len(run) - 1
        while i < last:
            j = last
            while j > i + 1:
                a = (self.lat[run[i]], self.lon[run[i]])
                b = (self.lat[run[j]], self.lon[run[j]])
                if self._chord_clear(a, b, closed):
                    break
                j -= 1
            smoothed.append(run[j])
            i = j
        return smoothed

    def _reconstruct(
        self,
        target: int,
        prev: list[int],
        prev_label: list[str | None],
        closed: tuple[str, ...] = (),
    ) -> tuple[list[tuple[float, float]], set[str]]:
        """Reconstruct the route and straighten grid runs by line of sight.

        Named chokepoint links, port-access edges and their waypoints remain
        fixed anchors. Only runs of ordinary grid nodes are simplified, with
        every long chord checked against land, cuts and the Arctic block.
        """
        nodes = []
        u = target
        while u != -1:
            nodes.append(u)
            u = prev[u]
        nodes.reverse()
        labels: set[str] = set()
        n_grid = len(self._grid_coords)
        coords: list[tuple[float, float]] = []

        def append_point(lat: float, lon: float) -> None:
            if not coords or coords[-1] != (lat, lon):
                coords.append((lat, lon))

        i = 0
        n_nodes = len(nodes)
        while i < n_nodes - 1:
            a = nodes[i]
            b = nodes[i + 1]
            if (a, b) in self.link_data:
                name, pts = self.link_data[(a, b)]
                if name:
                    labels.add(name)
                for lat, lon in pts:
                    append_point(lat, lon)
                i += 1
                continue
            if a < n_grid and b < n_grid:
                j = i + 1
                while (
                    j < n_nodes - 1
                    and nodes[j] < n_grid
                    and nodes[j + 1] < n_grid
                    and (nodes[j], nodes[j + 1]) not in self.link_data
                ):
                    j += 1
                run = nodes[i : j + 1]
                simplified = self._smooth_grid_run(run, closed)
                for node in simplified:
                    append_point(self.lat[node], self.lon[node])
                i = j
                continue
            append_point(self.lat[b], self.lon[b])
            i += 1
        # Cape crossing detection on the final geometry.
        if coords:
            for p, q in zip(coords[:-1], coords[1:]):
                if segments_intersect(p, q, CAPE_LINE[0], CAPE_LINE[1]):
                    labels.add("cape_good_hope")
                    break
        return coords, labels

    @staticmethod
    def _polyline_distance(coords: list[tuple[float, float]]) -> float:
        return sum(
            haversine_km(a[0], a[1], b[0], b[1])
            for a, b in zip(coords[:-1], coords[1:])
        )

    def route_port_ids(
        self, source: int, target: int, closed: Iterable[str] = ()
    ) -> tuple[Route, list[tuple[float, float]]]:
        """Shortest route between two graph nodes.

        The search is always run from the lower node id to the higher node id
        and reversed when needed, so distance, chokepoint set and geometry are
        exactly symmetric between origin and destination. This also removes
        the dependence of equal-length grid tie-breaking on query direction.
        """
        closed_tuple = tuple(sorted(set(closed)))
        if source == target:
            return Route(0.0, frozenset(), True), []
        if source > target:
            route, coords = self.route_port_ids(target, source, closed_tuple)
            return route, list(reversed(coords))
        dist, prev, prev_label = self._dijkstra_tree(source, closed_tuple)
        if not math.isfinite(dist[target]):
            return Route(math.inf, frozenset(), False), []
        coords, labels = self._reconstruct(target, prev, prev_label, closed_tuple)
        return Route(self._polyline_distance(coords), frozenset(labels), True), coords

    def route(self, origin: str, destination: str, closed: Iterable[str] = ()) -> Route:
        """Shortest route between two named ports, avoiding closed chokepoints."""
        closed_tuple = tuple(sorted(set(closed)))
        key = (origin, destination, closed_tuple)
        if key in self._route_cache:
            return self._route_cache[key]
        if origin not in self.port_node or destination not in self.port_node:
            raise KeyError(f"unknown port: {origin!r} or {destination!r}")
        result, _coords = self.route_port_ids(
            self.port_node[origin], self.port_node[destination], closed_tuple
        )
        self._route_cache[key] = result
        return result

    def route_with_geometry(
        self, origin: str, destination: str, closed: Iterable[str] = ()
    ) -> tuple[Route, list[tuple[float, float]]]:
        """Return a route and its polyline coordinates."""
        if origin not in self.port_node or destination not in self.port_node:
            raise KeyError(f"unknown port: {origin!r} or {destination!r}")
        return self.route_port_ids(
            self.port_node[origin], self.port_node[destination], tuple(sorted(set(closed)))
        )

    def routes_from_port(
        self, origin: str, destinations: Iterable[str], closed: Iterable[str] = ()
    ) -> dict[str, Route]:
        """Run one Dijkstra tree from a port and return routes to destinations."""
        closed_tuple = tuple(sorted(set(closed)))
        src = self.port_node[origin]
        dist, prev, prev_label = self._dijkstra_tree(src, closed_tuple)
        out: dict[str, Route] = {}
        for destination in destinations:
            dst = self.port_node[destination]
            if not math.isfinite(dist[dst]):
                out[destination] = Route(math.inf, frozenset(), False)
            else:
                coords, labels = self._reconstruct(dst, prev, prev_label, closed_tuple)
                out[destination] = Route(
                    self._polyline_distance(coords), frozenset(labels), True
                )
        return out


def dijkstra(
    adjacency: list[list[tuple]],
    source: int,
    target: int | None = None,
) -> tuple[list[float], list[int]]:
    """Standalone Dijkstra used in teaching and cross-checks.

    ``adjacency[u]`` is a list of tuples whose first two items are
    ``(neighbour, weight)``; extra tuple items are ignored.
    """
    n = len(adjacency)
    dist = [math.inf] * n
    prev = [-1] * n
    dist[source] = 0.0
    heap: list[tuple[float, int]] = [(0.0, source)]
    while heap:
        d, u = heapq.heappop(heap)
        if d != dist[u]:
            continue
        if target is not None and u == target:
            break
        for edge in adjacency[u]:
            v = edge[0]
            w = edge[1]
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                prev[v] = u
                heapq.heappush(heap, (nd, v))
    return dist, prev


def path_nodes(prev: list[int], target: int) -> list[int]:
    """Reconstruct node ids from a predecessor array."""
    nodes = []
    u = target
    while u != -1:
        nodes.append(u)
        u = prev[u]
    nodes.reverse()
    return nodes


@lru_cache(maxsize=1)
def get_graph() -> SeaGraph:
    """Cached default SeaGraph instance."""
    return SeaGraph()


def cache_key(origin: str, destination: str, closed: Iterable[str] = ()) -> str:
    closed_tuple = tuple(sorted(set(closed)))
    clos = ",".join(closed_tuple) if closed_tuple else "-"
    return f"{origin}|{destination}|{clos}"


def load_route_cache(path: Path | None = None) -> dict[str, dict]:
    """Load the JSON route cache if it exists."""
    path = path if path is not None else RESULTS_DIR / "route_cache.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_route_cache(cache: dict[str, dict], path: Path | None = None) -> None:
    """Write the JSON route cache sorted by key."""
    path = path if path is not None else RESULTS_DIR / "route_cache.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(cache, separators=(",", ":"), sort_keys=True), encoding="utf-8"
    )


def route_from_cache(
    graph: SeaGraph,
    origin: str,
    destination: str,
    closed: Iterable[str] = (),
    cache: dict[str, dict] | None = None,
    cache_path: Path | None = None,
) -> Route:
    """Return a route, consulting and updating a JSON cache."""
    key = cache_key(origin, destination, closed)
    if cache is None:
        cache = load_route_cache(cache_path)
    if key in cache:
        item = cache[key]
        if not item.get("reachable", True):
            return Route(math.inf, frozenset(), False)
        return Route(float(item["distance_km"]), frozenset(item["chokepoints"]), True)
    route = graph.route(origin, destination, closed)
    cache[key] = route.to_json()
    return route


def fill_route_cache(
    graph: SeaGraph,
    loading_ports: Iterable[str],
    discharge_ports: Iterable[str],
    closed_sets: Iterable[Iterable[str]] = ((),),
    cache_path: Path | None = None,
) -> dict[str, dict]:
    """Populate the JSON cache for all requested port pairs and closures.

    Routes are computed from the canonical (lower node id) endpoint and
    stored for both directions, so the cache is exactly symmetric and matches
    ``SeaGraph.route``. One Dijkstra tree is reused per canonical source node
    and closure set.
    """
    path = cache_path if cache_path is not None else RESULTS_DIR / "route_cache.json"
    cache = load_route_cache(path)
    origins = list(dict.fromkeys(loading_ports))
    destinations = list(dict.fromkeys(discharge_ports))
    node_to_port = {node: name for name, node in graph.port_node.items()}
    for closed in closed_sets:
        closed_tuple = tuple(sorted(set(closed)))
        needed: dict[int, set[int]] = {}
        for origin in origins:
            if origin not in graph.port_node:
                continue
            for destination in destinations:
                if destination not in graph.port_node:
                    continue
                key = cache_key(origin, destination, closed_tuple)
                reverse_key = cache_key(destination, origin, closed_tuple)
                if origin == destination:
                    if key not in cache:
                        cache[key] = Route(0.0, frozenset(), True).to_json()
                    continue
                if key in cache and reverse_key in cache:
                    continue
                n_origin = graph.port_node[origin]
                n_dest = graph.port_node[destination]
                if n_origin < n_dest:
                    source, target = n_origin, n_dest
                else:
                    source, target = n_dest, n_origin
                needed.setdefault(source, set()).add(target)
        for source, targets in needed.items():
            dist, prev, prev_label = graph._dijkstra_tree(source, closed_tuple)
            source_name = node_to_port[source]
            for target in targets:
                target_name = node_to_port[target]
                if not math.isfinite(dist[target]):
                    route = Route(math.inf, frozenset(), False)
                else:
                    coords, labels = graph._reconstruct(
                        target, prev, prev_label, closed_tuple
                    )
                    route = Route(
                        graph._polyline_distance(coords), frozenset(labels), True
                    )
                item = route.to_json()
                cache[cache_key(source_name, target_name, closed_tuple)] = item
                cache[cache_key(target_name, source_name, closed_tuple)] = item
    save_route_cache(cache, path)
    return cache
