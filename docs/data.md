# Data: sources, cleaning rules and routing assumptions

This page is for a reader who wants to know exactly what enters the model and
what was changed before any route is computed. It assumes basic spreadsheet
arithmetic and Python. The next pages are:

1. `00_basics.md`: the idea in plain words and a worked example by hand.
2. `01_sea_routes.md`: grid, Dijkstra, distance validation and the 2022-2024
   chokepoint baseline.
3. `data.md` (this page): sources, cleaning rules, exclusions, overland
   assumptions and data limitations.

All numeric tables below are generated from `results/` files and checked by
`tools/check_readme.py`.

## Sources and licences

- **Trade values and quantities.** CEPII BACI HS22 V202601, files
  `energy_2022.csv`, `energy_2023.csv` and `energy_2024.csv`, rows for
  HS 270900 (crude oil) and HS 271111 (liquefied natural gas). BACI is
  distributed under the Etalab Open Licence 2.0. Cite Gaulier and Zignago
  (2010), *BACI: International Trade Database at the Product-Level*, CEPII
  Working Paper 2010-23. The fields are `v` in thousand USD and `q` in tonnes;
  `t` is the year and `i`, `j` are BACI numeric country codes.
- **Country codes.** `country_codes.csv` maps BACI codes to ISO3. `S19` is the
  BACI code for Taiwan ("Other Asia, nes").
- **Chokepoint reference flows.** `eia_chokepoints_2020_1h25.csv`,
  `eia_chokepoints_2q25_3q26.csv` and `eia_strategic_inventories.csv`,
  transcribed by hand from U.S. Energy Information Administration (EIA)
  pages (public domain; the source URL is stored in each row). A blank cell
  means EIA printed "-". EIA warns that AIS data for Hormuz are especially
  unreliable from the end of February 2026; that warning applies to the 2026
  test, not to the 2022-2024 baseline here.
- **Land geometry.** Natural Earth 1:50m land, `ne_50m_land.zip` (public
  domain). The shapefile is read with the Python standard library only.

No file in `data/raw/` is modified by the code. Every derived value is written
to `results/`.

## Units and conversions

BACI gives mass in tonnes. The model converts to million tonnes per year
(Mt/yr) and then to the EIA native flow units:

$$
1\ \mathrm{Mt\ crude} = 7.33\ \mathrm{million\ barrels},
\qquad
1\ \mathrm{Mt\ LNG} = 48.0\ \mathrm{Bcf\ of\ gas}.
$$

For a year with $D$ days (2024 has 366 days),

$$
\mathrm{mb/d} = \frac{Q_{\mathrm{Mt}}\times 10^6 \times 7.33}{D\times 10^6},
\qquad
\mathrm{Bcf/d} = \frac{Q_{\mathrm{Mt}}\times 48.0}{D}.
$$

## Quantity cleaning

For each product-year, define the unit value of row $r$ as

$$
u_r = \frac{1000\thinspace v_r}{q_r},
$$

where $v_r$ is the BACI value in thousand USD and $q_r$ is the quantity in
tonnes. Rows with a missing or non-positive value or quantity are counted and
dropped; they are recorded in `results/cleaning_summary.json` and are not
silently filled.

The robust centre of the unit-value distribution is the **value-weighted
median** $m$: sort rows by $u_r$ and find the first unit value where the
cumulative value reaches half of the total value in that product-year. Then

$$
q_r' =
\begin{cases}
v_r\times 1000 / m, & u_r \lt 0.6m\ \text{or}\ u_r \gt 1.6m,\\
q_r, & \text{otherwise}.
\end{cases}
$$

Weighting by value gives large trade flows the dominant weight and prevents
many tiny rows from moving the median. The rule is applied to every year and
both products. There are 1258 replaced rows in total across 2022-2024; the 35
replaced rows above 1 Mt (either before or after replacement) are listed
below, as required. The 35 rows above 1 Mt are in `results/quantity_corrections.csv`; all 1258
replaced rows are in `results/quantity_corrections_all.csv`.

<!-- table:corrections -->
| Year | Product | Exporter | Importer | Q raw (Mt) | Unit value (USD/t) | Median (USD/t) | Q corrected (Mt) | Change (Mt) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2022 | crude | MYS | CHN | 24.67 | 309.3 | 739.2 | 10.32 | -14.35 |
| 2022 | crude | KAZ | ITA | 11.71 | 300.9 | 739.2 | 4.77 | -6.95 |
| 2022 | lng | USA | KOR | 5.75 | 554.5 | 979.9 | 3.26 | -2.50 |
| 2022 | lng | USA | FRA | 4.78 | 1586.0 | 979.9 | 7.73 | +2.95 |
| 2022 | lng | QAT | BEL | 3.78 | 1629.9 | 979.9 | 6.28 | +2.51 |
| 2022 | lng | NGA | PRT | 2.21 | 385.2 | 979.9 | 0.87 | -1.34 |
| 2022 | lng | USA | POL | 1.53 | 1586.0 | 979.9 | 2.47 | +0.94 |
| 2022 | lng | USA | LTU | 1.40 | 580.9 | 979.9 | 0.83 | -0.57 |
| 2022 | lng | USA | TUR | 1.14 | 1586.0 | 979.9 | 1.84 | +0.70 |
| 2022 | lng | EGY | ESP | 0.97 | 1688.4 | 979.9 | 1.67 | +0.70 |
| 2022 | lng | USA | S19 | 0.71 | 1586.0 | 979.9 | 1.15 | +0.44 |
| 2022 | lng | NOR | LTU | 0.64 | 2186.3 | 979.9 | 1.43 | +0.79 |
| 2022 | lng | OMN | THA | 0.64 | 1697.1 | 979.9 | 1.10 | +0.47 |
| 2022 | lng | USA | ARG | 0.63 | 1586.0 | 979.9 | 1.01 | +0.39 |
| 2022 | lng | PNG | KOR | 0.60 | 2248.3 | 979.9 | 1.37 | +0.77 |
| 2023 | crude | ARE | THA | 214.91 | 64.1 | 609.5 | 22.61 | -192.31 |
| 2023 | crude | LBY | THA | 40.66 | 30.9 | 609.5 | 2.06 | -38.60 |
| 2023 | crude | MYS | CHN | 32.49 | 310.3 | 609.5 | 16.54 | -15.95 |
| 2023 | crude | KAZ | ITA | 16.42 | 298.8 | 609.5 | 8.05 | -8.37 |
| 2023 | crude | USA | COL | 1.68 | 287.1 | 609.5 | 0.79 | -0.89 |
| 2023 | crude | RUS | POL | 1.15 | 339.2 | 609.5 | 0.64 | -0.51 |
| 2023 | crude | COG | NLD | 1.01 | 82.7 | 609.5 | 0.14 | -0.87 |
| 2023 | crude | BEL | NLD | 0.64 | 985.1 | 609.5 | 1.04 | +0.40 |
| 2023 | crude | KAZ | CHE | 0.14 | 5027.9 | 609.5 | 1.11 | +0.98 |
| 2023 | lng | NGA | PRT | 1.49 | 379.4 | 679.3 | 0.83 | -0.66 |
| 2023 | lng | TTO | CHL | 1.37 | 388.4 | 679.3 | 0.79 | -0.59 |
| 2023 | lng | RUS | NLD | 1.12 | 1263.7 | 679.3 | 2.09 | +0.97 |
| 2023 | lng | QAT | NLD | 1.06 | 1137.7 | 679.3 | 1.77 | +0.71 |
| 2023 | lng | AGO | NLD | 0.93 | 1116.1 | 679.3 | 1.53 | +0.60 |
| 2023 | lng | PNG | KOR | 0.62 | 1289.8 | 679.3 | 1.17 | +0.56 |
| 2024 | crude | ARE | THA | 151.66 | 97.3 | 593.1 | 24.87 | -126.79 |
| 2024 | crude | KAZ | ITA | 20.72 | 277.7 | 593.1 | 9.70 | -11.02 |
| 2024 | crude | BEL | NLD | 0.66 | 1065.7 | 593.1 | 1.18 | +0.53 |
| 2024 | crude | KAZ | CHE | 0.13 | 6606.2 | 593.1 | 1.42 | +1.29 |
| 2024 | crude | AGO | CAN | 0.01 | 80898.3 | 593.1 | 1.23 | +1.22 |

The known large errors are all caught: `ARE->THA` crude in 2023 and 2024,
`LBY->THA` 2023, `KAZ->ITA` in all three years and `MYS->CHN` in 2022-2023.
`MYS->CHN` in 2024 is **not** a unit-value outlier: it is a transshipment
problem handled separately below. The cleaning rules, counts and correction
list are unchanged from the baseline cleaning rules.

## LNG allow-list and exclusions

HS 271111 in BACI is not exclusively seaborne LNG. The code keeps an explicit
**allow-list** of seaborne LNG exporters:

`AGO, ARE, AUS, BRN, CMR, DZA, EGY, GNQ, IDN, MOZ, MYS, NGA, NOR, OMN, PER,
PNG, QAT, RUS, TTO, USA`.

Before the unit-value median is computed, any 271111 row not on this list, and
the pipeline rows below, are excluded with an explicit reason. Excluding them
first is important: pipeline gas has a different price level and would bias the
LNG median. The model excludes 1034 excluded rows in total (2022-2024):

- `IRN -> *`: Iranian pipeline gas to Turkey, Iraq and neighbours; Iran has no
  LNG export terminal in this dataset.
- `ISR -> *`: Israeli pipeline gas to Egypt (Leviathan/EMG); Israel has no LNG
  export terminal.
- `MOZ -> ZAF`: Ressano Garcia pipeline gas to South Africa.
- `EGY -> JOR`: Arab Gas Pipeline to Jordan.
- Everything else outside the allow-list: re-exports, small misclassified
  flows or non-LNG gas.

<!-- table:lng_exclusions -->
| Exclusion category | Rows (2022-2024) | Excluded quantity (Mt) |
| --- | --- | --- |
| Egypt -> Jordan pipeline | 3 | 0.4 |
| Iran pipeline gas (all destinations) | 9 | 7.9 |
| Israel pipeline gas (all destinations) | 5 | 10.5 |
| Mozambique -> South Africa pipeline | 3 | 8.6 |
| Other exporters outside LNG allow-list | 1014 | 18.5 |

The exclusion list is stored in `results/lng_exclusions.csv` with the reason
for every row. The allow-list and one explicit reason per named rule are in
`src/supplyroutes/routing.py`; the exclusion table is not a silent filter.

## Unattributed Malaysian crude

Malaysia reports 48.60 Mt of crude exports to China in 2024. That exceeds
Malaysia's own export capability because the flow contains transshipped oil.
The model does not invent an origin for the excess. It sets a stated
own-export level of **20.0 Mt** per year: the first 20.0 Mt of `MYS->CHN` is
loaded at the Malaysian port (Port Dickson); the remaining 28.60 Mt is
labelled **unattributed origin**. Two cases are run for 2024:

- `malaysia`: the whole flow is loaded at the Malaysian port;
- `gulf`: the excess 28.60 Mt is loaded at a Gulf proxy port (Ras Tanura,
  inside the Hormuz chokepoint).

In 2022 and 2023 the cleaned `MYS->CHN` flow is below the cap, so both cases
are identical. The effect on the Hormuz and Malacca comparisons is reported
in `docs/01_sea_routes.md` and `results/mys_attribution_effect.csv`. Under the
model geometry, the Gulf-loaded case raises both Hormuz and Malacca by the same
0.57 mb/d because the Malaysian port lies on the South China Sea side of the
Malacca link. This is a modelling assumption, not a measured split.

Iran's crude exports are absent in 2023 and 2024 in BACI; the model does not
invent a number for them. Reported 2022 Iranian crude flows, where present,
are kept as BACI reports them.

## Overland flows and port assumptions

Flows that are not seaborne have `loading_port = overland`, zero sea distance
and no chokepoints. The explicit overland rules are below. Every share is
marked `basis = assumption` because no port-level or pipeline-flow source
exists in `data/raw/`, with one documented exception: the Saudi crude split
between Ras Tanura (0.90) and Yanbu (0.10) cites EIA Today in Energy 65504
(June 2025), which reports 5.5 mb/d of Saudi crude through Hormuz in 2024; the
model gives 5.57 mb/d for the same flow. That basis is written in
`results/routing_assumptions.csv` and in the rule table below. The full table,
including land-locked exporters, is `results/routing_assumptions.csv` (columns
`exporter, importer, loading_port, share, basis, product`; wildcard importer
`*`).

<!-- table:overland -->
| Product | Exporter | Importer | Loading port | Share | Basis |
| --- | --- | --- | --- | --- | --- |
| crude | ARG | CHL | overland | 1 | assumption |
| crude | CAN | USA | overland | 1 | assumption |
| crude | KAZ | CHN | overland | 1 | assumption |
| crude | KAZ | RUS | overland | 1 | assumption |
| crude | KAZ | UZB | overland | 1 | assumption |
| crude | RUS | AZE | overland | 1 | assumption |
| crude | RUS | BLR | overland | 1 | assumption |
| crude | RUS | CHN | overland | 0.55 | assumption |
| crude | RUS | CZE | overland | 1 | assumption |
| crude | RUS | HUN | overland | 1 | assumption |
| crude | RUS | SVK | overland | 1 | assumption |
| crude | RUS | UZB | overland | 1 | assumption |
| crude | USA | CAN | overland | 1 | assumption |

Key overland treatments:

- Canada -> USA crude is overland (pipeline); USA -> Canada crude is also
  treated as overland.
- Russia -> Hungary, Slovakia and the Czech Republic is Druzhba pipeline
  (overland); Russia -> China is 55% overland (ESPO/Skovorodino) and 45% via
  Kozmino/Primorsk/Novorossiysk in the table.
- Kazakhstan -> China, Kazakhstan -> Uzbekistan and Kazakhstan -> Russia are
  overland; other Kazakh crude is loaded at Novorossiysk (CPC pipeline).
- Azerbaijan crude is loaded at Ceyhan (BTC pipeline); the pipeline leg is in
  the loading-port assumption.
- Land-locked exporters are overland; minor exporters not in the explicit
  table fall back to the nearest primary loading port by great-circle distance
  from a reference country coordinate. Minor flows that use a nearby discharge
  terminal as a loading proxy are still marked `assumption`.

Port shares are disclosed in `results/routing_assumptions.csv`; discharge
shares and the 41 loading / 36 discharge port entries are in
`results/ports_summary.json` and `src/supplyroutes/ports.py`. The model has 41
loading and 36 discharge ports. Port coordinates are terminal-level
approximations. All port shares are assumptions.

## Routing and calibration rules

The product-specific rules are gathered in `results/chokepoint_rules.csv`
with the basis and reason for each. Crude closes Panama and Sunda by rule;
long-haul crude excludes Suez by vessel/canal physics (see
`docs/01_sea_routes.md`); LNG has one calibrated Panama share; the Red Sea
avoidance share applies only to non-Russian through traffic using both Bab
el-Mandeb and Suez.

<!-- table:chokepoint_rules -->
| Rule | Product | Chokepoint | Setting | Value | Basis | Reason |
| --- | --- | --- | --- | --- | --- | --- |
| crude_long_haul_suez_excluded | crude | suez | closed_for_long_haul | - | assumption (vessel/canal draft physics) | Laden long-haul crude tankers are too deep for the Suez Canal, so crude between the Americas or West Africa and Asia, and from the Gulf to the Americas, goes round the Cape of Good Hope. Gulf -> Europe/Mediterranean and Russian exports keep the Suez route. Fixed by vessel/canal geometry, not fitted to EIA. |
| sunda_crude_excluded | crude | sunda | excluded_from_default | - | assumption | Sunda Strait is shallow for laden VLCCs; crude default routes exclude Sunda while Lombok stays open. LNG carriers may use Sunda. In the Malacca scenario crude goes via Lombok. |
| panama_crude_closed | crude | panama | closed | - | EIA Table 7 reports 0.1 mb/d crude through Panama in every year; large laden crude tankers do not fit through the canal | Crude default routes close Panama by rule; modeled Panama crude load is 0.0 mb/d while EIA Table 7 reports 0.1 mb/d each year. |
| panama_lng_share_2024 | lng | panama | calibrated_share | 0.906938 | EIA reports about 0.3 Bcf/d of LNG through Panama in 2025 (0.3 Bcf/d in 2Q25 and 4Q25 in the transcribed EIA table) | One share of eligible Panama LNG traffic is moved to the shortest route avoiding Panama and calibrated only on 0.3 Bcf/d in 2024. Applied to 2024; 2022-2023 have no matching annual Panama value in our data and use the same share (not a check). |
| bab_suez_avoidance_eligibility | * | bab_el_mandeb+suez | eligibility_rule | - | assumption | Avoidance applies only to non-Russian through traffic whose default route uses BOTH bab_el_mandeb and suez after the long-haul Suez rule. Cargo loaded inside the Red Sea (Yanbu) going east uses bab_el_mandeb only and has no reasonable alternative; cargo from Yanbu going north uses suez only. Russian exports are exempt. The share is calibrated on EIA Bab el-Mandeb 2024. |
| bab_suez_avoidance_share_crude_2024 | crude | bab_el_mandeb+suez | calibrated_share | 0.871463 | calibrated on EIA Bab el-Mandeb 2024 | Share of eligible non-Russian through traffic using both Bab el-Mandeb and Suez moved to the Cape route. |
| bab_suez_avoidance_share_lng_2024 | lng | bab_el_mandeb+suez | calibrated_share | 1.000000 | calibrated on EIA Bab el-Mandeb 2024 | Share of eligible non-Russian through traffic using both Bab el-Mandeb and Suez moved to the Cape route. |
| sau_ras_tanura_share | crude | hormuz | loading_share | 0.9 | EIA Today in Energy 65504 (June 2025): 5.5 mb/d Saudi crude through Hormuz in 2024 | Ras Tanura inside-Gulf share 0.9, Yanbu outside-Hormuz 0.1; model gives 5.57 mb/d Saudi crude through Hormuz in 2024 versus 5.5 mb/d EIA. |

## Incomplete importer data

Turkey's BACI imports are visibly incomplete: only 4.84 Mt of crude in 2024,
far below what a major refining country needs. The model flags Turkey instead
of patching the trade matrix:

<!-- table:incomplete_importers -->
| Year | Importer | Product | Reported BACI imports (Mt) |
| --- | --- | --- | --- |
| 2022 | TUR | crude | 6.17 |
| 2022 | TUR | lng | 7.42 |
| 2023 | TUR | crude | 7.42 |
| 2023 | TUR | lng | 2.98 |
| 2024 | TUR | crude | 4.84 |
| 2024 | TUR | lng | 2.57 |

The full flag and reason are also in `results/incomplete_importers.csv`. The
flagged flows are left at their reported values and therefore contribute to
the baseline error; no synthetic Turkish imports are added.

## Data limitations carried into the model

- BACI LNG quantities are lower than EIA chokepoint flows (for example Qatar
  and Malaysia), so LNG totals are structurally under-counted.
- Iran's 2023-2024 crude exports are missing; Hormuz and Malacca are therefore
  expected to be low and the baseline is not tuned to remove that gap.
- Turkey is incomplete and flagged; other small importers may also have gaps
  that are not visible from a single trade table.
- Malaysian transshipment is an origin ambiguity, not a quantity error; it is
  shown both ways.
- Port shares, pipeline assumptions and absence of canal capacity/tolls are
  assumptions. Crude Panama and Sunda are closed by rule; LNG Panama has a
  single calibrated share and is not a check in 2022-2023. The graph remains
  capacity-free elsewhere, and no canal tolls or queueing are modelled.
- BACI values/quantities with missing cells are counted and dropped rather
  than imputed.

## Exercises

1. A BACI row has `v = 10000` (thousand USD) and `q = 20000` tonnes. What is
   its unit value in USD/t?
2. Why are `IRN -> TUR` and `MOZ -> ZAF` removed before the LNG median is
   computed, instead of only being removed after cleaning?
3. Turkey reports 4.84 Mt of crude imports in 2024. What does the model do with
   that number, and why?

<details><summary>Short answers</summary>

1. $u = 1000 \times 10000 / 20000 = 500$ USD/t.
2. They are pipeline gas, not LNG. Keeping them in the median mixes a
   different price level and can trigger false quantity corrections on the
   remaining seaborne LNG rows.
3. It is kept as reported and flagged incomplete in
   `results/incomplete_importers.csv`; no synthetic imports are added, so the
   limitation remains visible in the error tables.

</details>
