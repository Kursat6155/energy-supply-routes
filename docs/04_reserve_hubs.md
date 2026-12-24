# Shared crude-reserve hubs: p-median and p-center

This page teaches facility location from a five-node hand example to exact
mixed-integer linear programming (MILP) and heuristics on the port network.
Prerequisites: `docs/00_basics.md`, `docs/01_sea_routes.md` and the API contract
in `docs/api.md`. All numbers come from files named `results/reserves_*`.

**p-median** minimises the import-weighted sum of sailing distances from the
chosen hubs to the discharge ports; **p-center** (import-weighted) minimises
the largest weighted hub-to-customer distance. Start with the five-node
example below, then read the formal definitions and the real 2024 results.

## Start here: worked five-node example by hand

Put five ports A, B, C, D and E on a line at positions 0, 2, 5, 9 and 10 km,
with crude import weights 4, 3, 2, 1 and 2 Mt/yr. The distance table is
$d(i,j)=|x_i-x_j|$. Choose $p=2$ hubs under the normal-route p-median
objective. For a pair $\lbrace u,v\rbrace$ the cost is

$$
F(\lbrace u,v\rbrace ) = \sum_{j} w_j \min(d(u,j), d(v,j)).
$$

For the best pair $\lbrace B,E\rbrace$: A pays $4\min(2,10)=8$, B pays 0, C pays
$2\min(3,5)=6$, D pays $1\min(7,1)=1$, and E pays 0; total $15$ Mt km/yr.
Checking all ten pairs by hand gives the table below.

| Hub pair | Cost (Mt km/yr) | Hub pair | Cost (Mt km/yr) |
| --- | ---: | --- | ---: |
| AB | 29 | AD | 16 |
| AC | 20 | AE | 17 |
| BC | 22 | BD | 16 |
| BE | **15** | CD | 31 |
| CE | 30 | DE | 65 |

The unique p-median optimum is $B,E$ with cost 15. The import-weighted p-center
for $p=2$ minimises $\max_j w_j \min(d(u,j),d(v,j))$; the minimum value is 8
and is tied by pairs AD, BD and BE (for example, A pays $4\times 2=8$ at BD).
The test file `tests/test_reserves.py` solves this five-node instance by brute
force, by the MILP solvers and by all four heuristics.

```python
from supplyroutes import reserves

problem = reserves.load_problem()  # cached 67 x 36 x 9 route table
median = reserves.solve_p_median(problem, p=3, basis="average")
center = reserves.solve_p_center(problem, p=3)
print(median["hubs"], median["cost"] / problem.total_weight_mt)
print(center["hubs"], center["cost"] / problem.total_weight_mt)
```

## The idea in plain words

A shared crude reserve is oil held at a port and refilled later. If a
chokepoint closes, ships can collect crude from a chosen hub instead of waiting
for a direct cargo from the original loading region. The question is **where to
put a small number of hubs** so that the sailing distance from hubs to the
discharge ports that import crude is small.

Two classical objectives answer two different worries:

- **p-median:** minimise the import-weighted sum of hub-to-customer distances.
  It cares about the average tonne of crude and is dominated by large import
  volumes such as China, Europe and India.
- **p-center (import-weighted):** minimise the largest import-weighted
  hub-to-customer distance. It cares about the worst-served customer and is
  more protective of small or remote importers. Weighting the distance by
  imports, $w_j d(i,j)$, puts large importers and small importers on one
  comparable scale; it is a modelling choice, not a probability.

The customer weights are 2024 seaborne crude imports at each discharge port
(36 ports, 1,962.4 Mt/yr in total) from
`supplyroutes.api.load_trade_matrix(2024, "crude")`. Candidate hubs are every
port in `supplyroutes.ports.PORTS` (67 ports: loading, discharge and shared).
Distances use `api.route_for_product(..., "crude", exporter=hub country,
importer=customer country, closed=scenario closure)`.

Nine closure scenarios are used: none, Hormuz, Malacca, Malacca+Sunda+Lombok,
Suez+Bab el-Mandeb, Hormuz+Suez+Bab el-Mandeb, Bosporus+Dardanelles, Danish
Straits and Panama. The scenario-average objective gives each closure **equal
weight, 1/9**. These are **equal weights, not probabilities**; no frequency of
future closures is claimed.

If a hub is inside a closed strait and cannot reach a customer, the route is
unreachable. For optimisation that pair is given a finite penalty distance of
40,000 km; unreachable import volume is also counted separately. Sensitivity to
the penalty is reported below.

## Method for the real instance

Let $S$ be a set of $p$ hubs, $s\in\lbrace 1,\dots,9\rbrace$ a scenario, $i$ a hub, $j$ a
customer, $w_j$ its import weight (Mt/yr), and $\tilde d_s(i,j)$ the crude-rule
sea distance with unreachable pairs set to 40,000 km. The scenario cost is

$$
f_s^{\mathrm{med}}(S)=\sum_j w_j \min_{i\in S}\tilde d_s(i,j),
\qquad
f_s^{\mathrm{cen}}(S)=\max_j w_j \min_{i\in S}\tilde d_s(i,j).
$$

The three p-median objectives are
$f_{\mathrm{norm}}=f_{\mathrm{none}}$ (normal routes),
$f_{\mathrm{avg}}=(1/9)\sum_s f_s$ (scenario average; each scenario keeps its
own nearest hub before averaging) and
$f_{\mathrm{worst}}=\max_s f_s$ (worst scenario). The p-center objective is
evaluated on normal routes, $f_{\mathrm{cen}}$, with the import weights inside
the maximum. Costs are in Mt km/yr; dividing by total imports gives an
equivalent import-weighted distance in km.

### Exact MILP

For p-median, binary $x_i$ opens a hub and continuous assignment $y_{s,i,j}$
assigns customer $j$ in scenario $s$ to open hub $i$:

$$
\min \sum_s \sum_{i,j} c_{s,i,j} y_{s,i,j} \quad\text{or}\quad \min t,
$$
subject to
$\sum_i y_{s,i,j}=1$, $\thickspace y_{s,i,j}\le x_i$, $\thickspace \sum_i x_i=p$, and for the
worst scenario $\sum_{i,j} c_{s,i,j} y_{s,i,j}\le t$ for every $s$, where
$c_{s,i,j}=w_j\tilde d_s(i,j)$ and the average case divides the objective by
9. For the import-weighted p-center on normal routes, the optimum is one of the
finite weighted distances $c_{0,i,j}$. A binary search over those candidates
solves a small set-cover MILP at each threshold: choose at most $p$ hubs so
that every customer is covered by a hub with $c_{0,i,j}\le$ threshold.

HiGHS is called through `scipy.optimize.milp`; the full grid of four
objectives and $p=1,\dots,5$ is solved with up to four processes. The
exact values were checked against enumeration of every design for $p=1,2$ and
$p=3$ (`results/reserves_bruteforce.csv`); the largest absolute difference is
below $10^{-9}$ Mt km/yr and the $p=3$ enumeration takes 0.07 s.

### Heuristics and evaluation metric

- **greedy:** add one hub at a time, each time the unused hub with lowest
  objective for the partial set. One deterministic run.
- **greedy + swap:** start from greedy and apply the best improving one-hub
  swap until no swap improves. One deterministic run.
- **tabu search:** start from a random $p$-hub set, evaluate all one-swap
  neighbours, forbid recently removed hubs for 7 iterations, accept the best
  allowed neighbour (aspiration if it beats the global best), stop after 8
  non-improving iterations or 24 iterations; 20 seeds.
- **genetic algorithm:** population 30, 40 generations, tournament size 3,
  union crossover truncated to $p$ hubs, mutation rate 0.25, two elites,
  10-generation patience; 20 seeds.

One "evaluation" is one hub-design objective calculation; neighbourhoods are
evaluated in vectorised arrays. Seeds are 0-19. The full per-seed table is
`results/reserves_heuristics_seeds.csv`; the summary is
`results/reserves_heuristics.csv`.

## Results on the 2024 port network

The exact optimal hubs and import-weighted distances are below
(`results/reserves_designs.csv`). Costs in Mt km/yr are the objective values;
`eq. km` divides by 1,962.4 Mt/yr.

<!-- table:designs_p3 -->
| Objective | p | Chosen hubs | Eq. km | Cost (Mt km/yr) | Solver s |
| --- | ---: | --- | ---: | ---: | ---: |
| median_normal | 1 | Singapore | 8992.99 | 17,647,885 | 0.08 |
| median_normal | 2 | Le Havre; Ningbo | 3487.10 | 6,843,105 | 0.04 |
| median_normal | 3 | Jamnagar; Le Havre; Ningbo | 2235.83 | 4,387,600 | 0.05 |
| median_normal | 4 | Houston; Jamnagar; Le Havre; Ningbo | 1853.39 | 3,637,100 | 0.04 |
| median_normal | 5 | Houston; Jamnagar; Los Angeles; Ningbo; Rotterdam | 1506.45 | 2,956,266 | 0.04 |
| median_average | 1 | Singapore | 10555.53 | 20,714,225 | 1.71 |
| median_average | 2 | Le Havre; Ningbo | 3679.03 | 7,219,738 | 0.71 |
| median_average | 3 | Jamnagar; Le Havre; Ningbo | 2363.74 | 4,638,612 | 0.54 |
| median_average | 4 | Houston; Jamnagar; Le Havre; Ningbo | 1981.30 | 3,888,112 | 0.63 |
| median_average | 5 | Houston; Jamnagar; Le Havre; Los Angeles; Ningbo | 1634.48 | 3,207,518 | 0.54 |
| median_worst | 1 | Kwinana | 13783.08 | 27,047,983 | 2.23 |
| median_worst | 2 | Le Havre; Ningbo | 4387.79 | 8,610,627 | 1.35 |
| median_worst | 3 | Jamnagar; Le Havre; Ningbo | 3136.52 | 6,155,122 | 1.38 |
| median_worst | 4 | Gdansk; Jamnagar; Le Havre; Ningbo | 2423.79 | 4,756,458 | 4.25 |
| median_worst | 5 | Gdansk; Houston; Jamnagar; Le Havre; Ningbo | 2041.35 | 4,005,958 | 3.80 |
| center_normal | 1 | Singapore | 927.26 | 1,819,663 | 0.03 |
| center_normal | 2 | Singapore; Ust-Luga | 723.83 | 1,420,456 | 0.03 |
| center_normal | 3 | Kaohsiung; New York; Sohar | 314.24 | 616,662 | 0.03 |
| center_normal | 4 | Arzew; New York; Sohar; Ulsan | 177.11 | 347,562 | 0.04 |
| center_normal | 5 | Arzew; Jamnagar; New York; Santos; Ulsan | 170.32 | 334,227 | 0.03 |

The p-median designs cluster around Asia and Europe, with Houston and Los
Angeles appearing for the Americas at larger $p$; the worst-scenario design
adds Gdansk to protect the Baltic under a Danish Straits closure. The
import-weighted p-center chooses a different pattern at $p=3$ (Kaohsiung, New
York, Sohar) and puts more weight on serving every importer's worst weighted
distance, which is why it does not simply repeat the p-median sites.

The map below uses the Natural Earth coastline and one panel for $p=3$. The
p-median hubs are the same under normal, average and worst-scenario objectives
(Jamnagar, Le Havre, Ningbo) and are marked with circles; the p-center hubs
(Kaohsiung, New York, Sohar) are marked with triangles.

![Shared reserve hubs for p = 3 on the Natural Earth coastline](img/reserve_hubs.png)

### Cost of robustness

Cross-evaluating each p-median design on every basis
(`results/reserves_robustness.csv`) shows where robustness is expensive. The
rows below give normal, average and worst-scenario equivalent distances (km)
and percentage regret above the optimum for that basis.

<!-- table:robustness -->
| p | Design basis | Normal km | Average km | Worst km | Normal regret % | Average regret % | Worst regret % |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | normal | 8993.0 | 10555.5 | 15188.5 | 0.0 | 0.0 | 10.2 |
| 1 | worst | 11405.0 | 12014.8 | 13783.1 | 26.8 | 13.8 | 0.0 |
| 2 | normal | 3487.1 | 3679.0 | 4387.8 | 0.0 | 0.0 | 0.0 |
| 2 | worst | 3487.1 | 3679.0 | 4387.8 | 0.0 | 0.0 | 0.0 |
| 3 | normal | 2235.8 | 2363.7 | 3136.5 | 0.0 | 0.0 | 0.0 |
| 3 | worst | 2235.8 | 2363.7 | 3136.5 | 0.0 | 0.0 | 0.0 |
| 4 | normal | 1853.4 | 1981.3 | 2754.1 | 0.0 | 0.0 | 13.6 |
| 4 | worst | 2178.6 | 2207.2 | 2423.8 | 17.5 | 11.4 | 0.0 |
| 5 | normal | 1506.5 | 1635.6 | 2418.4 | 0.0 | 0.1 | 18.5 |
| 5 | worst | 1796.2 | 1824.8 | 2041.4 | 19.2 | 11.6 | 0.0 |

At $p=1$ the normal-route design Singapore costs 10.2 % more than optimal
under the worst scenario, while the worst-scenario design Kwinana costs 26.8 %
more on normal routes. At $p=2$ and $p=3$ the same design is optimal on all
three bases (zero regret). At $p=4$ and $p=5$ the worst-scenario design adds
Gdansk and pays 17.5-19.2 % on normal routes, while the normal design loses
13.6-18.5 % in the worst scenario.

### Unreachable volume and penalty sensitivity

Unreachable volume is counted separately in `results/reserves_unreachable.csv`
(180 design-scenario rows; 37 positive). For the optimal designs, all hubs lie
outside closed straits, so most scenarios have zero unreachable volume. The
positive cases are customer ports behind a closed strait from every chosen hub:

| Scenario | Unreachable customers | Volume (Mt/yr) | Share of imports |
| --- | --- | ---: | ---: |
| Bosporus + Dardanelles | Constanta | 14.23 | 0.73 % |
| Danish Straits | Gdansk, Klaipeda (unless a Baltic hub is chosen) | 46.75 | 2.38 % |

A Baltic hub covers Gdansk and Klaipeda under a Danish closure: the worst-case
$p=4$ and $p=5$ designs choose Gdansk, and the $p=2$ p-center chooses Ust-Luga,
so those designs have zero Danish unreachable volume. Constanta stays
unreachable without a Black Sea hub; none of the optimal designs selects one.

The finite penalty changes both objective values and sometimes the chosen hubs
(`results/reserves_penalty_sensitivity.csv`). At low penalty a hub behind a
strait is cheap because an unreachable whole market is treated as a short
penalty distance; at 40,000 km the penalty is large enough to move the design
out of closed straits.

<!-- table:penalty -->
| Penalty km | Objective | p | Hubs | Eq. km | Max unreachable Mt/yr | Total unreachable Mt/yr |
| ---: | --- | ---: | --- | ---: | ---: | ---: |
| 1000 | median_average | 1 | Yanbu | 9220.75 | 1962.404 | 3985.792 |
| 5000 | median_average | 1 | Yanbu | 10123.45 | 1962.404 | 3985.792 |
| 20000 | median_average | 1 | Singapore | 10486.48 | 46.750 | 60.983 |
| 40000 | median_average | 1 | Singapore | 10555.53 | 46.750 | 60.983 |
| 80000 | median_average | 1 | Singapore | 10693.65 | 46.750 | 60.983 |
| 1000 | median_worst | 2 | Bilbao; Ningbo | 3769.96 | 46.750 | 60.983 |
| 5000 | median_worst | 2 | Bilbao; Ningbo | 3769.96 | 46.750 | 60.983 |
| 20000 | median_worst | 2 | Le Havre; Ningbo | 3911.34 | 46.750 | 60.983 |
| 40000 | median_worst | 2 | Le Havre; Ningbo | 4387.79 | 46.750 | 60.983 |
| 80000 | median_worst | 2 | Le Havre; Ningbo | 5340.70 | 46.750 | 60.983 |

Yanbu is attractive at a 1,000-5,000 km penalty despite losing the entire
market in the Suez+Bab el-Mandeb closure (and its Hormuz variant);
Bilbao;Ningbo is similarly replaced above 5,000 km. Between 20,000 and 80,000 km the chosen hubs are stable, so
40,000 km is not on a knife edge for these designs, but the objective rises
linearly with the penalty for the unreachable pairs.

### Heuristics versus the exact optimum

All 80 objective x $p$ summary rows are in `results/reserves_heuristics.csv`;
the table below shows $p=3$ (mean and worst gap over 20 seeds for random
heuristics, mean evaluations and mean time per run).

<!-- table:heuristics_p3 -->
| Objective | Heuristic | Runs | Mean gap % | Worst gap % | Mean evals | Mean time (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| center_normal | genetic | 20 | 2.97 | 7.34 | 454.2 | 7.21 |
| center_normal | greedy | 1 | 77.56 | 77.56 | 198.0 | 0.24 |
| center_normal | greedy_swap | 1 | 0.94 | 0.94 | 1158.0 | 1.58 |
| center_normal | tabu | 20 | 0.00 | 0.00 | 3082.6 | 4.86 |
| median_average | genetic | 20 | 3.73 | 14.01 | 769.2 | 12.41 |
| median_average | greedy | 1 | 27.39 | 27.39 | 198.0 | 0.27 |
| median_average | greedy_swap | 1 | 0.00 | 0.00 | 582.0 | 0.82 |
| median_average | tabu | 20 | 0.00 | 0.00 | 2074.6 | 3.40 |
| median_normal | genetic | 20 | 4.63 | 12.88 | 811.2 | 13.16 |
| median_normal | greedy | 1 | 20.88 | 20.88 | 198.0 | 0.26 |
| median_normal | greedy_swap | 1 | 0.00 | 0.00 | 582.0 | 0.93 |
| median_normal | tabu | 20 | 0.00 | 0.00 | 2074.6 | 3.40 |
| median_worst | genetic | 20 | 3.79 | 13.43 | 758.0 | 12.18 |
| median_worst | greedy | 1 | 32.30 | 32.30 | 198.0 | 0.25 |
| median_worst | greedy_swap | 1 | 0.00 | 0.00 | 582.0 | 0.82 |
| median_worst | tabu | 20 | 0.00 | 0.00 | 2084.2 | 3.39 |

Tabu search reaches the exact optimum in every one of the 20 objective x $p$
cases and all 20 seeds; greedy + swap does so except in center_normal at $p=3$
(0.94 % gap), and greedy alone is poor for p-center (up to 96 % at $p=5$)
because greedy additions cannot undo an early far customer choice. The genetic
algorithm is the weakest heuristic here: its mean gap reaches 26.1 % for
center_normal at $p=4$ and its worst seed gap reaches 88.6 %. At 67 candidates
and $p\le 5$ the exact MILP is fast enough (0.03-4.25 s per solve) that
heuristics are not needed for this size; they are useful as a check and for
larger instances.

### Larger synthetic instance (seeded, not real data)

To show scaling beyond 67 hubs, `results/reserves_synthetic.csv` uses a
clearly labelled seeded synthetic instance (seed 202612, 100 hubs, 60
customers, 9 scenarios, random geometry with scenario detours). The MILP for
$p=3$ average p-median has a 4 s time limit.

<!-- table:synthetic -->
| Method | Cost (synthetic units) | Gap to dual bound % | Evaluations | Time (s) |
| --- | ---: | ---: | ---: | ---: |
| MILP, 4 s time limit | 9,629,515 | 0.90 | - | 4.13 |
| greedy | 9,991,297 | 4.69 | 297 | 0.0005 |
| greedy_swap | 9,617,929 | 0.77 | 1461 | 0.0028 |
| tabu (seed 0) | 9,617,929 | 0.77 | 2911 | 0.0060 |
| genetic (seed 0) | 9,970,293 | 4.47 | 898 | 0.0160 |

After 4 s the MILP has an incumbent cost 9,629,515, a dual lower
bound 9,544,000 and a 0.89 % MIP gap; greedy + swap and tabu
find a slightly better feasible design (9,617,929) within 0.77 % of the dual
bound. This is a synthetic benchmark only, not a claim about real ports.

## Run times

From `results/reserves_summary.json` on the development machine, with the
cached route table already built: exact grid 6.9 s (20 solves, four
processes), brute-force checks $p=1,2,3$ 0.1 s total, penalty sensitivity 4.7 s
(eight extra MILPs), heuristics 5.7 s (840 rows), synthetic MILP 4.1 s, total
example 21.8 s. The one-time route table build takes about 5 minutes through
the public API and is stored in `results/reserves_route_matrix.npz`; examples
and tests load it.

## Assumptions and limitations

- **distance only:** the objective is sailing distance weighted by 2024 crude
  imports. It ignores storage construction and operating cost, politics,
  geology/site suitability, tank capacity, ship availability, port capacity,
  canal tolls/congestion and inventory turnover. Hubs are assumed to hold
  crude that is refilled later; the model does not simulate stock levels,
  drawdown or refilling.
- **Fixed demand and network.** Customer weights are 2024 seaborne imports from
  the 2024 routed matrix, not future demand; product rules are the crude
  rules of the API (Panama/Sunda crude closures and long-haul Suez exclusion),
  with no LNG hubs.
- **Scenarios and average.** The nine closures are a stated list; average-case
  weights are equal (1/9) and are not probabilities. Worst-case is the maximum
  over the nine.
- **Penalty for unreachable pairs.** The 40,000 km penalty is a modelling
  choice, not a physical distance; sensitivity at 1,000-80,000 km is shown, and
  unreachable volume is counted separately because a penalised objective alone
  hides lost supply.
- **p-center definition.** p-center is import-weighted and evaluated on normal
  routes only; changing to unweighted or to scenario-average p-center would
  change the hub choices.
- **Geometry and data.** Distances come from the 1-degree grid and explicit
  links of the sea graph, with the documented distance errors and port-share
  assumptions. The 2024 data do not include Iranian exports and contain other
  data-cleaning caveats; hub designs inherit those limitations.
- **Heuristics and synthetic case.** Tabu and genetic results depend on the
  stated budgets and seeds; the 100 x 60 synthetic instance is generated, not
  observed. MILP times depend on hardware and solver version.

## Exercises

1. In the five-node example, show why pair BE has cost 15 while AD has cost 16.
2. For $p=2$ in the real p-median results, why is the normal design also
   optimal for average and worst scenarios, while at $p=5$ the worst design
   differs from the normal design?
3. Using the penalty sensitivity table, explain why Yanbu is chosen at a
   1,000 km penalty but Singapore is chosen at 40,000 km.
4. Why does the $p=3$ import-weighted p-center choose Kaohsiung, New York and
   Sohar instead of the p-median hubs Jamnagar, Le Havre and Ningbo?

<details><summary>Short answers</summary>

1. BE: A 4x2=8, C 2x3=6, D 1x1=1, total 15. AD: B 3x2=6, C 2xmin(5,4)=8,
   E 2xmin(10,1)=2, total 16.
2. At $p=2$ the same two hubs Le Havre and Ningbo minimise every basis, so
   regret is zero. At $p=5$ the worst basis adds Gdansk to cover the Danish
   Straits closure while the normal basis prefers Los Angeles and Rotterdam;
   each design pays 17.9-19.2 % on the other basis (see robustness table).
3. At a low penalty the whole unreachable market is charged only 1,000 or
   5,000 km per tonne, making Yanbu's average cost attractive; at 40,000 km
   the unreachable volume dominates and Singapore, outside the closed
   straits, wins.
4. The p-center maximum is over import-weighted nearest distances. Large
   Asian, North American and Gulf customers dominate the worst weighted
   distance, pulling hubs toward remote high-weight markets rather than
   minimising the average tonne-kilometre as p-median does.

</details>
