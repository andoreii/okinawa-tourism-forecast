# 0003 leakage guards in features

Status: accepted

## Decision
- Everything derived from arrivals, FX, JNTO or weather is shifted at least 1 month, so month t only sees t-1 and older.
- Weather and typhoons for the target month aren't known when forecasting, so they're lagged too. Their same-month effect is only looked at descriptively in the EDA.
- Calendar features (month, holidays, covid flag) are known ahead and aren't shifted.
- `shift()` lags assume no missing months inside a series. `check_contiguous` enforces that.
- foreign_total is the sum of the other series, so it's not modelled.
- `test_no_leakage_from_current_month` changes month t's raw values and checks that no feature at t moves.

## Known gap
The prefecture publishes about 25 days after month end, so in real use lag_1 isn't available yet. lag_2 would be stricter.
