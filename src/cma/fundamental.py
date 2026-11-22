"""
Fundamental method library — forward-looking expected returns from today's
yields and valuations. Pure Python (no LLM). Used by every per-asset judge.

Every method returns a candidate dict:
    {"method", "value", "confidence", "components", "rationale", "available", "missing"}
  value       expected NOMINAL return per year over the IPS horizon, compound
              (geometric), as a decimal (0.05 = 5%)
  confidence  0..1 — how much the method deserves to be trusted for this asset.
              Set from the data-analysis evidence:
                bond yield -> bond return     R² 0.78  -> high (0.8)
                CAPE -> 10y equity return     R² 0.25  -> moderate (0.4–0.5)
                assets with no cash flows (gold, commodities) -> low (0.25–0.3)
  available   False when an input is missing; `missing` says which, and the
              method is skipped rather than guessed.
"""

import numpy as np
import pandas as pd

from cma import calibration
from cma import historical as h
from cma.ips import load_ips, load_market_inputs

LARGE = "US_LARGE_CAP_RETURN_PCT"
STALE_MONTHS = 12            # valuation older than this loses confidence
STALE_CONFIDENCE_FACTOR = 0.7


def candidate(method, value=None, confidence=0.0, components=None, rationale="", missing=None):
    return {
        "method": method,
        "value": None if value is None else float(value),
        "confidence": float(confidence) if value is not None else 0.0,
        "components": {k: (None if v is None else round(float(v), 6))
                       for k, v in (components or {}).items()},
        "rationale": rationale,
        "available": value is not None,
        "missing": missing,
    }


# ============================================================
# Context: everything the methods need, built once
# ============================================================

def build_context():
    ips = load_ips()
    inputs = load_market_inputs()
    a = inputs["assumptions"]

    macro = pd.read_csv(h.PROCESSED / "macro_monthly_extended.csv",
                        parse_dates=["Month"]).set_index("Month")
    last = macro.ffill().iloc[-1] / 100          # percent -> decimal
    val = pd.read_csv(h.PROCESSED / "valuation_us_large_cap_monthly.csv",
                      parse_dates=["Month"]).set_index("Month")

    ctx = {
        "ips": ips,
        "inputs": inputs,
        # "_pct" inputs are percent in the YAML; store them as decimals without the suffix
        "assumptions": {(k[:-4] if k.endswith("_pct") else k): (v / 100 if k.endswith("_pct") else v)
                        for k, v in a.items()},
        "as_of": macro.index[-1].date().isoformat(),
        "horizon": ips["horizon_years"],
        "tbill": last["TBILL_3M"],
        "y2": last["TREASURY_2Y"], "y5": last["TREASURY_5Y"], "y10": last["TREASURY_10Y"],
        "ig_yield": last["IG_YIELD"], "hy_yield": last["HY_YIELD"],
        "ig_oas": last["IG_OAS"], "hy_oas": last["HY_OAS"],
        "inflation": last["BREAKEVEN_10Y"],      # market-implied 10-year inflation
    }
    ctx["calibration"] = calibration.load()
    # Expected average cash rate over the horizon: 10Y yield minus the term premium
    # (the Fed's Kim-Wright estimate when fetched, else the documented fallback)
    tp = (inputs.get("rates") or {}).get("term_premium_pct")
    ctx["term_premium"] = tp / 100 if tp is not None else ctx["assumptions"]["treasury_term_premium"]
    ctx["term_premium_source"] = "Fed Kim-Wright (fetched)" if tp is not None else "fallback assumption"
    ctx["cash_expected"] = ctx["y10"] - ctx["term_premium"]

    # Expected real per-share earnings growth for foreign markets:
    # IMF real GDP growth forecast minus share dilution (fallback: the US figure)
    growth = inputs.get("growth") or {}
    for region, key in [("intl", "intl_real_gdp_growth_pct"), ("em", "em_real_gdp_growth_pct")]:
        g = growth.get(key)
        ctx[f"{region}_real_eps_growth"] = (None if g is None else
                                            (g - 100 * ctx["assumptions"][f"{region}_eps_dilution"]) / 100)

    # ---- US Large Cap valuation: Shiller, optionally overridden by market_inputs
    shiller = val.dropna(subset=["CAPE", "DIVIDEND_YIELD_PCT"]).iloc[-1]
    over = inputs["us_large_cap"]
    ctx["us_cape"] = over["cape"] or shiller["CAPE"]
    ctx["us_div_yield"] = (over["dividend_yield_pct"] or shiller["DIVIDEND_YIELD_PCT"]) / 100
    ctx["us_val_as_of"] = over["as_of"] or shiller.name.date().isoformat()
    ctx["us_val_source"] = over["source"] or "Robert Shiller ie_data.xls"
    age = (pd.Timestamp(ctx["as_of"]).to_period("M") - pd.Timestamp(ctx["us_val_as_of"]).to_period("M")).n
    ctx["us_val_age_months"] = age
    ctx["us_val_stale"] = age > STALE_MONTHS

    # "Normal" CAPE: median of the last cape_normal_window_months (30 years, chosen by backtest)
    cape_hist = val["CAPE"].dropna()
    ctx["cape_normal"] = cape_hist.iloc[-int(ctx["assumptions"]["cape_normal_window_months"]):].median()

    # Long-run real EPS growth: compound growth of S&P 500 earnings / CPI since 1950
    cpi = macro["CPI"].dropna()
    eps = val["EARNINGS_TTM"].dropna()
    real = (eps / cpi.reindex(eps.index)).dropna().loc["1950":]
    years = (real.index[-1] - real.index[0]).days / 365.25
    ctx["real_eps_growth"] = (real.iloc[-1] / real.iloc[0]) ** (1 / years) - 1

    # CAPE regression (same test as the data analysis E12): next-10y real return on 1/CAPE
    full = h.load_full_history("risk")
    infl = macro["CPI"].pct_change(fill_method=None)
    real_ret = ((1 + full[LARGE]) / (1 + infl) - 1).dropna()
    log = np.log1p(real_ret)
    fwd = np.expm1(log[::-1].rolling(120).sum()[::-1].shift(-1) * 12 / 120)
    df = pd.DataFrame({"y": fwd, "x": 1 / val["CAPE"]}).dropna()
    from cma.backtest import FORECAST_END          # only 10-year windows finished by the cutoff
    if FORECAST_END is not None:
        df = df.loc[:FORECAST_END]
    slope, intercept = np.polyfit(df["x"], df["y"], 1)
    ctx["cape_regression"] = {"intercept": intercept, "slope": slope,
                              "sample": f"{df.index.min().date()} → {df.index.max().date()}"}

    # Histories and betas for relative / equilibrium methods
    ctx["full_risk"] = full
    ctx["full_return"] = h.load_full_history("return")
    master = h.load_master()
    cov = h.ewma_covariance(master, 36)
    ctx["beta_vs_large"] = (cov[LARGE] / cov.loc[LARGE, LARGE]).to_dict()
    return ctx


def _stale_note(ctx):
    if ctx["us_val_stale"]:
        return (f" Valuation data is {ctx['us_val_age_months']} months old "
                f"({ctx['us_val_as_of']}); confidence reduced — fill market_inputs.yaml "
                f"with a current CAPE / dividend yield.")
    return ""


def _stale_factor(ctx):
    return STALE_CONFIDENCE_FACTOR if ctx["us_val_stale"] else 1.0


# ============================================================
# Cash and bonds
# ============================================================

def cash_current_tbill(ctx):
    return candidate("current_tbill", ctx["tbill"], 0.5,
                     {"tbill_3m": ctx["tbill"]},
                     "Assumes today's 3-month T-bill rate holds for 10 years.")


def cash_curve_implied(ctx):
    tp = ctx["term_premium"]
    return candidate("curve_implied_cash", ctx["cash_expected"], 0.7,
                     {"treasury_10y": ctx["y10"], "term_premium": tp},
                     f"Average short rate the yield curve implies: 10Y yield minus a term premium "
                     f"({ctx['term_premium_source']}).")


def treasury_yield(ctx, duration=6.0):
    """Intermediate Treasury index (duration ~6): interpolate the 5Y and 10Y yields."""
    y = ctx["y5"] + (ctx["y10"] - ctx["y5"]) * (duration - 5) / 5
    return candidate("yield_to_maturity", y, 0.8,
                     {"treasury_5y": ctx["y5"], "treasury_10y": ctx["y10"], "duration": duration},
                     "Starting yield ≈ return over the horizon for a bond index "
                     "(yield → 5y Treasury return R² 0.78 in the data analysis).")


def _treasury_at(ctx, years):
    if years <= 2:
        return ctx["y2"]
    if years <= 5:
        return ctx["y2"] + (ctx["y5"] - ctx["y2"]) * (years - 2) / 3
    return ctx["y5"] + (ctx["y10"] - ctx["y5"]) * (years - 5) / 5


def credit_yield_minus_loss(ctx, which):
    y = ctx[f"{which}_yield"]
    loss = ctx["assumptions"][f"{which}_expected_credit_loss"]
    conf = 0.8 if which == "ig" else 0.65   # HY default losses vary much more with the cycle
    return candidate("yield_minus_credit_loss", y - loss, conf,
                     {f"{which}_effective_yield": y, "expected_credit_loss": loss},
                     f"ICE BofA {which.upper()} effective yield minus long-run expected "
                     f"default losses.")


def credit_spread_build(ctx, which, duration):
    t = _treasury_at(ctx, duration)
    oas = ctx[f"{which}_oas"]
    loss = ctx["assumptions"][f"{which}_expected_credit_loss"]
    conf = 0.7 if which == "ig" else 0.55
    return candidate("treasury_plus_spread_minus_loss", t + oas - loss, conf,
                     {"treasury_yield_at_duration": t, "duration": duration,
                      "option_adjusted_spread": oas, "expected_credit_loss": loss},
                     "Same-duration Treasury yield + credit spread (OAS) − expected losses. "
                     "A cross-check on the yield method.")


# ============================================================
# Equities
# ============================================================

def equity_inverse_gordon(ctx, cape, div_yield, label, conf=0.5, cape_normal=None, real_growth=None):
    """Grinold-Kroner building blocks: dividend yield + real EPS growth +
    inflation + valuation change (CAPE closes part of its gap to 'normal').
    cape_normal: the market's own normal CAPE; defaults to the US normal."""
    if cape is None or div_yield is None:
        return candidate("inverse_gordon", missing=f"current CAPE and dividend yield for {label}",
                         rationale="Needs current valuation inputs (market_inputs.yaml).")
    a = ctx["assumptions"]
    normal = cape_normal or ctx["cape_normal"]
    target = cape * (normal / cape) ** a["cape_reversion_share"]
    valuation_change = (target / cape) ** (1 / ctx["horizon"]) - 1
    g = ctx["real_eps_growth"] if real_growth is None else real_growth
    value = (1 + div_yield) * (1 + g) * (1 + ctx["inflation"]) * (1 + valuation_change) - 1
    return candidate("inverse_gordon", value, conf,
                     {"dividend_yield": div_yield, "real_eps_growth": g,
                      "inflation": ctx["inflation"], "valuation_change_per_year": valuation_change,
                      "cape_now": cape, "cape_normal": normal,
                      "cape_end_of_horizon": target},
                     f"Dividend yield + real earnings growth + inflation, adjusted for CAPE "
                     f"moving {a['cape_reversion_share']:.0%} of the way back to normal over "
                     f"{ctx['horizon']} years.")


def equity_cape_yield(ctx, cape, label, conf=0.4):
    if cape is None:
        return candidate("cape_earnings_yield", missing=f"current CAPE for {label}",
                         rationale="Needs a current CAPE (market_inputs.yaml).")
    value = (1 + 1 / cape) * (1 + ctx["inflation"]) - 1
    return candidate("cape_earnings_yield", value, conf,
                     {"cape": cape, "earnings_yield_real": 1 / cape, "inflation": ctx["inflation"]},
                     "Cyclically adjusted earnings yield as the real return, plus inflation.")


def equity_cape_regression(ctx, cape, conf=0.45):
    r = ctx["cape_regression"]
    real = r["intercept"] + r["slope"] / cape
    value = (1 + real) * (1 + ctx["inflation"]) - 1
    return candidate("cape_regression", value, conf,
                     {"cape": cape, "intercept": r["intercept"], "slope": r["slope"],
                      "implied_real_return": real, "inflation": ctx["inflation"]},
                     f"Historical fit of next-10-year real return on 1/CAPE "
                     f"({r['sample']}, R² ≈ 0.25), plus inflation.")


def us_large_methods(ctx):
    f = _stale_factor(ctx)
    note = _stale_note(ctx)
    out = [
        equity_inverse_gordon(ctx, ctx["us_cape"], ctx["us_div_yield"], "US Large Cap", 0.5 * f),
        equity_cape_yield(ctx, ctx["us_cape"], "US Large Cap", 0.4 * f),
        equity_cape_regression(ctx, ctx["us_cape"], 0.45 * f),
    ]
    for c in out:
        c["rationale"] += note
    return out


def us_large_fundamental(ctx):
    """Confidence-weighted US Large Cap fundamental estimate (an anchor for
    relative and equilibrium methods)."""
    cands = [c for c in us_large_methods(ctx) if c["available"]]
    w = np.array([c["confidence"] for c in cands])
    return float(np.dot(w, [c["value"] for c in cands]) / w.sum())


def style_relative_to_large(ctx, asset, conf=0.35):
    """US Small / Value / Growth: US Large's fundamental estimate plus a shrunk
    share of the style's long-run return gap. Keeps the equity cluster
    consistent (the four are 0.92–0.95 correlated)."""
    full = ctx["full_return"]
    gap = h.annualized_return(full[asset].dropna()) - h.annualized_return(full[LARGE].dropna())
    shrink = ctx["assumptions"]["style_premium_shrink"]
    cal = ctx.get("calibration")
    if cal:   # per-style share of the gap that survived after 1990 (measured)
        shrink = cal["parameters"]["style_premium_shrink"]["by_style"].get(
            asset.replace("_RETURN_PCT", ""), shrink)
    base = us_large_fundamental(ctx)
    return candidate("relative_to_us_large", base + shrink * gap, conf * _stale_factor(ctx),
                     {"us_large_fundamental": base, "historical_gap_vs_large": gap, "shrink": shrink},
                     f"US Large fundamental estimate plus {shrink:.0%} of this style's "
                     f"1926–2026 return gap vs US Large (share that survived after 1990, measured).")


def equilibrium_beta(ctx, asset, conf=0.3):
    """CAPM-style anchor: cash + beta to US Large × US Large's expected premium."""
    beta = ctx["beta_vs_large"][asset]
    prem = us_large_fundamental(ctx) - ctx["cash_expected"]
    value = ctx["cash_expected"] + beta * prem
    return candidate("equilibrium_beta", value, conf,
                     {"cash_expected": ctx["cash_expected"], "beta_vs_us_large": beta,
                      "us_large_premium": prem},
                     "Return the asset would earn if priced only for its exposure to US "
                     "equity risk (beta from the EWMA covariance).")


def foreign_equity_methods(ctx, key, label):
    inp = ctx["inputs"][key]
    cape, dy = inp["cape"], inp["dividend_yield_pct"]
    dy = None if dy is None else dy / 100
    region = "intl" if key == "intl_developed" else "em"
    out = [equity_inverse_gordon(ctx, cape, dy, label, 0.45, cape_normal=inp.get("cape_normal"),
                                 real_growth=ctx.get(f"{region}_real_eps_growth")),
           equity_cape_yield(ctx, cape, label, 0.35)]
    for c in out:
        if c["available"]:
            c["rationale"] += f" Inputs: {inp['source']} as of {inp['as_of']}."
    return out


def reit_dividend_growth(ctx, conf=0.45):
    dy = ctx["inputs"]["reits"]["dividend_yield_pct"]
    if dy is None:
        return candidate("dividend_plus_growth", missing="current REIT dividend yield",
                         rationale="Needs a current REIT dividend yield (market_inputs.yaml).")
    dy /= 100
    g_real = 0.005   # REIT payouts have grown roughly with inflation plus a little
    value = (1 + dy) * (1 + g_real) * (1 + ctx["inflation"]) - 1
    return candidate("dividend_plus_growth", value, conf,
                     {"dividend_yield": dy, "real_dividend_growth": g_real, "inflation": ctx["inflation"]},
                     "REIT dividend yield + small real dividend growth + inflation.")


# ============================================================
# Real assets
# ============================================================

def gold_inflation_plus(ctx, conf=0.3):
    r = ctx["assumptions"]["gold_real_return"]
    value = (1 + ctx["inflation"]) * (1 + r) - 1
    return candidate("inflation_plus_real", value, conf,
                     {"inflation": ctx["inflation"], "real_return": r},
                     "Gold has no cash flows; long run it has roughly kept pace with "
                     "inflation plus a small real return.")


def commodity_collateral_plus_excess(ctx, conf=0.3):
    cal = ctx.get("calibration")
    if cal:
        c = cal["parameters"]["commodities"]
        ex = ctx["inflation"] + c["real_spot_change"] + c["roll_yield"]
        why = (f"T-bill collateral + expected inflation {ctx['inflation']:.2%} + measured real spot "
               f"change {c['real_spot_change']:+.2%} + measured roll yield {c['roll_yield']:+.2%} "
               f"(DBC/IMF {c['sample']}; roll 95% CI {c['roll_yield_ci95'][0]:+.1%} to {c['roll_yield_ci95'][1]:+.1%}).")
        comps = {"cash_expected": ctx["cash_expected"], "inflation": ctx["inflation"],
                 "real_spot_change": c["real_spot_change"], "roll_yield": c["roll_yield"]}
    else:
        ex = ctx["assumptions"]["commodity_excess_return"]
        why = "Commodity futures earn the T-bill rate on collateral plus an assumed excess return."
        comps = {"cash_expected": ctx["cash_expected"], "futures_excess_return": ex}
    return candidate("collateral_plus_excess", ctx["cash_expected"] + ex, conf, comps, why)


def gold_real_price_reversion(ctx, conf=0.3):
    cal = ctx.get("calibration")
    if not cal:
        return candidate("real_price_reversion", missing="calibration file (run calibrate_methods.ipynb)")
    g = cal["parameters"]["gold_real_price_reversion_forecast"]
    return candidate("real_price_reversion", g["value"], conf,
                     {"real_price_vs_median": g["real_price_vs_median"]},
                     f"Gold is {g['real_price_vs_median']:.1f}x its median inflation-adjusted price "
                     f"(1972-2026); historically, high real gold prices were followed by low "
                     f"10-year returns (regression on completed windows; only ~3 independent periods).")


# ============================================================
# Method registry: config files refer to methods by these names
# ============================================================

def run_method(name, ctx, asset, **params):
    registry = {
        "current_tbill": lambda: cash_current_tbill(ctx),
        "curve_implied_cash": lambda: cash_curve_implied(ctx),
        "treasury_yield": lambda: treasury_yield(ctx, **params),
        "credit_yield_minus_loss": lambda: credit_yield_minus_loss(ctx, **params),
        "credit_spread_build": lambda: credit_spread_build(ctx, **params),
        "us_large_methods": lambda: us_large_methods(ctx),
        "style_relative_to_large": lambda: style_relative_to_large(ctx, asset),
        "equilibrium_beta": lambda: equilibrium_beta(ctx, asset),
        "foreign_equity_methods": lambda: foreign_equity_methods(ctx, **params),
        "reit_dividend_growth": lambda: reit_dividend_growth(ctx),
        "gold_inflation_plus": lambda: gold_inflation_plus(ctx),
        "commodity_collateral_plus_excess": lambda: commodity_collateral_plus_excess(ctx),
        "gold_real_price_reversion": lambda: gold_real_price_reversion(ctx),
    }
    if name not in registry:
        raise KeyError(f"Unknown fundamental method '{name}'")
    out = registry[name]()
    return out if isinstance(out, list) else [out]
