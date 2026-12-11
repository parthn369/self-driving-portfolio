# Technical method library - momentum and trend signals. Pure Python.
#
# Evidence (data analysis E14): 12-month time-series momentum was statistically
# significant only for Treasuries; hit rates were 53-60%, and any predictive
# power fades within about a year. Over a 10-year CMA horizon that is worth
# very little, so this module produces:
#   * a signal score in [-1, +1] per asset (shown to the judge as context)
#   * a tiny expected-return tilt, capped at +/-MAX_TILT per year, scaled down by
#     how many of the horizon's years the signal can plausibly affect.

import numpy as np
import pandas as pd

from cma import historical as h

MAX_TILT = 0.0025          # +/-0.25%/yr before horizon scaling
SIGNAL_LIFETIME_YEARS = 1  # momentum fades within ~1 year (E14)


def signals(full=None):
    # Latest momentum / trend readings per asset (excluding cash).
    full = h.load_full_history("risk") if full is None else full
    rf = full[h.CASH]
    rows = {}
    for a in full.columns:
        if a == h.CASH:
            continue
        r = full[a].dropna()
        if len(r) < 13:
            continue
        cash = rf.reindex(r.index).fillna(0)
        mom12 = np.expm1(np.log1p(r.iloc[-12:]).sum()) - np.expm1(np.log1p(cash.iloc[-12:]).sum())
        mom3 = np.expm1(np.log1p(r.iloc[-3:]).sum()) - np.expm1(np.log1p(cash.iloc[-3:]).sum())
        level = (1 + r).cumprod()
        trend = level.iloc[-1] / level.iloc[-10:].mean() - 1          # vs 10-month average
        score = np.mean([np.sign(mom12), np.sign(mom3), np.sign(trend)])
        rows[a] = {"as_of": r.index[-1].date().isoformat(),
                   "momentum_12m_excess": float(mom12), "momentum_3m_excess": float(mom3),
                   "price_vs_10m_average": float(trend), "signal_score": float(score)}
    return pd.DataFrame(rows).T


def technical_tilt(asset, sig, horizon_years):
    # Candidate in the same format as the fundamental methods. Not an
    # expected-return estimate by itself: the judge adds `tilt` to its blend.
    if asset not in sig.index:
        return None
    s = sig.loc[asset]
    tilt = MAX_TILT * float(s["signal_score"]) * min(1.0, SIGNAL_LIFETIME_YEARS / horizon_years)
    return {
        "method": "technical_tilt",
        "tilt": tilt,
        "signal_score": float(s["signal_score"]),
        "components": {k: round(float(s[k]), 4) for k in
                       ["momentum_12m_excess", "momentum_3m_excess", "price_vs_10m_average"]},
        "rationale": (f"Momentum/trend score {s['signal_score']:+.2f} (−1 all bearish … +1 all "
                      f"bullish). Momentum fades within ~1 year and was rarely significant "
                      f"(E14), so over {horizon_years} years it moves the estimate by at most "
                      f"±{MAX_TILT * min(1.0, SIGNAL_LIFETIME_YEARS / horizon_years):.3%}."),
    }
