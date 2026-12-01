"""
Backtest engine — replaces hand-set method confidences with measured ones.

For each method, at every month t it builds the forecast the method WOULD HAVE
made using only information available at t (point-in-time), and compares it
with the return actually realized over the next HORIZON months. From the
forecast errors it estimates, per method group:

  bias, RMSE, MAE, correlation with outcomes
  combination weights  w_i ∝ 1 / MSE_i   (Bates & Granger 1969: the classic
                                          way to combine forecasts by accuracy)
  the combined forecast's error distribution -> statistical intervals

Groups and data:
  us_equity   US Large Cap (Fama-French), valuation from Shiller (1871-2024)
  us_styles   US Small / Value / Growth (Fama-French, 1926-2026)
  treasury    10-year Treasury total return (Shiller, 1871-2024), GS10 yield
  cash        1-month T-bill (Fama-French RF, 1926-2026)
  gold        gold 1972-2026 (World Bank to 2004, GLD after)
  credit      investment-grade proxy from Moody's Baa yields (1919-2026): monthly return
              = yield income - duration x yield change - expected loss. Includes the
              1930s, 1970s, 2008 and 2020 credit shocks (price moves from spreads).
              Moody's averages hold surviving bonds, so realized DEFAULTS are not in
              the proxy: fine for IG (small), HY is scaled up from it and validated
              against Vanguard's high-yield fund (VWEHX, 1978-2026).

Point-in-time inputs used where the live methods use market data that did not
exist historically:
  expected inflation  10-year breakeven (T10YIE) from Jan 2003, the same input the live
                      system uses; trailing 5-year CPI inflation before that
  expected cash       10Y yield minus a term premium estimated from history so far
  normal CAPE         median CAPE of the data available at t (variants tested)
  regressions         fitted only on 10-year windows already completed at t

Overlapping 10-year windows are heavily autocorrelated: `effective_n` (months
/ 120) is the honest count of independent observations.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from cma import historical as h

HORIZON = 120
START = "1881-01-31"          # earliest forecast month; each method starts once it has enough
                              # history (e.g. 20 years for the historical average, a 30-year
                              # median CAPE), so US stocks effectively start ~1900, not 1946
# Before Fama-French (Jul 1926) the backtest extends US stocks with Shiller's S&P
# composite total return (price + dividend) and cash with the NBER New York
# commercial paper rate minus its 1926-40 spread over T-bills (commercial paper is
# corporate borrowing, about 1 pp above T-bills). Shiller's early prices are monthly
# averages, which smooths monthly moves but barely affects 10-year returns.
CP_FILE = "rates/nber_m13002_commercial_paper_ny.dat"
CP_SPREAD_WINDOW = ("1926-07", "1940-12")
# No information from the 13-asset analysis window (May 2007 - Aug 2026) may enter
# any fitted number: weights, error ranges and regressions use only 10-year
# outcomes that finished by OUTCOME_CUTOFF, i.e. forecasts made up to FORECAST_END.
# Without this, the weights would partly reflect the same years the portfolios are
# later tested on (look-ahead). Set both to None to fit on the full history.
OUTCOME_CUTOFF = "2007-04-30"
FORECAST_END = "1997-04-30"   # OUTCOME_CUTOFF minus the 10-year horizon
RAW = h.DATA_DIR / "raw"


# ============================================================
# Data
# ============================================================

def month_end(idx):
    return pd.DatetimeIndex(pd.to_datetime(idx)).to_period("M").to_timestamp("M")


def load_shiller():
    raw = pd.read_excel(RAW / "valuation" / "shiller_ie_data.xls", sheet_name="Data",
                        header=None, skiprows=8)
    df = pd.DataFrame({
        "code": pd.to_numeric(raw[0], errors="coerce"),
        "P": pd.to_numeric(raw[1], errors="coerce"),
        "D": pd.to_numeric(raw[2], errors="coerce"),
        "E": pd.to_numeric(raw[3], errors="coerce"),
        "CPI": pd.to_numeric(raw[4], errors="coerce"),
        "GS10": pd.to_numeric(raw[6], errors="coerce") / 100,
        "CAPE": pd.to_numeric(raw[12], errors="coerce"),
        "BOND_GROSS": pd.to_numeric(raw[17], errors="coerce"),   # monthly 10Y total return, gross
    }).dropna(subset=["code", "P"])
    df.index = pd.to_datetime(df["code"].map(lambda x: f"{x:.2f}"), format="%Y.%m") + pd.offsets.MonthEnd(0)
    return df.drop(columns="code")


def load_gold_level():
    """Gold price level: World Bank monthly price to Nov 2004, then GLD returns."""
    wb = pd.read_csv(RAW / "gold" / "gold_monthly_datahub_worldbank.csv")
    wb = pd.Series(pd.to_numeric(wb["Price"], errors="coerce").values,
                   index=month_end(wb["Date"])).dropna()
    ext = pd.read_csv(RAW / "gold" / "gold_return_pct_extended.csv", parse_dates=["Month"])
    gld = ext[ext["SOURCE"].str.startswith("GLD")].set_index("Month")["GOLD_RETURN_PCT"] / 100
    level = wb.loc[:"2004-11-30"].copy()
    for m, r in gld.items():
        level.loc[m] = level.iloc[-1] * (1 + r)
    return level.sort_index()


def forward_return(r, months=HORIZON):
    """Annualized compound return over the NEXT `months` months (t+1 … t+months)."""
    log = np.log1p(r)
    fwd = log[::-1].rolling(months, min_periods=months).sum()[::-1].shift(-1)
    return np.expm1(fwd * 12 / months)


def trailing_annualized(r, months):
    return np.expm1(np.log1p(r).rolling(months, min_periods=months).sum() * 12 / months)


# ============================================================
# Point-in-time building blocks
# ============================================================

def expected_inflation(infl_m, index=None):
    """Point-in-time 10-year expected inflation.

    From Jan 2003 the 10-year breakeven (T10YIE, market-implied), which is what the
    live system uses; before that the trailing 5-year CPI inflation, the only
    measure available that far back. The trust weights are fitted on forecasts made
    by 1997, so only the replay period changes."""
    trail = trailing_annualized(infl_m, 60)
    macro = pd.read_csv(h.PROCESSED / "macro_monthly_extended.csv", parse_dates=["Month"])
    be = pd.Series(macro["BREAKEVEN_10Y"].values / 100, index=month_end(macro["Month"])).dropna()
    out = trail.copy()
    common = out.index.intersection(be.index)
    out.loc[common] = be.loc[common]
    return out if index is None else out.reindex(index)


def load_commercial_paper():
    """NBER macrohistory m13002: New York commercial paper rate, % a year, 1857-1971."""
    cp = pd.read_csv(RAW / CP_FILE, sep=r"\s+", header=None, names=["y", "m", "rate"])
    idx = pd.to_datetime(dict(year=cp["y"], month=cp["m"], day=1)) + pd.offsets.MonthEnd(0)
    return pd.Series(cp["rate"].values / 100, index=idx)


def extend_history(full, s):
    """Fama-French US Large Cap and T-bills, extended back before Jul 1926 with
    Shiller's S&P total return and the spread-adjusted commercial paper rate."""
    full = full.copy()
    large, cash = "US_LARGE_CAP_RETURN_PCT", h.CASH
    sp_tr = ((s["P"] + s["D"] / 12) / s["P"].shift(1) - 1).dropna()
    first = full[large].first_valid_index()
    early = sp_tr.loc[:first - pd.offsets.MonthEnd(1)]
    cp = load_commercial_paper()
    tb = full[cash].dropna() * 12
    spread = float((cp - tb).loc[CP_SPREAD_WINDOW[0]:CP_SPREAD_WINDOW[1]].dropna().mean())
    first_c = full[cash].first_valid_index()
    early_c = ((cp - spread).clip(lower=0) / 12).loc[:first_c - pd.offsets.MonthEnd(1)]
    idx = full.index.union(early.index).union(early_c.index)
    full = full.reindex(idx)
    full.loc[early.index, large] = early.values
    full.loc[early_c.index, cash] = early_c.values
    full.attrs["extension"] = (f"US Large before {first.date()}: Shiller S&P total return; cash before "
                               f"{first_c.date()}: NBER commercial paper minus {spread:.2%}")
    return full


def build_inputs():
    s = load_shiller()
    full = extend_history(h.load_full_history("return"), s)
    rf = full[h.CASH].dropna()
    cpi = s["CPI"]
    infl_m = cpi.pct_change(fill_method=None)

    x = pd.DataFrame(index=s.index)
    x["cape"] = s["CAPE"]
    x["dy"] = s["D"] / s["P"]
    x["gs10"] = s["GS10"]
    x["infl_exp"] = expected_inflation(infl_m, x.index)              # breakeven from 2003, else trailing 5-year CPI
    x["cash_now"] = (rf * 12).reindex(x.index)

    # Realized average cash over the next 10 years, and the ex-post term premium
    cash_fwd = forward_return(rf).reindex(x.index)
    x["cash_fwd"] = cash_fwd
    tp_expost = (x["gs10"] - cash_fwd)
    # term premium known at t = mean of ex-post premia whose 10 years have ended by t
    x["tp_hat"] = tp_expost.shift(HORIZON).expanding(min_periods=60).mean()
    x["cash_exp"] = x["gs10"] - x["tp_hat"]

    # Real EPS growth known at t: compound growth of E/CPI from 1881 to t
    real_e = (s["E"] / cpi).where(lambda v: v > 0)
    first = real_e.loc["1881":].dropna()
    years = (first.index - first.index[0]).days / 365.25
    x["g_real"] = pd.Series(np.where(years > 20, (first / first.iloc[0]) ** (1 / np.maximum(years, 1)) - 1, np.nan),
                            index=first.index).reindex(x.index)

    # Normal CAPE variants known at t
    cape = x["cape"]
    x["cape_norm_expanding"] = cape.expanding(min_periods=120).median()
    x["cape_norm_30y"] = cape.rolling(360, min_periods=240).median()
    x["cape_norm_20y"] = cape.rolling(240, min_periods=180).median()
    return x, s, full, rf


def historical_premium_pit(r, rf, cash_exp, min_months=240):
    """Expanding compound return above cash up to t, added to expected cash at t."""
    rel = np.log1p(r) - np.log1p(rf.reindex(r.index))
    n = rel.expanding(min_periods=min_months).count()
    prem = np.expm1(rel.expanding(min_periods=min_months).sum() * 12 / n)
    return (1 + cash_exp.reindex(r.index)) * (1 + prem) - 1


def expanding_regression_forecast(y_fwd, x_now, min_obs=120, fit_end=FORECAST_END):
    """At each t, fit y_fwd(s) = a + b x(s) on s with s + HORIZON <= t (completed
    windows only), and never on s after fit_end; then forecast a + b x(t)."""
    out = pd.Series(np.nan, index=x_now.index)
    df = pd.DataFrame({"y": y_fwd, "x": x_now}).dropna()
    if fit_end is not None:
        df = df.loc[:fit_end]
    for t in x_now.dropna().index:
        cutoff = t - pd.offsets.MonthEnd(HORIZON)
        train = df.loc[:cutoff]
        if len(train) < min_obs:
            continue
        b, a = np.polyfit(train["x"], train["y"], 1)
        out.loc[t] = a + b * x_now.loc[t]
    return out


# ============================================================
# Method forecasts per group
# ============================================================

def equity_forecasts(x, full, rf, reversion=0.5):
    large = full["US_LARGE_CAP_RETURN_PCT"].dropna()
    infl = x["infl_exp"]
    f = pd.DataFrame(index=x.index)
    for variant in ["expanding", "30y", "20y"]:
        normal = x[f"cape_norm_{variant}"]
        target = x["cape"] * (normal / x["cape"]) ** reversion
        val_change = (target / x["cape"]) ** (1 / 10) - 1
        f[f"inverse_gordon[{variant}]"] = (1 + x["dy"]) * (1 + x["g_real"]) * (1 + infl) * (1 + val_change) - 1
    f["cape_earnings_yield"] = (1 + 1 / x["cape"]) * (1 + infl) - 1

    cpi_m = load_shiller()["CPI"].pct_change(fill_method=None)
    real_large = ((1 + large) / (1 + cpi_m.reindex(large.index)) - 1).dropna()
    real_fwd = forward_return(real_large).reindex(x.index)
    real_fc = expanding_regression_forecast(real_fwd, 1 / x["cape"])
    f["cape_regression"] = (1 + real_fc) * (1 + infl) - 1
    f["historical_premium"] = historical_premium_pit(large, rf, x["cash_exp"]).reindex(x.index)
    realized = forward_return(large).reindex(x.index)
    return f, realized


def style_forecasts(x, full, rf, large_fundamental, shrink=0.5, beta_months=60):
    """US Small / Value / Growth: relative-to-large, equilibrium (beta), historical."""
    large = full["US_LARGE_CAP_RETURN_PCT"].dropna()
    out = {}
    for style in ["US_SMALL_CAP_RETURN_PCT", "US_VALUE_RETURN_PCT", "US_GROWTH_RETURN_PCT"]:
        r = full[style].dropna()
        f = pd.DataFrame(index=x.index)
        gap = (np.log1p(r) - np.log1p(large)).expanding(min_periods=240).mean() * 12
        f["relative_to_us_large"] = large_fundamental + shrink * np.expm1(gap).reindex(x.index)
        cov = r.rolling(beta_months).cov(large)
        beta = (cov / large.rolling(beta_months).var()).reindex(x.index)
        f["equilibrium_beta"] = x["cash_exp"] + beta * (large_fundamental - x["cash_exp"])
        f["historical_premium"] = historical_premium_pit(r, rf, x["cash_exp"]).reindex(x.index)
        out[style] = (f, forward_return(r).reindex(x.index))
    return out


def treasury_forecasts(x, s, rf):
    bond = (s["BOND_GROSS"] - 1).dropna()
    f = pd.DataFrame(index=x.index)
    f["yield_to_maturity"] = x["gs10"]
    f["historical_premium"] = historical_premium_pit(bond, rf, x["cash_exp"]).reindex(x.index)   # Shiller bonds from 1871
    return f, forward_return(bond).reindex(x.index)


IG_DURATION = 7.0     # modern investment-grade index duration (ICE BofA US Corporate ~6.5-7)


def load_baa():
    d = pd.read_csv(RAW / "fred_macro" / "BAA.csv")
    return pd.Series(pd.to_numeric(d["value"], errors="coerce").values / 100,
                     index=month_end(d["date"])).dropna()


def ig_proxy_returns(credit_loss=0.002, duration=IG_DURATION):
    """Approximate monthly total return of an investment-grade bond index from
    the Baa yield: income + price change from yield moves - expected losses."""
    y = load_baa()
    return (y.shift(1) / 12 - duration * y.diff() - credit_loss / 12).dropna()


def credit_forecasts(x, rf, credit_loss=0.002):
    r = ig_proxy_returns(credit_loss)
    y = load_baa()
    cash_exp = x["cash_exp"]
    f = pd.DataFrame(index=r.index)
    f["yield_minus_credit_loss"] = (y - credit_loss).reindex(r.index)
    f["historical_premium"] = historical_premium_pit(r, rf, cash_exp).reindex(r.index)
    return f, forward_return(r).reindex(r.index), r


def cash_forecasts(x):
    f = pd.DataFrame(index=x.index)
    f["current_tbill"] = x["cash_now"]
    f["curve_implied_cash"] = x["cash_exp"]
    return f, x["cash_fwd"]


def gold_forecasts(gold_real_return=0.005):
    level = load_gold_level().loc["1972":]
    macro = pd.read_csv(h.PROCESSED / "macro_monthly_extended.csv", parse_dates=["Month"]).set_index("Month")
    cpi = macro["CPI"].reindex(level.index).ffill()
    r = level.pct_change().dropna()
    infl_m = cpi.pct_change(fill_method=None)
    infl_exp = expected_inflation(infl_m, level.index)
    real_r = ((1 + r) / (1 + infl_m.reindex(r.index)) - 1).dropna()
    full = h.load_full_history("return")
    rf = full[h.CASH]
    x, _, _, _ = build_inputs()
    cash_exp = x["cash_exp"].reindex(level.index).ffill()

    f = pd.DataFrame(index=level.index)
    f["inflation_plus_real"] = (1 + infl_exp) * (1 + gold_real_return) - 1
    f["historical_premium"] = historical_premium_pit(r, rf, cash_exp, min_months=120).reindex(level.index)
    log_real_price = np.log(level / cpi)
    real_fwd = forward_return(real_r).reindex(level.index)
    real_fc = expanding_regression_forecast(real_fwd, log_real_price, min_obs=60)
    f["real_price_reversion"] = (1 + real_fc) * (1 + infl_exp) - 1
    meta = {"log_real_price_now": float(log_real_price.iloc[-1]),
            "log_real_price_median": float(log_real_price.median())}
    return f, forward_return(r).reindex(level.index), meta


# ============================================================
# Scoring and combination
# ============================================================

def score(forecasts, realized, start=START, methods=None, end=FORECAST_END):
    """Error statistics on the months where every method and the outcome exist,
    for forecasts made from `start` up to `end` (see FORECAST_END)."""
    methods = methods or list(forecasts.columns)
    df = forecasts[methods].join(realized.rename("realized")).loc[start:end].dropna()
    rows = []
    for m in methods:
        e = df[m] - df["realized"]
        rows.append({"method": m, "bias": e.mean(), "rmse": float(np.sqrt((e ** 2).mean())),
                     "mae": e.abs().mean(), "corr_with_outcome": df[m].corr(df["realized"])})
    table = pd.DataFrame(rows).set_index("method")
    inv = 1 / table["rmse"] ** 2
    table["weight"] = inv / inv.sum()
    combined = (df[methods] * table["weight"]).sum(axis=1)
    ce = combined - df["realized"]
    summary = {
        "start": df.index.min().date().isoformat(), "end": df.index.max().date().isoformat(),
        "months": len(df), "effective_n": round(len(df) / HORIZON, 1),
        "combined_bias": float(ce.mean()), "combined_rmse": float(np.sqrt((ce ** 2).mean())),
        "error_quantiles": {q: float(ce.quantile(q)) for q in [0.05, 0.10, 0.50, 0.90, 0.95]},
        "realized_mean": float(df["realized"].mean()),
    }
    return table, summary, df.assign(combined=combined)
