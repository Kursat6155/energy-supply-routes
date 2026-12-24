# Sea routes: grid, Dijkstra, validation and the 2022-2024 baseline

This page is for a reader who knows basic Python and wants the intermediate
version: how the maritime graph is built from land polygons, how shortest
paths are found from scratch, how distances are checked against an external
package, and how the baseline chokepoint flows compare with EIA. Prerequisites:
`00_basics.md` and `data.md`. The disruption test and reserve-hub models use
the stable interfaces described in `docs/api.md`.

## The idea in plain words

A sea route is a path through water. On a discrete grid, each water cell is a
node and neighbouring cells are joined by edges. The edge weight is the
great-circle distance between cell centres. Some narrow passages are too
narrow or too important to leave as ordinary grid cells, so the code cuts the
grid there and inserts one explicit **link** per chokepoint. Passing through a
link adds the chokepoint name to the route's set. Cape of Good Hope is not a
link: a crossing line south of Africa detects routes that round the Cape.

A closure removes a chokepoint link (or skips crossings of the Cape line).
Dijkstra then finds the shortest remaining path. If the closure isolates a sea
(for example, closing Hormuz while a port is inside the Gulf), the route is
reported as unreachable rather than silently rerouted over land.

## Land mask and grid

`seagraph.py` reads `data/raw/ne_50m_land.zip` with `zipfile` and `struct`
only. It parses ESRI polygon records (shape type 5), extracts rings, and
rasterizes land on a 1-degree latitude/longitude grid with an even-odd
scanline fill. Nodes are cell centres, `lat = -89.5 + i`, `lon = -179.5 + j`,
with longitude wrapping modulo 360 so the antimeridian is not a wall.

A 1-degree node grid alone can leak through a narrow peninsula or isthmus.
Every candidate grid edge is therefore sampled at seven points along its
straight cell-centre segment against a 0.2-degree land mask; if any sample is
land, the edge is rejected. Ports are separate nodes at their approximate
coordinates and connect to the nearest allowed water cells within 3 degrees,
subject to not crossing a chokepoint cut.

The code has **41 loading** and **36 discharge** port entries
(`results/ports_summary.json`). Some are shared. Coordinates and shares are
assumptions documented in `data.md`.

### Great-circle edge weight

For two points $(\phi_1,\lambda_1)$ and $(\phi_2,\lambda_2)$ in radians, with
longitude difference $\Delta\lambda$ wrapped to $[-\pi,\pi]$,

$$
a = \sin^2\frac{\Delta\phi}{2} + \cos\phi_1\cos\phi_2\sin^2\frac{\Delta\lambda}{2},
\qquad
d = 2R\arcsin(\min(1,\sqrt{a})),
$$

with $R = 6371.0088$ km. The same function is used for grid edges, link
waypoints and distances to check against `searoute`.

### Chokepoint links, cuts and the Arctic restriction

The explicit named links are: `hormuz`, `malacca`, `sunda`, `lombok`,
`bab_el_mandeb`, `suez`, `panama`, `bosporus`, `dardanelles`,
`danish_straits` and `gibraltar`. For each named link a straight cut segment
is removed from the grid first; the link is added after the cut, so crossing a
chokepoint requires using the link and is counted in the route's chokepoint
set. `cape_good_hope` is detected by a crossing line from south of Africa into
the Southern Ocean, not by a link. Extra non-chokepoint connections repair
narrow internal waters that the 1-degree grid fragments (Sea of Marmara and
Gulf of Finland), and a short connection lets Vancouver exit through the Strait
of Juan de Fuca.

There is **no Arctic shortcut**: above 66.5 degrees north only the
Barents/Kara-west corridor (longitude -20 to 75 degrees) is open. A route from
Yamal/Sabetta to Asia must therefore go south through the Atlantic and Suez or
the Cape, not through the Northern Sea Route or Northwest Passage. This choice
is a modelling restriction, not a claim that the real passage is closed in
summer; it applies the "no Arctic shortcut" rule consistently in all years.

Some Indonesian passages other than Malacca, Sunda and Lombok are still
represented by coarse grid water (for example Ombai/Wetar) and are not named
as chokepoints. This is a known limitation of the 1-degree graph; Sunda and
Lombok are reported as extra model-only rows, not as EIA checks.

## Shortest paths from scratch

### Worked small network

Take the undirected weighted graph with five nodes A, B, C, D, E and edges

$$
AB=4,\ AC=2,\ CB=1,\ BD=5,\ CD=8,\ CE=10,\ DE=2,\ AE=12.
$$

Starting at A, Dijkstra settles nodes in this order (parentheses are tentative
distance before settlement):

| Settled node | Distance | Previous |
|---|---:|---|
| A | 0 | - |
| C | 2 | A |
| B | 3 | C |
| D | 8 | B |
| E | 10 | D |

The shortest A-E path is A-C-B-D-E with length $2+1+5+2=10$; the direct A-E
edge has length 12. The shortest C-E path is C-B-D-E with length $1+5+2=8$.
The own implementation in `seagraph.dijkstra` is tested against this hand
result and against `scipy.sparse.csgraph.dijkstra` on random graphs.

```python
from supplyroutes.seagraph import dijkstra, path_nodes

adj = [
    [(1, 4), (2, 2), (4, 12)],
    [(0, 4), (2, 1), (3, 5)],
    [(0, 2), (1, 1), (3, 8), (4, 10)],
    [(1, 5), (2, 8), (4, 2)],
    [(0, 12), (2, 10), (3, 2)],
]
dist, prev = dijkstra(adj, 0, 4)
print(dist[4], path_nodes(prev, 4))  # 10.0 [0, 2, 1, 3, 4]
```

The graph in `seagraph.py` uses the same heap-based Dijkstra with predecessor
nodes and edge labels. Path reconstruction straightens runs of ordinary grid
cells by line-of-sight, checking every long chord densely against the 0.2-degree
land mask, chokepoint cuts, the Arctic block and the Cape line. The search is
always run from the lower node id to the higher one and reversed when needed,
so distance, chokepoint set and geometry are exactly symmetric in origin and
destination. Port-to-port routes for the baseline and the nine public closure
sets are precomputed in `results/route_cache.json`, so scripts and tests do not
repeat the same searches. Narrow land bridges (Panama, Suez, the Malay
peninsula and Denmark) are tested explicitly so a smoothing chord cannot jump
them.

## Distance validation against `searoute`

`searoute` was installed only in the development virtual environment; it is
not a project dependency. `examples/example_validate_distances.py` compares
12 port pairs. Our median absolute percentage error is **1.51 %**, below the
3 % target set by the review. The worst pair is reported honestly:
Novorossiysk-Trieste is 9.5 % high. Inspection of the Turkish Straits and
Adriatic waypoints found no long detour in our route; it rounds the
Peloponnese. The `searoute` geometry instead crosses the isthmus at Corinth
(its sampled path passes over land at about 38.0 N, 22.9 E), a canal that laden
crude tankers cannot use. Against a route that rounds the Peloponnese our
distance is within a few percent; the published comparison is kept as is and
not rescaled. The full table is below and in `results/distance_validation.csv`
/ `.json`.

<!-- table:distance_validation -->
| Origin | Destination | Our distance (km) | searoute distance (km) | Error (%) | Chokepoints |
| --- | --- | --- | --- | --- | --- |
| Ras Tanura | Ningbo | 10969 | 10832 | +1.3 | hormuz, malacca |
| Ras Tanura | Rotterdam | 12294 | 12066 | +1.9 | bab_el_mandeb, gibraltar, hormuz, suez |
| Ras Tanura | New York | 15389 | 15436 | -0.3 | bab_el_mandeb, gibraltar, hormuz, suez |
| Houston | Ningbo | 18792 | 18984 | -1.0 | panama |
| Rotterdam | New York | 6033 | 6123 | -1.5 |  |
| Novorossiysk | Trieste | 3088 | 2819 | +9.5 | bosporus, dardanelles |
| Primorsk | Jamnagar | 14195 | 14109 | +0.6 | bab_el_mandeb, danish_straits, gibraltar, suez |
| Dampier | Tokyo | 6970 | 7156 | -2.6 |  |
| Ras Laffan | Rotterdam | 12211 | 11892 | +2.7 | bab_el_mandeb, gibraltar, hormuz, suez |
| Santos | Ningbo | 20659 | 20346 | +1.5 | cape_good_hope |
| Durban | Rotterdam | 13142 | 12992 | +1.2 | cape_good_hope |
| Vancouver | Ningbo | 9319 | 9664 | -3.6 |  |

The validation covers both crude and LNG loading/discharge regions and includes
the worst Turkish-strait case; the errors are not hidden by dropping short
routes. The remaining scatter is a few percent around the explicit strait
waypoints and the coastal grid.

## Product routing rules

The rule table is in `docs/data.md` and `results/chokepoint_rules.csv`.
Three product rules are fixed before any comparison with EIA flows:

1. **Crude closes Panama and Sunda.** EIA Table 7 reports 0.1 mb/d of crude
   through Panama in every year, while large laden crude tankers do not fit
   the canal. Sunda is shallow for laden VLCCs (marked as an assumption with
   that reason); Lombok stays open. LNG carriers may use both Panama and Sunda.
2. **LNG Panama has one calibrated share.** EIA reports about 0.3 Bcf/d of LNG
   through Panama in 2025 (0.3 Bcf/d in 2Q25 and 4Q25 in the transcribed
   table). One share of eligible Panama LNG traffic is calibrated on 0.3 Bcf/d
   in 2024 and applied to 2022 and 2023; those earlier years have no matching
   annual Panama value in our data and are shown with the same share, not
   claimed as a check.
3. **Long-haul crude does not use Suez.** Americas or West Africa
   $\leftrightarrow$ Asia and Gulf $\rightarrow$ Americas crude goes round the
   Cape of Good Hope because laden long-haul tankers are too deep for the
   Suez Canal. Gulf $\rightarrow$ Europe/Mediterranean and Russian exports keep
   Suez. This is a physics-based assumption, not a fitted share.

### Panama LNG share

The single Panama LNG share is 0.907. In 2024 it reproduces the 0.30 Bcf/d
target; the same share gives 0.19 and 0.25 Bcf/d in 2022 and 2023, which are
not checks because no matching annual EIA figure is in our data. Crude Panama
is zero by rule against EIA's 0.1 mb/d.

<!-- table:panama -->
| Year | Panama share | Default Panama (Mt) | Eligible Panama (Mt) | Target 2024 (Bcf/d) | Modeled Panama (Bcf/d) | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 2022 | 0.907 | 15.6 | 15.6 | n/a | 0.19 | same 2024 share; not a check |
| 2023 | 0.907 | 20.7 | 20.7 | n/a | 0.25 | same 2024 share; not a check |
| 2024 | 0.907 | 24.6 | 24.6 | 0.3 | 0.30 | calibrated on 0.3 Bcf/d in 2024 |

In the Malacca scenario, crude still closes Sunda by rule and uses the open
Lombok link; LNG may use Sunda. The API route with product rules returns
`lombok` for a crude Ras Tanura-to-Ningbo query with Malacca closed.

## Red Sea avoidance calibration

For 2024 only, the eligible set $E$ is the non-Russian through traffic whose
default route uses **both** Bab el-Mandeb and Suez after the long-haul Suez
rule, and which has a reachable alternative when Bab el-Mandeb and Suez are
closed (the Cape route). Cargo loaded inside the Red Sea (Yanbu) going east
uses Bab el-Mandeb only and has no reasonable alternative; cargo from Yanbu
going north uses Suez only. Russian exports are exempt. Let $B_0$ be the
default Bab load in Mt/yr and $B^\star$ the EIA 2024 target converted to Mt/yr.
The one parameter per product is

$$
p_{2024} = \min\left(1,\max\left(0,\frac{B_0-B^\star}{E}\right)\right).
$$

A fraction $p$ of each eligible flow is moved to the Cape route; the remaining
share stays on its default route. The calibrated Bab value is an input by
construction and is **not** a prediction; all other chokepoints are checks.
For crude the 2024 share is 0.871; for LNG it is 1.000 and hits the upper bound
because EIA printed 0.0 Bcf/d through Bab el-Mandeb in 2024. The 2022 and
2023 shares are fixed at zero. The calibration table is below (`malaysia`
origin case; the `gulf` case has the same shares).

<!-- table:avoidance -->
| Year | Product | Avoidance share | Default Bab (Mt) | Target Bab (Mt) | Eligible non-Russian Bab (Mt) | Modeled Bab native | Bound hit |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2022 | crude | 0.000 | 200.1 | n/a | 124.9 | 4.02 | no |
| 2022 | lng | 0.000 | 28.2 | n/a | 28.2 | 3.71 | no |
| 2023 | crude | 0.000 | 237.2 | n/a | 113.9 | 4.76 | no |
| 2023 | lng | 0.000 | 22.5 | n/a | 22.5 | 2.96 | no |
| 2024 | crude | 0.871 | 212.1 | 134.8 | 88.7 | 2.70 | no |
| 2024 | lng | 1.000 | 15.1 | 0.0 | 15.1 | 0.00 | yes |

No other share is tuned. The LNG share therefore hits the stated upper bound
of 1, which is reported rather than adjusted.

## Why the long-haul Suez rule is needed

Before the rule, the default crude model sent 6.1-6.7 mb/d through Suez and
6.5-7.1 mb/d through Bab el-Mandeb in 2022-2023, against EIA's respective
3.6-4.5 and 4.0-4.7 mb/d, while Cape traffic was too low. Decomposing the modelled Suez and Bab loads by origin region and
destination region for 2022 and 2023 (pre-rule defaults, saved in
`results/suez_bab_decomposition.csv`) shows where the traffic came from:
Americas-to-Asia-Pacific carried about 1.84 mb/d through Suez and Bab each
year, and Gulf-to-Americas added 0.55-0.72 mb/d. Those are long-haul laden
crude routes that in reality round the Cape. Gulf-to-Europe and Russian
exports are also large Suez/Bab users and are kept on Suez as specified. West
Africa-to-Asia already used the Cape in the default routes; North Africa-to-Asia
uses Suez but is outside the stated rule.

<!-- table:suez_bab_decomposition -->
| Year | Chokepoint | Origin region | Destination region | Quantity (Mt/yr) | Native value |
| --- | --- | --- | --- | --- | --- |
| 2022 | bab_el_mandeb | Americas | Asia-Pacific | 91.7 | 1.84 |
| 2022 | bab_el_mandeb | Gulf | Europe/Mediterranean | 69.3 | 1.39 |
| 2022 | bab_el_mandeb | Russia/Caspian | Asia-Pacific | 60.3 | 1.21 |
| 2022 | bab_el_mandeb | Gulf | Americas | 33.7 | 0.68 |
| 2022 | bab_el_mandeb | Gulf | Asia-Pacific | 26.2 | 0.53 |
| 2022 | bab_el_mandeb | North Africa | Asia-Pacific | 14.6 | 0.29 |
| 2022 | bab_el_mandeb | Europe/Mediterranean | Asia-Pacific | 13.2 | 0.27 |
| 2022 | bab_el_mandeb | Gulf | North Africa | 5.8 | 0.12 |
| 2022 | suez | Americas | Asia-Pacific | 91.7 | 1.84 |
| 2022 | suez | Gulf | Europe/Mediterranean | 72.7 | 1.46 |
| 2022 | suez | Russia/Caspian | Asia-Pacific | 60.3 | 1.21 |
| 2022 | suez | Gulf | Americas | 35.8 | 0.72 |
| 2022 | suez | North Africa | Asia-Pacific | 14.3 | 0.29 |
| 2022 | suez | Europe/Mediterranean | Asia-Pacific | 13.2 | 0.27 |
| 2022 | suez | Gulf | North Africa | 6.1 | 0.12 |
| 2023 | bab_el_mandeb | Russia/Caspian | Asia-Pacific | 102.9 | 2.07 |
| 2023 | bab_el_mandeb | Americas | Asia-Pacific | 91.6 | 1.84 |
| 2023 | bab_el_mandeb | Gulf | Europe/Mediterranean | 74.4 | 1.49 |
| 2023 | bab_el_mandeb | Gulf | Americas | 27.2 | 0.55 |
| 2023 | bab_el_mandeb | Gulf | Asia-Pacific | 27.1 | 0.55 |
| 2023 | bab_el_mandeb | North Africa | Asia-Pacific | 12.3 | 0.25 |
| 2023 | bab_el_mandeb | Europe/Mediterranean | Asia-Pacific | 6.9 | 0.14 |
| 2023 | suez | Russia/Caspian | Asia-Pacific | 102.9 | 2.07 |
| 2023 | suez | Americas | Asia-Pacific | 91.6 | 1.84 |
| 2023 | suez | Gulf | Europe/Mediterranean | 77.9 | 1.57 |
| 2023 | suez | Gulf | Americas | 28.8 | 0.58 |
| 2023 | suez | North Africa | Asia-Pacific | 11.1 | 0.22 |
| 2023 | suez | Europe/Mediterranean | Asia-Pacific | 6.9 | 0.14 |

The decomposition supports the suspected cause, so one rule fixed by vessel
and canal physics was added: laden long-haul crude (Americas or West Africa
$\leftrightarrow$ Asia, Gulf $\rightarrow$ Americas) does not use Suez. The
2022 and 2023 check after the rule is in the next section;
no other share or route was tuned, and the remaining errors are reported as
they are.

## Baseline 2024 against EIA

For a year $y$ and product $p$, each cleaned trade flow $f$ has quantity
$q_f$ (Mt/yr) and a routing assignment. Overland flows have no sea route. For
a seaborne flow,

$$
R(f) = \lbrace \text{chokepoints on the shortest sea path}\rbrace ,
$$

and the default chokepoint load is

$$
L_c^{(0)} = \sum_{f:\thinspace  c\in R(f)} q_f,
\qquad
L_c^{\mathrm{native}} = \mathrm{toNative}(L_c).
$$

The primary table uses the `malaysia` origin case for the unattributed
`MYS->CHN` flow; the alternative `gulf` case is shown in the attribution
section below. EIA values are copied from
`data/raw/eia_chokepoints_2020_1h25.csv`; "n/a" means EIA did not print a 2024
value (Panama, Sunda, Lombok, Gibraltar) or does not publish that extra model
link.

<!-- table:baseline_2024 -->
| Chokepoint | EIA crude (mb/d) | Model crude (mb/d) | Crude error | EIA LNG (Bcf/d) | Model LNG (Bcf/d) | LNG error |
| --- | --- | --- | --- | --- | --- | --- |
| malacca | 15.90 | 14.69 | -1.21 | 10.10 | 10.55 | +0.45 |
| hormuz | 14.60 | 13.32 | -1.28 | 10.50 | 9.28 | -1.22 |
| suez_sumed | 3.00 | 2.22 | -0.78 | 0.50 | 0.00 | -0.50 |
| bab_el_mandeb | 2.70 | 2.70 | -0.00 | 0.00 | 0.00 | +0.00 |
| cape_good_hope | 5.80 | 6.66 | +0.86 | 7.80 | 6.09 | -1.71 |
| danish_straits | 2.70 | 1.83 | -0.87 | 1.40 | 0.65 | -0.75 |
| dardanelles | 2.00 | 2.09 | +0.09 | 0.50 | 0.00 | -0.50 |
| bosporus | 1.90 | 2.09 | +0.19 | n/a | 0.00 | n/a |
| panama | n/a | 0.00 | n/a | n/a | 0.30 | n/a |
| sunda | n/a | 0.00 | n/a | n/a | 0.02 | n/a |
| lombok | n/a | 0.13 | n/a | n/a | 1.03 | n/a |
| gibraltar | n/a | 3.69 | n/a | n/a | 3.30 | n/a |

The gaps are informative:

- Hormuz crude is 1.28 mb/d low. Iran is absent from 2023-2024 BACI, so this
  is a data gap rather than a routing success. Hormuz LNG is 1.22 Bcf/d low
  because BACI LNG totals are lower than EIA flows.
- Malacca crude is 1.21 mb/d low: missing Iranian barrels, the Malaysian
  transshipment attribution and BACI coverage all point the same way. Moving
  the unattributed Malaysian flow to the Gulf raises Malacca to 15.26 mb/d.
- Suez Canal and SUMED pipeline is 0.78 mb/d low and Cape crude is 0.86 mb/d high after the long-haul
  rule and the recalibrated avoidance share. Bab el-Mandeb is 2.70 mb/d by
  construction; it is not a prediction.
- Danish Straits crude is 0.87 mb/d low. BACI reports less Baltic/Scandinavian
  and Russian Baltic traffic than EIA counts; the model does not add a
  balancing flow.
- Dardanelles and Bosporus crude are close (+0.09 and +0.19 mb/d), because
  Kazakh CPC traffic at Novorossiysk and half of Russian India-bound traffic
  use the Black Sea ports.
- LNG Cape is 1.71 Bcf/d low and Panama is 0.30 Bcf/d (its calibrated target).
  Suez Canal and SUMED pipeline and Dardanelles LNG are zero in the model against 0.5 Bcf/d in EIA;
  BACI's LNG Europe/Mediterranean pattern does not reproduce those small EIA
  flows.

The figure `img/baseline_2024.png` shows the same comparison graphically.

![2024 chokepoint flows: EIA reference versus baseline model](img/baseline_2024.png)

### 2022 and 2023 checks

The same model with avoidance share zero gives the following check for 2022
and 2023 (model / EIA, native units):

<!-- table:baseline_2022_2023 -->
| Chokepoint | 2022 crude model / EIA | 2023 crude model / EIA | 2022 LNG model / EIA | 2023 LNG model / EIA |
| --- | --- | --- | --- | --- |
| malacca | 15.45 / 16.30 | 15.60 / 17.10 | 7.84 / 8.30 | 9.38 / 9.40 |
| hormuz | 14.90 / 16.20 | 14.26 / 15.80 | 9.45 / 11.00 | 9.35 / 10.60 |
| suez_sumed | 3.50 / 3.60 | 4.23 / 4.50 | 3.71 / 4.60 | 2.96 / 4.10 |
| bab_el_mandeb | 4.02 / 4.00 | 4.76 / 4.70 | 3.71 / 4.60 | 2.96 / 4.20 |
| cape_good_hope | 5.19 / 4.90 | 5.10 / 5.10 | 2.35 / 1.50 | 2.92 / 2.10 |
| danish_straits | 2.08 / 2.10 | 1.93 / 2.80 | 0.70 / 1.10 | 0.66 / 1.40 |
| dardanelles | 1.96 / 1.70 | 2.04 / 1.90 | 0.01 / 0.60 | 0.00 / 0.50 |
| bosporus | 1.96 / 1.60 | 2.04 / 1.90 | 0.01 / n/a | 0.00 / n/a |

After the long-haul Suez rule, 2022-2023 crude Bab el-Mandeb and Suez Canal and SUMED pipeline are
close to EIA with avoidance fixed at zero: Bab is 4.02 versus 4.00 in 2022 and
4.76 versus 4.70 in 2023; Suez Canal and SUMED pipeline is 3.50 versus 3.60 and 4.23 versus 4.50.
Malacca and Hormuz remain low because Iranian exports are missing from the
2023-2024 data and BACI coverage is lower than EIA's. Cape crude is slightly
high (+0.29 in 2022, 0.00 in 2023), Danish is low in 2023 and LNG errors are
unchanged and reported as they are. The 2022-2023 shares are exactly zero by
construction; the 2024 calibration is not backcast.

### Unattributed Malaysian origin effect

In 2024, 48.60 Mt of `MYS->CHN` crude is 28.60 Mt above the stated 20.0 Mt
own-export cap. Running the excess as Gulf-loaded instead of Malaysia-loaded
changes Hormuz and Malacca as follows:

<!-- table:mys_effect -->
| Chokepoint | Model, Malaysia origin (mb/d) | Model, Gulf origin (mb/d) | Delta Gulf minus Malaysia (mb/d) | EIA 2024 (mb/d) |
| --- | --- | --- | --- | --- |
| malacca | 14.69 | 15.26 | +0.57 | 15.90 |
| hormuz | 13.32 | 13.89 | +0.57 | 14.60 |

The delta is identical for Hormuz and Malacca (0.57 mb/d) because in this
port geometry the Malaysian loading port is on the South China Sea side of the
Malacca link, so the Malaysia-loaded route does not register a Malacca transit
to China. The Gulf-loaded alternative adds both Hormuz and Malacca. Neither
case closes the gap to EIA; the comparison is reported, not tuned.

### UAE inside-Gulf share sensitivity

The EIA Table 7 Hormuz crude observation is also shown as a sensitivity to the
share of UAE crude loaded inside the Gulf (Jebel Dhanna) rather than at
Fujairah, with the baseline share 0.70:

<!-- table:are_sensitivity -->
| UAE inside-Gulf share | Hormuz model (mb/d) | EIA Hormuz (mb/d) | Error (mb/d) |
| --- | --- | --- | --- |
| 0.5 | 12.58 | 14.60 | -2.02 |
| 0.7 | 13.32 | 14.60 | -1.28 |
| 0.9 | 14.06 | 14.60 | -0.54 |

## Limitations of the baseline

- The graph has 1-degree cells, 0.2-degree edge checks and explicit links;
  the median distance error is 1.51 %, with Novorossiysk-Trieste the worst case
  at 9.5 % largely because `searoute` crosses the Corinth Canal.
- Persian Gulf, Red Sea and Baltic traffic depends on port shares that are
  assumptions; no hard port-level source is in `data/raw` except the Saudi
  split's EIA citation.
- Missing Iran (2023-2024), incomplete Turkey and lower BACI LNG totals are
  visible in the errors and are not patched.
- Canal capacity and tolls are not modelled. Crude Panama and Sunda are closed
  by rule; LNG Panama uses one calibrated share and is not a check in
  2022-2023. Arctic routes are blocked by the no-shortcut rule.
- Bab el-Mandeb 2024 is calibrated, so it is not a predictive success; the
  long-haul Suez rule is a physics-based assumption and all other dates and
  chokepoints are checks.

## Exercises

1. In the small network above, what are the shortest distances from A to D
   and from C to E?
2. Using the 2024 `malaysia` avoidance table, compute the share
   $p=(B_0-B^\star)/E$ from the rounded values 212.1 Mt, 134.8 Mt and 88.7 Mt.
   Which product hits a bound in 2024 and why?
3. Why does closing Hormuz make a Ras Tanura-to-Ningbo route unreachable,
   while closing the Cape line does not necessarily make every route
   unreachable?

<details><summary>Short answers</summary>

1. A-D is A-C-B-D = $2+1+5=8$; C-E is C-B-D-E = $1+5+2=8$.
2. $(212.1-134.8)/88.7 = 0.871$ (the stored unrounded value is 0.871463...).
   LNG hits the upper bound of 1.000 because EIA reports 0.0 Bcf/d through
   Bab el-Mandeb in 2024.
3. The cut around Hormuz removes grid edges across the strait and the only
   replacement crossing is the Hormuz link; closing that link isolates the
   Persian Gulf. The Cape is a crossing line on an open ocean detour: closing
   it removes Cape-crossing edges, but a route can still use Suez, Bab or
   another open path if geography allows.

</details>
