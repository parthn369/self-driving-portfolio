# Sensitivity analysis of the hand-set CMA parameters (one at a time).
#
# For every judgment-call parameter, rebuild the CMAs with a LOW and a HIGH value
# (everything else at base) and measure how much the results move:
#   * each asset's 10-year expected return
#   * the 60/40 benchmark's expected return and volatility
#
# Uses the Python confidence-weighted blend, not the LLM judge (deterministic, no
# API calls). Method-confidence changes stand in for changes in judge weights.

import copy

import numpy as np
import pandas as pd

from cma import covariance, fundamental, judge, technical

LARGE = "US_LARGE_CAP_RETURN_PCT"

# Method groups for confidence scaling
GROUPS = {
    "valuation": {"inverse_gordon", "cape_earnings_yield", "cape_regression",
                  "relative_to_us_large", "dividend_plus_growth"},
    "historical": {"historical_premium"},
    "equilibrium": {"equilibrium_beta"},
    "yield": {"yield_to_maturity", "yield_minus_credit_loss", "treasury_plus_spread_minus_loss",
              "curve_implied_cash", "current_tbill"},
    "real_asset": {"inflation_plus_real", "collateral_plus_excess"},
}

# name: (kind, key, low, base, high, rationale-for-range)
# Measured items (method weights, term premium, style shrink, equity band, commodity
# excess, regional growth) are tested as ROBUSTNESS checks of the measurement;
# the remaining judgment calls are tested as before.
PARAMETERS = [
    ("historical weight × (measured)", "conf:historical", 0.5, 1.0, 1.5, "±50% around the backtest weight"),
    ("valuation weight × (measured)", "conf:valuation", 0.5, 1.0, 1.5, "±50% around the backtest weight"),
    ("equilibrium weight × (measured)", "conf:equilibrium", 0.5, 1.0, 1.5, "±50% around the backtest weight"),
    ("yield-method weight × (measured)", "conf:yield", 0.5, 1.0, 1.5, "±50% around the backtest weight"),
    ("real-asset weight × (measured)", "conf:real_asset", 0.5, 1.0, 1.5, "±50% around the backtest weight"),
    ("term premium (Fed estimate)", "assume:treasury_term_premium", 0.006, None, 0.0165, "0.6% … 1.65% (history)"),
    ("CAPE reversion share (judgment)", "assume:cape_reversion_share", 0.25, 0.50, 0.75, "quarter … three-quarters"),
    ("real EPS growth, US (measured)", "ctx:real_eps_growth", 0.015, None, 0.032, "1.5% … 3.2% a year"),
    ("Intl EPS dilution (literature)", "assume:intl_eps_dilution", 0.0, 0.01, 0.02, "0% … 2%"),
    ("EM EPS dilution (literature)", "assume:em_eps_dilution", 0.01, 0.02, 0.03, "1% … 3%"),
    ("IG credit loss (literature)", "assume:ig_expected_credit_loss", 0.001, 0.002, 0.004, "0.1% … 0.4%"),
    ("HY credit loss (literature)", "assume:hy_expected_credit_loss", 0.015, 0.025, 0.035, "1.5% … 3.5%"),
    ("gold real return (judgment)", "assume:gold_real_return", 0.0, 0.005, 0.015, "0% … 1.5%"),
    ("technical max tilt (judgment)", "tech:MAX_TILT", 0.0, technical.MAX_TILT, 0.01, "off … 1%/yr"),
    ("recent share of volatility (judgment)", "cov:w_recent_vol", 0.0, covariance.PARAMS["w_recent_vol"], 0.5, "long-run only … half recent"),
    ("recent share of correlation (judgment)", "cov:w_recent_corr", 0.0, covariance.PARAMS["w_recent_corr"], 1.0, "2007–26 only … recent only"),
    ("max inflation tilt (judgment)", "cov:max_inflation_tilt", 0.0, covariance.PARAMS["max_inflation_tilt"], 1.0, "off … full"),
    ("recession vol weight (judgment)", "cov:regime_vol_weight", 0.0, covariance.PARAMS["regime_vol_weight"], 0.5, "off … half the horizon"),
]


def run_cma(base_ctx, configs, overrides=None):
    # Build CMAs with `overrides` applied; return (expected returns, benchmark stats).
    overrides = overrides or {}
    ctx = copy.copy(base_ctx)
    ctx["assumptions"] = dict(base_ctx["assumptions"])
    conf_mult, cov_params = {}, dict(covariance.PARAMS)
    max_tilt, spread = technical.MAX_TILT, judge.CONSISTENCY_GROUPS["us_equity"]["max_spread"]

    for key, value in overrides.items():
        kind, name = key.split(":", 1)
        if kind == "assume":
            ctx["assumptions"][name] = value
            if name == "treasury_term_premium":     # derived once in build_context: recompute
                ctx["term_premium"] = value
                ctx["cash_expected"] = ctx["y10"] - value
            if name in ("intl_eps_dilution", "em_eps_dilution"):
                region = name.split("_")[0]
                g = (ctx["inputs"].get("growth") or {}).get(f"{region}_real_gdp_growth_pct")
                if g is not None:
                    ctx[f"{region}_real_eps_growth"] = g / 100 - value
        elif kind == "ctx":
            ctx[name] = value
        elif kind == "conf":
            conf_mult[name] = value
        elif kind == "cov":
            cov_params[name] = value
        elif kind == "tech":
            max_tilt = value
        elif kind == "rule":
            spread = value

    old_tilt, old_spread = technical.MAX_TILT, judge.CONSISTENCY_GROUPS["us_equity"]["max_spread"]
    technical.MAX_TILT, judge.CONSISTENCY_GROUPS["us_equity"]["max_spread"] = max_tilt, spread
    try:
        sig = technical.signals(ctx["full_risk"])
        entries = judge.build_candidates(ctx, configs, sig)
        for e in entries.values():
            for c in e["candidates"]:
                for group, methods in GROUPS.items():
                    if c["method"] in methods and group in conf_mult:
                        c["confidence"] *= conf_mult[group]
        blends = {}
        for a, e in entries.items():
            if sum(c["confidence"] for c in e["candidates"] if c["available"]) <= 0:
                for c in e["candidates"]:      # every method zeroed: fall back to equal weights
                    if c["available"]:
                        c["confidence"] = 1.0
            blends[a] = judge.auto_blend(e)
        final, _ = judge.enforce_rules({a: b["auto_blend"] for a, b in blends.items()}, blends)
    finally:
        technical.MAX_TILT, judge.CONSISTENCY_GROUPS["us_equity"]["max_spread"] = old_tilt, old_spread

    cov, _, detail, _ = covariance.forward_covariance(cov_params)
    er = pd.Series(final)
    vol = detail["forward_vol"].reindex(er.index)
    bench = pd.Series(ctx["ips"]["benchmark"]).reindex(er.index).fillna(0)
    arith = float(bench @ (er + 0.5 * vol ** 2))
    bvol = float(np.sqrt(bench.values @ cov.loc[er.index, er.index].values @ bench.values))
    return er, {"benchmark_return": arith - 0.5 * bvol ** 2, "benchmark_vol": bvol}


def one_at_a_time(parameters=PARAMETERS):
    base_ctx = fundamental.build_context()
    configs = judge.load_asset_configs()
    base_er, base_b = run_cma(base_ctx, configs)

    rows, per_asset = [], {}
    for label, key, low, base, high, why in parameters:
        if base is None:
            name = key.split(":", 1)[1]
            base = base_ctx["term_premium"] if name == "treasury_term_premium" else base_ctx[name]
        res = {}
        for side, val in [("low", low), ("high", high)]:
            er, b = run_cma(base_ctx, configs, {key: val})
            res[side] = (er, b)
            per_asset[(label, side)] = er - base_er
        moves = pd.concat([per_asset[(label, "low")], per_asset[(label, "high")]], axis=1).abs().max(axis=1)
        rows.append({
            "parameter": label, "low": low, "base": base, "high": high, "range_tested": why,
            "max_asset_move": moves.max(),
            "most_affected_asset": moves.idxmax().replace("_RETURN_PCT", ""),
            "benchmark_return_low": res["low"][1]["benchmark_return"] - base_b["benchmark_return"],
            "benchmark_return_high": res["high"][1]["benchmark_return"] - base_b["benchmark_return"],
            "benchmark_vol_low": res["low"][1]["benchmark_vol"] - base_b["benchmark_vol"],
            "benchmark_vol_high": res["high"][1]["benchmark_vol"] - base_b["benchmark_vol"],
        })
    table = pd.DataFrame(rows)
    table["benchmark_return_swing"] = (table["benchmark_return_high"] - table["benchmark_return_low"]).abs()
    table["benchmark_vol_swing"] = (table["benchmark_vol_high"] - table["benchmark_vol_low"]).abs()
    table = table.sort_values("max_asset_move", ascending=False).reset_index(drop=True)
    asset_moves = pd.DataFrame(per_asset).T
    asset_moves.columns = [c.replace("_RETURN_PCT", "") for c in asset_moves.columns]
    return table, asset_moves, base_er, base_b
