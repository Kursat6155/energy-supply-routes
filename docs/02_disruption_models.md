# Disruption models: from frozen trade to shared shortage and least distance

This page is for a reader who has read `00_basics.md`, `data.md` and
`01_sea_routes.md` and wants the intermediate-to-advanced method: how the four
disruption models are defined, why each conserves mass, worked examples for
each, the conditional 2026 inputs, and the scenario closures. The results of
the 2026 test are in `03_the_2026_test.md`.

Prerequisites: basic algebra, the conversion constants in `00_basics.md`, and
the idea of a chokepoint load from `01_sea_routes.md`. The code is in
`src/supplyroutes/disruption.py`, `scenarios.py`, `exposure.py` and
`metrics.py`; tests are in `tests/test_disruption_models.py`,
`tests/test_scenarios.py` and `tests/test_exposure.py`.

## The question in plain words

A maritime chokepoint closes or is sharply reduced. What happens to the
tonnes of crude oil and LNG that used to pass it? A model has to answer three
questions:

1. How much export supply is still available at each loading port after the
   disruption? (A port inside a closed strait may lose everything; a pipeline
   bypass may move some crude to another port.)
2. Who receives the remaining supply? (M1 keeps each exporter's customers
   proportional; M2 shares the shortage globally through IPF; M3 reallocates
   by least tonne-miles within a redirection limit.)
3. Which chokepoints do the remaining ships cross, and how does that change
   the chokepoint flows?

All model comparisons are **changes**. For a model $M$, product $p$,
chokepoint $c$ and quarter $q$:

$$
\widehat{\Delta}_{M,p,c,q}
= L_{M,p,c,q}^{\mathrm{disrupted}} - L_{M,p,c,q}^{\mathrm{2024\ baseline}},
$$

and the observed EIA change is

$$
\Delta^{\mathrm{EIA}}_{p,c,q}
= \mathrm{EIA}_{p,c,q} - \frac{1}{n}\sum_{r\in\lbrace 2Q25,3Q25,4Q25\rbrace }
\mathrm{EIA}_{p,c,r},
$$

where the mean skips blank cells (EIA prints "-") and a blank target remains
missing, never zero. Errors are $\widehat{\Delta}-\Delta^{\mathrm{EIA}}$.
The test is **conditional**: residual Hormuz flows are observed 2026 inputs,
the 2.6 mb/d bypass is the pre-crisis EIA June 2025 figure, and the 4.7 mb/d
bypass is the EIA figure from the page updated 3 March 2026, after the
disruption began. The 2026 numbers were known when the models were written,
so this is a retrospective test, not a blind forecast. The long-haul Suez
rule was added after seeing the 2022-2023 mismatch, so those years are not an
independent check for Suez, Bab el-Mandeb and the Cape.

## Start here: three small worked examples

The three allocation rules are easier to see on tiny numbers before looking
at the equations. All numbers below are illustrative examples, not results.

### Frozen trade (M1) by hand

An exporter has baseline sales of 70 to X and 30 to Y (total 100), and two
loading ports A and B with 60 and 40. A disruption leaves port A with 20 and
port B with 40 (total 60, a 40 % loss). Customer shares stay 70/30, and each
port's supply is spread over customers in the same share:

- A to X: $20\times 0.7=14$; A to Y: $20\times 0.3=6$;
- B to X: $40\times 0.7=28$; B to Y: $40\times 0.3=12$.

Total X receives 42 (was 70), Y receives 18 (was 30), total 60 = 100 - 40.
The test `test_m1_pro_rata_small_hand_example` checks exactly these numbers.

### Shared shortage (M2) by hand

Take a $2\times2$ matrix starting from all ones, row targets $(3,1)$ and
column targets $(2,2)$.

1. Row scale: multiply row 1 by $3/2$ and row 2 by $1/2$:
   $\begin{pmatrix}1.5&1.5\\0.5&0.5\end{pmatrix}$.
2. Column scale: both columns already sum to 2, so the matrix is unchanged.
3. Row and column sums equal the targets, so the result is
   $\begin{pmatrix}1.5&1.5\\0.5&0.5\end{pmatrix}$.

The test `test_ipf_small_hand_example_and_mass_balance` checks this matrix.

### Least-distance reallocation (M3) by hand

Two loading rows A and B supply 10 each; importers X and Y demand 10 each.
Costs per Mt are $c_{AX}=1$, $c_{AY}=5$, $c_{BX}=4$, $c_{BY}=2$. The cheapest
solution sends A to X and B to Y: $x_{AX}=10$, $x_{BY}=10$, objective
$10\times1+10\times2=30$; the crossed solution costs $10\times5+10\times4=90$.
If a lower bound forces $x_{AY}\ge3$, the least-cost solution becomes
$x_{AY}=3$, $x_{AX}=7$, $x_{BX}=3$, $x_{BY}=7$, with objective
$7+15+12+14=48$. The test `test_lp_versus_hand_solution_and_lower_bounds`
checks both the unconstrained and lower-bounded solutions, and a shortage case
where total supply is 10 and demand 16 gives shortage exactly 6.

## Conditional 2026 inputs used

The baseline is the cleaned 2024 BACI trade routed by the baseline rules. All
model quantities are Mt/yr on the 2024 day basis (366 days); native EIA inputs
are converted with the same constants: crude $7.33$ barrels per tonne, LNG
$48.0$ Bcf per Mt. The 2026 inputs are observed EIA flows used as inputs, not
model outputs:

- Residual Hormuz flow still passing the strait:
  - 2Q26: $3.8$ mb/d crude and $0.8$ Bcf/d LNG;
  - 3Q26: $7.3$ mb/d crude and $1.4$ Bcf/d LNG.
- Pipeline bypass of crude oil, two cases:
  - **2.6 mb/d** (EIA, June 2025): the pre-crisis input, shown first;
  - **4.7 mb/d** (EIA page updated 3 March 2026): a case with after-the-fact
    information, shown after the 2.6 case.
- No LNG bypass exists.
- Bypass split rule: UAE spare is the $1.8$ mb/d pipeline capacity minus the
  model's 2024 Fujairah crude loading (not below zero); the rest goes to Saudi
  Arabia. Bypassed crude loads at the bypass port (Yanbu for Saudi Arabia,
  Fujairah for the UAE), so Yanbu-to-Asia adds to Bab el-Mandeb traffic.
- The residual Hormuz flow is shared among Gulf exporters in proportion to
  their baseline Hormuz flow. Who actually passed is not in our data; EIA and
  press reporting on individual exporters is not used. This is an assumption.

| Parameter | Value | Basis |
| --- | --- | --- |
| 2024 day basis | 366 days | stated conversion year (2024 is a leap year) |
| Crude / LNG conversions | 7.33 bbl/t; 48.0 Bcf/Mt | stated in `00_basics.md` and code |
| 2024 Fujairah crude loading | 55.37 Mt/yr = 1.109 mb/d | 2024 baseline model routed flows |
| UAE Fujairah pipeline capacity | 1.8 mb/d | bypass rule |
| UAE spare | 0.691 mb/d (34.51 Mt/yr) | max(0, 1.8 - Fujairah loading) |
| 2Q26 residual Hormuz crude | 3.8 mb/d (189.74 Mt/yr) | EIA 2Q26 observed input |
| 2Q26 residual Hormuz LNG | 0.8 Bcf/d (6.10 Mt/yr) | EIA 2Q26 observed input |
| 3Q26 residual Hormuz crude | 7.3 mb/d (364.50 Mt/yr) | EIA 3Q26 observed input |
| 3Q26 residual Hormuz LNG | 1.4 Bcf/d (10.67 Mt/yr) | EIA 3Q26 observed input |
| Calibrated Red Sea avoidance, crude | 0.871 | calibrated on EIA Bab el-Mandeb 2024 |
| Calibrated Red Sea avoidance, LNG | 1.000 | calibrated on EIA Bab el-Mandeb 2024 (upper bound hit) |
| Calibrated Panama LNG share | 0.907 | calibrated on EIA 0.3 Bcf/d Panama 2024 |

<!-- table:inputs_2026 -->
| Product | Quarter | Bypass case (mb/d) | Residual Mt/yr | Bypass used Mt/yr | Lost supply Mt/yr | World availability |
| --- | --- | --- | --- | --- | --- | --- |
| crude | 2Q26 | 2.6 | 189.74 | 129.82 | 345.53 | 0.824 |
| crude | 2Q26 | 4.7 | 189.74 | 233.38 | 241.98 | 0.877 |
| crude | 3Q26 | 2.6 | 364.50 | 129.82 | 170.77 | 0.913 |
| crude | 3Q26 | 4.7 | 364.50 | 160.26 | 140.33 | 0.928 |
| lng | 2Q26 | no bypass | 6.10 | 0.00 | 64.62 | 0.822 |
| lng | 3Q26 | no bypass | 10.67 | 0.00 | 60.05 | 0.835 |

The residual and bypass rules keep the total available supply at the 2024
level outside the Gulf (no spare non-Gulf capacity is assumed). This is a
limitation: in reality higher non-Gulf output, demand response and stock draws
can cushion a loss. World demand in M1-M3 falls by exactly the lost supply.

### Red Sea avoidance in the disruption models

The main run keeps the 2024 calibrated Red Sea avoidance share (crude
$0.871$, LNG $1.000$) and the calibrated Panama LNG share $0.907$. The stated
alternative sets Red Sea avoidance to zero for both products while keeping
the Panama LNG share. Both runs are reported; neither is chosen after seeing
the result.

## Persistence (M0)

For every chokepoint and product, M0 predicts the 2025 average unchanged:

$$
\widehat{\Delta}^{\mathrm{M0}}_{p,c,q}=0.
$$

It is the naive benchmark against which every other model is scored. Its MAE
is the mean absolute observed EIA change; a model ratio to M0 above 1 means
the model is worse than doing nothing.

## Frozen trade (M1)

M1 freezes the 2024 trade relationships and reroutes the ships that remain.
For each product, let $H_e$ be exporter $e$'s 2024 baseline Hormuz flow,
$N_{e,p}$ its non-Hormuz flow at loading port $p$, and $H_{e,p}$ its Hormuz
flow at $p$. With residual Hormuz flow $R$ in mass units and bypass
$b_{e,p}$ (zero except Yanbu/Fujairah for crude):

$$
r_e = R\thinspace \frac{H_e}{\sum_{e'} H_{e'}},
\qquad
S'_{e,p} = N_{e,p} + H_{e,p}\frac{r_e}{H_e} + b_{e,p}.
$$

Bypass use is capped by the exporter's lost Hormuz export
$\max(0,H_e-r_e)$, so the model cannot create supply beyond 2024 exports.
Each Gulf exporter's remaining total $V'_e=\sum_p S'_{e,p}$ is spread over
its 2024 customers pro rata:

$$
q'_{e,i}=q_{e,i}\thinspace \frac{V'_e}{V_e},
\qquad
q'_{e,p,i}=S'_{e,p}\thinspace \frac{q_{e,i}}{V_e}.
$$

Non-Gulf exporters keep their 2024 flows exactly. Each resulting flow is
routed on the shortest available sea path, including the calibrated avoidance
and Panama splits. Lost supply is $\sum_e (V_e - V'_e)$ and total shipped mass
equals $V_{\mathrm{base}}-\mathrm{lost}$; nobody finds a replacement supplier.
The worked example above shows the same pro-rata rule on four small flows.

## Shared shortage (M2): iterative proportional fitting

M2 starts from the 2024 exporter-by-importer trade matrix $A^{(0)}$ (or, in
the component-aware scenario version, the 2024 loading-row by
importer-discharge-port matrix). It iteratively rescales rows and columns to
new row totals $s_i$ (new supply) and new column totals $d_j$ (importer demand
scaled by world availability $\lambda$):

$$
A^{(k+1/2)}_{ij}=A^{(k)}_{ij}\frac{s_i}{\sum_{j'}A^{(k)}_{ij'}},
\qquad
A^{(k+1)}_{ij}=A^{(k+1/2)}_{ij}\frac{d_j}{\sum_{i'}A^{(k+1/2)}_{i'j}}.
$$

For the 2026 test, $\lambda=(\sum_i s_i)/(\sum_i s_i^{(0)})$ so total demand
falls by exactly lost supply. The 2024 matrix has structural zeros; a tiny
floor $10^{-8}$ Mt is added to zero cells so that the iteration can place the
very small residual when a row's 2024 customers cannot absorb its scaled
demand. This adds less than $0.001$ Mt in the tested cases and is reported as
a numerical assumption. The resulting exporter totals are split over ports by
each exporter's post-disruption port supply shares and over discharge ports by
the 2024 importer discharge shares. The worked $2\times2$ example above is the
same row-column rescaling.

For scenarios, closures can split the sea graph into disconnected components
(for example the Black Sea when the Turkish Straits close, or the Baltic when
the Danish Straits close). The code therefore runs IPF inside each connected
sea component using the 2024 internal cells and new row/column totals scaled
by that component's availability $\min(1,S_k/D_k)$; surplus supply in a
component with more supply than local demand is trapped and counted as lost,
while a component with no supply cannot meet its demand. In a single connected
market this is exactly the global IPF above. The 2026 test has one main
component plus isolated Gulf loading ports, so the two definitions agree
there.

## Least-distance reallocation (M3): linear programme

M3 is a linear programme solved with HiGHS through `scipy.optimize.linprog`.
Rows $i$ are loading rows, columns $j$ importers, supplies $s_i$, demands
$d_j$, and costs $c_{ij}$ are expected route distances in km (weighted over
the importer's discharge ports and calibrated avoidance/Panama variants).
Variables $x_{ij}\ge0$ are Mt shipped, plus a shortage variable $\sigma_j\ge0$
per importer:

$$
\min_{x,\sigma}\ \sum_{i,j} c_{ij}x_{ij} + P\sum_j \sigma_j
$$

subject to

$$
\sum_j x_{ij}=s_i,
\qquad
\sum_i x_{ij}+\sigma_j=d_j,
$$

with $P=10^9$ (a large shortage penalty). For the 2026 run $d_j$ is the
baseline 2024 importer total, so total shortage equals lost supply exactly;
supply rows use the new 2026 supply totals. Disrupted (Hormuz-dependent)
baseline flows can be reallocated freely. Each undisrupted baseline flow
$b_{ij}$ may lose at most a share $\theta$ to other destinations:

$$
x_{ij}\ge (1-\theta)b_{ij}
$$

for baseline cells whose loading row does not use Hormuz. The reported band is
$\theta\in\lbrace 0,0.25,0.5,1\rbrace$; $\theta$ is not fitted. M3's own 2024 baseline is
the same LP with 2024 supplies and demands and all baseline cells bounded by
$(1-\theta)b_{ij}$; at $\theta=0$ it reproduces the 2024 baseline exactly.
The worked LP above shows the same cost minimisation and lower-bound logic.

## M1-M3 mass balance

For every model, every shipped flow is positive and the sum of shipped mass
equals the new available supply. M1 and M2 have total shipped mass equal to
the 2024 total minus lost supply; M3 has shortage $\sum_j\sigma_j$ equal to
that same lost supply. The code checks this in the tests. No model invents
Iranian exports (absent in 2023-2024 BACI), patches incomplete Turkish imports
or creates non-Gulf spare capacity.

## Scenario closures (full closure, no bypass) and exposure metrics

Scenarios apply a closure set to the 2024 baseline with the calibrated
avoidance/Panama shares. Every main scenario is a **full closure, no bypass**,
with **zero residual flow**; one supplementary Hormuz row in the results and
in `03_the_2026_test.md` adds a 4.7 mb/d crude pipeline bypass with zero
residual flow. Turkish Straits and Danish Straits closures leave local sea
components with their own loading and discharge ports (Novorossiysk-Constanta
and Primorsk/Ust-Luga-Gdansk/Klaipeda respectively); the component-aware M2
handles this explicitly, while M1 reroutes every reachable frozen flow and
loses the rest.

**Model note for the Danish and Turkish Straits.** In M2, the Baltic
component assumes Baltic EU buyers take the Russian crude trapped in the
Baltic, and the Black Sea component assumes Black Sea EU buyers take Russian
crude trapped there. The EU has banned most seaborne Russian crude imports
since December 2022, so the M2 allocation for those two closures is
unrealistic. Use **Frozen trade (M1)** for the Danish Straits and Turkish
Straits; M2 is kept in the result files only for completeness.

<!-- table:scenario_definitions -->
| Scenario | Closed chokepoints | Description |
| --- | --- | --- |
| hormuz | hormuz | Strait of Hormuz closed: full closure, no bypass (all Gulf loading ports isolated) |
| malacca_open | malacca | Strait of Malacca closed: full closure, no bypass; Sunda and Lombok open (crude still avoids Sunda by rule) |
| malacca_all_closed | lombok, malacca, sunda | Strait of Malacca, Sunda and Lombok closed: full closure, no bypass |
| suez_bab | bab_el_mandeb, suez | Suez Canal and SUMED pipeline, Bab el-Mandeb closed: full closure, no bypass |
| hormuz_bab | bab_el_mandeb, hormuz | Strait of Hormuz and Bab el-Mandeb closed: full closure, no bypass (Suez Canal and SUMED pipeline open) |
| turkish_straits | bosporus, dardanelles | Bosporus and Dardanelles (Turkish Straits) closed: full closure, no bypass |
| danish_straits | danish_straits | Danish Straits closed: full closure, no bypass |
| panama | panama | Panama Canal closed: full closure, no bypass |
| hormuz_bypass47 | hormuz | Strait of Hormuz closed with a 4.7 mb/d crude pipeline bypass and zero residual Hormuz flow (crude only; LNG has no bypass) |

For a scenario, model and region, `exposure.py` computes:

- **exposed share**: share of baseline seaborne imports whose baseline
  modelled route uses at least one closed chokepoint, weighting avoidance and
  Panama route variants by their shares;
- **volume lost**: baseline imports minus scenario imports (Mt/yr), and
  `lost_share` = lost / baseline;
- **extra tonne-miles**: $\sum_f q_f^{\mathrm{Mt}}\times
  (d_f^{\mathrm{scenario}}-d_f^{\mathrm{baseline}})\times 10^6\times0.621371$,
  where $d$ is the expected route distance for the same product/port query;
- **supplier HHI**: $\sum_e (q_e/\sum_{e'}q_{e'})^2$ on seaborne imports by
  exporter (range 0 to 1), baseline and scenario;
- **days of cover**: EIA 4Q25 strategic stocks (million barrels) divided by
  lost crude imports in mb/d. EIA publishes no single EU-27 figure, so it is
  n/a for EU-27; the EIA China figure includes commercial stocks, so
  countries are not directly comparable.

EU-27 imports exclude intra-EU trade: a flow with both exporter and importer
in the EU-27 is omitted from EU-27 baselines, exposure, lost volume, extra
tonne-miles and HHI. USA shares cover seaborne imports only and exclude
overland Canadian crude. Combined `both` rows in the output CSV add crude and
LNG tonnes; they are a mass aggregate, not an energy-equivalent aggregate, and
the heat map uses separate crude and LNG panels instead.

## Exercises

1. In the M1 worked example above, what are X's and Y's received totals if
   port A keeps 10 and port B keeps 30 (total 40)?
2. Starting from the $2\times2$ all-ones matrix, what is the IPF result for
   row targets $(4,2)$ and column targets $(3,3)$?
3. In the M3 worked LP, suppose the cost of B-to-Y rises to 10 while all other
   costs stay as before. What is the new optimal assignment?
4. Why does the 2026 Hormuz residual flow not count as a successful model
   prediction?

<details><summary>Short answers</summary>

1. Customer shares stay 70/30; A gives 7 to X and 3 to Y, B gives 21 to X
   and 9 to Y, so X receives 28 and Y receives 12 (total 40).
2. Row scaling multiplies the all-ones row by $4/2=2$ and $2/2=1$, giving
   row 1 $(2,2)$ and row 2 $(1,1)$; both columns already sum to 3, so the
   result is $\begin{pmatrix}2&2\\1&1\end{pmatrix}$.
3. With B-to-Y cost 10, the original assignment costs $10\times1+10\times10=110$,
   while the crossed assignment A-to-Y and B-to-X costs $10\times5+10\times4=90$,
   so the crossed assignment is optimal at 90.
4. Because the residual Hormuz flow is an observed input (3.8 mb/d in 2Q26,
   7.3 mb/d in 3Q26); the model is told it, so Hormuz is excluded from MAE,
   ratios and sign hits. The test is conditional on how much still passes
   Hormuz.

</details>
