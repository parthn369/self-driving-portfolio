# Point-in-time 10-year expected returns for all 13 assets, every month 2007-2026.
#
# Used by the forecast-driven walk-forward backtest (portfolio.walk_forward with
# mu_source="forecasts"): at each rebalance date the portfolios are built from
# the expected returns our forecasting methods would have produced THAT month,
# using only data available then.
#
# How each asset's forecast is made at month t
#   US Large            CAPE earnings yield, CAPE regression, inverse Gordon, historical
#                       average (cma/backtest.py, all point-in-time)
#   US Small/Value/Growth  relative to US Large, equilibrium beta, historical average
#   Treasuries          starting 10-year yield, historical average
#   Cash                current T-bill, yield-curve-implied cash
#   Investment grade    Baa yield minus expected credit loss, historical average
#   Gold                inflation + real return, real-price reversion, historical average
#   International, EM, REITs, High yield, Commodities
#                       (no point-in-time valuation history) equilibrium beta to US Large
#                       and their own historical average, equal weights
# Methods are combined with the trust weights from config/method_calibration.yaml.
# Those were fitted only on 10-year outcomes that finished by April 2007, so they
# are information an investor at any rebalance date (2010 onward) already had.
#
# Limitations (reported in `notes`):
#   * If the Shiller valuation and yield data end before the return data, later
#     months carry the last forecast forward (at most 24 months). With the
#     Nov 2026 Shiller file nothing is carried forward.
#   * Expected inflation (added to the US equity and gold forecasts) is the 10-year
#     breakeven from 2003, as in the live system; trailing 5-year CPI before that
#     (see backtest.expected_inflation).
#   * The AI judges are not replayed (hundreds of calls, and the models already know
#     how 2007-2026 turned out): this is the evidence-based blend they start from.

import numpy as np
import pandas as pd

from cma import backtest as bt
from cma import calibration as cal
from cma import historical as h
from cma.ips import load_market_inputs

LARGE = "US_LARGE_CAP_RETURN_PCT"
STYLE_GROUP = {"US_SMALL_CAP_RETURN_PCT": "us_small_cap", "US_VALUE_RETURN_PCT": "us_value",
               "US_GROWTH_RETURN_PCT": "us_growth"}
SIMPLE_ASSETS = ["INTL_DEVELOPED_RETURN_PCT", "EM_RETURN_PCT", "REITS_TOTAL_RETURN_PCT",
                 "US_HY_RETURN_PCT", "COMMODITIES_RETURN_PCT"]
BETA_MONTHS = 36      # high yield (from 2007) and commodities (from 2006) need a short window
CARRY_FORWARD_MONTHS = 24


def _blend(f, weights):
    # Weighted average across methods, renormalising over methods available at t.
    cols = [c for c in weights if c in f.columns]
    w = pd.Series({c: weights[c] for c in cols})
    vals = f[cols]
    avail = vals.notna().astype(float) * w
    return (vals.fillna(0) * w).sum(axis=1) / avail.sum(axis=1).replace(0, np.nan)


def _group_weights(calib, group, rename=None):
    rename = rename or {}
    return {rename.get(m, m): v["weight"] for m, v in calib["groups"][group]["methods"].items()}


def _equilibrium_beta(r, large, large_fc, cash_exp):
    cov = r.rolling(BETA_MONTHS).cov(large)
    beta = cov / large.rolling(BETA_MONTHS).var()
    beta = beta.reindex(large_fc.index)
    return cash_exp + beta * (large_fc - cash_exp)


def pit_expected_returns(calib=None, start="2007-01-31"):
    # Returns (DataFrame [month x asset] of 10-year geometric expected returns, notes).
    calib = calib or cal.load()
    x, s, full, rf = bt.build_inputs()
    cash_exp = x["cash_exp"]
    out, notes = {}, []

    # US Large
    fe, _ = bt.equity_forecasts(x, full, rf)
    w_eq = _group_weights(calib, "us_equity", {"inverse_gordon": "inverse_gordon[30y]"})
    large_fc = _blend(fe, w_eq)
    out[LARGE] = large_fc

    # US styles, consistency band around US Large
    shrink = calib["parameters"]["style_premium_shrink"]["value"]
    band = calib["parameters"]["us_equity_band"]["value"]
    for style, (f, _) in bt.style_forecasts(x, full, rf, large_fc, shrink=shrink).items():
        fc = _blend(f, _group_weights(calib, STYLE_GROUP[style]))
        out[style] = fc.clip(large_fc - band, large_fc + band)

    # Treasuries, cash
    ft, _ = bt.treasury_forecasts(x, s, rf)
    out["US_TREASURY_RETURN_PCT"] = _blend(ft, _group_weights(calib, "treasury"))
    fc, _ = bt.cash_forecasts(x)
    out["CASH_RETURN_PCT"] = _blend(fc, _group_weights(calib, "cash"))

    # Investment grade (Baa yield minus loss, history)
    a = load_market_inputs()["assumptions"]
    fcr, _, _ = bt.credit_forecasts(x, rf, a["ig_expected_credit_loss_pct"] / 100)
    out["US_IG_RETURN_PCT"] = _blend(fcr.reindex(x.index), _group_weights(calib, "credit_ig"))

    # Gold
    fg, _, _ = bt.gold_forecasts()
    out["GOLD_RETURN_PCT"] = _blend(fg.reindex(x.index), _group_weights(calib, "gold"))

    # Assets without point-in-time valuation history: equilibrium beta + own history
    large = full[LARGE]
    for asset in SIMPLE_ASSETS:
        r = full[asset].dropna()
        eq = _equilibrium_beta(r, large.reindex(r.index), large_fc, cash_exp)
        hist = bt.historical_premium_pit(r, rf, cash_exp, min_months=BETA_MONTHS).reindex(x.index)
        out[asset] = _blend(pd.DataFrame({"equilibrium_beta": eq, "historical_premium": hist}),
                            {"equilibrium_beta": 0.5, "historical_premium": 0.5})
    notes.append("International, EM, REITs, high yield, commodities: equilibrium beta to US Large "
                 "+ own historical average, equal weights (no point-in-time valuation history)")

    df = pd.DataFrame(out)
    last = df.dropna(how="all").index.max()
    months = pd.date_range(start, h.load_master().index.max(), freq="ME")
    df = df.reindex(df.index.union(months)).ffill(limit=CARRY_FORWARD_MONTHS).reindex(months)
    notes.append(f"valuation and yield inputs end {last.date()}: later months carry the last forecast forward")
    late = {c: df[c].first_valid_index() for c in df.columns if df[c].isna().any()}
    if late:
        notes.append("forecasts start later for: " + ", ".join(
            f"{c.replace('_RETURN_PCT', '')} ({d.date() if d is not None else 'never'})" for c, d in late.items())
            + " (short histories); the backtest's first rebalance is mid-2010")
    return df[list(h.load_master().columns)], notes
