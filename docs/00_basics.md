# Basics: how a closed chokepoint changes an oil or gas route

This page is for a reader with basic Python and secondary-school algebra; no
prior maritime or trade knowledge is assumed. After reading it you should be
able to explain what a chokepoint flow means, convert between tonnes and
barrels (or Bcf), and compute a load by hand. The next pages are:

1. `00_basics.md` (this page): plain idea, units and a worked example.
2. `01_sea_routes.md`: the graph, Dijkstra, distance validation and the
   baseline results.
3. `data.md`: sources, cleaning rules and assumptions.

## The idea in plain words

Crude oil and LNG move by ship from loading ports near producers to discharge
ports near consumers. Many routes pass through narrow sea passages such as
the Strait of Hormuz, the Strait of Malacca or the Suez Canal. A **chokepoint**
is a passage that a large share of trade cannot easily avoid.

A simple route model answers three questions for any trade flow:

1. Which loading port and which discharge port represent the flow?
2. What is the shortest sea path between them, and which chokepoints does it
   cross?
3. If one chokepoint is closed or partly avoided, what is the alternative path
   and which chokepoint loads change?

A few rules come from ship and canal geometry rather than from fitting: large
laden crude tankers do not use Panama, Sunda is shallow for laden VLCCs while
Lombok stays open, and long-haul crude from the Americas or West Africa to Asia
or from the Gulf to the Americas goes round the Cape instead of using the Suez
Canal. LNG carriers may use Panama and Sunda, with one calibrated Panama share.

The model uses a grid of sea cells and an explicit link across each named
chokepoint. It does not model ship size, canal tolls, port congestion or
politics. That simplicity is deliberate: the goal is a transparent baseline
that can be compared with published EIA flows and tested on a later disruption.

## Units and a worked conversion

The BACI trade files give quantities in tonnes. The EIA chokepoint tables use
million barrels per day (mb/d) for crude and billion cubic feet per day
(Bcf/d) for LNG. The conversions used throughout the project are

$$
1\ \mathrm{Mt\ crude} = 7.33\ \mathrm{million\ barrels},
\qquad
1\ \mathrm{Mt\ LNG} = 48.0\ \mathrm{Bcf\ of\ gas}.
$$

Take the 2024 `ARE -> THA` crude row after the quantity correction from
`data.md`: $q = 24.87$ Mt. The year 2024 has 366 days, so

$$
Q_{\mathrm{mb/d}}
= \frac{24.87\times 10^6 \times 7.33}{366\times 10^6}
= 0.498\ \mathrm{mb/d}.
$$

For LNG, 1 Mt/yr in 2024 is

$$
1\times \frac{48.0}{366} = 0.131\ \mathrm{Bcf/d}.
$$

These numbers are small enough to check with a calculator. The same formulas
are implemented in `supplyroutes.constants`.

## A worked chokepoint load by hand

Suppose, purely as an **illustrative** example, there are two seaborne crude
flows:

- flow A: 30 Mt/yr from the Gulf to East Asia, crossing Hormuz and Malacca;
- flow B: 20 Mt/yr from the Gulf to South Asia, crossing Hormuz only.

The chokepoint load of Hormuz is the sum of all flows whose route contains
Hormuz:

$$
L_{\mathrm{Hormuz}} = 30 + 20 = 50\ \mathrm{Mt/yr},
\qquad
L_{\mathrm{Malacca}} = 30\ \mathrm{Mt/yr}.
$$

If Hormuz closes and both flows have no sea bypass, both are lost from the sea
model and both chokepoint loads become zero. If Malacca closes and both flows
can use another Indonesian passage, Malacca becomes zero while Hormuz stays at
50 Mt/yr plus the length of the detour. This is why the model reports each
chokepoint separately: a closure changes both the route and the set of
chokepoints used.

## Red Sea avoidance in plain words

In 2024 many ships avoided the Red Sea and went around the Cape of Good Hope.
The model represents this with one share $p$ per product:

- find the non-Russian flows whose default route uses **both** Bab el-Mandeb
  and Suez and that have a Cape alternative (the **eligible** traffic $E$).
  Cargo loaded inside the Red Sea going east uses Bab el-Mandeb only and is not
  eligible; cargo from Yanbu going north uses Suez only;
- compute the default Bab load $B_0$ with no avoidance;
- take the EIA 2024 Bab flow as the target $B^\star$;
- set

$$
p = \min\left(1,\max\left(0,\frac{B_0 - B^\star}{E}\right)\right).
$$

The share $p$ of eligible traffic is then moved to the Cape route. For
example, if $B_0 = 300$ Mt/yr, $B^\star = 210$ Mt/yr and $E = 120$ Mt/yr, then
$p = (300-210)/120 = 0.75$: three quarters of eligible traffic takes the Cape.
The number 0.75 is an illustrative calculation; the fitted values from the
2024 baseline are in `01_sea_routes.md`. For 2022 and 2023 the avoidance share
is set to zero, because the pre-crisis baseline is the reference for those
years. If a fitted share reaches 0 or 1 the table reports it; in 2024 the LNG
share hits the upper bound of 1.

## What the model does not do

- It does not know which ships are available or what a canal costs.
- It does not create missing trade flows (for example, Iranian exports absent
  in 2023-2024 or incomplete Turkish imports).
- It does not model pipeline capacity; overland flows are simply removed from
  the sea network using explicit assumptions listed in `data.md`.
- It does not adjust port shares to make errors disappear.

## Code sketch

```python
from supplyroutes.constants import crude_mt_to_mbd, lng_mt_to_bcfd
from supplyroutes.seagraph import get_graph

print(crude_mt_to_mbd(24.87, 2024))   # 0.498...
print(lng_mt_to_bcfd(100.0, 2024))    # 13.11...
graph = get_graph()
route = graph.route("Ras Tanura", "Ningbo")
print(sorted(route.chokepoints))      # ['hormuz', 'malacca']
```

## Exercises

1. Convert 100 Mt/yr of crude in 2024 to mb/d using the formula above.
2. Convert 50 Mt/yr of LNG in 2024 to Bcf/d.
3. In the illustrative two-flow example, if flow A is rerouted away from
   Malacca but still crosses Hormuz, what are the new Hormuz and Malacca
   loads?

<details><summary>Short answers</summary>

1. $100\times 7.33/366 = 2.003$ mb/d.
2. $50\times 48.0/366 = 6.557$ Bcf/d.
3. Hormuz stays 50 Mt/yr; Malacca falls to 0 Mt/yr.

</details>
