# Monitoring layer: what happens AFTER the committee's decision. Pure Python.
#
# The IPS and the CRO set rules for running the portfolio between reviews:
#
#   drift        rebalance off-cycle if any asset drifts more than 5 points from its
#                target (IPS: process.rebalance_drift_trigger)
#   review       flag the portfolio for a risk review when it is 15% below its peak
#                (CRO conditions on the live run: -15% to -20% triggers)
#   de-risk      at 20% below its peak, move to the Min Variance portfolio (the least
#                risky IPS-compliant portfolio the committee already reviewed) ...
#   re-risk      ... and return to the chosen portfolio once the loss has recovered to
#                10% below the peak
#
# All thresholds were set from the IPS and the CRO's written conditions BEFORE any test
# (see analysis/monitoring_rules_test.ipynb), and are not tuned on results.
#
# `simulate` replays a portfolio month by month with these rules: weights drift with
# returns, scheduled rebalances come from a list of target weights (for example the
# walk-forward log), and trading costs apply to every trade. With every rule off it
# reproduces portfolio.walk_forward exactly.
#
# `check` is the monthly monitoring report for a live portfolio: each rule, its
# threshold, today's reading and whether it is breached.

import numpy as np
import pandas as pd

from cma import historical as h
from cma import portfolio as P

RULES = {
    "drift": 0.05,          # IPS: off-cycle rebalance if any asset drifts more than 5 points
    "dd_review": -0.15,     # CRO: flag for a risk review
    "dd_derisk": -0.20,     # CRO: de-risk to the Min Variance portfolio
    "dd_recover": -0.10,    # return to the chosen portfolio once the loss is back to -10%
}
NO_RULES = {"drift": None, "dd_review": None, "dd_derisk": None, "dd_recover": None}


def rules_from_ips(ips):
    # The monitoring thresholds as written in the IPS process section (RULES if absent).
    p = ips.get("process") or {}
    return {"drift": p.get("rebalance_drift_trigger", RULES["drift"]),
            "dd_review": p.get("drawdown_review", RULES["dd_review"]),
            "dd_derisk": p.get("drawdown_derisk", RULES["dd_derisk"]),
            "dd_recover": p.get("drawdown_recover", RULES["dd_recover"])}


def simulate(returns, targets, safe=None, rules=RULES, cost_bps=10):
    # Month-by-month replay of one portfolio with monitoring rules.
    #
    # returns  monthly asset returns (decimals), columns = assets
    # targets  {date: weights Series}: the scheduled target set at the END of that month
    # safe     {date: weights Series}: the de-risk portfolio known at that date (needed
    #          only when dd_derisk is set); the latest one on or before a date is used
    # Returns (monthly net returns Series, events DataFrame, annual turnover).
    rules = {**NO_RULES, **(rules or {})}
    assets = list(returns.columns)
    dates = sorted(targets)
    first = dates[0]
    safe_dates = sorted(safe) if safe else []
    vec = lambda w: pd.Series(w).reindex(assets).fillna(0.0).values  # noqa: E731

    tgt = vec(targets[first])
    safe_now = vec(safe[max(d for d in safe_dates if d <= first)]) if safe_dates and min(safe_dates) <= first else None
    w, cost, turnover = tgt.copy(), 0.0, 0.0
    value = peak = 1.0
    derisked, reviewed = False, False
    out, events = [], []
    months = returns.loc[returns.index > first]
    for t, row in months.iterrows():
        r = row.values
        gross = float(w @ r)
        net = gross - cost
        cost = 0.0
        value *= 1 + net
        peak = max(peak, value)
        dd = value / peak - 1
        out.append((t, net))
        w = w * (1 + r) / (1 + gross)

        scheduled = t in targets
        if scheduled:
            tgt = vec(targets[t])
        if safe_dates and t >= safe_dates[0]:
            safe_now = vec(safe[max(d for d in safe_dates if d <= t)])

        # drawdown rules
        changed = False
        if rules["dd_review"] is not None:
            if dd <= rules["dd_review"] and not reviewed:
                reviewed = True
                events.append({"date": t, "event": "risk review flagged", "drawdown": dd})
            elif dd > rules["dd_review"] / 2:
                reviewed = False
        if rules["dd_derisk"] is not None and safe_now is not None:
            if not derisked and dd <= rules["dd_derisk"]:
                derisked, changed = True, True
                events.append({"date": t, "event": "de-risked to Min Variance", "drawdown": dd})
            elif derisked and dd >= rules["dd_recover"]:
                derisked, changed = False, True
                events.append({"date": t, "event": "returned to chosen portfolio", "drawdown": dd})
        desired = safe_now if derisked else tgt

        drifted = rules["drift"] is not None and float(np.abs(w - desired).max()) > rules["drift"]
        if drifted and not (scheduled or changed):
            events.append({"date": t, "event": "drift rebalance", "drawdown": dd})
        if scheduled or changed or drifted:
            trade = float(np.abs(desired - w).sum())
            turnover += trade
            cost = trade * cost_bps / 1e4
            w = desired.copy()

    perf = pd.Series(dict(out)).sort_index()
    years = len(perf) / 12
    return perf, pd.DataFrame(events, columns=["date", "event", "drawdown"]), turnover / years


def targets_from_log(wlog, method, assets):
    # Scheduled targets of one method from a portfolio.walk_forward weights log.
    d = wlog[wlog["method"] == method].set_index("date")[assets]
    return {pd.Timestamp(k): v for k, v in d.iterrows()}


def check(weights, ips, cov, history, peak_window=None, rules=None, target=None):
    # Monthly monitoring report for a live portfolio.
    #
    # weights  current weights (Series by asset); target = the committee's target weights
    #          (defaults to weights, i.e. right after a rebalance)
    # cov      the forward covariance (annual)
    # history  monthly returns; the portfolio's recent path is replayed with today's
    #          weights to read its drawdown and realised volatility
    # Returns a DataFrame: rule, threshold, reading, status.
    rules = rules or rules_from_ips(ips)
    assets = list(weights.index)
    w = weights.reindex(assets).fillna(0.0).values
    tg = (target if target is not None else weights).reindex(assets).fillna(0.0).values
    S = cov.loc[assets, assets].values
    b = P.benchmark_weights(ips, assets)
    path = P.historical_path(weights, history[assets])
    if peak_window:
        path = path.iloc[-peak_window:]
    growth = (1 + path).cumprod()
    dd_now = float(growth.iloc[-1] / growth.cummax().iloc[-1] - 1)
    lo, hi = ips["objective"]["volatility_band"]
    exp_vol = float(np.sqrt(w @ S @ w))
    real_vol = float(path.iloc[-12:].std() * np.sqrt(12))
    te = float(np.sqrt(max((w - b) @ S @ (w - b), 0)))
    rows = [
        ("Hard rules (caps, groups, tracking error)", "all pass",
         "; ".join(P.hard_violations(w, ips, assets, S)) or "all pass"),
        ("Largest drift from target", f"<= {rules['drift']:.0%}", f"{np.abs(w - tg).max():.1%}"),
        ("Drawdown from peak (review)", f"> {rules['dd_review']:.0%}", f"{dd_now:.1%}"),
        ("Drawdown from peak (de-risk)", f"> {rules['dd_derisk']:.0%}", f"{dd_now:.1%}"),
        ("Expected volatility", f"{lo:.0%} to {hi:.0%}", f"{exp_vol:.1%}"),
        ("Realised volatility, last 12 months", f"{lo:.0%} to {hi:.0%}", f"{real_vol:.1%}"),
        ("Tracking error vs benchmark", f"<= {ips['constraints']['max_tracking_error']:.0%} (warn at 5%)", f"{te:.1%}"),
    ]
    status = [
        "ok" if rows[0][2] == "all pass" else "BREACH",
        "ok" if np.abs(w - tg).max() <= rules["drift"] else "rebalance",
        "ok" if dd_now > rules["dd_review"] else "review",
        "ok" if dd_now > rules["dd_derisk"] else "de-risk",
        "ok" if lo <= exp_vol <= hi else "outside band",
        "ok" if lo <= real_vol <= hi else "outside band",
        "ok" if te <= 0.05 else ("warning" if te <= ips["constraints"]["max_tracking_error"] else "BREACH"),
    ]
    return pd.DataFrame([(r[0], r[1], r[2], s) for r, s in zip(rows, status)],
                        columns=["check", "limit", "reading", "status"])
