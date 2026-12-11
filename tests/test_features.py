import numpy as np
import pandas as pd
import pytest

from features import FEATURES, add_features, check_contiguous


def fake_monthly(n=30, countries=("taiwan", "korea")):
    rows = []
    months = pd.date_range("2018-01-01", periods=n, freq="MS")
    for k, c in enumerate(countries):
        for i, m in enumerate(months):
            rows.append({
                "month": m, "country": c, "arrivals": 1000 * (k + 1) + 10 * i,
                "is_prelim": False, "jnto_arrivals": 5000 + i, "jpy_per_unit": 4.0 + 0.01 * i,
                "temp_mean": 20.0, "precip_mm": 100.0, "sunshine_h": 150.0, "heavy_rain_days": 1,
                "typhoon_count": 0, "typhoon_max_wind_kt": 0, "typhoon_hours": 0, "typhoon_flag": 0,
                "holiday_days": 1, "jp_holiday_days": 1, "covid": 0,
            })
    # foreign_total should get dropped
    rows.append({**rows[0], "country": "foreign_total"})
    return pd.DataFrame(rows)


def test_lags_line_up():
    f = add_features(fake_monthly())
    tw = f[f["country"] == "taiwan"].reset_index(drop=True)
    assert tw.loc[13, "lag_1"] == pytest.approx(tw.loc[12, "y"])
    assert tw.loc[13, "lag_12"] == pytest.approx(tw.loc[1, "y"])
    assert np.isnan(tw.loc[0, "lag_1"])
    assert "foreign_total" not in set(f["country"].astype(str))


def test_lags_dont_cross_countries():
    f = add_features(fake_monthly())
    kr = f[f["country"] == "korea"].reset_index(drop=True)
    assert np.isnan(kr.loc[0, "lag_1"])


def test_no_leakage_from_current_month():
    # changing month t's arrivals / fx / weather must not move any feature at month t
    raw = fake_monthly()
    target = pd.Timestamp("2019-06-01")
    before = add_features(raw)
    raw2 = raw.copy()
    mask = raw2["month"] == target
    raw2.loc[mask, ["arrivals", "jpy_per_unit", "jnto_arrivals", "temp_mean", "typhoon_count"]] = [1e6, 99.0, 1e6, 35.0, 3]
    after = add_features(raw2)
    num = [c for c in FEATURES if c != "country"]
    a = before[before["month"] == target][num].reset_index(drop=True)
    b = after[after["month"] == target][num].reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)


def test_contiguous_check_catches_gap():
    raw = fake_monthly()
    raw = raw[~((raw["country"] == "taiwan") & (raw["month"] == "2018-05-01"))]
    with pytest.raises(ValueError):
        check_contiguous(add_features(raw))


def test_fx_move_skips_first_month_and_domestic():
    from train import apply_fx_move
    fc = pd.DataFrame({
        "month": pd.to_datetime(["2026-09-01", "2026-10-01", "2026-10-01"]),
        "country": ["taiwan", "taiwan", "domestic"],
        "forecast": [100.0, 100.0, 100.0],
    })
    out = apply_fx_move(fc, 10, 0.5)
    assert out["forecast"].tolist() == pytest.approx([100.0, 100 * 1.1 ** 0.5, 100.0])
