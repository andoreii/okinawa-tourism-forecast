import sys
from pathlib import Path

import lightgbm as lgb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from features import DB, load_monthly  # noqa: E402
from train import apply_fx_move, recursive_forecast  # noqa: E402

st.set_page_config(page_title="okinawa-tourism-forecast", layout="wide")

MODEL_PATH = ROOT / "models" / "lgbm.txt"
if not DB.exists() or not MODEL_PATH.exists():
    st.error("no data/model yet. run: uv run python src/ingest.py && uv run python src/transform.py && uv run python src/train.py")
    st.stop()


@st.cache_data
def get_data():
    return load_monthly()


@st.cache_resource
def get_model():
    return lgb.Booster(model_file=str(MODEL_PATH))


@st.cache_data
def get_forecast():
    return recursive_forecast(get_model(), get_data(), horizon=12)


ELAST = pd.read_csv(ROOT / "reports" / "fx_elasticity.csv").iloc[0]


df = get_data()
countries = sorted(df["country"].unique())
foreign = [c for c in countries if c not in ("domestic", "foreign_total")]

st.title("okinawa-tourism-forecast")
st.caption("monthly tourist arrivals to okinawa by origin. data: okinawa prefecture 入域観光客統計, JNTO, FRED, open-meteo, JMA best track")

with st.sidebar:
    picked = st.multiselect("countries", countries, default=["taiwan", "korea", "china", "hong_kong"])
    start = st.slider("from year", 2011, int(df["month"].dt.year.max()), 2015)
    log_y = st.checkbox("log scale", value=False)

tab_trend, tab_fc, tab_model = st.tabs(["trends", "forecast", "model"])

with tab_trend:
    v1, v2 = st.columns([1, 3])
    view = v1.radio("view", ["all years", "single year", "compare years"], horizontal=True)
    if view == "all years":
        d = df[df["country"].isin(picked) & (df["month"].dt.year >= start)]
        fig = px.line(d, x="month", y="arrivals", color="country", log_y=log_y)
        fig.add_vrect(x0="2020-04-01", x1="2022-12-01", fillcolor="grey", opacity=0.15, line_width=0,
                      annotation_text="covid", annotation_position="top left")
        fig.update_xaxes(title=None)
    elif view == "compare years":
        cc1, cc2 = v2.columns([1, 2])
        opts = [c for c in countries if c != "foreign_total"] + ["foreign_total"]
        country_cmp = cc1.selectbox("country", opts, index=opts.index(picked[0]) if picked and picked[0] in opts else 0)
        dc = df[df["country"] == country_cmp]
        years = sorted(dc["month"].dt.year.unique(), reverse=True)
        default = [y for y in [years[0], years[0] - 1, years[0] - 2, 2019] if y in years]
        sel = cc2.multiselect("years", years, default=default)
        d = dc[dc["month"].dt.year.isin(sel)].assign(
            year=lambda x: x["month"].dt.year.astype(str), m=lambda x: x["month"].dt.month)
        fig = px.line(d.sort_values(["year", "m"]), x="m", y="arrivals", color="year", log_y=log_y, markers=True,
                      title=f"{country_cmp}: year over year")
        fig.update_xaxes(title=None, tickmode="array", tickvals=list(range(1, 13)),
                         ticktext=["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
                         range=[0.5, 12.5])
        # yoy % for the two latest picked years, month by month
        if len(sel) >= 2:
            a, b = sorted(sel)[-1], sorted(sel)[-2]
            w = d.pivot(index="m", columns="year", values="arrivals")
            yoy = (w[str(a)] / w[str(b)] - 1) * 100
            both = w[[str(a), str(b)]].dropna()
            tot = (both[str(a)].sum() / both[str(b)].sum() - 1) * 100 if len(both) else float("nan")
            st.caption(f"{a} vs {b}, same months ({len(both)}): {tot:+.1f}%. by month: "
                       + ", ".join(f"{fig.layout.xaxis.ticktext[m - 1]} {v:+.0f}%" for m, v in yoy.dropna().items()))
    else:
        years = sorted(df["month"].dt.year.unique(), reverse=True)
        year = v2.selectbox("year", years)
        d = df[df["country"].isin(picked) & (df["month"].dt.year == year)]
        fig = px.line(d, x="month", y="arrivals", color="country", log_y=log_y, markers=True)
        # one tick per month, jan-dec even if the year is incomplete
        fig.update_xaxes(title=None, dtick="M1", tickformat="%b",
                         range=[f"{year - 1}-12-17", f"{year}-12-15"])
    st.plotly_chart(fig, width="stretch")

    prelim = df[df["is_prelim"]]["month"].unique()
    if len(prelim):
        st.caption("preliminary months (domestic/foreign totals only, no country split yet): "
                   + ", ".join(pd.to_datetime(prelim).strftime("%Y-%m")))

    c1, c2 = st.columns(2)
    yr = df[df["country"].isin(foreign)].assign(year=df["month"].dt.year)
    yr = yr[yr["year"] >= start].groupby(["year", "country"])["arrivals"].sum().reset_index()
    full_years = df.groupby(df["month"].dt.year)["month"].nunique()
    yr = yr[yr["year"].isin(full_years[full_years == 12].index)]
    c1.plotly_chart(px.bar(yr, x="year", y="arrivals", color="country", title="foreign arrivals by year (full years only)"),
                    width="stretch")
    yr["share"] = yr["arrivals"] / yr.groupby("year")["arrivals"].transform("sum")
    c2.plotly_chart(px.area(yr, x="year", y="share", color="country", title="country mix"),
                    width="stretch")

    fx = df[df["country"].isin([c for c in picked if c in foreign])]
    fx = fx[fx["month"].dt.year >= start]
    if len(fx):
        fx = fx.assign(fx_index=fx["jpy_per_unit"] / fx.groupby("country")["jpy_per_unit"].transform("first") * 100)
        st.plotly_chart(px.line(fx, x="month", y="fx_index", color="country",
                                title=f"yen per unit of origin currency, indexed to {start}=100 (up = weaker yen)"),
                        width="stretch")

with tab_fc:
    st.markdown(
        "12-month recursive forecast from the lightgbm model. the fx slider doesn't go through the trees: "
        "their fx response is mixed up with the 2022-23 reopening (yen fell ~20% right as arrivals exploded), "
        f"so it applies a pooled elasticity instead: **{ELAST.elasticity:.2f}** (se {ELAST.se:.2f}, n={int(ELAST.n)}), "
        "estimated on yoy changes outside covid/reopening. effect starts in forecast month 2.")
    c1, c2 = st.columns([1, 3])
    country = c1.selectbox("country", [c for c in countries if c != "foreign_total"],
                           index=[c for c in countries if c != "foreign_total"].index("taiwan"))
    move = c1.slider("yen vs origin currency (%)", -30, 30, 0, step=5,
                     help="+10 = yen 10% weaker (more yen per unit of their currency)")
    base = get_forecast()
    what_if = apply_fx_move(base, move, ELAST.elasticity)

    hist = df[(df["country"] == country) & (df["month"] >= "2022-01-01")]
    b = base[base["country"] == country]
    w = what_if[what_if["country"] == country]
    fig = go.Figure()
    fig.add_scatter(x=hist["month"], y=hist["arrivals"], name="actual", mode="lines")
    fig.add_scatter(x=b["month"], y=b["forecast"], name="forecast", mode="lines", line=dict(dash="dash"))
    if move != 0:
        fig.add_scatter(x=w["month"], y=w["forecast"], name=f"what-if yen {move:+d}%", mode="lines", line=dict(dash="dot"))
    fig.update_layout(height=450, yaxis_title="arrivals / month")
    c2.plotly_chart(fig, width="stretch")

    tot_b, tot_w = b["forecast"].sum(), w["forecast"].sum()
    c1.metric("next 12m forecast", f"{tot_b:,.0f}")
    if move != 0:
        c1.metric("with fx move", f"{tot_w:,.0f}", f"{(tot_w / tot_b - 1) * 100:+.1f}%")
    if country == "domestic":
        c1.caption("domestic has no fx feature, slider does nothing here")

    all_b = base[base["country"] != "domestic"].groupby("month")["forecast"].sum()
    all_w = what_if[what_if["country"] != "domestic"].groupby("month")["forecast"].sum()
    st.caption(f"all foreign, next 12m: {all_b.sum():,.0f} base vs {all_w.sum():,.0f} with fx move "
               f"({(all_w.sum() / all_b.sum() - 1) * 100:+.1f}%)")
    tbl = b.assign(what_if=w["forecast"].values, month=b["month"].dt.strftime("%Y-%m")).round(0)
    st.dataframe(tbl, hide_index=True, width="stretch")

with tab_model:
    rep = ROOT / "reports"
    st.subheader("time-series cv, 1-month ahead")
    st.markdown("expanding window, retrained every month. wape = sum|err| / sum(actual). "
                "mape skips months where actual = 0 (france/indonesia round to 0 sometimes).")
    ov = pd.read_csv(rep / "metrics_overall.csv")
    st.dataframe(ov.round(3), hide_index=True)
    pc = pd.read_csv(rep / "metrics_by_country.csv")
    win = st.radio("window", ["2023+", "2024+"], horizontal=True)
    t = pc[pc["window"] == win].pivot(index="country", columns="model", values="mape")
    t["avg_arrivals"] = pc[pc["window"] == win].groupby("country")["avg_arrivals"].first()
    st.dataframe(t.sort_values("avg_arrivals", ascending=False).round(3), width="stretch")
    st.subheader("shap")
    st.image(str(rep / "figures" / "shap_summary.png"))
