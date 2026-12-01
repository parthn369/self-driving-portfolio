"""
Tactical layer: 1-year expected-return signals from "history in similar conditions".

The 10-year outlook (CMA) stays the anchor. This module asks a different
question: for the NEXT YEAR, does the state of the economy today say anything
about which assets do better than usual? Two signals, both strictly
point-in-time (at month t they use only data an investor had by month t):

  1. Regime Sharpe ratio  (Chava, Hsu & Zeng 2020, "Does History Repeat Itself?")
     Regime = sign of the output gap: the residual of log industrial production
     on a linear + quadratic time trend, re-fitted every month on data up to
     the previous month (one month publication lag, as in the paper). Each
     asset's Sharpe ratio is then measured over all past months that were in
     the SAME regime as now. The paper ranks 40 equity industries on it; here
     it is applied to our 13 asset classes.

  2. Similar months  (after Chen, Hoberg & Zhang 2025, "Haven't We Seen This Before?")
     The state of the economy is a short vector of macro readings (growth,
     inflation, labour market, policy rate, yield curve, credit spread, output
     gap), each standardised with an expanding window. The K past months
     closest to today's state are found, and each asset's average excess
     return over the 12 months that followed them is the forecast. The paper
     builds the state from 200 years of newspaper text; we use macro data.
     `familiarity` says how close the analogs are (low = unfamiliar state).

Each signal is turned into a TILT: the regime-specific number minus the same
number measured on all history. A tilt of zero means "this regime says nothing
special about this asset". Tilts are added to an anchor (the 10-year forecast
or the neutral prior) and capped, so the tactical layer can lean the portfolio
but not take it over.

`placebo=True` on either signal breaks the link to today's conditions (opposite
regime / random past months) to check that any gain comes from the conditioning.
"""

import numpy as np
import pandas as pd

from cma import historical as h

CASH = "CASH_RETURN_PCT"
MIN_MONTHS_TREND = 120        # months of industrial production before the first output gap
MIN_REGIME_MONTHS = 60        # an asset needs this many same-regime months for a regime Sharpe
K_ANALOGS = 25                # similar months per date (the paper's choice)
MIN_ANALOGS = 10              # analogs with return data needed for an asset's forecast
ANALOG_MIN_GAP = 60           # analogs must be at least 5 years old (the paper's choice)
HORIZON = 12                  # months ahead
TILT_CAP = 0.03               # a tilt moves an expected return by at most 3 points
STATE_VARS = ["INDUSTRIAL_PROD_YOY", "CPI_YOY", "UNEMPLOYMENT_12M_CHANGE", "REAL_FED_FUNDS",
              "TERM_SPREAD_10Y_3M", "BAA_10Y_SPREAD", "OUTPUT_GAP"]


def load_macro():
    m = pd.read_csv(h.PROCESSED / "macro_monthly_extended.csv", parse_dates=[0], index_col=0)
    m.index = m.index + pd.offsets.MonthEnd(0)
    return m


def excess_returns(purpose="risk"):
    """Monthly excess returns over cash, each asset's full clean history."""
    r = h.load_full_history(purpose)
    return r.drop(columns=CASH).sub(r[CASH], axis=0)


# ------------------------------------------------------------------ 1. output-gap regime

def _gap_residuals(log_ip):
    """Standardised residuals of log IP on a linear + quadratic trend (whole series given)."""
    t = np.arange(len(log_ip), dtype=float)
    X = np.column_stack([np.ones_like(t), t, t ** 2])
    beta, *_ = np.linalg.lstsq(X, log_ip.values, rcond=None)
    res = log_ip.values - X @ beta
    return pd.Series(res / res.std(ddof=3), index=log_ip.index)


def output_gap_vintages(macro=None, lag=1):
    """{month t: Series of output gaps for every month up to t-lag}, re-fitted at each t.
    The regime known at t is the sign of the last value; the regimes of earlier
    months are re-read from the same fit, as in the paper."""
    macro = load_macro() if macro is None else macro
    log_ip = np.log(macro["INDUSTRIAL_PROD"].dropna())
    out = {}
    for i in range(MIN_MONTHS_TREND + lag, len(log_ip) + lag):
        known = log_ip.iloc[:i - lag + 1] if lag else log_ip.iloc[:i + 1]
        t = known.index[-1] + pd.offsets.MonthEnd(lag)
        out[t] = _gap_residuals(known)
    return out


def regime_now(vintages):
    """Series: the output gap known at each month (real time), sign = regime."""
    return pd.Series({t: g.iloc[-1] for t, g in vintages.items()}).sort_index()


# ------------------------------------------------------------------ 2. regime Sharpe ratio

def _sharpe(x):
    x = x.dropna()
    return x.mean() / x.std() * np.sqrt(12) if len(x) >= MIN_REGIME_MONTHS and x.std() > 0 else np.nan


def cfnai_gap(macro=None, window=3):
    """Alternative regime measure (the paper's robustness check): the 3-month average of
    the Chicago Fed National Activity Index. Above zero = growth above trend. Unlike the
    quadratic-trend output gap it cannot stay on one side for decades. Indexed by the
    month the data describes; regime_sharpe applies the one-month publication lag."""
    macro = load_macro() if macro is None else macro
    return macro["CFNAI"].rolling(window).mean().dropna()


def series_vintages(gap_series, lag=1):
    """{month t: the gap series as known at t (data up to t-lag)} for a series that is
    not re-fitted, so it fits the same code path as output_gap_vintages."""
    months = pd.date_range(gap_series.index[0] + pd.offsets.MonthEnd(lag),
                           gap_series.index[-1] + pd.offsets.MonthEnd(lag), freq="ME")
    return {t: gap_series.loc[:t - pd.offsets.MonthEnd(lag)] for t in months}


def regime_sharpe(dates, excess=None, vintages=None, placebo=False):
    """For each date: every asset's Sharpe ratio over past months in the same regime
    (`regime`), over all past months (`all`), and the difference (`tilt`).
    vintages: output_gap_vintages() (default) or series_vintages(cfnai_gap()).
    Returns DataFrame indexed by (date, asset)."""
    excess = excess_returns() if excess is None else excess
    vintages = output_gap_vintages() if vintages is None else vintages
    rows = []
    for t in dates:
        if t not in vintages or len(vintages[t]) < MIN_REGIME_MONTHS:
            continue
        gap = vintages[t]
        positive_now = gap.iloc[-1] > 0
        if placebo:
            positive_now = not positive_now
        # month m's regime is set by the gap known one month before it (same lag as live)
        label = (gap > 0).shift(1).dropna()
        same = label.index[label == positive_now]
        past = excess.loc[:t]
        for a in excess.columns:
            x = past[a]
            rows.append({"date": t, "asset": a, "regime_positive": bool(gap.iloc[-1] > 0),
                         "regime": _sharpe(x.reindex(same)), "all": _sharpe(x),
                         "months_in_regime": int(x.reindex(same).notna().sum())})
    df = pd.DataFrame(rows).set_index(["date", "asset"])
    df["tilt"] = df["regime"] - df["all"]
    return df


# ------------------------------------------------------------------ 3. similar months

def state_vector(macro=None, vintages=None, lag=1):
    """Macro state known at each month: the STATE_VARS, lagged for publication and
    standardised with an expanding window (no future data in the scaling)."""
    macro = load_macro() if macro is None else macro
    vintages = output_gap_vintages(macro) if vintages is None else vintages
    s = pd.DataFrame(index=macro.index)
    s["UNEMPLOYMENT_12M_CHANGE"] = macro["UNEMPLOYMENT"].diff(12)
    for c in STATE_VARS:
        if c in macro:
            s[c] = macro[c]
    s = s.shift(lag)
    s["OUTPUT_GAP"] = regime_now(vintages)          # already real time
    s = s[STATE_VARS].dropna()
    mean = s.expanding(MIN_MONTHS_TREND).mean()
    std = s.expanding(MIN_MONTHS_TREND).std()
    return ((s - mean) / std).dropna()


LONG_STATE_VARS = ["IP_YOY", "CPI_YOY", "REAL_SHORT_RATE", "TERM_SPREAD", "BAA_AAA_SPREAD", "OUTPUT_GAP"]


def load_long_macro():
    """Monthly macro data back to 1919, from files already in the project:
    industrial production and Moody's Aaa/Baa yields (FRED, from 1919), CPI and the
    10-year yield (Shiller, from 1871; FRED after Shiller's file ends), and the short
    rate (T-bills from 1926, NBER commercial paper minus its usual spread before)."""
    from cma import backtest as bt
    raw = h.PROCESSED.parent / "raw" / "fred_macro"

    def fred(name):
        x = pd.read_csv(raw / f"{name}.csv", parse_dates=["date"]).set_index("date")["value"]
        x.index = x.index + pd.offsets.MonthEnd(0)
        return pd.to_numeric(x, errors="coerce")

    sh = bt.load_shiller()
    recent = load_macro()
    m = pd.DataFrame({"INDUSTRIAL_PROD": fred("INDPRO"), "BAA": fred("BAA") / 100, "AAA": fred("AAA") / 100})
    cpi_new = fred("CPIAUCSL")
    join = cpi_new.index[0]                              # splice Shiller CPI onto FRED CPI by ratio
    cpi_old = sh["CPI"].loc[:join] * (cpi_new.loc[join] / sh["CPI"].loc[join])
    m["CPI"] = pd.concat([cpi_old.iloc[:-1], cpi_new])
    long_rate = sh["GS10"].copy()
    later = (recent["TREASURY_10Y"] / 100).loc[long_rate.index[-1] + pd.offsets.MonthEnd(1):]
    m["LONG_RATE"] = pd.concat([long_rate, later])
    cash = bt.extend_history(h.load_full_history("return"), sh)[CASH]
    m["SHORT_RATE"] = cash * 12
    return m.loc["1919":].dropna(subset=["INDUSTRIAL_PROD"])


def long_state_vector(macro=None, vintages=None, lag=1, standardise="expanding", window=36):
    """Macro state from 1930 on (LONG_STATE_VARS), known at each month.
    standardise="expanding": each reading against all its history so far (how unusual
        is today against everything seen).
    standardise="trailing": against its last `window` months, as the paper does (how
        unusual is today against the recent past)."""
    macro = load_long_macro() if macro is None else macro
    vintages = output_gap_vintages(macro) if vintages is None else vintages
    s = pd.DataFrame(index=macro.index)
    s["IP_YOY"] = macro["INDUSTRIAL_PROD"].pct_change(12)
    s["CPI_YOY"] = macro["CPI"].pct_change(12)
    s["REAL_SHORT_RATE"] = macro["SHORT_RATE"] - s["CPI_YOY"]
    s["TERM_SPREAD"] = macro["LONG_RATE"] - macro["SHORT_RATE"]
    s["BAA_AAA_SPREAD"] = macro["BAA"] - macro["AAA"]
    s = s.shift(lag)
    s["OUTPUT_GAP"] = regime_now(vintages)
    s = s[LONG_STATE_VARS].dropna()
    if standardise == "trailing":
        mean, std = s.rolling(window + 1).mean(), s.rolling(window + 1).std()
    else:
        mean, std = s.expanding(MIN_MONTHS_TREND).mean(), s.expanding(MIN_MONTHS_TREND).std()
    return ((s - mean) / std).dropna()


LONG_RETURN_SOURCES = {
    "US_LARGE_CAP_RETURN_PCT": "Shiller S&P total return before Jul 1926",
    "US_TREASURY_RETURN_PCT": "Shiller 10-year Treasury total return before Nov 1991",
    "US_IG_RETURN_PCT": "Vanguard long-term IG fund (VWESX) Feb 1980 - Jul 2002; Baa-yield proxy before",
    "US_HY_RETURN_PCT": "Vanguard high-yield fund (VWEHX) Feb 1980 - Apr 2007",
    "GOLD_RETURN_PCT": "World Bank monthly-average price from 1972",
    "COMMODITIES_RETURN_PCT": "IMF all-commodity SPOT price index Feb 1992 - Feb 2006 (not a futures return)",
}


def long_returns():
    """Monthly returns with every asset pushed back as far as files already on disk allow.
    Only for averaging returns after selected months: the older pieces are proxies (see
    LONG_RETURN_SOURCES) and are not clean enough for volatility or correlation.
    International developed (1990) and emerging markets (1989) have no earlier monthly data."""
    from . import backtest as bt
    s = bt.load_shiller()
    full = bt.extend_history(h.load_full_history("return"), s)
    raw = bt.RAW

    def backfill(col, older):
        older = older.dropna()
        first = full[col].first_valid_index()
        older = older.loc[:first - pd.offsets.MonthEnd(1)]
        idx = full.index.union(older.index)
        out = full.reindex(idx)
        out.loc[older.index, col] = older.values
        return out

    def fund(name):
        d = pd.read_csv(raw / "credit" / name, index_col=0, parse_dates=True)["return"]
        d.index = d.index + pd.offsets.MonthEnd(0)
        return d

    full = backfill("US_TREASURY_RETURN_PCT", s["BOND_GROSS"] - 1)
    full = backfill("US_IG_RETURN_PCT", fund("vwesx_monthly_returns.csv"))
    full = backfill("US_IG_RETURN_PCT", bt.ig_proxy_returns())
    full = backfill("US_HY_RETURN_PCT", fund("vwehx_monthly_returns.csv"))
    imf = pd.read_csv(raw / "commodities" / "imf_primary_commodity_prices.csv")
    imf = pd.Series(pd.to_numeric(imf["All Commodity Price Index"], errors="coerce").values,
                    index=bt.month_end(imf["Date"])).dropna()
    full = backfill("COMMODITIES_RETURN_PCT", imf.pct_change())
    return full.sort_index()


def long_excess_returns():
    """Monthly excess returns over cash on the lengthened histories (see long_returns)."""
    r = long_returns()
    return r.drop(columns=CASH).sub(r[CASH], axis=0)


def mix_forecasts(returns, sm, share=0.30, halflife=36, sharpe_prior=0.30):
    """Month x asset expected returns for portfolio.walk_forward(forecasts=...), built
    from history alone: cash + (1 - share) x the whole-history average excess return
    + share x the average after the selected similar months. share=0 is the plain
    historical average; share=1 uses only the selected months. An asset with no
    selected-months reading uses its whole history; one with no history at all uses the
    neutral prior (cash + sharpe_prior x volatility)."""
    assets = list(returns.columns)
    whole, analog = sm["all"].unstack("asset"), sm["analog"].unstack("asset")
    out = {}
    for t in returns.index[35:]:
        hist = returns.loc[:t]
        vol = pd.Series(np.sqrt(np.diag(h.ewma_covariance(hist, halflife).values)), index=assets)
        rf = float(hist[CASH].iloc[-12:].mean() * 12)
        base = rf + sharpe_prior * vol - 0.5 * vol ** 2
        if t in whole.index:
            w, a = whole.loc[t].reindex(assets), analog.loc[t].reindex(assets)
            x = (1 - share) * w + share * a.where(a.notna(), w)
            base = (rf + x - 0.5 * vol ** 2).where(x.notna(), base)
        base[CASH] = rf
        out[t] = base
    return pd.DataFrame(out).T[assets]


TREND_K = 0.5   # trend tilt: weight x 1.5 after a positive 12-month excess return, x 0.5 after a negative one


def trend_signal(returns, t, months=12):
    """+1 / -1 / 0 per asset: sign of its excess return over cash in the `months` up to t
    (time-series momentum, Moskowitz, Ooi & Pedersen 2012). Cash gets 0."""
    x = returns.drop(columns=CASH).sub(returns[CASH], axis=0).loc[:t].iloc[-months:]
    s = np.sign(x.sum()).where(x.notna().all(), 0.0)
    return s.reindex(returns.columns).fillna(0.0)


def trend_tilt(weights, signal, ips, cov, k=TREND_K):
    """Scale each asset's weight by (1 + k x trend sign), then take the nearest portfolio
    that meets every IPS hard rule (same solver as equal weight). Symmetric: it adds to
    whatever has been rising and cuts whatever has been falling, US large cap or not."""
    from . import portfolio as P
    assets = list(weights.index)
    target = weights.values * (1 + k * signal.reindex(assets).fillna(0.0).values)
    target = target / target.sum()
    w = P._solve(lambda v: ((v - target) ** 2).sum(), ips, assets, np.asarray(cov),
                 jac=lambda v: 2 * (v - target), x0=target)
    return pd.Series(w, index=assets)


def forward_excess(excess, horizon=HORIZON):
    """Annualised excess return over the `horizon` months AFTER each month."""
    fwd = excess.rolling(horizon, min_periods=horizon).sum().shift(-horizon)
    return fwd * 12 / horizon


def similar_months(dates, excess=None, state=None, k=K_ANALOGS, placebo=False, seed=0,
                   metric="euclidean", horizon=HORIZON):
    """For each date: the average next-12-month excess return after the k most similar
    past months (`analog`), after all eligible past months (`all`), the difference
    (`tilt`) and how similar the analogs are (`familiarity`, 1 = identical).
    Analogs must be at least ANALOG_MIN_GAP months old, so their outcome is known.
    metric: "euclidean" (closest readings) or "cosine" (same pattern of unusual readings,
    whatever their size; the paper's measure). horizon: months of return that follow each
    analog (12 here; the paper uses 1 and then smooths the forecast over 12 months)."""
    excess = excess_returns() if excess is None else excess
    state = state_vector() if state is None else state
    fwd = forward_excess(excess, horizon)
    rng = np.random.default_rng(seed)
    rows, picks = [], {}
    for t in dates:
        if t not in state.index:
            continue
        cutoff = t - pd.offsets.MonthEnd(ANALOG_MIN_GAP)
        pool = state.loc[:cutoff]
        if len(pool) < 4 * k:
            continue
        z = state.loc[t].values
        cos_all = (pool.values @ z) / (np.linalg.norm(pool.values, axis=1) * np.linalg.norm(z) + 1e-12)
        dist = -cos_all if metric == "cosine" else np.sqrt(((pool.values - z) ** 2).sum(axis=1))
        order = rng.permutation(len(pool))[:k] if placebo else np.argsort(dist)[:k]
        chosen = pool.index[order]
        picks[t] = chosen
        cos = cos_all[order]
        outcomes, base = fwd.reindex(chosen), fwd.reindex(pool.index)
        for a in excess.columns:
            got = outcomes[a].dropna()
            rows.append({"date": t, "asset": a, "familiarity": float(cos.mean()),
                         "analog": got.mean() if len(got) >= MIN_ANALOGS else np.nan,
                         "all": base[a].mean() if base[a].notna().sum() >= MIN_REGIME_MONTHS else np.nan,
                         "analogs_with_data": len(got)})
    df = pd.DataFrame(rows).set_index(["date", "asset"])
    df["tilt"] = df["analog"] - df["all"]
    return df, picks


# ------------------------------------------------------------------ 4. does it predict?

def predictive_check(signal, excess=None, horizon=HORIZON, months=(12,), split="2007-04-30"):
    """Each year-end, rank assets by the signal and by their NEXT-12-month risk-adjusted
    excess return, and take the rank correlation (information coefficient). Also the
    spread: top third minus bottom third. signal: Series indexed (date, asset).
    Non-overlapping (one date per year), so the t-statistics are honest."""
    excess = excess_returns() if excess is None else excess
    fwd = forward_excess(excess, horizon)
    vol = excess.rolling(36, min_periods=24).std() * np.sqrt(12)
    rows = []
    for t, g in signal.groupby(level="date"):
        if t.month not in months or t not in fwd.index:
            continue
        s = g.droplevel("date").dropna()
        y = fwd.loc[t].reindex(s.index).dropna()
        s = s.reindex(y.index)
        if len(s) < 5:
            continue
        ra = (y / vol.loc[t].reindex(y.index)).dropna()
        n3 = max(len(s) // 3, 1)
        order = s.sort_values().index
        rows.append({"date": t, "assets": len(s),
                     "ic": s.reindex(ra.index).rank().corr(ra.rank()),
                     "spread": y[order[-n3:]].mean() - y[order[:n3]].mean()})
    df = pd.DataFrame(rows).set_index("date")

    def summary(x, label):
        n = len(x)
        if n < 3:
            return {"period": label, "years": n}
        return {"period": label, "years": n, "mean_ic": x["ic"].mean(),
                "ic_tstat": x["ic"].mean() / (x["ic"].std() / np.sqrt(n)),
                "hit_rate": (x["ic"] > 0).mean(), "mean_spread": x["spread"].mean(),
                "spread_tstat": x["spread"].mean() / (x["spread"].std() / np.sqrt(n))}
    cut = pd.Timestamp(split)
    table = pd.DataFrame([summary(df, "all years"), summary(df[df.index <= cut], f"up to {cut.year}"),
                          summary(df[df.index > cut], f"after {cut.year}")]).set_index("period")
    return table, df


# ------------------------------------------------------------------ 5. forecasts for the replay

def replay_forecasts(returns, anchor=None, tilt=None, kind="sharpe", strength=1.0, cap=TILT_CAP,
                     halflife=36, sharpe_prior=0.30):
    """Month x asset expected returns for portfolio.walk_forward(forecasts=...).

    anchor: DataFrame of point-in-time 10-year forecasts (geometric), or None for the
            neutral prior (cash + sharpe_prior x volatility).
    tilt:   Series indexed (date, asset): a Sharpe-ratio tilt (kind="sharpe", multiplied
            by the asset's current volatility) or a return tilt (kind="return").
    The tilt is scaled by `strength`, capped at +/- cap, and added to the anchor.
    Volatility and cash are computed exactly as walk_forward does, from `returns` so far."""
    assets = list(returns.columns)
    out = {}
    for t in returns.index[35:]:
        hist = returns.loc[:t]
        vol = pd.Series(np.sqrt(np.diag(h.ewma_covariance(hist, halflife).values)), index=assets)
        rf = float(hist[CASH].iloc[-12:].mean() * 12)
        base = rf + sharpe_prior * vol - 0.5 * vol ** 2          # geometric, like the anchor
        base[CASH] = rf
        if anchor is not None and len(anchor.loc[:t]):
            a = anchor.reindex(columns=assets).loc[:t].iloc[-1]
            base = a.where(a.notna(), base)
        if tilt is not None and t in tilt.index.get_level_values("date"):
            x = tilt.xs(t, level="date").reindex(assets)
            add = (x * vol if kind == "sharpe" else x) * strength
            base = base + add.clip(-cap, cap).fillna(0.0)
        out[t] = base
    return pd.DataFrame(out).T[assets]


def equal_weight_calibration(calib):
    """The same calibration with every method weight set equal within its group: the
    'forecast combination puzzle' benchmark for the replay."""
    import copy
    c = copy.deepcopy(calib)
    for g in c["groups"].values():
        n = len(g["methods"])
        for m in g["methods"].values():
            m["weight"] = 1.0 / n
    return c
