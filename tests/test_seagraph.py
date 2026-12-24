import json
import math

import numpy as np
import pytest
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra as scipy_dijkstra

from supplyroutes.constants import (
    bcfd_to_lng_mt,
    crude_mt_to_mbd,
    days_in_year,
    lng_mt_to_bcfd,
    mbd_to_crude_mt,
    mt_to_native,
    native_to_mt,
)
from supplyroutes.ports import PORTS
from supplyroutes.seagraph import (
    get_graph,
    haversine_km,
    is_arctic_blocked,
    load_route_cache,
    dijkstra,
    path_nodes,
)


@pytest.fixture(scope="module")
def graph():
    return get_graph()


def test_unit_conversions_hand_values():
    assert days_in_year(2024) == 366
    assert days_in_year(2023) == 365
    # 100 Mt crude in 366 days: 100e6 * 7.33 / 366 / 1e6
    assert math.isclose(crude_mt_to_mbd(100.0, 2024), 100.0 * 7.33 / 366.0)
    assert math.isclose(mbd_to_crude_mt(1.0, 2024), 366.0 / 7.33)
    assert math.isclose(crude_mt_to_mbd(100.0, 2024), 2.0027322404371584)
    assert math.isclose(lng_mt_to_bcfd(1.0, 2024), 48.0 / 366.0)
    assert math.isclose(lng_mt_to_bcfd(50.0, 2024), 50.0 * 48.0 / 366.0)
    assert math.isclose(bcfd_to_lng_mt(1.0, 2024), 366.0 / 48.0)
    assert math.isclose(mt_to_native("crude", 10.0, 2024), crude_mt_to_mbd(10.0, 2024))
    assert math.isclose(native_to_mt("lng", 5.0, 2024), bcfd_to_lng_mt(5.0, 2024))


def test_shapefile_and_masks(graph):
    # Paris is land, North Atlantic is water at the 1-degree cell centres.
    assert graph.land[138][182] is True   # lat 48.5, lon 2.5
    assert graph.allowed[120][139] is True  # lat 30.5, lon -40.5 ocean
    assert len(graph._grid_coords) > 30000
    # Arctic block: Barents/Kara-west corridor open, NSR/NWP blocked.
    assert is_arctic_blocked(70.0, 40.0) is False
    assert is_arctic_blocked(70.0, 100.0) is True
    assert is_arctic_blocked(70.0, -100.0) is True
    assert is_arctic_blocked(60.0, 100.0) is False


def test_haversine_and_antimeridian_edge():
    # 1 degree of longitude at the equator, crossing the antimeridian.
    d = haversine_km(0.0, 179.5, 0.0, -179.5)
    assert math.isclose(d, haversine_km(0.0, 0.0, 0.0, 1.0), rel_tol=1e-9)
    assert 110.0 < d < 112.0


def test_dijkstra_hand_network_and_scipy():
    adj = [
        [(1, 4), (2, 2), (4, 12)],
        [(0, 4), (2, 1), (3, 5)],
        [(0, 2), (1, 1), (3, 8), (4, 10)],
        [(1, 5), (2, 8), (4, 2)],
        [(0, 12), (2, 10), (3, 2)],
    ]
    dist, prev = dijkstra(adj, 0, 4)
    assert math.isclose(dist[4], 10.0)
    assert path_nodes(prev, 4) == [0, 2, 1, 3, 4]
    # C -> E is 8 via C-B-D-E (not direct 10).
    dist_c, prev_c = dijkstra(adj, 2, 4)
    assert math.isclose(dist_c[4], 8.0)
    assert path_nodes(prev_c, 4) == [2, 1, 3, 4]

    # Compare all-source distances on a random undirected graph against scipy.
    rng = np.random.default_rng(12)
    n = 12
    arrays = []
    for i in range(n):
        for j in range(i + 1, n):
            if rng.random() < 0.35:
                w = float(rng.integers(1, 10))
                arrays.append((i, j, w))
    mat = np.full((n, n), np.inf)
    np.fill_diagonal(mat, 0.0)
    adj2 = [[] for _ in range(n)]
    for i, j, w in arrays:
        mat[i, j] = mat[j, i] = w
        adj2[i].append((j, w))
        adj2[j].append((i, w))
    ref = scipy_dijkstra(csr_matrix(mat), directed=False)
    for source in range(n):
        dist_own, _ = dijkstra(adj2, source)
        assert np.allclose(dist_own, ref[source], rtol=1e-12, atol=1e-12)


def test_port_route_chokepoints_and_symmetry(graph):
    cases = [
        ("Ras Tanura", "Ningbo", {"hormuz", "malacca"}),
        ("Fujairah", "Ningbo", {"malacca"}),
        ("Sohar", "Ningbo", {"malacca"}),
        ("Yanbu", "Rotterdam", {"suez", "gibraltar"}),
        ("Yanbu", "Ningbo", {"bab_el_mandeb", "malacca"}),
        ("Novorossiysk", "Trieste", {"bosporus", "dardanelles"}),
        ("Primorsk", "Rotterdam", {"danish_straits"}),
        ("Gdansk", "Rotterdam", {"danish_straits"}),
        ("Santos", "Ningbo", {"cape_good_hope"}),
        ("Durban", "Rotterdam", {"cape_good_hope"}),
        ("Houston", "Ningbo", {"panama"}),
    ]
    for origin, destination, expected in cases:
        route = graph.route(origin, destination)
        assert route.reachable
        assert expected.issubset(route.chokepoints)
    # Symmetry of distance and chokepoint set.
    for origin, destination, _ in cases[:5]:
        a = graph.route(origin, destination)
        b = graph.route(destination, origin)
        assert math.isclose(a.distance_km, b.distance_km, rel_tol=1e-9)
        assert a.chokepoints == b.chokepoints
    # Sanity check a known distance from validation (within 10 km).
    assert 10960 < graph.route("Ras Tanura", "Ningbo").distance_km < 10980


def test_closed_chokepoint_is_never_used(graph):
    # Closures that isolate a sea produce unreachable routes.
    assert not graph.route("Ras Tanura", "Ningbo", closed=("hormuz",)).reachable
    for chokepoint, origin, destination in [
        ("dardanelles", "Novorossiysk", "Trieste"),
        ("bosporus", "Novorossiysk", "Trieste"),
        ("danish_straits", "Primorsk", "Rotterdam"),
    ]:
        route = graph.route(origin, destination, closed=(chokepoint,))
        assert (not route.reachable) or (chokepoint not in route.chokepoints)

    # Closures with an alternative route must avoid the closed chokepoint.
    closures = [
        ("malacca", "Ras Tanura", "Ningbo"),
        ("bab_el_mandeb", "Ras Tanura", "Rotterdam"),
        ("suez", "Ras Tanura", "Rotterdam"),
        ("gibraltar", "Ras Tanura", "Rotterdam"),
        ("panama", "Houston", "Ningbo"),
        ("cape_good_hope", "Santos", "Ningbo"),
        ("sunda", "Ras Tanura", "Ningbo"),
        ("lombok", "Ras Tanura", "Ningbo"),
    ]
    for chokepoint, origin, destination in closures:
        route = graph.route(origin, destination, closed=(chokepoint,))
        assert chokepoint not in route.chokepoints
        if route.reachable:
            assert route.distance_km > 0

    route = graph.route("Ras Tanura", "Rotterdam", closed=("bab_el_mandeb", "suez"))
    assert route.reachable
    assert "cape_good_hope" in route.chokepoints
    assert "bab_el_mandeb" not in route.chokepoints
    assert "suez" not in route.chokepoints


def test_narrow_land_bridges_are_not_jumped(graph):
    # Straight lines across narrow land bridges must be blocked by the fine
    # (0.2-degree) land mask, so smoothing chords cannot jump them.
    bridges = [
        ((9.5, -80.5), (7.5, -80.5)),   # Panama isthmus
        ((31.5, 32.5), (29.5, 32.5)),   # Suez isthmus
        ((6.0, 99.5), (6.0, 102.0)),    # Malay peninsula
        ((56.0, 8.0), (56.0, 11.0)),    # Jutland / Denmark
    ]
    for a, b in bridges:
        assert not graph._land_chord_clear(a, b), (a, b)
        assert not graph._chord_base_clear(a, b), (a, b)
    # Routes that have no alternative cannot jump a closed land-bridge canal:
    # Panama closed forces a long detour that is not the direct isthmus chord.
    direct = graph.route("Houston", "Ningbo")
    closed = graph.route("Houston", "Ningbo", closed=("panama",))
    assert "panama" in direct.chokepoints
    assert closed.reachable
    assert "panama" not in closed.chokepoints
    assert closed.distance_km > direct.distance_km + 4000


def test_antimeridian_route_and_no_arctic_shortcut(graph):
    route, coords = graph.route_with_geometry("Tokyo", "Los Angeles")
    assert route.reachable
    assert 7000 < route.distance_km < 12000
    # Path crosses the date line (longitude jump larger than 180 degrees).
    assert any(abs(b[1] - a[1]) > 180.0 for a, b in zip(coords[:-1], coords[1:]))

    yamal_route, yamal_coords = graph.route_with_geometry("Sabetta", "Ningbo")
    assert yamal_route.reachable
    # No point in the blocked Arctic sector, and no Northern Sea Route shortcut.
    for lat, lon in yamal_coords:
        if lat > 66.5:
            wrapped = (lon + 180.0) % 360.0 - 180.0
            assert -20.0 <= wrapped <= 75.0
    assert yamal_route.distance_km > 20000

    rotterdam = graph.route("Sabetta", "Rotterdam")
    assert rotterdam.reachable
    assert rotterdam.distance_km < 6000


def test_route_cache_contains_expected_routes():
    cache = load_route_cache()
    assert cache
    assert "Ras Tanura|Ningbo|-" in cache
    item = cache["Ras Tanura|Ningbo|-"]
    assert item["reachable"] is True
    assert "hormuz" in item["chokepoints"]
    assert "malacca" in item["chokepoints"]
    assert "Ras Tanura|Rotterdam|bab_el_mandeb,suez" in cache


def test_distance_validation_results():
    rows = json.loads((__import__("pathlib").Path(__file__).resolve().parents[1] / "results" /
                       "distance_validation.json").read_text())
    assert rows["n_pairs"] == 12
    assert rows["median_abs_error_pct"] < 5.0
    assert rows["passes_median_threshold"] is True
    errors = sorted(p["abs_error_pct"] for p in rows["pairs"])
    median = (errors[5] + errors[6]) / 2.0
    assert math.isclose(median, rows["median_abs_error_pct"], rel_tol=1e-12)
    worst = max(rows["pairs"], key=lambda p: p["abs_error_pct"])
    assert rows["worst_pair"]["origin"] == worst["origin"]
    assert rows["worst_pair"]["destination"] == worst["destination"]


def test_port_catalogue_has_required_roles():
    assert "Ras Tanura" in PORTS and "Fujairah" in PORTS and "Yanbu" in PORTS
    assert "Rotterdam" in PORTS and "Trieste" in PORTS
    assert "Sabetta" in PORTS and "Prigorodnoye" in PORTS and "Murmansk" in PORTS
    assert PORTS["Ras Tanura"].country == "SAU"
