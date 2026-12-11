from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "okinawa.duckdb"

LAGS = [1, 2, 3, 6, 12]

FEATURES = (
    [f"lag_{l}" for l in LAGS]
    + ["roll3", "yoy_lag1", "fx_chg12_lag1", "jnto_log_lag1",
       "temp_lag1", "precip_lag1", "typhoon_count_lag1", "typhoon_hours_lag1",
       "month_num", "holiday_days", "jp_holiday_days", "covid", "covid_lag12", "country"]
)


def load_monthly(db=DB):
    con = duckdb.connect(str(db), read_only=True)
    df = con.sql("select * from monthly").df()
    con.close()
    df["month"] = pd.to_datetime(df["month"])
    # duckdb hands back nullable Int64 for jnto (has nulls), shap/numpy don't like it
    df["jnto_arrivals"] = df["jnto_arrivals"].astype("float64")
    return df


def add_features(df):
    # foreign_total is just the sum of the rest, don't model it
    df = df[df["country"] != "foreign_total"].copy()
    df = df.sort_values(["country", "month"]).reset_index(drop=True)
    df["y"] = np.log1p(df["arrivals"])
    g = df.groupby("country")

    # everything derived from y / fx / jnto / weather is shifted >= 1 so month t only sees t-1 and older
    for l in LAGS:
        df[f"lag_{l}"] = g["y"].shift(l)
    df["roll3"] = g["y"].transform(lambda s: s.shift(1).rolling(3).mean())
    df["yoy_lag1"] = g["y"].shift(1) - g["y"].shift(13)

    # only the yoy change goes in the model. the raw level is basically a time/country id
    # (krw ~0.1, usd ~150, yen weakest in 2024) and made the what-if slider extrapolate like crazy
    fx_log = np.log(df["jpy_per_unit"])
    df["fx_log_lag1"] = fx_log.groupby(df["country"]).shift(1)
    df["fx_chg12_lag1"] = df["fx_log_lag1"] - fx_log.groupby(df["country"]).shift(13)
    df["jnto_log_lag1"] = np.log1p(g["jnto_arrivals"].shift(1))

    # weather/typhoon of the target month isn't known when forecasting, so lag it too
    df["temp_lag1"] = g["temp_mean"].shift(1)
    df["precip_lag1"] = g["precip_mm"].shift(1)
    df["typhoon_count_lag1"] = g["typhoon_count"].shift(1)
    df["typhoon_hours_lag1"] = g["typhoon_hours"].shift(1)

    # calendar stuff is known ahead, no shift needed
    df["month_num"] = df["month"].dt.month
    df["covid_lag12"] = g["covid"].shift(12).fillna(0)
    df["country"] = df["country"].astype("category")
    return df


def check_contiguous(df):
    # shift() lags assume no missing months inside a series
    for c, s in df.groupby("country", observed=True)["month"]:
        s = s.sort_values()
        expected = pd.date_range(s.iloc[0], s.iloc[-1], freq="MS")
        if len(expected) != len(s):
            raise ValueError(f"{c} has gaps")
    return True


def model_frame(db=DB):
    raw = load_monthly(db)
    df = add_features(raw)
    check_contiguous(df)
    # need at least lag_1 to say anything
    return df[df["lag_1"].notna()].reset_index(drop=True)
