# Data sources and licences

The files in `data/raw/` are inputs to the model and are not modified by the
code. Derived tables, cleaned quantities and route caches are written to
`results/`.

## CEPII BACI trade files

`energy_2022.csv`, `energy_2023.csv` and `energy_2024.csv` contain rows for
HS 270900 (crude oil) and HS 271111 (liquefied natural gas) from CEPII BACI
HS22 V202601. Fields are `v` (thousand USD), `q` (tonnes), `t` (year), `i` and
`j` (BACI numeric country codes; `country_codes.csv` maps them to ISO3, with
`S19` the code for Taiwan, "Other Asia, nes").

BACI is distributed under the **Etalab Open Licence 2.0**. Citation: Gaulier,
G. and Zignago, S. (2010), *BACI: International Trade Database at the
Product-Level. The 1994-2007 Version*, CEPII Working Paper 2010-23.

## U.S. Energy Information Administration (EIA) tables

`eia_chokepoints_2020_1h25.csv`, `eia_chokepoints_2q25_3q26.csv` and
`eia_strategic_inventories.csv` were transcribed by hand from U.S. Energy
Information Administration (EIA) pages; each row stores its source URL and
period. EIA material is in the **public domain**. A blank cell means EIA
printed "-". EIA warns that AIS data for Hormuz are especially unreliable from
the end of February 2026. EIA's 2022-2024 annual values are used for the
baseline; the 2025-2026 values are used in the conditional 2026 test as
observed EIA flows, including the residual Hormuz flows. The 2.6 mb/d crude
bypass is the EIA June 2025 figure; the 4.7 mb/d bypass is from the EIA page
updated 3 March 2026, after the disruption began.

## Natural Earth land polygons

`ne_50m_land.zip` is Natural Earth 1:50m land geometry, in the **public
domain**. It is read with the Python standard library only.

## Reuse

Please keep the source citations and licences above with any reuse of the raw
data. The package code is MIT licensed (see the repository `LICENSE`).
