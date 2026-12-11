# okinawa-tourism-forecast

Side project: forecasting monthly tourist arrivals to Okinawa by origin country, and trying to figure out what actually moves them (exchange rates, weather, typhoons, holidays).

Pipeline is plain python + DuckDB + SQL files, then LightGBM vs SARIMA vs seasonal naive, plus a Streamlit dashboard.

![trends](reports/figures/app_trends.jpg)
![single year](reports/figures/app_single_year.jpg)
![forecast](reports/figures/app_forecast.jpg)

## Data

| source | what | notes |
|---|---|---|
| Okinawa Prefecture 入域観光客統計 | monthly arrivals, domestic + 14 countries + "other" | fiscal-year Excel files, one sheet per month. 2011-04 to 2026-08 by country |
| JNTO 訪日外客数 | monthly arrivals to all of Japan by country | used as a feature (lagged). source: 日本政府観光局（JNTO） |
| FRED (H.10) | daily FX, JPY/USD + 11 other currencies | cross rates to get JPY per unit of each origin currency |
| Open-Meteo archive | daily Naha weather | swapped in for JMA's obsdl, which is a manual web form |
| JMA RSMC best track | typhoon tracks | storms within 300km of Naha per month |
| `holidays` package | public holidays for each origin country | |

Countries: taiwan, korea, china, hong_kong, usa, canada, uk, france, thailand, singapore, malaysia, indonesia, australia, other, plus domestic. Thailand/Singapore/Malaysia/Indonesia start 2013-06 and Canada/Australia 2016-04 (that's when the prefecture started breaking them out).

## Running it

Needs [uv](https://docs.astral.sh/uv/). No API keys.

```bash
uv sync
uv run python src/ingest.py      # downloads to data/raw (~15MB)
uv run python src/transform.py   # parses excel, runs sql/*.sql, builds data/processed/okinawa.duckdb
uv run python src/train.py       # cv, final model, shap, 12 month forecast (~1 min)
uv run streamlit run app.py
uv run pytest
```

EDA is in `notebooks/eda.ipynb`.

## Models

All on log1p(arrivals). 1-month-ahead, expanding window, retrained every month from 2023-01 to 2026-08. Every lag/FX/JNTO/weather feature is shifted by at least a month, and there's a test that changes month t's values and checks no feature at month t moves.

- **seasonal naive**: same month last year
- **SARIMA** (1,1,1)(0,1,1,12) per country with a covid dummy, refit every 6 months
- **LightGBM**: one global model across all countries. lags 1/2/3/6/12, rolling mean, yoy change, 12-month FX change, JNTO arrivals, last month's weather/typhoons, holidays, covid flag

WAPE = sum|error| / sum(actual). Domestic is ~650k/month so it dominates `wape_all`, which is why there's a foreign-only column too.

| window | model | wape_all | wape_foreign | median country MAPE |
|---|---|---|---|---|
| 2023+ | seasonal naive | 0.169 | 0.447 | 0.511 |
| 2023+ | SARIMA | 0.431 | 1.389 | 0.821 |
| 2023+ | **LightGBM** | **0.125** | **0.216** | **0.398** |
| 2024+ | seasonal naive | 0.126 | 0.375 | 0.346 |
| 2024+ | SARIMA | 0.139 | 0.305 | 0.360 |
| 2024+ | **LightGBM** | **0.116** | **0.202** | **0.305** |

The 2023 window is rough on anything seasonal because of the reopening. Seasonal naive compares against 2022 (near zero), and SARIMA blew up on taiwan/hong kong as it tried to extrapolate the recovery. 2024+ is the fairer comparison.

Per country MAPE, 2024+ (full table in `reports/metrics_by_country.csv`):

| country | LightGBM | SARIMA | seasonal naive | avg/month |
|---|---|---|---|---|
| domestic | 0.087 | 0.090 | **0.047** | 647,700 |
| taiwan | **0.185** | 0.290 | 0.343 | 90,900 |
| korea | **0.113** | 0.261 | 0.277 | 44,400 |
| china | **0.432** | 0.706 | 1.373 | 24,700 |
| hong_kong | **0.194** | 0.327 | 0.246 | 17,400 |
| usa | 0.428 | **0.288** | 0.325 | 4,200 |
| france | **0.383** | 0.508 | 0.488 | 500 |

![shap](reports/figures/shap_summary.png)

## Findings

- **Seasonality is different per market.** Domestic peaks in August (index 1.26 vs. an average month, 2014-19), Taiwan in June (1.38), Korea in January (1.32).
- **COVID**: foreign arrivals were zero for most of 2020-04 to 2022. Korea was back above its 2019 same-month level by 2023-09, Hong Kong by 2024-01, Taiwan by 2024-08. Foreign total hit 2,835,400 in 2025 vs 2,930,000 in 2019 (0.97x).
- **Country mix shifted to Taiwan**: 32% of foreign arrivals in 2019 → 40% in 2025. Korea is 1.53x its 2019 level, China 0.56x.
- **China fell off a cliff again**: down 48-85% YoY every month from 2025-12 to 2026-08 (mostly 70%+), after China's Nov 2025 advisory against travel to Japan. Nothing in the features predicts that. China has the worst MAPE of the big markets.
- **FX matters, moderately**: pooled YoY regression with country fixed effects, outside COVID/reopening: elasticity **0.58** (se 0.18, n=1472, p=0.001). So a 10% weaker yen goes with ~5.8% more arrivals. It's strongest for Korea (corr 0.48), Taiwan (0.35) and Hong Kong (0.33).
- **Typhoons dent domestic arrivals a bit**: about -1.1% per 24h of a storm within 300km (pre-COVID, controlling for month and trend, p<0.001).
- **In the model**, last month's arrivals and the 3-month rolling mean do most of the work. JNTO national arrivals is the top external feature. FX change, weather and holidays are small.

## Known issues / TODO

- **The FX what-if slider doesn't use LightGBM.** I tried that first. A +20% yen move gave Korea +175%, because the yen weakened ~20% during 2022-23, right as arrivals exploded after reopening, so the trees learned "weak yen = huge growth". Dropping the FX level feature (it's basically a time/country ID) helped, but it was still nonsense. The slider now applies the 0.58 elasticity to the base forecast, which is simple but at least defensible.
- Seasonal naive beats LightGBM on domestic (4.7% vs 8.7% MAPE). A per-series model for domestic would probably do better. I tried a "seasonal naive + drift" feature and it didn't help, so I stopped tuning on the test window.
- The 12-month forecast is recursive, so it carries recent momentum forward. Taiwan is +20-30% YoY in 2026, and the forecast keeps that going into 2027, which is probably too optimistic.
- The prefecture publishes ~25 days after month end, so in real life lag_1 isn't available at forecast time. lag_2 would be more honest.
- All prefecture numbers are rounded to 100, so France/Indonesia (~400-500/month) are mostly rounding noise and sometimes 0. MAPE skips the zero months.
- Preliminary (速報) monthly reports have no country breakdown, so the latest 2 months only have domestic/foreign totals.
- The best-track file only goes to 2026-08. Later months use climatology in the forecast.
- LightGBM on macOS: the pip wheel needs Homebrew's libomp, so `pyproject.toml` builds it from source without OpenMP. Slower to install, works fine at this data size.
- TODO: prediction intervals (quantile LightGBM), and a model of per-airline seat capacity, which probably explains a lot of the Korea/Taiwan swings.
