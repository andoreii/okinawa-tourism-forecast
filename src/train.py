import sys
import time
import warnings
from pathlib import Path

import lightgbm as lgb
import matplotlib
import numpy as np
import pandas as pd
from statsmodels.tsa.statespace.sarimax import SARIMAX

sys.path.insert(0, str(Path(__file__).resolve().parent))
from features import FEATURES, add_features, load_monthly, model_frame

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
MODELS = ROOT / "models"
REPORTS = ROOT / "reports"

TEST_START = "2023-01-01"
SARIMA_REFIT_EVERY = 6

LGB_PARAMS = dict(
    objective="regression", learning_rate=0.03, n_estimators=600, num_leaves=15,
    min_child_samples=10, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
    reg_lambda=1.0, verbose=-1, random_state=42,
)


def fit_lgb(train):
    m = lgb.LGBMRegressor(**LGB_PARAMS)
    m.fit(train[FEATURES], train["y"], categorical_feature=["country"])
    return m


def cv_lgb(df):
    preds = []
    for m in sorted(df.loc[df["month"] >= TEST_START, "month"].unique()):
        train = df[df["month"] < m]
        test = df[df["month"] == m]
        model = fit_lgb(train)
        p = np.expm1(model.predict(test[FEATURES]))
        preds.append(pd.DataFrame({"month": m, "country": test["country"].astype(str).values,
                                   "model": "lightgbm", "pred": p}))
    return pd.concat(preds)


def cv_naive(df):
    out = df[df["month"] >= TEST_START][["month", "country", "lag_12"]].copy()
    out["pred"] = np.expm1(out["lag_12"])
    out["model"] = "seasonal_naive"
    out["country"] = out["country"].astype(str)
    return out[["month", "country", "model", "pred"]]


def cv_sarima(df):
    preds = []
    for country, s in df.groupby("country", observed=True):
        s = s.set_index("month").sort_index()
        y = s["y"].asfreq("MS")
        exog = s["covid"].asfreq("MS").astype(float)
        test_months = y.index[y.index >= TEST_START]
        res = None
        for i, m in enumerate(test_months):
            y_tr, x_tr = y[y.index < m], exog[exog.index < m]
            if res is None or i % SARIMA_REFIT_EVERY == 0:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    res = SARIMAX(y_tr, exog=x_tr, order=(1, 1, 1), seasonal_order=(0, 1, 1, 12),
                                  enforce_stationarity=False, enforce_invertibility=False
                                  ).fit(disp=False, maxiter=200)
                fitted = res
            else:
                fitted = res.apply(y_tr, exog=x_tr)
            fc = fitted.forecast(1, exog=exog.loc[[m]].values.reshape(-1, 1))
            preds.append((m, str(country), "sarima", float(np.expm1(fc.iloc[0]))))
    return pd.DataFrame(preds, columns=["month", "country", "model", "pred"])


def metrics(preds, actual):
    d = preds.merge(actual, on=["month", "country"])
    d["abs_err"] = (d["pred"] - d["arrivals"]).abs()
    d["ape"] = (d["abs_err"] / d["arrivals"]).where(d["arrivals"] > 0)
    rows = []
    for window, start in [("2023+", "2023-01-01"), ("2024+", "2024-01-01")]:
        w = d[d["month"] >= start]
        for model, g in w.groupby("model"):
            foreign = g[g["country"] != "domestic"]
            rows.append({
                "window": window, "model": model,
                "wape_all": g["abs_err"].sum() / g["arrivals"].sum(),
                "wape_foreign": foreign["abs_err"].sum() / foreign["arrivals"].sum(),
                "mape_median_country": g.groupby("country")["ape"].mean().median(),
                "n": len(g),
            })
    overall = pd.DataFrame(rows)
    per_country = []
    for window, start in [("2023+", "2023-01-01"), ("2024+", "2024-01-01")]:
        pc = (d[d["month"] >= start].groupby(["country", "model"])
              .agg(mape=("ape", "mean"), avg_arrivals=("arrivals", "mean")).reset_index())
        per_country.append(pc.assign(window=window))
    per_country = pd.concat(per_country)
    return overall, per_country, d


def future_rows(hist, start, horizon, raw):
    months = pd.date_range(start, periods=horizon, freq="MS")
    fx = raw[raw["jpy_per_unit"].notna()][["month", "country", "jpy_per_unit"]]
    clim = raw.groupby(raw["month"].dt.month)[["temp_mean", "precip_mm", "typhoon_count", "typhoon_hours"]].mean()
    rows = []
    for c in hist["country"].unique():
        h = hist[hist["country"] == c].iloc[-1]
        fx_c = fx[fx["country"] == c].set_index("month")["jpy_per_unit"]
        jn = raw[(raw["country"] == c)].set_index("month")["jnto_arrivals"]
        for m in months:
            r = {"month": m, "country": c, "arrivals": np.nan, "covid": 0, "is_prelim": False}
            if len(fx_c):
                r["jpy_per_unit"] = fx_c.get(m, fx_c.iloc[-1])
            else:
                r["jpy_per_unit"] = np.nan
            if m in jn.index and pd.notna(jn.get(m)):
                r["jnto_arrivals"] = jn[m]
            elif jn.notna().sum() > 24:
                last = jn.dropna()
                ratio = last.iloc[-3:].sum() / last.shift(12).iloc[-3:].sum()
                ly = jn.get(m - pd.DateOffset(years=1), np.nan)
                r["jnto_arrivals"] = ly * ratio if pd.notna(ly) else last.iloc[-1]
            else:
                r["jnto_arrivals"] = np.nan
            known_weather = raw[(raw["month"] == m)]
            for col in ["temp_mean", "precip_mm", "typhoon_count", "typhoon_hours"]:
                v = known_weather[col].iloc[0] if len(known_weather) and pd.notna(known_weather[col].iloc[0]) else clim.loc[m.month, col]
                r[col] = v
            r["holiday_days"] = h["holiday_days"]
            rows.append(r)
    return pd.DataFrame(rows)


def holiday_counts(months, countries):
    import holidays as hol
    from transform import HOLIDAY_CODES
    out = {}
    years = sorted({m.year for m in months})
    jp = hol.country_holidays("JP", years=years)
    for c in countries:
        code = HOLIDAY_CODES.get(c)
        hs = hol.country_holidays(code, years=years) if code else {}
        for m in months:
            out[(m, c)] = sum(1 for d in hs if d.year == m.year and d.month == m.month)
    jp_counts = {m: sum(1 for d in jp if d.year == m.year and d.month == m.month) for m in months}
    return out, jp_counts


def recursive_forecast(model, raw, horizon=12):
    raw = raw[raw["country"] != "foreign_total"].copy()
    hist = raw.copy()
    last_month = {c: g["month"].max() for c, g in hist.groupby("country")}
    out = []
    start = min(last_month.values()) + pd.DateOffset(months=1)
    end = start + pd.DateOffset(months=horizon - 1)
    months = pd.date_range(start, end, freq="MS")
    hcounts, jpcounts = holiday_counts(months, list(last_month))
    fut = future_rows(hist, start, horizon, raw)
    fut["holiday_days"] = [hcounts[(m, c)] for m, c in zip(fut["month"], fut["country"])]
    fut["jp_holiday_days"] = [jpcounts[m] for m in fut["month"]]
    fut = fut[[m > last_month[c] for m, c in zip(fut["month"], fut["country"])]]

    work = pd.concat([hist, fut], ignore_index=True)
    for m in months:
        f = add_features(work)
        rows = f[(f["month"] == m) & f["arrivals"].isna()]
        if rows.empty:
            continue
        p = np.expm1(model.predict(rows[FEATURES]))
        for c, v in zip(rows["country"].astype(str), p):
            idx = work.index[(work["month"] == m) & (work["country"] == c)]
            work.loc[idx, "arrivals"] = v
            out.append({"month": m, "country": c, "forecast": v})
    return pd.DataFrame(out)


def fx_elasticity(raw):
    import statsmodels.formula.api as smf
    d = raw[~raw["country"].isin(["domestic", "foreign_total"])].sort_values(["country", "month"]).copy()
    g = d.groupby("country")
    d["arr_yoy"] = np.log(d["arrivals"].where(d["arrivals"] > 0)) - np.log(g["arrivals"].shift(12).where(lambda s: s > 0))
    d["fx_yoy"] = np.log(d["jpy_per_unit"]) - np.log(g["jpy_per_unit"].shift(12))
    d = d[(d["month"] < "2020-01-01") | (d["month"] >= "2024-01-01")].dropna(subset=["arr_yoy", "fx_yoy"])
    r = smf.ols("arr_yoy ~ fx_yoy + C(country)", data=d).fit()
    return {"elasticity": r.params["fx_yoy"], "se": r.bse["fx_yoy"], "pvalue": r.pvalues["fx_yoy"], "n": int(r.nobs)}


def apply_fx_move(fc, move_pct, elasticity):
    out = fc.copy()
    first = out["month"].min()
    hit = (out["country"] != "domestic") & (out["month"] > first)
    out.loc[hit, "forecast"] *= (1 + move_pct / 100) ** elasticity
    return out


def shap_plot(model, df):
    import shap
    X = df[FEATURES]
    explainer = shap.TreeExplainer(model)
    sv = explainer.shap_values(X)
    (REPORTS / "figures").mkdir(parents=True, exist_ok=True)
    plt.figure()
    shap.summary_plot(sv, X, show=False, max_display=15)
    plt.tight_layout()
    plt.savefig(REPORTS / "figures" / "shap_summary.png", dpi=120)
    plt.close()
    imp = pd.DataFrame({"feature": FEATURES, "mean_abs_shap": np.abs(sv).mean(axis=0)})
    return imp.sort_values("mean_abs_shap", ascending=False)


def main():
    t0 = time.time()
    raw = load_monthly()
    df = model_frame()
    df = df[df["month"] >= "2012-01-01"].reset_index(drop=True)
    actual = df[["month", "country", "arrivals"]].assign(country=lambda d: d["country"].astype(str))

    print("cv lightgbm...")
    p_lgb = cv_lgb(df)
    print("cv sarima...")
    p_sar = cv_sarima(df)
    p_nv = cv_naive(df)
    preds = pd.concat([p_nv, p_sar, p_lgb])
    overall, per_country, detail = metrics(preds, actual)
    print(overall.to_string(index=False))

    PROC.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(exist_ok=True)
    detail.to_csv(PROC / "cv_predictions.csv", index=False)
    overall.to_csv(REPORTS / "metrics_overall.csv", index=False)
    per_country.to_csv(REPORTS / "metrics_by_country.csv", index=False)

    print("final fit + shap...")
    model = fit_lgb(df)
    MODELS.mkdir(exist_ok=True)
    model.booster_.save_model(str(MODELS / "lgbm.txt"))
    imp = shap_plot(model, df)
    imp.to_csv(REPORTS / "shap_importance.csv", index=False)
    print(imp.head(10).to_string(index=False))

    fx = fx_elasticity(raw)
    pd.DataFrame([fx]).to_csv(REPORTS / "fx_elasticity.csv", index=False)
    print("fx elasticity", fx)

    fc = recursive_forecast(model, raw, horizon=12)
    fc.to_csv(PROC / "forecast.csv", index=False)
    print("forecast rows", len(fc), "done in", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
