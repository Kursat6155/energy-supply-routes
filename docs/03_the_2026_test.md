# The 2026 conditional test: where flows went, given how much still passed Hormuz

This page is the advanced disruption test. Read `02_disruption_models.md` first for M0-M3, the conditional 2026 inputs and the metrics. The first section is a one-page summary; long tables and diagnostics are lower.

## One-page summary

**Question.** Given how much crude oil and LNG still passed the Strait of Hormuz in 2Q26 and 3Q26 (observed EIA values used as inputs), where do the remaining flows go, and which chokepoints change? The 2.6 mb/d crude pipeline bypass is the EIA June 2025 pre-crisis input and is shown first; the 4.7 mb/d bypass is from the EIA page updated 3 March 2026, after the disruption began, and is shown as the case with after-the-fact information.

**What the test can and cannot say.** This is a **conditional, retrospective test**: 2026 EIA numbers were known when the models were written, residual Hormuz flows are observed 2026 inputs, and the long-haul Suez rule was added after seeing the 2022-2023 mismatch. It is not a blind forecast, and 2022-2023 are not an independent check for Suez, Bab el-Mandeb and the Cape of Good Hope. Hormuz itself is excluded from MAE, ratios and sign hits because the residual flow is an input.

**Findings.**

- With the pre-crisis 2.6 mb/d bypass case, Frozen trade (M1) has pooled crude MAE 0.716 mb/d versus 1.492 mb/d for Persistence (M0), a ratio to no-change of 0.480, and Shared shortage (M2) has 0.754 mb/d (ratio 0.505). With the after-the-fact 4.7 mb/d bypass, Frozen trade (M1) is 0.709 mb/d (ratio 0.475). Least-distance reallocation (M3) spans 0.694 to 0.915 mb/d (ratio 0.465 to 0.614) at 2.6 mb/d and 0.712 to 0.788 mb/d (ratio 0.477 to 0.528) at 4.7 mb/d over all theta. For LNG, Shared shortage (M2) has 0.851 Bcf/d (ratio 0.580), but its leave-one-chokepoint-out range is 0.407 to 0.943; M3 spans 1.141 to 1.952 Bcf/d (ratio 0.778 to 1.331).
- **Bab el-Mandeb depends mainly on the bypass input.** In 2Q26 Frozen trade (M1) predicts +1.56 mb/d against observed +3.27 with 2.6 mb/d bypass, but +3.39 against +3.27 with 4.7 mb/d; in 3Q26 it predicts +2.15 against +1.77 with 4.7 mb/d. Bab el-Mandeb is not systematically too low; it is low only for the 2.6 mb/d case and close for 4.7 mb/d.
- **The fall at the Strait of Malacca follows largely by arithmetic from the Hormuz input**, so the gain over persistence is not evidence of a strong model. About six chokepoints and two quarters are few data points, and 2Q26 and 3Q26 are not independent.
- **Cape of Good Hope LNG is a clear failure of every model** (observed +3.27 Bcf/d in 2Q26 and +1.27 in 3Q26, models about -1.6 to +0.1). This is consistent with Asian buyers replacing Gulf LNG with Atlantic cargoes, which M1 excludes by design and M2/M3 miss because non-Gulf supply is fixed and allocation ignores price. EIA reports the flow change; we do not claim a cause as fact.
- **M0 matches or beats every model at Danish Straits crude** (MAE 0.20 mb/d), also beats the models at Dardanelles crude (0.25 mb/d), and ties at Suez LNG (observed changes 0 and +0.8 Bcf/d).
- **Limits.** The leave-one-chokepoint-out range is wide and sometimes crosses 1.0 (for example Frozen trade (M1) LNG 0.342 to 1.286). The theta band of M3 is not monotone. The full tables below report both avoidance regimes and all models.

**Small result table (calibrated avoidance, pooled 2Q26 and 3Q26, excluding Hormuz).** MAE is in native units: mb/d for crude, Bcf/d for LNG. The ratio to persistence is model MAE divided by M0 MAE; a value below 1 beats doing nothing. M3 rows give the full range over theta = 0, 0.25, 0.5, 1 (theta is not selected). The leave-one-chokepoint-out range recomputes that ratio after dropping each scored chokepoint in turn.

<!-- table:doc3_summary -->
| Product | Bypass case | Model | MAE | Ratio to Persistence (M0) | Leave-one-chokepoint-out range |
| --- | --- | --- | ---: | ---: | --- |
| Crude oil | 2.6 mb/d (June 2025, pre-crisis) | Frozen trade (M1) | 0.716 | 0.480 | 0.403 to 0.732 |
| Crude oil | 2.6 mb/d (June 2025, pre-crisis) | Shared shortage (M2) | 0.754 | 0.505 | 0.454 to 0.607 |
| Crude oil | 2.6 mb/d (June 2025, pre-crisis) | Least-distance reallocation (M3), all theta | 0.694 to 0.915 | 0.465 to 0.614 | 0.339 to 1.098 |
| Crude oil | 4.7 mb/d (updated 3 March 2026, after-the-fact) | Frozen trade (M1) | 0.709 | 0.475 | 0.407 to 0.622 |
| Crude oil | 4.7 mb/d (updated 3 March 2026, after-the-fact) | Shared shortage (M2) | 0.781 | 0.524 | 0.478 to 0.670 |
| Crude oil | 4.7 mb/d (updated 3 March 2026, after-the-fact) | Least-distance reallocation (M3), all theta | 0.712 to 0.788 | 0.477 to 0.528 | 0.302 to 0.790 |
| LNG | no bypass | Frozen trade (M1) | 0.987 | 0.673 | 0.342 to 1.286 |
| LNG | no bypass | Shared shortage (M2) | 0.851 | 0.580 | 0.407 to 0.943 |
| LNG | no bypass | Least-distance reallocation (M3), all theta | 1.141 to 1.952 | 0.778 to 1.331 | 0.469 to 1.783 |

![2Q26 predicted versus observed chokepoint changes](img/disruption_2026_predicted_vs_observed.png)

## Read this first: conditional retrospective test, not a blind forecast

**The 2026 EIA numbers were known to the author when the models were designed and written.** The test is conditional: it asks where flows go, given how much still passes Hormuz and two bypass cases. The 2.6 mb/d bypass is the EIA June 2025 pre-crisis input shown first; the 4.7 mb/d bypass is the EIA figure from the page updated 3 March 2026, after the disruption began, shown as the case with after-the-fact information. Residual Hormuz flows are observed 2026 EIA values used as inputs, so Hormuz itself is never counted as a successful prediction. This is not a blind forecast. In addition, the long-haul Suez rule was added after seeing the 2022-2023 mismatch between modelled Suez, Bab el-Mandeb and Cape flows and EIA; therefore 2022 and 2023 are not an independent check for Suez, Bab el-Mandeb and the Cape. EIA also warns that AIS data for Hormuz are especially unreliable from the end of February 2026. The residual Hormuz flow is shared among Gulf exporters in proportion to their baseline Hormuz flow; EIA and press evidence of who actually passed is not in our data, and we do not use it.

The compared quantity is always a change:

$$
\widehat{\Delta}_{M,p,c,q}
= L_{M,p,c,q}^{\mathrm{disrupted}} - L_{M,p,c,q}^{\mathrm{2024\ baseline}},
\qquad
\Delta^{\mathrm{EIA}}_{p,c,q}
= \mathrm{EIA}_{p,c,q} - \frac{1}{n}\sum_{r\in\lbrace 2Q25,3Q25,4Q25\rbrace }\mathrm{EIA}_{p,c,r}.
$$

EIA blanks are missing, never zero; for example Bab el-Mandeb LNG is blank in 2Q25, 3Q25, 2Q26 and 3Q26, so it contributes no scored observations. The scored chokepoints are Malacca, Suez (EIA "suez_sumed"), Bab el-Mandeb, Danish Straits, Dardanelles and Cape of Good Hope. Hormuz is reported for diagnosis only and is excluded from MAE, ratios and sign hits.

## Inputs used

The inputs are stored in `results/disruption_assumptions.json` and `results/disruption_supply.csv`:

- 2Q26 residual Hormuz: 3.8 mb/d crude (189.74 Mt/yr on the 2024 basis) and 0.8 Bcf/d LNG (6.10 Mt/yr); 3Q26: 7.3 mb/d crude (364.50 Mt/yr) and 1.4 Bcf/d LNG (10.67 Mt/yr).
- 2024 model Fujairah crude loading: 55.37 Mt/yr = 1.109 mb/d. UAE spare = max(0, 1.8 - 1.109) = 0.691 mb/d (34.51 Mt/yr); the rest of the 2.6 or 4.7 mb/d bypass is assigned to Saudi Arabia and loaded at Yanbu.
- Pipeline bypass cases: **2.6 mb/d (EIA, June 2025, pre-crisis)** is shown first; **4.7 mb/d (EIA page updated 3 March 2026, after-the-fact)** is the second case.
- Red Sea avoidance main run: crude 0.871, LNG 1.000; alternative run: zero avoidance for both. Panama LNG share stays 0.907 in both.
- No LNG bypass exists. Supply outside the Gulf stays at the 2024 level (no spare non-Gulf capacity assumed). M1-M3 conserve mass and world demand falls by exactly the lost supply.

| Product | Quarter | Bypass case (mb/d) | Residual Mt/yr | Bypass used Mt/yr | Lost supply Mt/yr | World availability |
| --- | --- | --- | --- | --- | --- | --- |
| crude | 2Q26 | 2.6 | 189.74 | 129.82 | 345.53 | 0.824 |
| crude | 2Q26 | 4.7 | 189.74 | 233.38 | 241.98 | 0.877 |
| crude | 3Q26 | 2.6 | 364.50 | 129.82 | 170.77 | 0.913 |
| crude | 3Q26 | 4.7 | 364.50 | 160.26 | 140.33 | 0.928 |
| lng | 2Q26 | no bypass | 6.10 | 0.00 | 64.62 | 0.822 |
| lng | 3Q26 | no bypass | 10.67 | 0.00 | 60.05 | 0.835 |

## Metrics and the complete model comparison

The table below is generated from `results/disruption_metrics.csv`; MAE is in native units (mb/d crude, Bcf/d LNG) and excludes Hormuz. A sign hit uses a dead band of 0.2 mb/d for crude and 0.3 Bcf/d for LNG: both predicted and observed inside the band count as unchanged and match each other. The **leave-one-chokepoint-out range** recomputes the ratio to Persistence (M0) after dropping each scored chokepoint in turn; the range shows how much a single chokepoint moves the ratio because there are only six scored chokepoints (five for LNG because Bab el-Mandeb LNG is blank). The complete per-chokepoint x product x quarter x model x bypass x avoidance predicted/observed/error table has 588 rows in `results/disruption_comparison.csv`.

<!-- table:metrics_all -->
| Avoidance | Product | Bypass | Model | n | MAE | M0 MAE | Ratio to M0 | Sign hits | Leave-one-chokepoint-out range |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| calibrated | crude | 2.6 | Persistence (M0) | 12 | 1.492 | 1.492 | 1.000 | 3/12 | 1.000 to 1.000 |
| calibrated | crude | 2.6 | Frozen trade (M1) | 12 | 0.716 | 1.492 | 0.480 | 8/12 | 0.403 to 0.732 |
| calibrated | crude | 2.6 | Shared shortage (M2) | 12 | 0.754 | 1.492 | 0.505 | 8/12 | 0.454 to 0.607 |
| calibrated | crude | 2.6 | Least-distance reallocation (M3), theta=0 | 12 | 0.915 | 1.492 | 0.614 | 10/12 | 0.448 to 1.098 |
| calibrated | crude | 2.6 | Least-distance reallocation (M3), theta=0.25 | 12 | 0.873 | 1.492 | 0.585 | 8/12 | 0.415 to 1.039 |
| calibrated | crude | 2.6 | Least-distance reallocation (M3), theta=0.5 | 12 | 0.730 | 1.492 | 0.489 | 8/12 | 0.386 to 0.842 |
| calibrated | crude | 2.6 | Least-distance reallocation (M3), theta=1 | 12 | 0.694 | 1.492 | 0.465 | 8/12 | 0.339 to 0.793 |
| calibrated | crude | 4.7 | Persistence (M0) | 12 | 1.492 | 1.492 | 1.000 | 3/12 | 1.000 to 1.000 |
| calibrated | crude | 4.7 | Frozen trade (M1) | 12 | 0.709 | 1.492 | 0.475 | 10/12 | 0.407 to 0.622 |
| calibrated | crude | 4.7 | Shared shortage (M2) | 12 | 0.781 | 1.492 | 0.524 | 9/12 | 0.478 to 0.670 |
| calibrated | crude | 4.7 | Least-distance reallocation (M3), theta=0 | 12 | 0.788 | 1.492 | 0.528 | 10/12 | 0.359 to 0.790 |
| calibrated | crude | 4.7 | Least-distance reallocation (M3), theta=0.25 | 12 | 0.712 | 1.492 | 0.477 | 8/12 | 0.302 to 0.732 |
| calibrated | crude | 4.7 | Least-distance reallocation (M3), theta=0.5 | 12 | 0.744 | 1.492 | 0.498 | 8/12 | 0.396 to 0.728 |
| calibrated | crude | 4.7 | Least-distance reallocation (M3), theta=1 | 12 | 0.743 | 1.492 | 0.498 | 8/12 | 0.383 to 0.770 |
| calibrated | lng | no_bypass | Persistence (M0) | 10 | 1.467 | 1.467 | 1.000 | 4/10 | 1.000 to 1.000 |
| calibrated | lng | no_bypass | Frozen trade (M1) | 10 | 0.987 | 1.467 | 0.673 | 6/10 | 0.342 to 1.286 |
| calibrated | lng | no_bypass | Shared shortage (M2) | 10 | 0.851 | 1.467 | 0.580 | 6/10 | 0.407 to 0.943 |
| calibrated | lng | no_bypass | Least-distance reallocation (M3), theta=0 | 10 | 1.141 | 1.467 | 0.778 | 6/10 | 0.469 to 1.325 |
| calibrated | lng | no_bypass | Least-distance reallocation (M3), theta=0.25 | 10 | 1.494 | 1.467 | 1.019 | 6/10 | 0.727 to 1.465 |
| calibrated | lng | no_bypass | Least-distance reallocation (M3), theta=0.5 | 10 | 1.690 | 1.467 | 1.152 | 6/10 | 0.958 to 1.407 |
| calibrated | lng | no_bypass | Least-distance reallocation (M3), theta=1 | 10 | 1.952 | 1.467 | 1.331 | 6/10 | 1.164 to 1.783 |
| zero_avoidance | crude | 2.6 | Persistence (M0) | 12 | 1.492 | 1.492 | 1.000 | 3/12 | 1.000 to 1.000 |
| zero_avoidance | crude | 2.6 | Frozen trade (M1) | 12 | 0.873 | 1.492 | 0.585 | 7/12 | 0.466 to 0.946 |
| zero_avoidance | crude | 2.6 | Shared shortage (M2) | 12 | 0.984 | 1.492 | 0.660 | 8/12 | 0.548 to 0.924 |
| zero_avoidance | crude | 2.6 | Least-distance reallocation (M3), theta=0 | 12 | 0.982 | 1.492 | 0.658 | 6/12 | 0.415 to 1.189 |
| zero_avoidance | crude | 2.6 | Least-distance reallocation (M3), theta=0.25 | 12 | 1.015 | 1.492 | 0.681 | 8/12 | 0.544 to 1.235 |
| zero_avoidance | crude | 2.6 | Least-distance reallocation (M3), theta=0.5 | 12 | 0.829 | 1.492 | 0.556 | 8/12 | 0.388 to 0.979 |
| zero_avoidance | crude | 2.6 | Least-distance reallocation (M3), theta=1 | 12 | 0.694 | 1.492 | 0.465 | 8/12 | 0.339 to 0.793 |
| zero_avoidance | crude | 4.7 | Persistence (M0) | 12 | 1.492 | 1.492 | 1.000 | 3/12 | 1.000 to 1.000 |
| zero_avoidance | crude | 4.7 | Frozen trade (M1) | 12 | 0.786 | 1.492 | 0.527 | 7/12 | 0.420 to 0.670 |
| zero_avoidance | crude | 4.7 | Shared shortage (M2) | 12 | 0.859 | 1.492 | 0.576 | 8/12 | 0.470 to 0.758 |
| zero_avoidance | crude | 4.7 | Least-distance reallocation (M3), theta=0 | 12 | 0.854 | 1.492 | 0.573 | 7/12 | 0.504 to 0.882 |
| zero_avoidance | crude | 4.7 | Least-distance reallocation (M3), theta=0.25 | 12 | 0.854 | 1.492 | 0.573 | 8/12 | 0.422 to 0.928 |
| zero_avoidance | crude | 4.7 | Least-distance reallocation (M3), theta=0.5 | 12 | 0.703 | 1.492 | 0.471 | 8/12 | 0.293 to 0.671 |
| zero_avoidance | crude | 4.7 | Least-distance reallocation (M3), theta=1 | 12 | 0.743 | 1.492 | 0.498 | 8/12 | 0.383 to 0.770 |
| zero_avoidance | lng | no_bypass | Persistence (M0) | 10 | 1.467 | 1.467 | 1.000 | 4/10 | 1.000 to 1.000 |
| zero_avoidance | lng | no_bypass | Frozen trade (M1) | 10 | 0.987 | 1.467 | 0.673 | 5/10 | 0.519 to 1.286 |
| zero_avoidance | lng | no_bypass | Shared shortage (M2) | 10 | 0.851 | 1.467 | 0.580 | 8/10 | 0.453 to 0.943 |
| zero_avoidance | lng | no_bypass | Least-distance reallocation (M3), theta=0 | 10 | 1.141 | 1.467 | 0.778 | 5/10 | 0.618 to 1.325 |
| zero_avoidance | lng | no_bypass | Least-distance reallocation (M3), theta=0.25 | 10 | 1.510 | 1.467 | 1.030 | 5/10 | 0.858 to 1.478 |
| zero_avoidance | lng | no_bypass | Least-distance reallocation (M3), theta=0.5 | 10 | 1.647 | 1.467 | 1.123 | 5/10 | 0.985 to 1.315 |
| zero_avoidance | lng | no_bypass | Least-distance reallocation (M3), theta=1 | 10 | 1.474 | 1.467 | 1.005 | 6/10 | 1.000 to 1.007 |

### Predicted versus observed changes in the main calibrated run

Entries are predicted change with error in parentheses, in native units. The key figure above summarises 2Q26.

**Crude oil, bypass 2.6 mb/d, 2Q26 (calibrated avoidance; predicted change with error in parentheses, mb/d)**

| Chokepoint | EIA observed | Persistence (M0) | Frozen trade (M1) | Shared shortage (M2) | Least-distance reallocation (M3), theta=0 | Least-distance reallocation (M3), theta=0.25 | Least-distance reallocation (M3), theta=0.5 | Least-distance reallocation (M3), theta=1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Strait of Malacca | -5.63 | +0.00 (+5.63) | -4.69 (+0.94) | -3.64 (+1.99) | -6.40 (-0.77) | -6.60 (-0.97) | -6.39 (-0.76) | -6.58 (-0.95) |
| Suez Canal and SUMED pipeline | +0.40 | +0.00 (-0.40) | +0.11 (-0.29) | +0.05 (-0.35) | +1.14 (+0.74) | +0.09 (-0.31) | -0.31 (-0.71) | +0.00 (-0.40) |
| Bab el-Mandeb | +3.27 | +0.00 (-3.27) | +1.56 (-1.70) | +1.69 (-1.57) | +0.43 (-2.83) | +1.09 (-2.18) | +1.59 (-1.67) | +1.91 (-1.36) |
| Danish Straits | +0.20 | +0.00 (-0.20) | -0.11 (-0.31) | -0.16 (-0.36) | -0.00 (-0.20) | +0.00 (-0.20) | -0.00 (-0.20) | +0.00 (-0.20) |
| Dardanelles | +0.50 | +0.00 (-0.50) | -0.02 (-0.52) | -0.01 (-0.51) | +0.00 (-0.50) | -0.06 (-0.56) | -0.04 (-0.54) | -0.00 (-0.50) |
| Cape of Good Hope | +0.40 | +0.00 (-0.40) | -1.07 (-1.47) | -0.12 (-0.52) | -1.66 (-2.06) | -1.69 (-2.09) | -0.95 (-1.35) | +1.26 (+0.86) |

**Crude oil, bypass 4.7 mb/d, 2Q26 (calibrated avoidance; predicted change with error in parentheses, mb/d)**

| Chokepoint | EIA observed | Persistence (M0) | Frozen trade (M1) | Shared shortage (M2) | Least-distance reallocation (M3), theta=0 | Least-distance reallocation (M3), theta=0.25 | Least-distance reallocation (M3), theta=0.5 | Least-distance reallocation (M3), theta=1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Strait of Malacca | -5.63 | +0.00 (+5.63) | -3.24 (+2.39) | -2.51 (+3.12) | -4.33 (+1.31) | -4.53 (+1.11) | -4.32 (+1.32) | -4.51 (+1.13) |
| Suez Canal and SUMED pipeline | +0.40 | +0.00 (-0.40) | +0.35 (-0.05) | +0.26 (-0.14) | +1.14 (+0.74) | +0.09 (-0.31) | -0.31 (-0.71) | +0.00 (-0.40) |
| Bab el-Mandeb | +3.27 | +0.00 (-3.27) | +3.39 (+0.13) | +3.57 (+0.30) | +2.51 (-0.76) | +3.16 (-0.10) | +3.67 (+0.40) | +3.98 (+0.72) |
| Danish Straits | +0.20 | +0.00 (-0.20) | +0.00 (-0.20) | -0.10 (-0.30) | -0.00 (-0.20) | +0.00 (-0.20) | -0.00 (-0.20) | +0.00 (-0.20) |
| Dardanelles | +0.50 | +0.00 (-0.50) | -0.02 (-0.52) | +0.00 (-0.50) | +0.00 (-0.50) | -0.06 (-0.56) | -0.04 (-0.54) | -0.00 (-0.50) |
| Cape of Good Hope | +0.40 | +0.00 (-0.40) | -0.95 (-1.35) | -0.33 (-0.73) | -1.66 (-2.06) | -1.69 (-2.09) | -0.95 (-1.35) | +1.26 (+0.86) |

**Crude oil, bypass 2.6 mb/d, 3Q26 (calibrated avoidance; predicted change with error in parentheses, mb/d)**

| Chokepoint | EIA observed | Persistence (M0) | Frozen trade (M1) | Shared shortage (M2) | Least-distance reallocation (M3), theta=0 | Least-distance reallocation (M3), theta=0.25 | Least-distance reallocation (M3), theta=0.5 | Least-distance reallocation (M3), theta=1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Strait of Malacca | -3.53 | +0.00 (+3.53) | -2.26 (+1.27) | -1.78 (+1.75) | -2.90 (+0.63) | -3.10 (+0.43) | -2.89 (+0.64) | -3.08 (+0.45) |
| Suez Canal and SUMED pipeline | +1.60 | +0.00 (-1.60) | +0.15 (-1.45) | +0.12 (-1.48) | +1.14 (-0.46) | +0.09 (-1.51) | -0.31 (-1.91) | +0.00 (-1.60) |
| Bab el-Mandeb | +1.77 | +0.00 (-1.77) | +1.61 (-0.16) | +1.67 (-0.10) | +0.43 (-1.33) | +1.09 (-0.68) | +1.59 (-0.17) | +1.91 (+0.14) |
| Danish Straits | +0.20 | +0.00 (-0.20) | -0.03 (-0.23) | -0.08 (-0.28) | -0.00 (-0.20) | +0.00 (-0.20) | -0.00 (-0.20) | +0.00 (-0.20) |
| Dardanelles | +0.00 | +0.00 (+0.00) | -0.01 (-0.01) | -0.00 (-0.00) | +0.00 (+0.00) | -0.06 (-0.06) | -0.04 (-0.04) | -0.00 (-0.00) |
| Cape of Good Hope | -0.40 | +0.00 (+0.40) | -0.63 (-0.23) | -0.27 (+0.13) | -1.66 (-1.26) | -1.69 (-1.29) | -0.95 (-0.55) | +1.26 (+1.66) |

**Crude oil, bypass 4.7 mb/d, 3Q26 (calibrated avoidance; predicted change with error in parentheses, mb/d)**

| Chokepoint | EIA observed | Persistence (M0) | Frozen trade (M1) | Shared shortage (M2) | Least-distance reallocation (M3), theta=0 | Least-distance reallocation (M3), theta=0.25 | Least-distance reallocation (M3), theta=0.5 | Least-distance reallocation (M3), theta=1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Strait of Malacca | -3.53 | +0.00 (+3.53) | -1.84 (+1.70) | -1.46 (+2.08) | -2.29 (+1.24) | -2.49 (+1.04) | -2.28 (+1.25) | -2.47 (+1.06) |
| Suez Canal and SUMED pipeline | +1.60 | +0.00 (-1.60) | +0.22 (-1.38) | +0.19 (-1.41) | +1.14 (-0.46) | +0.09 (-1.51) | -0.31 (-1.91) | +0.00 (-1.60) |
| Bab el-Mandeb | +1.77 | +0.00 (-1.77) | +2.15 (+0.38) | +2.21 (+0.45) | +1.04 (-0.72) | +1.70 (-0.07) | +2.20 (+0.44) | +2.52 (+0.75) |
| Danish Straits | +0.20 | +0.00 (-0.20) | +0.00 (-0.20) | -0.06 (-0.26) | -0.00 (-0.20) | +0.00 (-0.20) | -0.00 (-0.20) | +0.00 (-0.20) |
| Dardanelles | +0.00 | +0.00 (+0.00) | -0.01 (-0.01) | +0.00 (+0.00) | +0.00 (+0.00) | -0.06 (-0.06) | -0.04 (-0.04) | -0.00 (-0.00) |
| Cape of Good Hope | -0.40 | +0.00 (+0.40) | -0.60 (-0.20) | -0.31 (+0.09) | -1.66 (-1.26) | -1.69 (-1.29) | -0.95 (-0.55) | +1.10 (+1.50) |

**LNG, no bypass, 2Q26 (calibrated avoidance; predicted change with error in parentheses, Bcf/d)**

| Chokepoint | EIA observed | Persistence (M0) | Frozen trade (M1) | Shared shortage (M2) | Least-distance reallocation (M3), theta=0 | Least-distance reallocation (M3), theta=0.25 | Least-distance reallocation (M3), theta=0.5 | Least-distance reallocation (M3), theta=1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Strait of Malacca | -4.07 | +0.00 (+4.07) | -4.97 (-0.91) | -5.41 (-1.35) | -5.44 (-1.38) | -6.75 (-2.68) | -8.06 (-3.99) | -8.30 (-4.23) |
| Suez Canal and SUMED pipeline | +0.00 | +0.00 (+0.00) | +0.00 (+0.00) | +0.00 (+0.00) | +0.00 (+0.00) | +0.00 (+0.00) | +0.35 (+0.35) | +1.76 (+1.76) |
| Bab el-Mandeb | n/a (blank) | +0.00 (n/a) | +0.00 (n/a) | +0.00 (n/a) | +0.00 (n/a) | +0.00 (n/a) | +0.35 (n/a) | +1.76 (n/a) |
| Danish Straits | -0.27 | +0.00 (+0.27) | +0.00 (+0.27) | -0.11 (+0.15) | +0.00 (+0.27) | +0.00 (+0.27) | +0.00 (+0.27) | +0.00 (+0.27) |
| Dardanelles | -0.13 | +0.00 (+0.13) | +0.00 (+0.13) | -0.00 (+0.13) | +0.00 (+0.13) | +0.00 (+0.13) | +0.00 (+0.13) | +0.00 (+0.13) |
| Cape of Good Hope | +3.27 | +0.00 (-3.27) | -0.97 (-4.24) | +0.09 (-3.17) | -1.06 (-4.33) | -1.52 (-4.79) | -1.33 (-4.60) | -1.60 (-4.86) |

**LNG, no bypass, 3Q26 (calibrated avoidance; predicted change with error in parentheses, Bcf/d)**

| Chokepoint | EIA observed | Persistence (M0) | Frozen trade (M1) | Shared shortage (M2) | Least-distance reallocation (M3), theta=0 | Least-distance reallocation (M3), theta=0.25 | Least-distance reallocation (M3), theta=0.5 | Least-distance reallocation (M3), theta=1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Strait of Malacca | -4.07 | +0.00 (+4.07) | -4.62 (-0.55) | -5.07 (-1.00) | -5.44 (-1.38) | -6.75 (-2.68) | -7.79 (-3.72) | -7.71 (-3.64) |
| Suez Canal and SUMED pipeline | +0.80 | +0.00 (-0.80) | +0.00 (-0.80) | +0.00 (-0.80) | +0.00 (-0.80) | +0.00 (-0.80) | +0.35 (-0.45) | +1.76 (+0.96) |
| Bab el-Mandeb | n/a (blank) | +0.00 (n/a) | +0.00 (n/a) | +0.00 (n/a) | +0.00 (n/a) | +0.00 (n/a) | +0.35 (n/a) | +1.76 (n/a) |
| Danish Straits | -0.57 | +0.00 (+0.57) | +0.00 (+0.57) | -0.11 (+0.46) | +0.00 (+0.57) | +0.00 (+0.57) | +0.00 (+0.57) | +0.00 (+0.57) |
| Dardanelles | -0.23 | +0.00 (+0.23) | +0.00 (+0.23) | -0.00 (+0.23) | +0.00 (+0.23) | +0.00 (+0.23) | +0.00 (+0.23) | +0.00 (+0.23) |
| Cape of Good Hope | +1.27 | +0.00 (-1.27) | -0.90 (-2.17) | +0.05 (-1.21) | -1.06 (-2.33) | -1.52 (-2.79) | -1.33 (-2.60) | -1.60 (-2.86) |

### What the comparison says, including bad results

- **No model is uniformly good.** In the calibrated 2.6 mb/d bypass case Frozen trade (M1) has pooled crude ratio 0.480 and Shared shortage (M2) 0.505, while Least-distance reallocation (M3) spans 0.465 to 0.614 over all theta (MAE 0.694 to 0.915 mb/d); in the 4.7 mb/d case Frozen trade (M1) is 0.475, Shared shortage (M2) 0.524, and M3 spans 0.477 to 0.528 (MAE 0.712 to 0.788 mb/d); in LNG Shared shortage (M2) is 0.580. All M3 settings are reported and theta is not selected. Error levels remain large: Persistence (M0) crude MAE is 1.492 mb/d and the M3 crude MAE remains 0.694 to 0.915 mb/d across theta.
- **M0 matches or beats every model at Danish Straits crude** (M0 MAE 0.20 mb/d versus Frozen trade (M1) 0.27, Shared shortage (M2) 0.32, Least-distance reallocation (M3) theta=0 0.20; theta>0 is also 0.20). It also beats the models at Dardanelles crude (0.25 versus 0.27 and 0.26) and ties Frozen trade (M1)/Shared shortage (M2) at Suez Canal and SUMED pipeline LNG (0.40 Bcf/d, observed changes 0 and +0.8). The models' small negative changes at Danish and Dardanelles are not in every case inside the dead band, so persistence wins those locations.
- **Bab el-Mandeb depends mainly on the bypass input.** In 2Q26 Frozen trade (M1) gives +1.56 mb/d against observed +3.27 with the 2.6 mb/d bypass (a shortfall), but +3.39 against +3.27 with 4.7 mb/d; in 3Q26 it gives +2.15 against +1.77 with 4.7 mb/d. Shared shortage (M2) behaves similarly (+1.69 vs +3.27 at 2.6; +3.57 at 4.7). Bab el-Mandeb is not systematically too low: it depends mainly on the bypass input, because the bypass rule loads Saudi barrels at Yanbu and adds Bab el-Mandeb traffic.
- **The fall at the Strait of Malacca follows largely by arithmetic from the Hormuz input**, so the gain over persistence is not evidence of a strong model. Observed -5.63 mb/d in 2Q26 and -3.53 in 3Q26; Frozen trade (M1) -4.69/-2.26 at 2.6 mb/d and -3.24/-1.84 at 4.7 mb/d. About six chokepoints and two quarters are few data points, and 2Q26 and 3Q26 are not independent.
- **Cape of Good Hope LNG is a clear failure of every model's sign.** EIA reports a large increase (+3.27 Bcf/d in 2Q26, +1.27 in 3Q26), while Frozen trade (M1) predicts -0.97 and -0.90 and Shared shortage (M2) predicts only +0.09 and +0.05; Least-distance reallocation (M3) theta>0 is worse (-1.3 to -1.6). This is consistent with Asian buyers replacing Gulf LNG with Atlantic cargoes, which M1 excludes by design and M2/M3 miss because non-Gulf supply is fixed and allocation ignores price. EIA reports the flow change; we do not know the cause from our data.
- **Suez Canal and SUMED pipeline crude changes are missed.** Observed +0.40 and +1.60 mb/d; models predict between -0.31 and +1.14 mb/d. The bypass rule sends Yanbu crude to Asia via Bab el-Mandeb, but not by the observed amount; remaining differences may reflect routing changes, AIS gaps or destination changes not in our data.
- **Leave-one-chokepoint-out ranges are wide and sometimes cross 1.0** (for example Frozen trade (M1) LNG 0.342 to 1.286 and Least-distance reallocation (M3), theta=0 0.469 to 1.325), so the pooled ranking is not robust to dropping one chokepoint.
- **The zero-avoidance alternative changes the results materially**: for example calibrated Frozen trade (M1) crude 2.6 ratio 0.480 becomes 0.585 under zero avoidance; Least-distance reallocation (M3) spans 0.465 to 0.614 calibrated versus 0.465 to 0.681 under zero avoidance; in LNG Shared shortage (M2) stays 0.580 while M3 spans 0.778 to 1.331 calibrated versus 0.778 to 1.123 under zero avoidance. Both are shown; neither is selected after seeing the result.
- **The theta band in M3 is not monotone**: for LNG the ratio rises from 0.778 at theta=0 to 1.019-1.331 at theta>0 (calibrated), while for crude it is non-monotone in both bypass cases (0.465-0.614 at 2.6 mb/d and 0.477-0.528 at 4.7 mb/d). theta is not fitted and the full band is reported.

### Reasons the real world can differ from the models

The residuals are not only model error; several things changed alongside the Hormuz disruption and are not in the model. Possible reasons, stated without claiming they caused any particular residual:

- **Demand response and stock draws**: consumers reduced purchases or drew strategic stocks, which the fixed-demand 2024 trade matrix does not model; EIA's 4Q25 strategic inventories show large stock buffers in several importers.
- **Higher non-Gulf output and reallocation**: US, Atlantic Basin, Brazilian and other non-Gulf supply could replace lost barrels; M1-M3 keep non-Gulf supply at its 2024 level (no spare capacity assumed), except M3 reallocation among existing flows.
- **Sanctions and trade-policy changes**, including restrictions on Iranian and Russian trade, change observed trade patterns; the BACI baseline is missing Iranian crude exports in 2023-2024 and has incomplete Turkish imports.
- **AIS gaps and measurement**: EIA warns AIS data for Hormuz are especially unreliable from the end of February 2026, and observed EIA flows can include ship-to-ship transfers, floating storage or reporting gaps.
- **Routing changes not in the product rules**: carriers changed Panama/Suez usage for LNG and re-routed around the Cape; the model's calibrated 2024 avoidance shares are held fixed (or zero in the alternative), so a large change in avoidance behaviour is not captured.
- **Pipeline bypass assumptions**: the 2.6 mb/d pre-crisis and 4.7 mb/d after-the-fact cases bound total bypass; the split between Saudi Arabia and the UAE, the pro-rata sharing of the residual Hormuz flow among exporters, and the assumption that bypassed oil loads at Yanbu/Fujairah are all assumptions, not measured facts.

## Scenario closures (full closure, no bypass) and exposure

The eight main closure scenarios are evaluated on the 2024 baseline with calibrated avoidance. Every main scenario is **full closure, no bypass**, with zero residual flow. Frozen trade (M1) reroutes frozen trade and loses unreachable flows; Shared shortage (M2) runs component-aware IPF from the 2024 trade matrix to remaining supply and local availability-scaled importer totals. One supplementary Hormuz row adds a 4.7 mb/d crude pipeline bypass with zero residual flow (crude only; no LNG bypass). Scenario definitions and model equations are in `02_disruption_models.md`.

**Danish Straits and Turkish Straits M2 note.** The Shared shortage (M2) result for the Danish Straits assumes Baltic EU buyers take the Russian crude trapped in the Baltic; the EU has banned most seaborne Russian crude imports since December 2022, so this is unrealistic. The same check applies to the Turkish Straits M2, where the Black Sea component assumes Black Sea EU buyers take the Russian crude trapped inside the strait. **Use Frozen trade (M1) for the Danish and Turkish Straits.** M2 is kept in the result files for completeness only.

**Malacca closure distance.** Closing the Strait of Malacca, Sunda and Lombok loses no volume only because a longer route exists around the Indonesian passages represented in the grid. The extra distance is reported below: closing only the Strait of Malacca adds 15.7 % and 3.21 x 10^12 tonne-km for crude and 3.9 % and 0.1257 x 10^12 tonne-km for LNG; closing Malacca, Sunda and Lombok adds 35.3 % and 7.20 x 10^12 tonne-km (about 7.2 trillion tonne-km) for crude and 21.3 % and 0.683 x 10^12 tonne-km for LNG (Frozen trade (M1) and Shared shortage (M2) give the same flows for these closures). Exact values are in `results/scenario_summary.csv`.

**Turkish Straits and Danish Straits M2 rows are not shown in the table below; use Frozen trade (M1).** Shared shortage (M2) is unrealistic for those closures because it assumes EU buyers take Russian crude trapped inside the strait (see the note above); the M2 rows remain in `results/scenario_summary.csv` for completeness.

<!-- table:scenario_summary -->
| Scenario | Closed chokepoints | Treatment | Model | Product | Baseline Mt | Scenario Mt | Lost Mt | Lost share | Availability | Extra distance % | Extra x10^9 tonne-km | Isolated loading ports |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| hormuz | hormuz | full closure, no bypass | Frozen trade (M1) | crude | 1962.4 | 1297.3 | 665.10 | 33.9% | 0.661 | 0.00 | 0.0 | Basrah, Jebel Dhanna, Kharg Island, Mina al-Ahmadi, Ras Laffan, Ras Tanura |
| hormuz | hormuz | full closure, no bypass | Frozen trade (M1) | lng | 363.2 | 292.5 | 70.72 | 19.5% | 0.805 | 0.00 | 0.0 | Das Island, Ras Laffan |
| hormuz | hormuz | full closure, no bypass | Shared shortage (M2) | crude | 1962.4 | 1297.3 | 665.10 | 33.9% | 0.661 | 0.00 | 0.0 | Basrah, Jebel Dhanna, Kharg Island, Mina al-Ahmadi, Ras Laffan, Ras Tanura |
| hormuz | hormuz | full closure, no bypass | Shared shortage (M2) | lng | 363.2 | 292.5 | 70.72 | 19.5% | 0.805 | 0.00 | 0.0 | Das Island, Ras Laffan |
| malacca_open | malacca | full closure, no bypass | Frozen trade (M1) | crude | 1962.4 | 1962.4 | 0.00 | 0.0% | 1.000 | 15.72 | 3206.4 | - |
| malacca_open | malacca | full closure, no bypass | Frozen trade (M1) | lng | 363.2 | 363.2 | 0.00 | 0.0% | 1.000 | 3.92 | 125.7 | - |
| malacca_open | malacca | full closure, no bypass | Shared shortage (M2) | crude | 1962.4 | 1962.4 | 0.00 | 0.0% | 1.000 | 15.72 | 3206.4 | - |
| malacca_open | malacca | full closure, no bypass | Shared shortage (M2) | lng | 363.2 | 363.2 | 0.00 | 0.0% | 1.000 | 3.92 | 125.7 | - |
| malacca_all_closed | lombok, malacca, sunda | full closure, no bypass | Frozen trade (M1) | crude | 1962.4 | 1962.4 | 0.00 | 0.0% | 1.000 | 35.28 | 7195.9 | - |
| malacca_all_closed | lombok, malacca, sunda | full closure, no bypass | Frozen trade (M1) | lng | 363.2 | 363.2 | 0.00 | 0.0% | 1.000 | 21.28 | 683.0 | - |
| malacca_all_closed | lombok, malacca, sunda | full closure, no bypass | Shared shortage (M2) | crude | 1962.4 | 1962.4 | 0.00 | 0.0% | 1.000 | 35.28 | 7195.9 | - |
| malacca_all_closed | lombok, malacca, sunda | full closure, no bypass | Shared shortage (M2) | lng | 363.2 | 363.2 | 0.00 | 0.0% | 1.000 | 21.28 | 683.0 | - |
| suez_bab | bab_el_mandeb, suez | full closure, no bypass | Frozen trade (M1) | crude | 1962.4 | 1930.3 | 32.06 | 1.6% | 0.984 | 6.04 | 1209.4 | Yanbu |
| suez_bab | bab_el_mandeb, suez | full closure, no bypass | Frozen trade (M1) | lng | 363.2 | 363.2 | 0.00 | 0.0% | 1.000 | -0.01 | -0.2 | - |
| suez_bab | bab_el_mandeb, suez | full closure, no bypass | Shared shortage (M2) | crude | 1962.4 | 1930.3 | 32.06 | 1.6% | 0.984 | 6.02 | 1208.7 | Yanbu |
| suez_bab | bab_el_mandeb, suez | full closure, no bypass | Shared shortage (M2) | lng | 363.2 | 363.2 | 0.00 | 0.0% | 1.000 | -0.01 | -0.2 | - |
| hormuz_bab | bab_el_mandeb, hormuz | full closure, no bypass | Frozen trade (M1) | crude | 1962.4 | 1295.2 | 667.20 | 34.0% | 0.660 | 11.88 | 1547.0 | Basrah, Jebel Dhanna, Kharg Island, Mina al-Ahmadi, Ras Laffan, Ras Tanura |
| hormuz_bab | bab_el_mandeb, hormuz | full closure, no bypass | Frozen trade (M1) | lng | 363.2 | 292.5 | 70.72 | 19.5% | 0.805 | -0.01 | -0.2 | Das Island, Ras Laffan |
| hormuz_bab | bab_el_mandeb, hormuz | full closure, no bypass | Shared shortage (M2) | crude | 1962.4 | 1296.7 | 665.75 | 33.9% | 0.661 | 10.91 | 1661.3 | Basrah, Jebel Dhanna, Kharg Island, Mina al-Ahmadi, Ras Laffan, Ras Tanura |
| hormuz_bab | bab_el_mandeb, hormuz | full closure, no bypass | Shared shortage (M2) | lng | 363.2 | 292.5 | 70.72 | 19.5% | 0.805 | -0.01 | -0.3 | Das Island, Ras Laffan |
| turkish_straits | bosporus, dardanelles | full closure, no bypass | Frozen trade (M1) | crude | 1962.4 | 1858.1 | 104.31 | 5.3% | 0.947 | 0.00 | 0.0 | - |
| turkish_straits | bosporus, dardanelles | full closure, no bypass | Frozen trade (M1) | lng | 363.2 | 363.2 | 0.00 | 0.0% | 1.000 | 0.00 | 0.0 | - |
| danish_straits | danish_straits | full closure, no bypass | Frozen trade (M1) | crude | 1962.4 | 1871.2 | 91.24 | 4.6% | 0.954 | 0.00 | 0.0 | - |
| danish_straits | danish_straits | full closure, no bypass | Frozen trade (M1) | lng | 363.2 | 358.3 | 4.92 | 1.4% | 0.986 | 0.00 | 0.0 | - |
| panama | panama | full closure, no bypass | Frozen trade (M1) | crude | 1962.4 | 1962.4 | 0.00 | 0.0% | 1.000 | 0.00 | 0.0 | - |
| panama | panama | full closure, no bypass | Frozen trade (M1) | lng | 363.2 | 363.2 | 0.00 | 0.0% | 1.000 | 0.70 | 22.5 | - |
| panama | panama | full closure, no bypass | Shared shortage (M2) | crude | 1962.4 | 1962.4 | 0.00 | 0.0% | 1.000 | 0.00 | 0.0 | - |
| panama | panama | full closure, no bypass | Shared shortage (M2) | lng | 363.2 | 363.2 | 0.00 | 0.0% | 1.000 | 0.70 | 22.5 | - |
| hormuz_bypass47 | hormuz | 4.7 mb/d crude bypass, zero residual | Frozen trade (M1) | crude | 1962.4 | 1532.0 | 430.42 | 21.9% | 0.781 | 0.00 | 0.0 | Basrah, Jebel Dhanna, Kharg Island, Mina al-Ahmadi, Ras Laffan, Ras Tanura |
| hormuz_bypass47 | hormuz | 4.7 mb/d crude bypass, zero residual | Shared shortage (M2) | crude | 1962.4 | 1532.0 | 430.42 | 21.9% | 0.781 | 0.00 | 0.0 | Basrah, Jebel Dhanna, Kharg Island, Mina al-Ahmadi, Ras Laffan, Ras Tanura |

The heat map below shows the share of seaborne imports lost by region, with crude and LNG in separate panels (crude and LNG tonnes are not added). All scenarios shown are full closure, no bypass; all-zero rows (below 0.001% share) are omitted. USA shares exclude overland Canadian crude, and EU-27 excludes intra-EU trade. M2 for Danish Straits and Turkish Straits is not used (see the note above).

![Scenario exposure heat map](img/scenario_exposure_heatmap.png)

### Exposure key table for the Hormuz scenario (full closure, no bypass)

The tables below show crude oil (first) and LNG (second) separately for the Strait of Hormuz full-closure scenario. EU-27 days of cover is n/a because EIA lists no single EU-27 figure; China's 4Q25 stock includes commercial stocks, so it is not directly comparable to the strategic stocks of the other countries. **USA shares cover seaborne imports only and exclude overland Canadian crude.**

**Crude oil**

<!-- table:exposure_crude -->
| Model | Region | Baseline imports Mt | Exposed share | Lost Mt | Lost share | Extra 10^9 tonne-miles | HHI baseline to scenario | Days of cover (crude only) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| Frozen trade (M1) | EU27 | 453.6 | 13.8% | 62.8 | 13.8% | 0.000 | 0.090 to 0.107 | n/a |
| Frozen trade (M1) | CHN | 462.9 | 40.1% | 185.5 | 40.1% | 0.000 | 0.098 to 0.120 | 376.1 |
| Frozen trade (M1) | USA | 134.3 | 20.9% | 28.1 | 20.9% | 0.000 | 0.096 to 0.120 | 734.3 |
| Frozen trade (M1) | IND | 243.5 | 41.2% | 100.3 | 41.2% | 0.000 | 0.213 to 0.424 | 10.5 |
| Frozen trade (M1) | JPN | 116.9 | 76.3% | 89.2 | 76.3% | 0.000 | 0.344 to 0.332 | 147.3 |
| Frozen trade (M1) | KOR | 137.0 | 64.4% | 88.2 | 64.4% | 0.000 | 0.187 to 0.234 | 44.7 |
| Shared shortage (M2) | EU27 | 453.6 | 13.8% | 165.0 | 36.4% | 0.000 | 0.090 to 0.110 | n/a |
| Shared shortage (M2) | CHN | 462.9 | 40.1% | 156.9 | 33.9% | 0.000 | 0.098 to 0.111 | 444.6 |
| Shared shortage (M2) | USA | 134.3 | 20.9% | 45.5 | 33.9% | 0.000 | 0.096 to 0.113 | 453.1 |
| Shared shortage (M2) | IND | 243.5 | 41.2% | 82.5 | 33.9% | 0.000 | 0.213 to 0.349 | 12.7 |
| Shared shortage (M2) | JPN | 116.9 | 76.3% | 39.6 | 33.9% | 0.000 | 0.344 to 0.218 | 331.3 |
| Shared shortage (M2) | KOR | 137.0 | 64.4% | 46.4 | 33.9% | 0.000 | 0.187 to 0.274 | 84.9 |

**LNG**

<!-- table:exposure_lng -->
| Model | Region | Baseline imports Mt | Exposed share | Lost Mt | Lost share | Extra 10^9 tonne-miles | HHI baseline to scenario | Days of cover (crude only) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| Frozen trade (M1) | EU27 | 73.4 | 10.3% | 7.5 | 10.3% | 0.000 | 0.238 to 0.283 | n/a |
| Frozen trade (M1) | CHN | 76.3 | 25.2% | 19.2 | 25.2% | 0.000 | 0.204 to 0.261 | n/a |
| Frozen trade (M1) | USA | 1.9 | 0.0% | 0.0 | 0.0% | 0.000 | 0.400 to 0.400 | n/a |
| Frozen trade (M1) | IND | 26.9 | 53.8% | 14.5 | 53.8% | 0.000 | 0.234 to 0.204 | n/a |
| Frozen trade (M1) | JPN | 65.8 | 5.8% | 3.8 | 5.8% | 0.000 | 0.199 to 0.222 | n/a |
| Frozen trade (M1) | KOR | 46.1 | 20.2% | 9.3 | 20.2% | 0.000 | 0.149 to 0.176 | n/a |
| Shared shortage (M2) | EU27 | 73.4 | 10.3% | 14.3 | 19.5% | 0.000 | 0.238 to 0.281 | n/a |
| Shared shortage (M2) | CHN | 76.3 | 25.2% | 14.9 | 19.5% | 0.000 | 0.204 to 0.267 | n/a |
| Shared shortage (M2) | USA | 1.9 | 0.0% | 0.4 | 19.5% | 0.000 | 0.400 to 0.420 | n/a |
| Shared shortage (M2) | IND | 26.9 | 53.8% | 5.2 | 19.5% | 0.000 | 0.234 to 0.252 | n/a |
| Shared shortage (M2) | JPN | 65.8 | 5.8% | 12.8 | 19.5% | 0.000 | 0.199 to 0.224 | n/a |
| Shared shortage (M2) | KOR | 46.1 | 20.2% | 9.0 | 19.5% | 0.000 | 0.149 to 0.182 | n/a |

The scenario results show the expected contrast between M1 and M2 under Hormuz: M1 concentrates the loss on regions that bought from Gulf exporters (Japan and Korea lose 50.9 % and 53.3 % of combined seaborne imports; crude shares are 76.3 % and 64.4 %), while M2 spreads the shortage more uniformly (about 28-34 % across the six regions for combined imports, with the EU external share affected by intra-EU trade aggregation). In the Turkish and Danish Straits scenarios the graph has local sea components (Black Sea and Baltic); M1 loses more trade than M2 because shared shortage can reallocate within components, but as noted above Shared shortage (M2) is unrealistic for those two closures and Frozen trade (M1) should be used. For Danish Straits crude, Frozen trade (M1) loses 91.2 Mt (4.6 %) while Shared shortage (M2) loses only 2.25 Mt (0.1 %), because main-component supply can meet main demand and the Baltic component's own supply almost covers its local demand; this difference is a model assumption about how shared shortage is distributed, not a forecast.

### Scenario lost-share values by product (heat-map data)

**Crude oil lost share of seaborne imports** (USA columns exclude overland Canadian crude)

<!-- table:lost_share_crude -->
| Scenario | Model | EU-27 | China | United States | India | Japan | South Korea |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| hormuz | Frozen trade (M1) | 13.8% | 40.1% | 20.9% | 41.2% | 76.3% | 64.4% |
| hormuz | Shared shortage (M2) | 36.4% | 33.9% | 33.9% | 33.9% | 33.9% | 33.9% |
| malacca_open | Frozen trade (M1) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| malacca_open | Shared shortage (M2) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| malacca_all_closed | Frozen trade (M1) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| malacca_all_closed | Shared shortage (M2) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| suez_bab | Frozen trade (M1) | 0.9% | 1.7% | 1.2% | 1.3% | 4.0% | 3.5% |
| suez_bab | Shared shortage (M2) | 1.8% | 1.6% | 1.6% | 1.6% | 1.6% | 1.6% |
| hormuz_bab | Frozen trade (M1) | 13.8% | 40.1% | 22.1% | 41.2% | 76.3% | 64.4% |
| hormuz_bab | Shared shortage (M2) | 36.4% | 33.9% | 34.3% | 33.9% | 33.9% | 33.9% |
| turkish_straits | Frozen trade (M1) | 10.1% | 0.2% | 1.3% | 19.1% | 0.0% | 1.1% |
| danish_straits | Frozen trade (M1) | 10.5% | 0.2% | 0.0% | 17.0% | 0.0% | 0.0% |
| panama | Frozen trade (M1) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| panama | Shared shortage (M2) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

**LNG lost share of seaborne imports** (USA columns exclude overland Canadian crude)

<!-- table:lost_share_lng -->
| Scenario | Model | EU-27 | China | United States | India | Japan | South Korea |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| hormuz | Frozen trade (M1) | 10.3% | 25.2% | 0.0% | 53.8% | 5.8% | 20.2% |
| hormuz | Shared shortage (M2) | 19.5% | 19.5% | 19.5% | 19.5% | 19.5% | 19.5% |
| malacca_open | Frozen trade (M1) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| malacca_open | Shared shortage (M2) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| malacca_all_closed | Frozen trade (M1) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| malacca_all_closed | Shared shortage (M2) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| suez_bab | Frozen trade (M1) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| suez_bab | Shared shortage (M2) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| hormuz_bab | Frozen trade (M1) | 10.3% | 25.2% | 0.0% | 53.8% | 5.8% | 20.2% |
| hormuz_bab | Shared shortage (M2) | 19.5% | 19.5% | 19.5% | 19.5% | 19.5% | 19.5% |
| turkish_straits | Frozen trade (M1) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| danish_straits | Frozen trade (M1) | 6.7% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| panama | Frozen trade (M1) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| panama | Shared shortage (M2) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

## Weak points and limitations

- **Retrospective and conditional**: 2026 EIA numbers were known when the models were written, residual Hormuz flows are observed 2026 inputs, the 2.6 mb/d bypass is from June 2025 and the 4.7 mb/d bypass from the EIA page updated 3 March 2026 (after-the-fact information); the long-haul Suez rule was added after seeing 2022-2023 mismatches, so 2022-2023 are not independent checks for Suez, Bab el-Mandeb and the Cape.
- **Residual and bypass are inputs**: Hormuz itself is excluded; who actually passed is not in our data and the pro-rata sharing among Gulf exporters is an assumption. Bypass capacities and the UAE spare rule are inputs/cases; cap effects leave unused bypass capacity in some exporter/quarter cases.
- **No demand response, stock draws, spare non-Gulf capacity or sanctions**: supply outside the Gulf is held at 2024 level; world demand falls by exactly lost supply; importers do not substitute beyond the matrix mechanics.
- **Fixed avoidance and Panama shares**: calibrated 2024 shares are kept; the zero-avoidance alternative shows sensitivity but neither is fitted to 2026.
- **Graph and data limitations**: 1-degree sea grid with explicit links, no canal capacity/tolls/queueing, no Arctic shortcut; Iranian crude exports are absent in 2023-2024 BACI and Turkish imports are flagged incomplete; EIA blanks are missing; AIS gaps especially for Hormuz after February 2026.
- **Disconnected sea components in scenarios**: the Turkish and Danish straits closures isolate Black Sea/Baltic local components; the component-aware M2 availability rule is a modelling choice and the M2/M1 gap in those scenarios is sensitive to it. Closing Malacca, Sunda and Lombok does not isolate Asia in this 1-degree graph because unnamed Indonesian passages (such as Ombai/Wetar) remain represented as grid water; the scenario reports zero lost volume and only extra distance.
- **Metrics have few observations and wide leave-one-chokepoint-out ranges**: six chokepoints (five scored for LNG) and two quarters are few data points, and 2Q26 and 3Q26 are not independent; sign hits with dead bands are coarse and the pooled MAE ranking changes when one chokepoint is dropped.
- **M2 for Danish and Turkish Straits is unrealistic**: it assumes EU buyers take Russian crude trapped inside the strait, but the EU has banned most seaborne Russian crude imports since December 2022; use Frozen trade (M1).
- **USA shares exclude overland Canadian crude** and EU-27 excludes intra-EU trade; combined crude+LNG tonnes in the CSV are a mass aggregate, not an energy-equivalent aggregate.

## Exercises

1. Using `results/disruption_comparison.csv`, find the observed 2Q26 change at the Strait of Malacca for crude oil and verify that the Frozen trade (M1) predicted error with the 2.6 mb/d bypass is $(-4.69)-(-5.63)=+0.94$ mb/d (rounded values).
2. If Persistence (M0) has MAE 1.492 mb/d and Least-distance reallocation (M3), theta=1 has MAE 0.694 mb/d, what is the ratio to Persistence (M0) to three decimals, and what does a ratio below 1 mean?
3. Why is days of cover for EU-27 left blank in the exposure table even though France and Spain have EIA stock entries?
4. In the Hormuz scenario, why does Shared shortage (M2) give a smaller Japanese loss share than Frozen trade (M1), and why is that not a claim about what would happen in reality?

<details><summary>Short answers</summary>

1. Observed change is $11.5-17.133=-5.633$ mb/d; Frozen trade (M1) predicts -4.69 mb/d (2Q26, calibrated, bypass 2.6), so error = predicted - observed = +0.94 mb/d (rounded).
2. $0.694/1.492=0.465$. A ratio below 1 means the model's MAE is lower than the naive no-change benchmark Persistence (M0) on the same scored observations.
3. EIA's strategic inventory table lists individual countries and "Other OECD Europe", not a single EU-27 total; we do not sum or substitute it, so EU-27 days of cover is n/a.
4. Shared shortage (M2) uses iterative proportional fitting with world availability scaling and shares the shortage across importers, so it allocates part of the remaining supply to Japan and reduces its loss share relative to Frozen trade (M1)'s frozen Gulf customers. It is an assumption of the shared-shortage model, not a forecast or evidence about actual Japanese procurement.

</details>
