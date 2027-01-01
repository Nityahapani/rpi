# Rajkot Price Index - 2027-01


- Reference month 2026-11: index **107.86**, YoY **6.22%**
- Latest month 2027-01 (nowcast): index **107.58**  (95% CI 107.12-108.58)
- Nowcast 90% band for 2027-01: **106.13 - 109.05** (split-conformal from a rolling-origin back-test on official data; conservative)
- Month-on-month: **0.03%**
- Year-on-year: **5.43%**
- Weight with a real quote in this vintage, before any imputation: **30.8%** (the rest of this month's basket is filled by the rules below or by an official stand-in - it is NOT the same as the share that is independent of MoSPI)

## What is independent vs official-linked
- Official-linked stand-ins (MoSPI Gujarat-urban item indices) fill items with no independent source yet; they run to 2026-11. Their plan weight: 10.7%.
- Independent of MoSPI (observed, proxied or modelled): 89.3% of plan weight (in the latest month 2027-01: 46.6%). Months after 2026-11 are a nowcast: a trailing gap with no observation is filled by the seasonal-trend prior (long-run mean monthly change plus an empirical-Bayes-shrunk calendar-month deviation from 11 years of official Gujarat-urban data), while interior gaps and items without a seasonal table fall back to the item's own 12-month mean drift. Back-tested one-month-ahead error about 0.6 pp.
- No data at all: 0.0% of weight.

## Robustness variants (latest index level)
| item | level |
|---|---|
| geks_jevons | 107.58 |
| jevons_chain | 107.58 |
| regular_price | 107.58 |

## Divisions (change since base)
| item | % change |
|---|---|
| Personal care & misc. | 16.18 |
| Restaurants & accommodation | 13.23 |
| Transport | 12.91 |
| Education | 10.99 |
| Information & communication | 9.11 |
| Clothing & footwear | 6.42 |
| Household goods & services | 6.39 |
| Food & non-alcoholic beverages | 5.61 |
| Housing, water, electricity, fuels | 5.25 |
| Health | 3.96 |
| Recreation & culture | 3.37 |

_Weights: APPROX: MoSPI CPI2024 all-India urban group shares x Gujarat-urban division weights implied from official indices (ridge lambda=0.001, hold-out RMSE 0.013 idx pts vs 0.133 for all-India weights); within-group weights recovered node by node from the published official index tree (rpi/hierweights.py, blocked-CV ridge, top-down redistribution of unmapped branches); covers 92.8% of basket | price-updated to 2025-01 with official item indices. Run: 20270101T133955355398Z._