import json
import math

import pytest

from supplyroutes import api
from supplyroutes.baseline import API_PRECOMPUTED_CLOSED_SETS
from supplyroutes.constants import RESULTS_DIR
from supplyroutes.data import clean_year
from supplyroutes.ports import PORTS
from supplyroutes.seagraph import cache_key


def test_trade_matrix_layout_and_mass_balance():
    matrix = api.load_trade_matrix(2024, "crude")
    assert matrix.loading_ports and matrix.discharge_ports
    assert matrix.matrix_mt.shape == (len(matrix.loading_ports), len(matrix.discharge_ports))
    assert all(port in PORTS for port in matrix.loading_ports)
    assert all(port in PORTS for port in matrix.discharge_ports)
    assert math.isclose(
        matrix.total_seaborne_mt + matrix.overland_mt,
        sum(f["q_mt"] for f in clean_year(2024).flows if f["product"] == "crude"),
        rel_tol=1e-12,
    )
    nested = matrix.as_dict()
    assert math.isclose(
        sum(sum(row.values()) for row in nested.values()),
        matrix.total_seaborne_mt,
        rel_tol=1e-12,
    )
    assert matrix.overland_mt > 200
    gulf = api.load_trade_matrix(2024, "crude", unattributed_case="gulf")
    assert math.isclose(
        gulf.total_seaborne_mt + gulf.overland_mt,
        matrix.total_seaborne_mt + matrix.overland_mt,
        rel_tol=1e-12,
    )
    assert gulf.matrix_mt.shape != matrix.matrix_mt.shape or not (
        gulf.matrix_mt == matrix.matrix_mt
    ).all()
    lng = api.load_trade_matrix(2024, "lng")
    assert lng.total_seaborne_mt > 300
    with pytest.raises(ValueError):
        api.load_trade_matrix(2024, "coal")
    with pytest.raises(ValueError):
        api.load_trade_matrix(2024, "crude", unattributed_case="other")


def test_precomputed_route_cache_covers_all_required_sets():
    cache = json.loads((RESULTS_DIR / "route_cache.json").read_text(encoding="utf-8"))
    ports = sorted(PORTS)
    for closed in API_PRECOMPUTED_CLOSED_SETS:
        for origin in ports:
            for destination in ports:
                key = cache_key(origin, destination, closed)
                assert key in cache, key
    # API closure set list has the nine requested sets and canonical tuples.
    assert len(api.PRECOMPUTED_CLOSED_SETS) == 9
    assert () in api.PRECOMPUTED_CLOSED_SETS
    assert ("hormuz",) in api.PRECOMPUTED_CLOSED_SETS
    assert ("lombok", "malacca", "sunda") in api.PRECOMPUTED_CLOSED_SETS
    assert ("bab_el_mandeb", "hormuz", "suez") in api.PRECOMPUTED_CLOSED_SETS


def test_route_api_is_cached_symmetric_and_respects_closures():
    a = api.route("Ras Tanura", "Ningbo")
    b = api.route("Ningbo", "Ras Tanura")
    assert a.reachable and b.reachable
    assert math.isclose(a.distance_km, b.distance_km, rel_tol=1e-12)
    assert a.distance == a.distance_km
    assert a.chokepoints == b.chokepoints == frozenset({"hormuz", "malacca"})
    assert 10960 < a.distance_km < 10980

    assert not api.route("Ras Tanura", "Ningbo", closed={"hormuz"}).reachable
    cape = api.route("Ras Tanura", "Rotterdam", closed={"suez", "bab_el_mandeb"})
    assert cape.reachable and "cape_good_hope" in cape.chokepoints
    assert "suez" not in cape.chokepoints and "bab_el_mandeb" not in cape.chokepoints
    assert api.route("Houston", "Ningbo", closed={"panama"}).reachable
    assert "panama" not in api.route("Houston", "Ningbo", closed={"panama"}).chokepoints
    with pytest.raises(KeyError):
        api.route("Not A Port", "Ningbo")


def test_product_rules_and_long_haul_rule():
    rules = api.product_rules()
    assert set(rules["crude"]["base_closed"]) == {"panama", "sunda"}
    assert rules["lng"]["base_closed"] == ()
    assert "Today in Energy 65504" not in str(rules)  # SAU share is not a route rule

    usa_chn = api.route_for_product(
        "Houston", "Ningbo", "crude", exporter="USA", importer="CHN"
    )
    assert usa_chn.reachable
    assert "suez" not in usa_chn.chokepoints
    assert "panama" not in usa_chn.chokepoints
    assert "cape_good_hope" in usa_chn.chokepoints

    sau_nld = api.route_for_product(
        "Ras Tanura", "Rotterdam", "crude", exporter="SAU", importer="NLD"
    )
    assert "suez" in sau_nld.chokepoints
    rus_ind = api.route_for_product(
        "Novorossiysk", "Jamnagar", "crude", exporter="RUS", importer="IND"
    )
    assert "suez" in rus_ind.chokepoints
    # Malacca scenario: crude base closes Sunda, so with Malacca closed the
    # route uses the open Lombok link.
    malacca_closed = api.route_for_product(
        "Ras Tanura", "Ningbo", "crude", exporter="SAU", importer="CHN",
        closed={"malacca"},
    )
    assert malacca_closed.reachable
    assert "lombok" in malacca_closed.chokepoints
    assert "malacca" not in malacca_closed.chokepoints
    assert "sunda" not in malacca_closed.chokepoints

    lng_panama = api.route_for_product("Houston", "Ningbo", "lng")
    assert "panama" in lng_panama.chokepoints
    assert api.load_trade_legs(2024, "lng")
