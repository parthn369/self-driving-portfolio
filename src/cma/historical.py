"""
Historical-analysis module — Step 0 of the CMA layer.

Pure computation (no LLM). Every CMA agent reads its outputs:
  - per-asset statistics: return, volatility, Sharpe, drawdown, tails,
    trailing returns, and behaviour in recessions / high inflation
  - baseline covariance and correlation matrices for portfolio construction

Inputs (written by src/data/download_final.ipynb):
  data/processed/master_monthly_returns_12_assets_extended.csv
      common window, all 13 assets present every month -> covariance
  data/processed/monthly_returns_full_history_extended.csv
      each asset's full history -> per-asset statistics
  data/processed/macro_monthly_extended.csv
      NBER recession flag and CPI inflation -> regime statistics

All returns are converted from percent to decimals on load.
All annualized numbers are decimals (0.05 = 5%).
"""

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.covariance import LedoitWolf

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "data"
PROCESSED = DATA_DIR / "processed"
MASTER_FILE = PROCESSED / "master_monthly_returns_12_assets_extended.csv"
FULL_HISTORY_FILE = PROCESSED / "monthly_returns_full_history_extended.csv"
MACRO_FILE = PROCESSED / "macro_monthly_extended.csv"

CASH = "CASH_RETURN_PCT"
PERIODS_PER_YEAR = 12

# Two start dates per asset, because data quality affects risk and return
# differently:
#  RISK_HISTORY_START   volatility, correlation, drawdown, Sharpe, regime stats.
#                       Must be clean month-end market prices.
#  RETURN_HISTORY_START long-run average return only. Monthly-AVERAGE prices
#                       distort month-to-month moves (risk) but barely change
#                       the long-run compound return, so a longer history is OK.
# Assets not listed use all their data for both.
RISK_HISTORY_START = {
    "GOLD_RETURN_PCT": (
        "2004-12-31",
        "Before Dec 2004 gold is the World Bank monthly-AVERAGE price, which "
        "smooths returns (autocorrelation +0.27) and understates volatility.",
    ),
    "COMMODITIES_RETURN_PCT": (
        "2006-03-31",
        "Investable DBC data starts Mar 2006; no clean month-end history before.",
    ),
}
RETURN_HISTORY_START = {
    "GOLD_RETURN_PCT": (
        "1972-01-31",
        "The US dollar gold price was fixed until Bretton Woods ended (Aug 1971); "
        "1972-2004 uses monthly-average prices, acceptable for a long-run mean only.",
    ),
}
# Back-compatible name used by run_historical.ipynb
HISTORY_START_OVERRIDES = RISK_HISTORY_START

# Lag-1 autocorrelation above this (and significant) is treated as stale or
# smoothed pricing, and volatility is corrected for it (see unsmoothed_vol).
SMOOTHING_THRESHOLD = 0.05
# Only assets whose underlying securities can trade thinly (stale prices).
# Not cash (persistent because interest rates are persistent) and not
# futures/ETF-based series like commodities (liquid; their autocorrelation is
# trending, not stale pricing).
STALE_PRICING_CANDIDATES = {
    "US_LARGE_CAP_RETURN_PCT", "US_SMALL_CAP_RETURN_PCT", "US_VALUE_RETURN_PCT",
    "US_GROWTH_RETURN_PCT", "INTL_DEVELOPED_RETURN_PCT", "EM_RETURN_PCT",
    "REITS_TOTAL_RETURN_PCT",
}

# Regime definitions used for conditional statistics.
HIGH_INFLATION_CPI_YOY = 3.0      # CPI year-over-year, percent
MIN_REGIME_MONTHS = 24            # below this, regime numbers are flagged as unreliable


# ============================================================
# Loading
# ============================================================

def _load_pct_returns(path):
    df = pd.read_csv(path, parse_dates=["Month"]).set_index("Month").sort_index()
    return df.apply(pd.to_numeric, errors="coerce") / 100.0


def load_master():
    """Common-window monthly returns (decimals), no missing values."""
    return _load_pct_returns(MASTER_FILE)


def load_full_history(purpose="risk"):
    """Each asset's full monthly history (decimals), NaN before an asset exists.
    purpose="risk"   applies RISK_HISTORY_START   (clean month-end data only)
    purpose="return" applies RETURN_HISTORY_START (longer, for long-run means)"""
    df = _load_pct_returns(FULL_HISTORY_FILE)
    starts = RISK_HISTORY_START if purpose == "risk" else RETURN_HISTORY_START
    for asset, (start, _reason) in starts.items():
        if asset in df:
            df.loc[df.index < pd.Timestamp(start), asset] = np.nan
    return df


def load_regimes():
    """Monthly regime flags: RECESSION (NBER) and HIGH_INFLATION (CPI YoY >= 3%)."""
    macro = pd.read_csv(MACRO_FILE, parse_dates=["Month"]).set_index("Month")
    # 1.0 = in regime, 0.0 = not, NaN = no data for that month.
    regimes = pd.DataFrame(index=macro.index)
    regimes["RECESSION"] = (macro["NBER_RECESSION"] == 1).astype(float)
    regimes["HIGH_INFLATION"] = (macro["CPI_YOY"] >= HIGH_INFLATION_CPI_YOY).astype(float)
    regimes.loc[macro["NBER_RECESSION"].isna(), "RECESSION"] = np.nan
    regimes.loc[macro["CPI_YOY"].isna(), "HIGH_INFLATION"] = np.nan
    return regimes


# ============================================================
# Per-asset statistics
# ============================================================

def annualized_return(r):
    """Geometric (compound) annual return."""
    r = r.dropna()
    return (1 + r).prod() ** (PERIODS_PER_YEAR / len(r)) - 1


def annualized_vol(r):
    return r.dropna().std() * np.sqrt(PERIODS_PER_YEAR)


def unsmoothed_vol(r):
    """Volatility corrected for stale / smoothed pricing.

    When prices are stale (thinly traded stocks in the 1920s-40s, small caps,
    emerging markets) part of each month's move shows up a month late, which
    creates positive lag-1 autocorrelation (rho) and makes monthly volatility
    look too low. Under an AR(1) model the true volatility is
        observed_vol x sqrt((1 + rho) / (1 - rho)).
    Applied only when rho > SMOOTHING_THRESHOLD and the Ljung-Box test (6 lags)
    is significant; otherwise returns the plain volatility.
    Returns (adjusted volatility, rho, applied?)."""
    from statsmodels.stats.diagnostic import acorr_ljungbox
    r = r.dropna()
    vol = annualized_vol(r)
    rho = r.autocorr(1)
    p = float(acorr_ljungbox(r, lags=[6], return_df=True)["lb_pvalue"].iloc[0])
    if rho > SMOOTHING_THRESHOLD and p < 0.05:
        return vol * np.sqrt((1 + rho) / (1 - rho)), rho, True
    return vol, rho, False


def drawdown_series(r):
    wealth = (1 + r.dropna()).cumprod()
    return wealth / wealth.cummax() - 1


def max_drawdown(r):
    """Worst peak-to-trough loss, with peak, trough and recovery months."""
    dd = drawdown_series(r)
    trough = dd.idxmin()
    wealth = (1 + r.dropna()).cumprod()
    peak = wealth.loc[:trough].idxmax()
    recovered = dd.loc[trough:][dd.loc[trough:] >= 0]
    return {
        "max_drawdown": float(dd.min()),
        "peak": peak.date().isoformat(),
        "trough": trough.date().isoformat(),
        "recovery": recovered.index[0].date().isoformat() if len(recovered) else None,
    }


def trailing_returns(r, years=(1, 3, 5, 10)):
    """Annualized return over the last N years (None if not enough data)."""
    r = r.dropna()
    out = {}
    for y in years:
        n = y * PERIODS_PER_YEAR
        out[f"trailing_{y}y"] = float(annualized_return(r.iloc[-n:])) if len(r) >= n else None
    return out


def asset_stats(r, rf):
    """Summary statistics for one asset's monthly returns `r` (decimals);
    `rf` is the cash / risk-free monthly return on the same dates."""
    r = r.dropna()
    rf = rf.reindex(r.index)
    excess = (r - rf).dropna()
    downside = excess[excess < 0]
    var_95 = r.quantile(0.05)
    vol = annualized_vol(r)
    excess_vol = annualized_vol(excess)

    stats = {
        "start": r.index.min().date().isoformat(),
        "end": r.index.max().date().isoformat(),
        "months": int(len(r)),
        "ann_return_geometric": float(annualized_return(r)),
        "ann_return_arithmetic": float(r.mean() * PERIODS_PER_YEAR),
        "ann_volatility": float(vol),
        "ann_excess_return": float(excess.mean() * PERIODS_PER_YEAR),
        "sharpe": float(excess.mean() * PERIODS_PER_YEAR / excess_vol) if excess_vol > 1e-3 else None,
        "sortino": (
            float(excess.mean() * PERIODS_PER_YEAR
                  / (np.sqrt((downside ** 2).sum() / len(excess)) * np.sqrt(PERIODS_PER_YEAR)))
            if len(downside) else None
        ),
        "skew": float(r.skew()),
        "excess_kurtosis": float(r.kurt()),
        "best_month": float(r.max()),
        "worst_month": float(r.min()),
        "pct_positive_months": float((r > 0).mean()),
        "var_95_monthly": float(var_95),
        "cvar_95_monthly": float(r[r <= var_95].mean()),
    }
    adj_vol, rho, applied = unsmoothed_vol(r)
    if r.name not in STALE_PRICING_CANDIDATES:
        adj_vol, applied = annualized_vol(r), False
    stats["autocorr_lag1"] = float(rho)
    stats["ann_volatility_unsmoothed"] = float(adj_vol)
    stats["smoothing_adjusted"] = bool(applied)
    stats.update(max_drawdown(r))
    stats.update(trailing_returns(r))
    return stats


def stats_table(returns, rf=None, long_run_returns=None):
    """One row of asset_stats per column of `returns`.
    If `long_run_returns` is given (load_full_history("return")), adds the
    long-run compound return and its start date from that longer history."""
    rf = returns[CASH] if rf is None else rf
    rows = {asset: asset_stats(returns[asset], rf) for asset in returns.columns}
    table = pd.DataFrame(rows).T.rename_axis("asset")
    if long_run_returns is not None:
        for asset in returns.columns:
            s = long_run_returns[asset].dropna()
            table.loc[asset, "long_run_return_geometric"] = float(annualized_return(s))
            table.loc[asset, "long_run_start"] = s.index.min().date().isoformat()
    return table


def regime_stats(returns, regimes):
    """Annualized mean return and volatility of each asset inside vs outside
    each regime. Flags regimes with fewer than MIN_REGIME_MONTHS months."""
    rows = []
    for regime in regimes.columns:
        flag = regimes[regime].reindex(returns.index)
        for state, label in [(True, "in"), (False, "out")]:
            mask = flag == state
            for asset in returns.columns:
                r = returns.loc[mask, asset].dropna()
                if r.empty:
                    continue
                rows.append({
                    "regime": regime,
                    "state": label,
                    "asset": asset,
                    "months": len(r),
                    "ann_mean_return": r.mean() * PERIODS_PER_YEAR,
                    "ann_volatility": annualized_vol(r),
                    "reliable": len(r) >= MIN_REGIME_MONTHS,
                })
    return pd.DataFrame(rows)


def historical_premium_estimate(asset, cash_expected, full_return):
    """Historical method (a weak anchor for expected returns): the asset's
    long-run compound return ABOVE CASH, added to the cash rate expected over
    the horizon. Using the premium (not the raw return) removes the effect of
    unusually low or high past interest rates.

    Confidence reflects how little history can pin down an average return
    (data analysis F16: ±6% over 19 years) and the fact that long equity
    records include one-off valuation gains (US CAPE ~15 -> ~35 since 1926):
    0.15 with 50+ years of data, 0.10 with 25+, 0.05 otherwise — about half
    the confidence of a valuation method, so history anchors but never leads.
    Same dict format as cma.fundamental."""
    r = full_return[asset].dropna()
    rf = full_return[CASH].reindex(r.index).fillna(0)
    years = len(r) / PERIODS_PER_YEAR
    rel = (1 + r) / (1 + rf)
    premium = rel.prod() ** (1 / years) - 1
    se = (rel - 1).std() * np.sqrt(PERIODS_PER_YEAR) / np.sqrt(years)
    value = (1 + cash_expected) * (1 + premium) - 1
    conf = 0.15 if years >= 50 else 0.10 if years >= 25 else 0.05
    return {
        "method": "historical_premium",
        "value": float(value),
        "confidence": conf,
        "components": {"premium_over_cash": round(float(premium), 6),
                       "premium_standard_error": round(float(se), 6),
                       "cash_expected": round(float(cash_expected), 6),
                       "years_of_history": round(years, 1)},
        "rationale": (f"Long-run compound return above cash since {r.index.min().date()} "
                      f"({years:.0f} years, ±{1.96 * se:.1%} 95% range on the premium), "
                      f"added to the expected cash rate."),
        "available": True,
        "missing": None,
    }


# ============================================================
# Covariance and correlation
# ============================================================

def cov_to_corr(cov):
    sd = np.sqrt(np.diag(cov))
    return cov / np.outer(sd, sd)


def sample_covariance(returns):
    """Annualized sample covariance."""
    return returns.cov() * PERIODS_PER_YEAR


def shrunk_covariance(returns):
    """Ledoit-Wolf shrinkage applied to the CORRELATION matrix, then rescaled
    by each asset's own sample volatility.

    Shrinking the covariance directly toward a scaled identity would pull
    cash (vol ~0.5%) and equities (vol ~20%) toward the same variance. Working
    on standardized returns shrinks only the correlations (toward zero), which
    makes the matrix more stable while keeping every asset's volatility.

    Returns (annualized covariance DataFrame, shrinkage intensity 0..1)."""
    sd = returns.std()
    z = (returns - returns.mean()) / sd
    lw = LedoitWolf().fit(z.values)
    corr = cov_to_corr(lw.covariance_)
    cov = corr * np.outer(sd, sd) * PERIODS_PER_YEAR
    return pd.DataFrame(cov, index=returns.columns, columns=returns.columns), float(lw.shrinkage_)


def ewma_covariance(returns, halflife_months=36):
    """Exponentially weighted covariance: recent months count more.
    A 36-month half-life means a month 3 years ago gets half the weight of
    the latest month. Annualized."""
    x = returns.values
    n = len(x)
    lam = 0.5 ** (1 / halflife_months)
    w = lam ** np.arange(n - 1, -1, -1)
    w = w / w.sum()
    mu = w @ x
    d = x - mu
    cov = (d * w[:, None]).T @ d / (1 - (w ** 2).sum())   # bias-corrected
    cov = cov * PERIODS_PER_YEAR
    return pd.DataFrame(cov, index=returns.columns, columns=returns.columns)


def conditional_correlation(returns, mask):
    """Sample correlation using only the months where `mask` is True."""
    sub = returns.loc[mask.reindex(returns.index).fillna(False).astype(bool)]
    return sub.corr(), len(sub)


def covariance_diagnostics(cov):
    """Checks that a covariance matrix is usable by an optimizer."""
    eig = np.linalg.eigvalsh(cov.values)
    return {
        "min_eigenvalue": float(eig.min()),
        "max_eigenvalue": float(eig.max()),
        "condition_number": float(eig.max() / eig.min()) if eig.min() > 0 else None,
        "positive_definite": bool(eig.min() > 0),
    }
