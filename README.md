# Energy Supply Routes: Oil and LNG Flows When a Chokepoint Closes

An open-data Python package for maritime routing, chokepoint flow scenarios and shared reserve-hub location for crude oil and LNG.

[![CI](https://github.com/Kursat6155/energy-supply-routes/actions/workflows/ci.yml/badge.svg)](https://github.com/Kursat6155/energy-supply-routes/actions/workflows/ci.yml)
[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)

## Question and main result

If a maritime chokepoint closes, where do crude oil and LNG flows go, who loses supply, and how well does a simple open-data model predict it? The disruption of the Strait of Hormuz in 2026 allows a real test.

- **Crude oil:** given how much oil still passes Hormuz, a model that only re-routes existing trade has about half the error of assuming that nothing changes elsewhere (ratio 0.48).
- **LNG:** the gain is smaller (ratio 0.58 to 0.67) for two of the three models; the least-distance model can be worse than assuming no change (0.78 to 1.33). Every model misses the large rise in LNG around the Cape of Good Hope.
- **Shared reserves:** for three crude storage hubs, Jamnagar, Le Havre and Ningbo minimise sailing distance in normal conditions, on average over nine scenarios and in the worst scenario.

This is a retrospective, conditional test: the 2026 figures were known when the model was written, the remaining Hormuz flow is an input, and much of the gain at the Strait of Malacca follows from that input. Six chokepoints and two quarters are few data points.

![2Q26 predicted versus observed chokepoint changes](docs/img/disruption_2026_predicted_vs_observed.png)

**Small result table (calibrated avoidance, pooled 2Q26 and 3Q26, Hormuz
excluded).** Ratios below 1 beat no change (Persistence, M0); M3 rows give
the full range over theta = 0, 0.25, 0.5, 1 (theta is not selected). See
`docs/03_the_2026_test.md` for all models and both avoidance runs.

<!-- table:readme_results -->
| Product | Bypass case | Model | MAE | Ratio to Persistence (M0) | Leave-one-chokepoint-out range |
| --- | --- | --- | ---: | ---: | --- |
| Crude oil | 2.6 mb/d (June 2025, pre-crisis) | Frozen trade (M1) | 0.716 | 0.480 | 0.403 to 0.732 |
| Crude oil | 2.6 mb/d (June 2025, pre-crisis) | Shared shortage (M2) | 0.754 | 0.505 | 0.454 to 0.607 |
| Crude oil | 2.6 mb/d (June 2025, pre-crisis) | Least-distance reallocation (M3), all theta | 0.694 to 0.915 | 0.465 to 0.614 | 0.339 to 1.098 |
| Crude oil | 4.7 mb/d (3 March 2026, after-the-fact) | Frozen trade (M1) | 0.709 | 0.475 | 0.407 to 0.622 |
| Crude oil | 4.7 mb/d (3 March 2026, after-the-fact) | Shared shortage (M2) | 0.781 | 0.524 | 0.478 to 0.670 |
| Crude oil | 4.7 mb/d (3 March 2026, after-the-fact) | Least-distance reallocation (M3), all theta | 0.712 to 0.788 | 0.477 to 0.528 | 0.302 to 0.790 |
| LNG | no bypass | Frozen trade (M1) | 0.987 | 0.673 | 0.342 to 1.286 |
| LNG | no bypass | Shared shortage (M2) | 0.851 | 0.580 | 0.407 to 0.943 |
| LNG | no bypass | Least-distance reallocation (M3), all theta | 1.141 to 1.952 | 0.778 to 1.331 | 0.469 to 1.783 |

Failures stated plainly: Cape of Good Hope LNG is missed by every model
(observed +3.27 Bcf/d in 2Q26, models about -1.6 to +0.1 Bcf/d); the
leave-one-chokepoint-out range crosses 1 for Frozen trade (M1) LNG and for
several Least-distance reallocation (M3) settings; Persistence (M0) matches or
beats the models at Danish Straits crude (MAE 0.20 mb/d) and Dardanelles crude
(0.25 mb/d), and ties at Suez Canal and SUMED pipeline LNG. The Cape LNG miss
is consistent with Asian buyers replacing Gulf LNG with Atlantic cargoes, which
M1 excludes by design and M2/M3 miss because non-Gulf supply is fixed and
allocation ignores price.

📄 **Project poster:** [PDF](docs/poster/poster.pdf) · [PNG](docs/poster/poster.png), a one-page summary of motivation, method, results and limitations.

## Why

The repository builds a transparent, reproducible baseline from open trade and
chokepoint data: a sea grid from Natural Earth land polygons, cleaned CEPII
BACI trade assigned to loading and discharge ports, product rules based on
vessel and canal geometry, and no tuned shares beyond the stated 2024
calibration. It then asks three questions with the same routing layer:

1. How closely does the 2022-2024 baseline reproduce EIA chokepoint flows?
2. Given the observed 2026 residual Hormuz flow and bypass cases, where do
   flows go and how large are the errors?
3. Where could a small number of shared crude-reserve hubs be located if the
   objective is sailing distance only?

## Shared reserve hubs at p = 3

Under the 2024 seaborne crude import weights, all three p-median objectives
(normal routes, equal-weight scenario average and worst scenario) choose the
same three hubs at p = 3: **Jamnagar, Le Havre and Ningbo**. The
import-weighted p-center chooses **Kaohsiung, New York and Sohar** instead.
See Assumptions and limitations for what a distance-only design omits.

![Shared reserve hubs for p = 3 on the Natural Earth coastline](docs/img/reserve_hubs.png)

## What losing Hormuz means for six importers

Full-closure, no-bypass scenario on the 2024 baseline with calibrated
avoidance. Frozen trade (M1) freezes 2024 customers; Shared shortage (M2)
shares the shortage through IPF. Values are shares of seaborne imports lost.
Regional coverage and stock caveats are in Assumptions and limitations.

<!-- table:readme_hormuz -->
| Region | Crude lost share: Frozen trade (M1) | Crude lost share: Shared shortage (M2) | LNG lost share: Frozen trade (M1) | LNG lost share: Shared shortage (M2) | Crude days of cover (4Q25, M1) |
| --- | ---: | ---: | ---: | ---: | ---: |
| EU-27 | 13.8% | 36.4% | 10.3% | 19.5% | n/a |
| China | 40.1% | 33.9% | 25.2% | 19.5% | 376.1 |
| United States | 20.9% | 33.9% | 0.0% | 19.5% | 734.3 |
| India | 41.2% | 33.9% | 53.8% | 19.5% | 10.5 |
| Japan | 76.3% | 33.9% | 5.8% | 19.5% | 147.3 |
| South Korea | 64.4% | 33.9% | 20.2% | 19.5% | 44.7 |

## Reading path

Start with the basics and data, then the routing and disruption methods, then
the results and the reserve-hub problem. Every page teaches from a plain
worked example to the advanced method on real data.

1. [docs/00_basics.md](docs/00_basics.md) - chokepoint flows, units and a worked conversion.
2. [docs/data.md](docs/data.md) - sources, quantity cleaning, LNG exclusions and overland
   assumptions.
3. [docs/01_sea_routes.md](docs/01_sea_routes.md) - grid, Dijkstra from scratch, distance validation
   and the 2022-2024 baseline.
4. [docs/02_disruption_models.md](docs/02_disruption_models.md) - worked M1/M2/M3 examples, models, inputs
   and scenario closures.
5. [docs/03_the_2026_test.md](docs/03_the_2026_test.md) - one-page summary, conditional 2026 results,
   exposure and limitations.
6. [docs/04_reserve_hubs.md](docs/04_reserve_hubs.md) - five-node example, MILP, heuristics and hub
   results.
7. [docs/api.md](docs/api.md) - stable public API reference.

Prerequisites: basic Python and secondary-school algebra for the beginner
pages; familiarity with matrices and linear programming for `02` and `04`.

## Install

Python 3.10 or newer is required.

```bash
pip install git+https://github.com/Kursat6155/energy-supply-routes
```

For development, clone the repository and run:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
```

## Quickstart

The installed package includes the raw data and runtime route caches. This
snippet runs from any directory:

```python
from supplyroutes import api, reserves

matrix = api.load_trade_matrix(2024, "crude")
print(round(matrix.total_seaborne_mt, 1), round(matrix.overland_mt, 1))

route = api.route_for_product(
    "Ras Tanura", "Ningbo", "crude", exporter="SAU", importer="CHN"
)
print(round(route.distance_km), sorted(route.chokepoints))

problem = reserves.load_problem()
design = reserves.solve_p_median(problem, 3, "normal")
print(design["hubs"])
```

Expected output is a 2024 seaborne crude total of about 1962.4 Mt with
overland flows separated, a 10969 km route through Hormuz and Malacca, and
the three p = 3 hubs Jamnagar, Le Havre and Ningbo.

## Features

- Maritime grid graph from Natural Earth 1:50m land polygons with explicit
  named chokepoint links and no Arctic shortcut.
- 41 loading and 36 discharge ports, product routing rules, cached routes for
  the standard closure sets, and distance validation against `searoute`
  (median absolute error 1.51 %).
- BACI cleaning with value-weighted unit-value rules, explicit LNG exclusions,
  overland and port-share assumptions, and a 2022-2024 baseline compared with
  EIA chokepoint flows.
- Disruption models M0-M3 (persistence, frozen trade, IPF shared shortage and
  least-distance LP), conditional 2026 test, scenario closures, exposure
  metrics and figures.
- Exact p-median and p-center MILP for shared crude-reserve hubs, brute-force
  checks for p up to 3, four heuristics, a seeded synthetic scaling case, and
  tests for mass balance, avoidance, symmetry, hand solutions and solver
  agreement.

## Assumptions and limitations

- **Conditional and retrospective, with Hormuz as an input.** The 2026 EIA
  numbers were known when the models were written; residual Hormuz flows are
  observed inputs, the 2.6 mb/d bypass is from June 2025 (pre-crisis), the
  4.7 mb/d bypass is from the EIA page updated 3 March 2026 (after-the-fact),
  and the long-haul Suez rule was added after seeing the 2022-2023 mismatch,
  so those years are not an independent check for Suez Canal and SUMED
  pipeline, Bab el-Mandeb and the Cape. Hormuz is excluded from MAE, ratios
  and sign hits; who actually passed is not in the data, so the residual is
  shared among Gulf exporters pro rata.
- **Fixed supply and demand.** M1-M3 hold supply outside the Gulf at its 2024
  level and model no demand response, stock draws, spare non-Gulf capacity or
  sanctions; world demand falls by exactly the lost supply.
- **Scenario closures and data gaps.** Scenario closures are full closure, no
  bypass, with zero residual flow (one supplementary Hormuz row uses a 4.7
  mb/d crude bypass). Closing Malacca, Sunda and Lombok loses no volume only
  because longer routes exist; the extra distance is 35.3 % and
  7.20 x 10^12 tonne-km (about 7.2 trillion tonne-km) for crude. Iranian crude
  exports are absent from 2023-2024 BACI, Turkish imports are visibly
  incomplete and flagged rather than patched, BACI LNG totals are lower than
  EIA flows, EIA warns that AIS data for Hormuz are especially unreliable after
  February 2026, and EIA blanks are missing, never zero.
- **Graph and port assumptions.** 1-degree grid with 0.2-degree land checks, no
  canal capacity, tolls or queueing; port shares and most overland splits are
  assumptions except the Saudi split tied to EIA Today in Energy 65504.
- **Danish and Turkish Straits M2.** Shared shortage (M2) assumes EU buyers
  take Russian crude trapped inside the strait; the EU has banned most
  seaborne Russian crude imports since December 2022, so Frozen trade (M1) is
  used for those closures.
- **Distance-only hubs.** Hub locations ignore storage cost, geology, politics,
  tank capacity, ship availability and inventory turnover; scenario-average
  hub weights are equal (1/9), not probabilities; the synthetic larger case is
  seeded and labelled synthetic.
- **Regional exposure.** USA shares exclude overland Canadian crude, EU-27
  excludes intra-EU trade, and combined crude+LNG tonnes in the CSV are a mass
  aggregate, not an energy-equivalent aggregate. Days of cover use EIA 4Q25
  strategic stocks; EU-27 has no single EIA figure, and China's figure includes
  commercial stocks.

Full details, worked examples and exercises are in `docs/`.

## Data sources and licences

- **CEPII BACI HS22 V202601**, files `energy_2022.csv`, `energy_2023.csv`,
  `energy_2024.csv`, rows for HS 270900 (crude) and 271111 (LNG), distributed
  under the Etalab Open Licence 2.0. Cite Gaulier, G. and Zignago, S. (2010),
  *BACI: International Trade Database at the Product-Level*, CEPII Working
  Paper 2010-23.
- **U.S. Energy Information Administration (EIA)**, chokepoint and strategic
  inventory tables transcribed by hand from EIA pages, public domain, with
  source URLs and dates in each row (`data/raw/eia_*.csv`). The 2022-2024
  annual values support the baseline; 2025-2026 values support the conditional
  test.
- **Natural Earth 1:50m land**, `ne_50m_land.zip`, public domain.

See `data/README.md` for the data licence notes. The package code is MIT
licensed (`LICENSE`).

## Project structure

```text
energy-supply-routes/
├── data/raw/                  # untouched BACI, EIA and Natural Earth inputs
├── docs/                      # teaching pages, API reference, figures and poster
├── examples/                  # scripts that generate results and figures
├── results/                   # generated CSV, JSON and route caches
├── src/supplyroutes/          # package source
├── tests/                     # pytest suite
├── tools/check_readme.py      # checks documented numbers against results
├── CHANGELOG.md
├── CITATION.cff
├── CONTRIBUTING.md
├── LICENSE
├── MANIFEST.in
├── pyproject.toml
└── setup.py                   # packages raw data and runtime caches
```

## Related projects

- [strategic-program-planner](https://github.com/Kursat6155/strategic-program-planner): critical path, limited teams and Monte Carlo risk for programme schedules.
- [robust-energy-design](https://github.com/Kursat6155/robust-energy-design): sizing a green hydrogen plant when costs and weather are uncertain.
- [mcda-university-admissions](https://github.com/Kursat6155/mcda-university-admissions): weighted sum, AHP and TOPSIS with sensitivity analysis.
- [outguess-the-machine](https://github.com/Kursat6155/outguess-the-machine): guard three gates against an attacker that learns your habits
- [guard-the-grid](https://github.com/Kursat6155/guard-the-grid): stop false meter readings that no alarm can see, at the lowest possible price
- [fewer-lines-more-power](https://github.com/Kursat6155/fewer-lines-more-power): switch off power lines and deliver more, with a proven maximum

All projects by topic: [topic explorer](https://kursat6155.github.io/strategos-portfolio/).

## Related simulations

- [Pathfinding](https://eigenarium.com/en/sim/pathfinding/): shortest routes around obstacles, the core of the sea-route model.

[Eigenarium](https://eigenarium.com/en/) is my free, open collection of interactive science simulations.

## Contributing

Contributions are welcome; please read `CONTRIBUTING.md` and open an issue
before a large change. Run `ruff check .`, `pytest -q` and
`python tools/check_readme.py` before opening a pull request.

## Citation

If you use this software, cite it as below or use `CITATION.cff`:

```bibtex
@software{deniz_energy_supply_routes_2026,
  author  = {Deniz, Kürşat},
  title   = {energy-supply-routes},
  year    = {2026},
  version = {0.1.0},
  license = {MIT},
  url     = {https://github.com/Kursat6155/energy-supply-routes}
}
```

## Author

**Kürşat Deniz** - [GitHub](https://github.com/Kursat6155) -
[website](https://kursatdeniz.me)
