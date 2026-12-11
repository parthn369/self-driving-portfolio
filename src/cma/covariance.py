# Forward-looking covariance for the CMA horizon. Pure Python.
#
#   volatility_i = w_recent * EWMA vol + (1 - w_recent) * long-run vol
#                  then scaled for the macro regime (recession probability)
#   correlation  = w_corr_recent * EWMA corr + (1 - w_corr_recent) * 2007-2026 corr
#                  then tilted toward the high-inflation correlations when the
#                  macro agent reads inflation as elevated
#   covariance   = D * correlation * D, repaired to be positive definite
#
# Why blend (not just EWMA)? EWMA won the 12-month-ahead horse race (E15), but
# the CMA horizon is 10 years: volatility shocks fade within months to a couple
# of years, so most of a 10-year period looks like the long run. Correlation
# regimes last longer (the stock-bond sign held for ~20 years before 2022), so
# recent correlations keep more weight.
#
# Long-run volatility uses data since 1973 (modern era), not 1926: the Great
# Depression and war-time stale prices (equity vol 31-45%) would overstate a
# 10-year forward volatility.
#
# Inputs are the files written by run_historical.ipynb and macro_agent.ipynb.

import json

import numpy as np
import pandas as pd

from cma import historical as h

PARAMS = {
    "w_recent_vol": 0.25,         # share of EWMA vol in the 10-year vol
    "w_recent_corr": 0.50,        # share of EWMA corr in the 10-year corr
    "max_inflation_tilt": 0.50,   # weight on high-inflation correlations at inflation score >= 1
    "regime_vol_weight": 0.25,    # how much of the horizon the current regime affects
    "long_run_vol_start": "1973-01-31",  # long-run vol = modern era. 1926-46 (Depression,
                                         # war-time stale prices: 31-45% equity vol) is not a
                                         # sensible 10-year forward reference.
}

HIST = h.PROCESSED / "historical"
MACRO = h.PROCESSED / "macro"


def _nearest_psd_corr(c):
    # Clip negative eigenvalues and rescale to a valid correlation matrix.
    vals, vecs = np.linalg.eigh(c)
    vals = np.clip(vals, 1e-6, None)
    m = vecs @ np.diag(vals) @ vecs.T
    d = np.sqrt(np.diag(m))
    return m / np.outer(d, d)


def forward_covariance(params=PARAMS):
    master = h.load_master()
    assets = list(master.columns)
    macro_view = json.loads((MACRO / "macro_view.json").read_text())
    regime = pd.read_csv(HIST / "regime_stats.csv")
    corr_infl = pd.read_csv(HIST / "correlation_high_inflation.csv", index_col=0).loc[assets, assets]

    ewma = h.ewma_covariance(master, 36)
    ewma_vol = np.sqrt(np.diag(ewma))
    ewma_corr = h.cov_to_corr(ewma).loc[assets, assets]
    window_corr = master.corr().loc[assets, assets]
    # Long-run vol per asset since long_run_vol_start (or its first clean month),
    # corrected for stale pricing only where that is plausible (equities, REITs).
    full = h.load_full_history("risk").loc[params["long_run_vol_start"]:]
    long_vol = []
    for a in assets:
        r = full[a].dropna()
        v = h.unsmoothed_vol(r)[0] if a in h.STALE_PRICING_CANDIDATES else h.annualized_vol(r)
        long_vol.append(v)
    long_vol = np.array(long_vol)

    # Volatility: recent vs long run, then regime scaling
    w = params["w_recent_vol"]
    vol = w * ewma_vol + (1 - w) * long_vol

    p_rec = macro_view["probabilities"]["recession"]
    rec_in = regime[(regime.regime == "RECESSION") & (regime.state == "in")].set_index("asset")
    rec_out = regime[(regime.regime == "RECESSION") & (regime.state == "out")].set_index("asset")
    ratio = (rec_in["ann_volatility"] / rec_out["ann_volatility"]).reindex(assets)
    reliable = rec_in["reliable"].reindex(assets).fillna(False).astype(bool)
    ratio = ratio.where(reliable, 1.0).fillna(1.0).values
    # Expected vol multiplier: blend recession vs normal vol by recession probability,
    # applied only to the share of the horizon the current regime can affect.
    regime_mult = 1 + params["regime_vol_weight"] * p_rec * (ratio - 1)
    vol = vol * regime_mult

    # Correlation: recent vs window, then inflation tilt
    wc = params["w_recent_corr"]
    corr = wc * ewma_corr.values + (1 - wc) * window_corr.values
    infl_score = macro_view["scores"]["inflation"]
    lam = params["max_inflation_tilt"] * float(np.clip(infl_score, 0, 1))
    corr = (1 - lam) * corr + lam * corr_infl.values
    corr = _nearest_psd_corr(corr)

    cov = corr * np.outer(vol, vol)
    detail = pd.DataFrame({
        "ewma_vol": ewma_vol, "long_run_vol": long_vol, "regime_vol_multiplier": regime_mult,
        "forward_vol": vol,
    }, index=assets)
    meta = {
        "params": params,
        "recession_probability": p_rec,
        "inflation_score": infl_score,
        "inflation_tilt_weight": lam,
        "min_eigenvalue": float(np.linalg.eigvalsh(cov).min()),
    }
    as_df = lambda m: pd.DataFrame(m, index=assets, columns=assets)  # noqa: E731
    return as_df(cov), as_df(corr), detail, meta
