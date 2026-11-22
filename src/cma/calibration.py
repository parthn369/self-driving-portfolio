"""
Calibration — turns backtests and statistical inference into the numbers the
CMA build uses instead of hand-set values. Writes config/method_calibration.yaml.

  Method weights      inverse-MSE weights from 10-year forecast backtests (cma/backtest.py)
  Forecast intervals  each group's combined-forecast error quantiles (5% / 95%)
  Style shrink        share of the long-run style gap that survived after 1990
  Equity band         standard deviation of 10-year style-vs-large gaps since 1990
  Commodities         excess return = inflation + real spot change + roll yield,
                      each measured on DBC / IMF spot data with bootstrap intervals
  Gold                real-price reversion forecast (point-in-time regression)
  Term premium        historical ex-post estimate (the live value comes from the Fed model)
  Credit (IG, HY)     weights from a Moody's Baa backtest (1946-2016); ranges from REAL fund
                      returns that include defaults (Vanguard VWESX for IG, VWEHX for HY,
                      1980-2016), forecast = starting yield - expected loss - fund fee

Each item records its sample, effective number of independent 10-year periods,
and method, so the CMA report can say exactly what is estimated and how well.
"""

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from cma import backtest as bt
from cma import historical as h
from cma.ips import CONFIG_DIR

CALIBRATION_FILE = CONFIG_DIR / "method_calibration.yaml"
STYLES = ["US_SMALL_CAP_RETURN_PCT", "US_VALUE_RETURN_PCT", "US_GROWTH_RETURN_PCT"]
EQUITY_METHODS = ["inverse_gordon[30y]", "cape_earnings_yield", "cape_regression", "historical_premium"]
PUBLICATION_SPLIT = "1990-01-31"   # style premia became widely known (Fama-French 1992)
RNG = np.random.default_rng(20261017)
MIN_EFFECTIVE_N = 2.0   # fewer independent 10-year periods than this: too thin to fit weights


def _group_record(table, summary, realized_vol, note=""):
    return {
        "sample": f"{summary['start']} to {summary['end']}",
        "effective_n": summary["effective_n"],
        "methods": {m.replace("[30y]", ""): {
            "weight": round(float(r.weight), 4), "rmse": round(float(r.rmse), 5),
            "bias": round(float(r.bias), 5), "corr_with_outcome": round(float(r.corr_with_outcome), 3)}
            for m, r in table.iterrows()},
        "combined_rmse": round(summary["combined_rmse"], 5),
        "combined_bias": round(summary["combined_bias"], 5),
        "error_p05": round(summary["error_quantiles"][0.05], 5),
        "error_p95": round(summary["error_quantiles"][0.95], 5),
        "reference_vol": round(float(realized_vol), 5),
        "note": note,
    }


def _vol(r, start, end):
    return r.loc[start:end].std() * np.sqrt(12)


def _block_bootstrap_mean(x, n=5000, block=12):
    x = np.asarray(x)
    T, k = len(x), int(np.ceil(len(x) / block))
    means = [x[((RNG.integers(0, T, k)[:, None] + np.arange(block)[None, :]).ravel()[:T]) % T].mean() * 12
             for _ in range(n)]
    return [float(v) for v in np.percentile(means, [2.5, 97.5])]


def _yahoo_monthly(ticker, cache_dir=h.DATA_DIR / "raw" / "credit"):
    """Monthly total returns (adjusted close) for a fund; cached so reruns work offline."""
    import time
    import requests
    cache = cache_dir / f"{ticker.lower()}_monthly_returns.csv"
    try:
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
                         params={"period1": 0, "period2": int(time.time()), "interval": "1d",
                                 "includeAdjustedClose": "true", "events": "div,splits"},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=40)
        r.raise_for_status()
        res = r.json()["chart"]["result"][0]
        px = pd.Series(res["indicators"]["adjclose"][0]["adjclose"],
                       index=pd.to_datetime(res["timestamp"], unit="s")).dropna()
        m = px.groupby(px.index.to_period("M")).last()
        m.index = m.index.to_timestamp("M")
        ret = m.pct_change().dropna().iloc[:-1]              # drop the current partial month
        ret.rename("return").to_csv(cache)
        return ret
    except Exception:
        if cache.exists():
            return pd.read_csv(cache, index_col=0, parse_dates=True)["return"]
        raise


def _credit_groups(x, rf, assumptions):
    """IG and HY groups: method weights from the Baa proxy backtest, forecast-error
    ranges from real fund returns (defaults included)."""
    f, r_fwd, proxy = bt.credit_forecasts(x, rf, assumptions["ig_expected_credit_loss"])
    t, sm, _ = bt.score(f, r_fwd)
    baa = bt.load_baa()
    macro = pd.read_csv(h.PROCESSED / "macro_monthly_extended.csv", parse_dates=["Month"]).set_index("Month")
    hy = macro["HY_YIELD"].dropna() / 100
    hy_gap = float((hy - baa.reindex(hy.index)).dropna().mean())
    groups = {}
    for key, ticker, loss, gap, fee in [
            ("credit_ig", "VWESX", assumptions["ig_expected_credit_loss"], 0.0, 0.0021),
            ("credit_hy", "VWEHX", assumptions["hy_expected_credit_loss"], hy_gap, 0.0021)]:
        fund = _yahoo_monthly(ticker)
        real = bt.forward_return(fund).dropna().loc[:bt.FORECAST_END]   # outcomes finished by the cutoff
        fc = (baa + gap - loss - fee).reindex(real.index)
        df = pd.DataFrame({"fc": fc, "real": real}).dropna()
        e = df["fc"] - df["real"]
        rec = _group_record(t, sm, proxy.loc[sm["start"]:sm["end"]].std() * np.sqrt(12))
        rec.update({
            "combined_rmse": round(float(np.sqrt((e ** 2).mean())), 5),
            "combined_bias": round(float(e.mean()), 5),
            "error_p05": round(float(e.quantile(0.05)), 5),
            "error_p95": round(float(e.quantile(0.95)), 5),
            "reference_vol": round(float(fund.std() * np.sqrt(12)), 5),
            "interval_sample": f"{df.index.min().date()} to {df.index.max().date()}",
            "interval_effective_n": round(len(df) / bt.HORIZON, 1),
            "note": (f"Weights: Moody's Baa backtest ({sm['start']} to {sm['end']}). Ranges: {ticker} "
                     f"actual returns incl. defaults vs starting yield - loss - fee"
                     + (f"; HY yield rebuilt as Baa + {hy_gap:.2%} (2023-26 average gap)" if gap else "")),
        })
        groups[key] = rec
    return groups


def run():
    x, s, full, rf = bt.build_inputs()
    out = {"generated": date.today().isoformat(),
           "horizon_months": bt.HORIZON,
           "outcome_cutoff": bt.OUTCOME_CUTOFF, "forecast_end": bt.FORECAST_END,
           "groups": {}, "parameters": {}}
    large = full["US_LARGE_CAP_RETURN_PCT"].dropna()

    # ---- US equity (US Large Cap)
    fe, re_ = bt.equity_forecasts(x, full, rf)
    t, sm, _ = bt.score(fe, re_, methods=EQUITY_METHODS)
    out["groups"]["us_equity"] = _group_record(
        t, sm, _vol(large, sm["start"], sm["end"]),
        "Normal CAPE = 30-year rolling median (beat all-history and 20-year medians).")
    large_fund = (fe[EQUITY_METHODS] * t["weight"]).sum(axis=1, min_count=len(EQUITY_METHODS))

    # ---- US styles
    for style, (f, r) in bt.style_forecasts(x, full, rf, large_fund, shrink=0.5).items():
        ts, ss, _ = bt.score(f, r)
        key = style.replace("_RETURN_PCT", "").lower()
        out["groups"][key] = _group_record(ts, ss, _vol(full[style].dropna(), ss["start"], ss["end"]))

    # ---- Treasury and cash
    ft, rt = bt.treasury_forecasts(x, s, rf)
    t, sm, _ = bt.score(ft, rt)
    out["groups"]["treasury"] = _group_record(
        t, sm, _vol((s["BOND_GROSS"] - 1).dropna(), sm["start"], sm["end"]),
        "10-year Treasury total return (Shiller) as the long-history proxy.")
    fc, rc = bt.cash_forecasts(x)
    t, sm, _ = bt.score(fc, rc)
    out["groups"]["cash"] = _group_record(t, sm, 0.01, "Error measured on the average cash rate over 10 years.")

    # ---- Credit (IG, HY)
    from cma.ips import load_market_inputs
    a = load_market_inputs()["assumptions"]
    assumptions = {k[:-4] if k.endswith("_pct") else k: (v / 100 if k.endswith("_pct") else v)
                   for k, v in a.items()}
    out["groups"].update(_credit_groups(x, rf, assumptions))

    # ---- Gold
    fg, rg, meta = bt.gold_forecasts()
    t, sm, _ = bt.score(fg, rg, start="1972-01-31")
    gold_r = bt.load_gold_level().pct_change().dropna()
    gold = _group_record(t, sm, _vol(gold_r, sm["start"], sm["end"]),
                         "Only ~3 independent 10-year periods: weights and intervals are very uncertain.")
    if sm["effective_n"] < MIN_EFFECTIVE_N:
        # Too little evidence before the cutoff to fit weights or an error range:
        # equal weights, and US equity's error range scaled by gold's volatility.
        eq = out["groups"]["us_equity"]
        for m in gold["methods"].values():
            m["weight"] = round(1 / len(gold["methods"]), 4)
        gold.update({"error_p05": eq["error_p05"], "error_p95": eq["error_p95"],
                     "reference_vol": eq["reference_vol"],
                     "interval_effective_n": eq["effective_n"], "interval_sample": eq["sample"],
                     "note": (f"Only {sm['effective_n']} independent 10-year period(s) before the outcome cutoff: "
                              "equal method weights; error range borrowed from US equity, scaled by volatility.")})
    out["groups"]["gold"] = gold
    out["parameters"]["gold_real_price_reversion_forecast"] = {
        "value": round(float(fg["real_price_reversion"].dropna().iloc[-1]), 5),
        "as_of": fg["real_price_reversion"].dropna().index[-1].date().isoformat(),
        "real_price_vs_median": round(float(np.exp(meta["log_real_price_now"] - meta["log_real_price_median"])), 2),
        "method": "Regression of next-10-year real gold return on log(gold / CPI), fitted on completed windows",
    }

    # ---- Style shrink and equity band
    ratios, sds = {}, {}
    for style in STYLES:
        gap_m = (np.log1p(full[style]) - np.log1p(large)).loc[:bt.OUTCOME_CUTOFF]
        full_gap = gap_m.dropna().mean() * 12
        post_gap = gap_m.loc[PUBLICATION_SPLIT:].dropna().mean() * 12
        ratios[style] = post_gap / full_gap if full_gap else np.nan
        g10 = (bt.forward_return(full[style].dropna()) - bt.forward_return(large)).dropna()
        sds[style] = g10.loc[PUBLICATION_SPLIT:bt.FORECAST_END].std()
    clipped = {k: float(np.clip(v, 0, 1)) for k, v in ratios.items()}
    out["parameters"]["style_premium_shrink"] = {
        "value": round(float(np.mean(list(clipped.values()))), 3),
        "by_style": {k.replace("_RETURN_PCT", ""): round(v, 3) for k, v in clipped.items()},
        "raw_ratio": {k.replace("_RETURN_PCT", ""): round(float(v), 3) for k, v in ratios.items()},
        "method": "Style gap vs US Large since 1990 / since 1926 (consistent with ~half of "
                  "premia disappearing after publication, McLean & Pontiff 2016)",
    }
    out["parameters"]["us_equity_band"] = {
        "value": round(float(np.mean(list(sds.values()))), 4),
        "by_style": {k.replace("_RETURN_PCT", ""): round(float(v), 4) for k, v in sds.items()},
        "method": "Standard deviation of 10-year style-minus-large returns, windows starting 1990 to the cutoff",
    }

    # ---- Commodities: decomposition with bootstrap intervals
    dbc = h.load_full_history("risk")["COMMODITIES_RETURN_PCT"].dropna()
    imf = pd.read_csv(h.DATA_DIR / "raw" / "commodities" / "commodities_monthly_returns.csv")
    spot = pd.Series(imf.iloc[:, 1].values / 100, index=bt.month_end(imf.iloc[:, 0]))
    macro = pd.read_csv(h.PROCESSED / "macro_monthly_extended.csv", parse_dates=["Month"]).set_index("Month")
    d = pd.DataFrame({"dbc": dbc, "rf": full[h.CASH], "spot": spot,
                      "infl": macro["CPI"].pct_change(fill_method=None)}).dropna()
    excess = np.log1p(d.dbc) - np.log1p(d.rf)
    roll = excess - np.log1p(d.spot)
    real_spot = np.log1p(d.spot) - np.log1p(d.infl)
    out["parameters"]["commodities"] = {
        "sample": f"{d.index.min().date()} to {d.index.max().date()}",
        "cutoff_note": "NOT cut at the outcome cutoff: the investable fund (DBC) only exists from 2006",
        "excess_return": round(float(excess.mean() * 12), 5), "excess_return_ci95": _block_bootstrap_mean(excess),
        "real_spot_change": round(float(real_spot.mean() * 12), 5), "real_spot_change_ci95": _block_bootstrap_mean(real_spot),
        "roll_yield": round(float(roll.mean() * 12), 5), "roll_yield_ci95": _block_bootstrap_mean(roll),
        "method": "DBC return minus T-bills = (spot change, IMF index) + roll yield; "
                  "expected excess = expected inflation + real spot change + roll yield",
    }

    # ---- Term premium (historical ex-post estimate)
    out["parameters"]["term_premium_historical"] = {
        "value": round(float(x["tp_hat"].dropna().iloc[-1]), 5),
        "method": "Mean of 10Y yield minus realized average cash over the next 10 years, 1926 onward",
    }

    header = ("# AUTO-GENERATED by cma/calibration.py (calibrate_methods.ipynb). Do not edit by hand.\n"
              "# Backtest-based method weights, forecast-error intervals and data-estimated parameters.\n")
    CALIBRATION_FILE.write_text(header + yaml.safe_dump(out, sort_keys=False, width=110))
    return out


def load():
    return yaml.safe_load(CALIBRATION_FILE.read_text()) if CALIBRATION_FILE.exists() else None
