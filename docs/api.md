# Public API for the disruption and reserve-hub models

`supplyroutes.api` is the stable interface that the disruption test and the
shared-reserve location models build on. It returns cleaned trade by loading
port and discharge port, shortest sea routes with distance and chokepoints, and
the product routing rules. Import from `supplyroutes.api`, not from internal
helpers.

## Quick start

```python
from supplyroutes import api

matrix = api.load_trade_matrix(2024, "crude", unattributed_case="malaysia")
print(matrix.matrix_mt.shape)
print(matrix.total_seaborne_mt, matrix.overland_mt)

r = api.route("Ras Tanura", "Ningbo")
print(round(r.distance_km, 1), sorted(r.chokepoints))
print(r.reachable, r.distance)          # distance is an alias for distance_km

# The product rule applies Panama/Sunda closures and the long-haul Suez rule.
r2 = api.route_for_product(
    "Houston", "Ningbo", "crude", exporter="USA", importer="CHN"
)
print(sorted(r2.chokepoints))           # cape_good_hope, malacca

# A scenario closes a chokepoint on top of the product rules.
r3 = api.route_for_product(
    "Ras Tanura", "Ningbo", "crude",
    exporter="SAU", importer="CHN", closed={"malacca"},
)
print(sorted(r3.chokepoints))           # hormuz, lombok
```

## Trade matrix

### `load_trade_matrix(year, product, *, unattributed_case="malaysia", are_inside_share=None, raw_dir=None) -> TradeMatrix`

`load_cleaned_trade_matrix` is an alias with the same signature. Loads the cleaned BACI year, assigns each flow to a loading port and a
discharge port using `ports.py` and `routing.py`, and aggregates seaborne
tonnes into a dense matrix indexed by loading port and discharge port.

- `year`: integer year present in `data/raw/` (2022, 2023, 2024).
- `product`: `"crude"` or `"lng"`.
- `unattributed_case`: `"malaysia"` (excess `MYS->CHN` loaded at Port Dickson)
  or `"gulf"` (loaded at the Gulf proxy Ras Tanura). The default is the primary
  baseline case.
- `are_inside_share`: optional override in `[0, 1]` for the UAE crude share
  loaded inside the Gulf (Jebel Dhanna) instead of Fujairah; used by the
  sensitivity table.
- `raw_dir`: optional override of the raw data directory.

`TradeMatrix` fields:

| Field | Meaning |
| --- | --- |
| `year`, `product`, `unattributed_case` | Inputs echoed |
| `loading_ports` | Ordered tuple of loading-port names |
| `discharge_ports` | Ordered tuple of discharge-port names |
| `matrix_mt` | NumPy array, shape `(len(loading_ports), len(discharge_ports))`, Mt/yr |
| `overland_mt` | Overland volume excluded from the sea matrix, Mt/yr |
| `total_seaborne_mt` | Sum of `matrix_mt`, Mt/yr |
| `total_overland_mt` | Same as `overland_mt` |
| `matrix.as_dict()` | Nested `{loading_port: {discharge_port: Mt}}` |
| `matrix.rows()` | Nonzero cells as dictionaries |

Mass balance: `matrix_mt.sum() + overland_mt` equals the cleaned product total
from `clean_year(year)`. Overland flows (pipeline, land-locked, explicit
overland pairs) are not sea routes and are not in the matrix.

### `load_trade_legs(year, product=None, *, unattributed_case="malaysia", are_inside_share=None, raw_dir=None) -> list[dict]`

Returns the same cleaned routed legs with fields `year, product, exporter,
importer, q_mt, overland, loading_port, discharge_port, component`. Use this
when a downstream model needs exporter/importer identities or the overland component;
use `load_trade_matrix` for route algebra on ports.

## Routing

### `route(origin, destination, closed=()) -> Route`

Returns the shortest sea route between two named ports avoiding every
chokepoint in `closed` (an iterable/set of names). Port names must exist in
`supplyroutes.ports.PORTS`; unknown names raise `KeyError`.

`Route` has:

- `distance_km` (float, km; `distance` is an alias),
- `chokepoints` (`frozenset[str]` of chokepoints traversed),
- `reachable` (bool; false when the closure isolates the route, then
  `distance_km == inf`).

Distance and chokepoint set are exactly symmetric in origin and destination.
The nine closure sets below are precomputed in `results/route_cache.json` for
every pair of ports in `PORTS`; any other closure set is computed on demand
and kept in memory for the process.

### Precomputed closure sets

`api.PRECOMPUTED_CLOSED_SETS` contains:

| Closure set | Tuple (sorted) |
| --- | --- |
| none | `()` |
| Hormuz | `("hormuz",)` |
| Malacca | `("malacca",)` |
| Malacca + Sunda + Lombok | `("lombok", "malacca", "sunda")` |
| Suez Canal and SUMED pipeline + Bab el-Mandeb | `("bab_el_mandeb", "suez")` |
| Hormuz + Suez Canal and SUMED pipeline + Bab el-Mandeb | `("bab_el_mandeb", "hormuz", "suez")` |
| Bosporus + Dardanelles | `("bosporus", "dardanelles")` |
| Danish Straits | `("danish_straits",)` |
| Panama | `("panama",)` |

Additional baseline closure sets are also in the cache, including the crude
default (`panama, sunda`) and the avoidance closures.

### `route_for_product(origin, destination, product, *, exporter=None, importer=None, closed=()) -> Route`

Applies the product rules before adding the user's `closed` set:

- **crude**: close `panama` and `sunda` by default. If `exporter` and
  `importer` ISO3 codes are given and they satisfy the long-haul rule
  (Americas or West Africa $\leftrightarrow$ Asia, Gulf $\rightarrow$
  Americas), also close `suez`.
- **lng**: no base closure; Panama and Sunda stay available for LNG (the
  calibrated Panama share is a flow-share rule, documented in
  `results/chokepoint_rules.csv`, not a geometric closure).

Long-haul crude rule (`routing.crude_long_haul_avoids_suez`): laden long-haul
crude tankers are too deep for the Suez Canal, so
Americas/West Africa $\leftrightarrow$ Asia and Gulf $\rightarrow$ Americas
go round the Cape. Gulf $\rightarrow$ Europe/Mediterranean and Russian exports
keep Suez. The rule is fixed by vessel/canal physics, not fitted to EIA.

`api.closed_set_for_product(...)` returns the effective `frozenset` of closed
chokepoints for a flow. `api.product_rules()` returns a copy of the product
rules and their bases (`PRODUCT_RULES`); the rule constants are also in
`results/chokepoint_rules.csv`.

## Other helpers

- `native_value(product, q_mt, year)` converts Mt/yr to EIA native units
  (mb/d for crude, Bcf/d for LNG) using the stated conversion constants.
- `reload_route_cache()` clears the in-memory cache and reloads
  `results/route_cache.json` if the file was regenerated.
- `supplyroutes.baseline.load_eia()`/`eia_value()` and
  `supplyroutes.seagraph.get_graph()` remain available for reference and
  development checks, but the public models use the API functions above.

## Assumptions and limits

- Trade matrices depend on the port and overland assumptions recorded in
  `results/routing_assumptions.csv`; all shares are assumptions except the
  Saudi crude split tied to EIA Today in Energy 65504.
- The underlying graph has 1-degree cells, 0.2-degree land checks and explicit
  named links; distances are a few percent from `searoute`, with the
  Novorossiysk-Trieste check discussed in `docs/01_sea_routes.md`.
- No canal capacity, tolls, queueing, ship size classes or Arctic routes are
  modelled. Product rules encode the main physical exclusions as closures.
- The cache stores all ordered port pairs for the nine public closure sets;
  if you change the graph or a closure set, regenerate
  `results/route_cache.json` with `examples/example_baseline.py`.
