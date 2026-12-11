# 0004 fx features and the what-if slider

Status: accepted

## Context
The first version used log FX level plus 12-month change, and fed shocked FX through LightGBM for the slider. A +20% yen move gave Korea +175%. The level is basically a time/country id (KRW ~0.1, USD ~150, yen weakest in 2024). The 12-month change is confounded with the 2022-23 reopening, when the yen fell ~20% just as arrivals exploded.

## Decision
- The model only gets `fx_chg12_lag1`, not the level.
- The slider applies a pooled elasticity to the base forecast: YoY log arrivals on YoY log FX with country fixed effects, dropping 2020-2023 (covid + reopening noise). Estimate: 0.58 (se 0.18).
- FX enters with a lag, so the first forecast month is left alone.
- Cross rates: JPY per unit = DEXJPUS / DEXxxUS, or DEXJPUS * DEXUSxx for the three USD-per-unit quotes. Indonesia and other have no clean series and use USD. FRED rows for US holidays are blank and get dropped.
