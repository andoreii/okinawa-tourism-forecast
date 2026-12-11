# 0005 evaluation setup and recursive forecast

Status: accepted

## Decision
- CV test months start at 2023-01. MAPE during covid means nothing (near-zero foreign arrivals). 2024+ is reported separately, because 2023 is reopening noise.
- WAPE is the headline. MAPE skips months where actual = 0 (France and Indonesia round to 0 sometimes). WAPE still counts them.
- SARIMA is refit every 6 months and re-filtered with fixed params in between, to keep runtime down.
- 12-month forecast: series end at different months (prelim months only have domestic), so it starts from the earliest end. Future rows that are already observed are dropped.
- Future exogenous values: actual FX if known, otherwise hold the last value. JNTO actual if published, otherwise same month last year scaled by the latest 3-month YoY. Weather and typhoons: actual if known, otherwise the monthly climatology.
