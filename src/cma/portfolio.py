"""
Portfolio construction under the IPS (Phase 2).

Five methods, each solved with the IPS hard constraints built in
(long-only, fully invested, per-asset caps, equity/bond group bands, and
tracking error <= 6% vs the 60/40 benchmark):

  equal_weight   as close to 1/N as the IPS allows             (DeMiguel et al. 2009)
  risk_parity    each asset contributes as equally to risk as   (Maillard, Roncalli &
                 the IPS allows                                  Teiletche 2010)
  min_variance   lowest volatility
  max_sharpe     highest (expected return - cash) / volatility   (Markowitz 1952)
  min_cvar       smallest average loss in the worst 5% of months, (Rockafellar &
                 while expecting at least the 60/40's return      Uryasev 2000)

Only max_sharpe and min_cvar use expected returns; the other three use risk only.

min_cvar needs return scenarios: the 2007-2026 monthly history (its fat tails,
crashes and correlations) shifted so each asset's mean equals its CMA expected
return. That keeps 2008 and 2022 in the scenarios without assuming the past
average returns repeat.

Everything is plain Python (scipy). The LLM agents come later (review, vote,
CIO); they will choose between these portfolios, not compute them.
"""

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from cma import historical as h
from cma import ips as ipsmod

METHODS = ["equal_weight", "risk_parity", "min_variance", "max_sharpe", "min_cvar"]
LABELS = {"equal_weight": "Equal weight", "risk_parity": "Risk parity", "min_variance": "Min variance",
          "max_sharpe": "Max Sharpe", "min_cvar": "Min CVaR", "benchmark": "60/40 benchmark"}
CVAR_LEVEL = 0.95
TOL = 1e-4            # constraint tolerance when checking a solution


# ------------------------------------------------------------------ constraints

def benchmark_weights(ips, assets):
    return pd.Series(ips["benchmark"]).reindex(assets).fillna(0.0).values


def bounds(ips, assets):
    return [(0.0, ipsmod.asset_max(ips, a)) for a in assets]


def constraints(ips, assets, cov, with_te=True, risk_floor=False):
    """SLSQP constraint list: fully invested, group bands, tracking error, and (only for
    the return-seeking methods, risk_floor=True) the IPS risk floor."""
    n = len(assets)
    cons = [{"type": "eq", "fun": lambda w: w[:n].sum() - 1.0,
             "jac": lambda w: np.r_[np.ones(n), np.zeros(len(w) - n)]}]
    for g, (lo, hi) in ips["constraints"]["groups"].items():
        mask = np.array([a in ips["groups"][g] for a in assets], dtype=float)
        cons += [{"type": "ineq", "fun": lambda w, m=mask, lo=lo: m @ w[:n] - lo,
                  "jac": lambda w, m=mask: np.r_[m, np.zeros(len(w) - n)]},
                 {"type": "ineq", "fun": lambda w, m=mask, hi=hi: hi - m @ w[:n],
                  "jac": lambda w, m=mask: np.r_[-m, np.zeros(len(w) - n)]}]
    if with_te:
        b, S, te = benchmark_weights(ips, assets), np.asarray(cov), ips["constraints"]["max_tracking_error"]
        cons.append({"type": "ineq", "fun": lambda w: te ** 2 - (w[:n] - b) @ S @ (w[:n] - b),
                     "jac": lambda w: np.r_[-2 * S @ (w[:n] - b), np.zeros(len(w) - n)]})
    # Risk floor (ips["optimiser"]["min_vol_vs_benchmark"] = k): expected volatility at
    # least k x the IPS benchmark's, so Max Sharpe and Min CVaR cannot settle on a low-risk
    # mix under the IPS volatility band. k = 1.0 is always feasible (the benchmark itself).
    # Not applied to equal weight, risk parity or min variance, which do not seek return.
    k = (ips.get("optimiser") or {}).get("min_vol_vs_benchmark") if risk_floor else None
    if k and cov is not None:
        b2, S2 = benchmark_weights(ips, assets), np.asarray(cov)
        floor = k ** 2 * float(b2 @ S2 @ b2)
        cons.append({"type": "ineq", "fun": lambda w: w[:n] @ S2 @ w[:n] - floor,
                     "jac": lambda w: np.r_[2 * S2 @ w[:n], np.zeros(len(w) - n)]})
    return cons


def _solve(objective, ips, assets, cov, jac=None, x0=None, risk_floor=False):
    n = len(assets)
    starts = [x0] if x0 is not None else []
    starts += [benchmark_weights(ips, assets), np.full(n, 1.0 / n)]
    best = None
    for start in starts:
        r = minimize(objective, start, jac=jac, method="SLSQP", bounds=bounds(ips, assets),
                     constraints=constraints(ips, assets, cov, risk_floor=risk_floor), options={"maxiter": 1000, "ftol": 1e-12})
        w = np.clip(r.x, 0, None)
        w = w / w.sum()
        if not hard_violations(w, ips, assets, cov) and (best is None or objective(w) < objective(best)):
            best = w
    if best is None:
        raise RuntimeError("no IPS-feasible solution found")
    return best


# ------------------------------------------------------------------ the five methods

def equal_weight(ips, assets, cov, **_):
    n = len(assets)
    target = np.full(n, 1.0 / n)
    return _solve(lambda w: ((w - target) ** 2).sum(), ips, assets, cov,
                  jac=lambda w: 2 * (w - target))


def risk_contributions(w, cov):
    S = np.asarray(cov)
    var = w @ S @ w
    return w * (S @ w) / var


def risk_parity(ips, assets, cov, **_):
    n = len(assets)
    S = np.asarray(cov)
    def obj(w):
        return ((risk_contributions(w, S) - 1.0 / n) ** 2).sum() * 100
    # start from inverse-volatility weights (the no-correlation risk-parity answer)
    iv = 1 / np.sqrt(np.diag(S))
    return _solve(obj, ips, assets, cov, x0=iv / iv.sum())


def min_variance(ips, assets, cov, **_):
    S = np.asarray(cov)
    return _solve(lambda w: w @ S @ w * 100, ips, assets, cov, jac=lambda w: 2 * S @ w * 100)


def max_sharpe(ips, assets, cov, mu, rf, **_):
    S, ex = np.asarray(cov), np.asarray(mu) - rf
    def obj(w):
        return -(ex @ w) / np.sqrt(w @ S @ w)
    return _solve(obj, ips, assets, cov, risk_floor=True)


def scenarios_with_means(history, mu):
    """Monthly scenarios: the historical months, re-centred on the CMA means
    (annual arithmetic mu / 12). Keeps crashes and correlations, not past averages."""
    x = history[list(mu.index)].values
    return x - x.mean(axis=0) + np.asarray(mu) / 12


def cvar(port_returns, level=CVAR_LEVEL):
    """Average loss in the worst (1 - level) share of months (positive number)."""
    losses = np.sort(-np.asarray(port_returns))[::-1]
    k = max(1, int(np.ceil((1 - level) * len(losses))))
    return losses[:k].mean()


def min_cvar(ips, assets, cov, mu, scenarios, return_floor, level=CVAR_LEVEL, **_):
    """Rockafellar-Uryasev: minimise a + 1/((1-level)T) * sum(u), u >= loss - a, u >= 0,
    with expected return >= return_floor, plus all IPS constraints."""
    R = np.asarray(scenarios)
    T, n = R.shape
    k = 1.0 / ((1 - level) * T)
    mu = np.asarray(mu)
    def obj(x):
        return x[n] + k * x[n + 1:].sum()
    def obj_jac(x):
        return np.r_[np.zeros(n), 1.0, np.full(T, k)]
    cons = constraints(ips, assets, cov, risk_floor=True)
    cons += [
        # u_t + a + R_t w >= 0   (u_t >= loss_t - a, loss = -R w)
        {"type": "ineq", "fun": lambda x: x[n + 1:] + x[n] + R @ x[:n],
         "jac": lambda x: np.hstack([R, np.ones((T, 1)), np.eye(T)])},
        {"type": "ineq", "fun": lambda x: mu @ x[:n] - return_floor,
         "jac": lambda x: np.r_[mu, np.zeros(T + 1)]},
    ]
    bnds = bounds(ips, assets) + [(None, None)] + [(0.0, None)] * T
    best = None
    for w0 in [benchmark_weights(ips, assets), np.full(n, 1.0 / n)]:
        losses = -R @ w0
        a0 = np.quantile(losses, level)
        x0 = np.r_[w0, a0, np.maximum(losses - a0, 0)]
        r = minimize(obj, x0, jac=obj_jac, method="SLSQP", bounds=bnds, constraints=cons,
                     options={"maxiter": 1000, "ftol": 1e-12})
        w = np.clip(r.x[:n], 0, None)
        w = w / w.sum()
        if not hard_violations(w, ips, assets, cov) and mu @ w >= return_floor - TOL:
            if best is None or cvar(R @ w, level) < cvar(R @ best, level):
                best = w
    if best is None:
        raise RuntimeError("min_cvar: no IPS-feasible solution meets the return floor")
    return best


SOLVERS = {"equal_weight": equal_weight, "risk_parity": risk_parity, "min_variance": min_variance,
           "max_sharpe": max_sharpe, "min_cvar": min_cvar}


# ------------------------------------------------------------------ library for the researcher agent
# Well-known methods that are NOT among the five above. The researcher agent
# (cma/researcher.py) may propose ONE of them as an extra candidate; it never writes
# a new method itself, so every candidate is tested code. Not part of METHODS: the
# main pipeline does not use them unless the researcher run is switched on.
# Methods that have no natural way to respect the IPS (HRP, inverse volatility) are
# solved "as close as the IPS allows", exactly like equal_weight.

def _project(target, ips, assets, cov):
    """IPS-feasible weights closest (least squares) to a target weight vector."""
    target = np.asarray(target, dtype=float) / np.sum(target)
    return _solve(lambda w: ((w - target) ** 2).sum(), ips, assets, cov,
                  jac=lambda w: 2 * (w - target), x0=target)


def max_diversification(ips, assets, cov, **_):
    """Highest diversification ratio: weighted average volatility / portfolio volatility
    (Choueifaty & Coignard 2008). Risk only."""
    S = np.asarray(cov)
    vol = np.sqrt(np.diag(S))
    return _solve(lambda w: -(w @ vol) / np.sqrt(w @ S @ w), ips, assets, cov)


def _risky(assets):
    """Mask of the assets other than cash. The 1/volatility-based methods leave cash out of
    their target: its volatility is near zero, so 1/vol would hand it almost everything."""
    return np.array([a != "CASH_RETURN_PCT" for a in assets])


def inverse_volatility(ips, assets, cov, **_):
    """Weights proportional to 1 / volatility (Kirby & Ostdiek 2012) over the non-cash
    assets, as close as the IPS allows."""
    S, keep = np.asarray(cov), _risky(assets)
    target = np.zeros(len(assets))
    target[keep] = 1 / np.sqrt(np.diag(S)[keep])
    return _project(target, ips, assets, cov)


def _hrp_weights(cov):
    """Hierarchical risk parity (Lopez de Prado 2016): cluster assets on correlation
    distance, order them by the tree, then split risk by recursive bisection."""
    from scipy.cluster.hierarchy import leaves_list, linkage
    from scipy.spatial.distance import squareform
    S = np.asarray(cov)
    sd = np.sqrt(np.diag(S))
    corr = np.clip(S / np.outer(sd, sd), -1, 1)
    dist = np.sqrt(np.clip((1 - corr) / 2, 0, None))
    np.fill_diagonal(dist, 0)
    order = list(leaves_list(linkage(squareform(dist, checks=False), method="single")))
    w = np.ones(len(S))

    def cluster_var(idx):
        sub = S[np.ix_(idx, idx)]
        iv = 1 / np.diag(sub)
        iv /= iv.sum()
        return iv @ sub @ iv

    stack = [order]
    while stack:
        idx = stack.pop()
        if len(idx) < 2:
            continue
        left, right = idx[:len(idx) // 2], idx[len(idx) // 2:]
        vl, vr = cluster_var(left), cluster_var(right)
        a = 1 - vl / (vl + vr)
        w[left] *= a
        w[right] *= 1 - a
        stack += [left, right]
    return w / w.sum()


def hierarchical_risk_parity(ips, assets, cov, **_):
    """Hierarchical risk parity over the non-cash assets, as close as the IPS allows. Risk only."""
    S, keep = np.asarray(cov), _risky(assets)
    target = np.zeros(len(assets))
    target[keep] = _hrp_weights(S[np.ix_(keep, keep)])
    return _project(target, ips, assets, cov)


def max_entropy(ips, assets, cov, mu, rf, **_):
    """Most evenly spread weights (highest Shannon entropy, Bera & Park 2008) whose
    expected Sharpe ratio is at least the 60/40's: the method the paper's researcher
    agent proposed. Uses expected returns."""
    S, ex = np.asarray(cov), np.asarray(mu) - rf
    b = benchmark_weights(ips, assets)
    floor = (ex @ b) / np.sqrt(b @ S @ b)
    n = len(assets)
    obj = lambda w: float(np.sum(np.clip(w, 1e-12, None) * np.log(np.clip(w, 1e-12, None))))  # noqa: E731
    cons = constraints(ips, assets, cov) + [
        {"type": "ineq", "fun": lambda w: ex @ w[:n] - floor * np.sqrt(w[:n] @ S @ w[:n])}]
    best = None
    for w0 in [b, np.full(n, 1.0 / n)]:
        r = minimize(obj, w0, method="SLSQP", bounds=bounds(ips, assets), constraints=cons,
                     options={"maxiter": 1000, "ftol": 1e-12})
        w = np.clip(r.x, 0, None)
        w = w / w.sum()
        ok = not hard_violations(w, ips, assets, cov) and ex @ w >= floor * np.sqrt(w @ S @ w) - TOL
        if ok and (best is None or obj(w) < obj(best)):
            best = w
    if best is None:
        raise RuntimeError("max_entropy: no IPS-feasible solution meets the Sharpe floor")
    return best


LIBRARY = {
    "max_diversification": {
        "solver": max_diversification, "label": "Max diversification", "uses_returns": False,
        "reference": "Choueifaty & Coignard (2008)",
        "idea": "maximise the diversification ratio (average asset volatility / portfolio volatility): "
                "hold the assets whose moves cancel out most",
        "philosophy": "the only free lunch is diversification; hold the mix whose parts cancel each "
                      "other's moves the most"},
    "hierarchical_risk_parity": {
        "solver": hierarchical_risk_parity, "label": "Hierarchical risk parity", "uses_returns": False,
        "reference": "Lopez de Prado (2016)",
        "idea": "group similar assets into clusters, then split risk between clusters before splitting "
                "it inside them; avoids inverting the covariance matrix",
        "philosophy": "correlations are noisy; spread risk across clusters of similar assets first, "
                      "then within them"},
    "inverse_volatility": {
        "solver": inverse_volatility, "label": "Inverse volatility", "uses_returns": False,
        "reference": "Kirby & Ostdiek (2012)",
        "idea": "weight each asset by 1 / its volatility, ignoring correlations",
        "philosophy": "calmer assets deserve more capital; correlations are too unstable to rely on"},
    "max_entropy": {
        "solver": max_entropy, "label": "Max entropy", "uses_returns": True,
        "reference": "Bera & Park (2008)",
        "idea": "spread the weights as evenly as possible (highest Shannon entropy) while keeping an "
                "expected Sharpe ratio at least the 60/40's",
        "philosophy": "spread the bets as widely as possible, but only among mixes that still earn "
                      "the 60/40's return per unit of risk"},
}
SOLVERS.update({k: v["solver"] for k, v in LIBRARY.items()})
LABELS.update({k: v["label"] for k, v in LIBRARY.items()})


def build_all(ips, mu, cov, rf, history, methods=METHODS):
    """All methods for one set of inputs. mu: annual ARITHMETIC expected returns
    (Series indexed by asset); cov: annual covariance; rf: expected cash return;
    history: monthly returns used for the CVaR scenarios.
    Returns (weights DataFrame [asset x method], notes)."""
    assets = list(mu.index)
    cov = cov.loc[assets, assets]
    b = benchmark_weights(ips, assets)
    mu = optimiser_returns(mu, cov.values, rf, ips, assets)
    scen = scenarios_with_means(history, mu)
    floor = float(np.asarray(mu) @ b)           # at least the 60/40's expected return
    out, notes = {}, []
    for m in methods:
        try:
            out[m] = SOLVERS[m](ips, assets, cov.values, mu=mu.values, rf=rf, scenarios=scen,
                                return_floor=floor)
        except RuntimeError as e:
            notes.append(f"{m}: {e}")
    out["benchmark"] = b
    return pd.DataFrame(out, index=assets), notes


# ------------------------------------------------------------------ checks and stats

def hard_violations(w, ips, assets, cov):
    """List of broken HARD constraints (empty list = compliant)."""
    out = []
    if (w < -TOL).any():
        out.append("short position")
    if abs(w.sum() - 1) > TOL:
        out.append(f"weights sum to {w.sum():.4f}")
    for a, x in zip(assets, w):
        if x > ipsmod.asset_max(ips, a) + TOL:
            out.append(f"{a} {x:.1%} above cap {ipsmod.asset_max(ips, a):.0%}")
    for g, (lo, hi) in ips["constraints"]["groups"].items():
        s = sum(x for a, x in zip(assets, w) if a in ips["groups"][g])
        if s < lo - TOL or s > hi + TOL:
            out.append(f"{g} {s:.1%} outside {lo:.0%}-{hi:.0%}")
    b = benchmark_weights(ips, assets)
    te = float(np.sqrt(max((w - b) @ np.asarray(cov) @ (w - b), 0)))
    if te > ips["constraints"]["max_tracking_error"] + TOL:
        out.append(f"tracking error {te:.2%} above {ips['constraints']['max_tracking_error']:.0%}")
    return out


def historical_path(weights, returns):
    """Monthly returns of fixed weights, rebalanced monthly, on the history."""
    return returns[list(weights.index)] @ weights


def portfolio_stats(w, mu, cov, rf, inflation, ips, history):
    """Forward-looking stats from the CMA, plus a historical replay of the same
    weights on 2007-2026 (monthly rebalanced).

    The hist_* numbers are IN-SAMPLE for any method built from 2007-2026 data
    (risk model, CVaR scenarios): they replay a portfolio on the months it was
    fitted to, so they flatter it (most of all min_cvar, which minimises losses
    in exactly those months). Use out_of_sample_stress() to judge crash
    behaviour; only fixed-weight portfolios like the 60/40 are clean here."""
    assets = list(mu.index)
    S = cov.loc[assets, assets].values
    w = np.asarray(w)
    arith = float(np.asarray(mu) @ w)
    vol = float(np.sqrt(w @ S @ w))
    geo = arith - 0.5 * vol ** 2
    b = benchmark_weights(ips, assets)
    rc = risk_contributions(w, S)
    path = historical_path(pd.Series(w, index=assets), history)
    scen = scenarios_with_means(history, mu) @ w
    return {
        "expected_return": geo, "expected_real_return": (1 + geo) / (1 + inflation) - 1,
        "volatility": vol, "sharpe": (arith - rf) / vol,
        "tracking_error": float(np.sqrt(max((w - b) @ S @ (w - b), 0))),
        "cvar_95_monthly": cvar(scen),
        "effective_bets": float(1 / (rc ** 2).sum()),
        "hist_max_drawdown": h.max_drawdown(path)["max_drawdown"],
        "hist_worst_12m": float((1 + path).rolling(12).apply(np.prod, raw=True).min() - 1),
        "hist_2008": float((1 + path.loc["2008"]).prod() - 1),
        "hist_2022": float((1 + path.loc["2022"]).prod() - 1),
    }


def ips_report(w, stats, ips, assets, cov, drawdown=None):
    """Hard constraints (must pass) and soft targets (flagged if missed).
    drawdown: the worst out-of-sample drawdown (from out_of_sample_stress);
    without it the in-sample replay is used and labelled as such."""
    lo_r, hi_r = ips["objective"]["real_return_target"]
    lo_v, hi_v = ips["objective"]["volatility_band"]
    if drawdown is None:
        dd_key, dd = "max_drawdown (in-sample replay)", stats["hist_max_drawdown"]
    else:
        dd_key, dd = "max_drawdown (out-of-sample stress)", drawdown
    soft = {
        "real_return_target": stats["expected_real_return"] >= lo_r,
        "volatility_band": lo_v <= stats["volatility"] <= hi_v,
        dd_key: dd >= ips["objective"]["max_drawdown"],
    }
    return {"hard_violations": hard_violations(np.asarray(w), ips, assets, cov),
            "soft_targets_met": soft, "soft_misses": [k for k, ok in soft.items() if not ok]}


# ------------------------------------------------------------------ out-of-sample stress test

STRESS_SPLITS = {
    # build the portfolio WITHOUT the crisis, then see how it does in the crisis
    "unseen_2008": {"build": ("2009-07", "2026-08"), "test": ("2007-05", "2009-06"),
                    "label": "2008 crisis, built on Jul 2009 – Aug 2026 only"},
    # build on the first half, test on the second (includes 2020 and 2022)
    "unseen_2016_26": {"build": ("2007-05", "2016-08"), "test": ("2016-09", "2026-08"),
                       "label": "Sep 2016 – Aug 2026, built on May 2007 – Aug 2016 only"},
}


PIT_FILE = h.PROCESSED / "portfolio" / "pit_expected_returns.csv"


def split_inputs(mu, rf, build, cov, history, pit=None):
    """Expected returns and cash rate for one stress split, with no look-ahead.
    If the build window ends at the latest month, today's CMA is what was known
    then, so (mu, rf) are used as they are. If it ends earlier (a forward split,
    e.g. build to 2016, test 2016-26), today's CMA would leak the test period
    (today's prices reflect it), so use the point-in-time forecast made at the
    end of the build window (cma/pit_forecasts.py, saved by build_portfolios),
    converted to arithmetic with the build-window volatility, and the cash rate
    of the build window's last 12 months. Assets without a forecast that month
    get the backtest prior, as in walk_forward. Returns (mu, rf, notes)."""
    end = build.index[-1]
    if end >= history.index[-1]:
        return mu, rf, []
    if pit is None:
        if not PIT_FILE.exists():
            return mu, rf, [f"no point-in-time forecasts saved; today's CMA used for the build window to {end:%b %Y}"]
        pit = pd.read_csv(PIT_FILE, index_col=0, parse_dates=True)
    assets = list(mu.index)
    vol = pd.Series(np.sqrt(np.diag(cov.loc[assets, assets].values)), index=assets)
    rf_pit = float(build["CASH_RETURN_PCT"].iloc[-12:].mean() * 12)
    mu_pit = pd.Series(rf_pit + SHARPE_PRIOR * vol, index=assets)
    mu_pit["CASH_RETURN_PCT"] = rf_pit
    known = pit.reindex(columns=assets).loc[:end]
    if known.empty:
        return mu_pit, rf_pit, [f"no point-in-time forecast by {end:%b %Y}; prior used"]
    f = known.iloc[-1]
    have = f.notna()
    mu_pit[have] = (f + 0.5 * vol ** 2)[have]
    notes = [f"forecasts as of {known.index[-1]:%b %Y} (point-in-time)"]
    if (~have).any():
        notes.append(f"no forecast for {', '.join(f.index[~have])}; prior used")
    return mu_pit, rf_pit, notes


def out_of_sample_stress(ips, mu, rf, history, methods=METHODS, splits=STRESS_SPLITS, halflife=36, pit=None):
    """Crash behaviour on months the portfolio was NOT built from.
    For each split: risk model (EWMA) and CVaR scenarios from the build window
    only, and the expected returns known at the end of the build window (today's
    CMA for unseen_2008, the point-in-time forecast for the forward split; see
    split_inputs). The weights are then held (monthly rebalanced) through the
    test window. Only Max Sharpe and Min CVaR use expected returns; the other
    methods are unaffected by that choice.
    Returns (results DataFrame [split x method], weights {split: DataFrame})."""
    rows, weights = [], {}
    for key, sp in splits.items():
        build = history.loc[sp["build"][0]:sp["build"][1]]
        test = history.loc[sp["test"][0]:sp["test"][1]]
        cov = h.ewma_covariance(build[list(mu.index)], halflife)
        mu_s, rf_s, input_notes = split_inputs(mu, rf, build, cov, history, pit)
        W, notes = build_all(ips, mu_s, cov, rf_s, build, methods)
        notes = input_notes + notes
        weights[key] = W
        for m in W.columns:
            path = historical_path(W[m], test)
            rows.append({"split": key, "method": m, "test_months": len(path),
                         "test_return": float((1 + path).prod() - 1),
                         "test_max_drawdown": h.max_drawdown(path)["max_drawdown"],
                         "test_worst_month": float(path.min()),
                         "notes": "; ".join(notes)})
    return pd.DataFrame(rows), weights


def worst_oos_drawdown(stress):
    """Worst out-of-sample drawdown per method across all splits."""
    return stress.groupby("method")["test_max_drawdown"].min()


# ------------------------------------------------------------------ walk-forward backtest

SHARPE_PRIOR = 0.30      # backtest only: every asset assumed to earn cash + 0.30 x its volatility


def black_litterman(mu, cov, rf, ips, assets, sharpe=SHARPE_PRIOR, confidence=0.5):
    """Blend our forecasts with the returns implied by the IPS benchmark (Black and
    Litterman 1992; He and Litterman 1999).

    Implied returns: the expected returns under which the benchmark is the best
    portfolio, pi = cash + (sharpe / benchmark vol) x cov x benchmark weights.
    Views: our forecast for every asset, each with variance = the asset's own variance
    x (1 - confidence) / confidence. confidence 0.5 gives a view the same weight as the
    implied return (the standard default); 1.0 returns our forecasts unchanged; 0.0
    returns the implied returns. Cash keeps its own forecast."""
    S, q, b = np.asarray(cov, float), np.asarray(mu, float), benchmark_weights(ips, assets)
    pi = rf + sharpe / np.sqrt(b @ S @ b) * (S @ b)
    if confidence >= 1:
        post = q.copy()
    elif confidence <= 0:
        post = pi.copy()
    else:
        omega = np.diag(np.diag(S)) * (1 - confidence) / confidence
        post = pi + S @ np.linalg.solve(S + omega, q - pi)
    if "CASH_RETURN_PCT" in assets:
        i = list(assets).index("CASH_RETURN_PCT")
        post[i] = q[i]
    return post


def optimiser_returns(mu, cov, rf, ips, assets):
    """Expected returns handed to Max Sharpe and Min CVaR: our forecasts, or their
    Black-Litterman blend when ips["optimiser"]["black_litterman"] is true. The CMA
    table and all reported statistics keep using our own forecasts."""
    opt = ips.get("optimiser") or {}
    if not opt.get("black_litterman"):
        return mu
    return pd.Series(black_litterman(np.asarray(mu), cov, rf, ips, assets,
                                     confidence=opt.get("view_confidence", 0.5)), index=list(assets))


def walk_forward(returns, ips, cpi=None, methods=METHODS, min_months=36, halflife=36,
                 rebalance="QE", cost_bps=10, sharpe_prior=SHARPE_PRIOR, forecasts=None):
    """Point-in-time backtest of the five methods vs the 60/40, 2007-2026.

    At each quarter-end, using ONLY data up to that month:
      covariance  EWMA (36-month half-life) on the history so far
      returns     forecasts=None: a no-view prior, cash + sharpe_prior x volatility for
                  every asset (tests portfolio CONSTRUCTION only).
                  forecasts=DataFrame [month x asset] of 10-year geometric expected
                  returns made point-in-time (cma/pit_forecasts.py): the system's own
                  forecasts that month, converted to arithmetic (+ variance / 2). Tests
                  whether our forecasts lead to better portfolios.
      scenarios   history so far, re-centred on the prior (for min_cvar)
    Weights drift with returns between rebalances; trading costs cost_bps per
    unit of turnover. Returns (monthly returns DataFrame, weights log, notes)."""
    assets = list(returns.columns)
    dates = returns.index
    rb_dates = set(returns.resample(rebalance).last().index)
    rb_dates = [d for d in dates if d in rb_dates and dates.get_loc(d) + 1 >= min_months]
    b = benchmark_weights(ips, assets)
    cash = "CASH_RETURN_PCT"
    current = {m: None for m in [*methods, "benchmark"]}
    out = {m: [] for m in current}
    log, notes = [], []
    start = dates.get_loc(rb_dates[0]) + 1
    for i in range(start, len(dates)):
        prev = dates[i - 1]
        if prev in rb_dates:                                   # rebalance at the end of `prev`
            hist = returns.loc[:prev]
            cov = h.ewma_covariance(hist, halflife).values
            rf = float(hist[cash].iloc[-12:].mean() * 12)
            vol = np.sqrt(np.diag(cov))
            mu = pd.Series(rf + sharpe_prior * vol, index=assets)
            mu[cash] = rf
            if forecasts is not None:
                f = forecasts.reindex(columns=assets).loc[:prev].iloc[-1] if len(forecasts.loc[:prev]) else None
                if f is not None:
                    have = f.notna()
                    mu[have] = (f + 0.5 * pd.Series(vol, index=assets) ** 2)[have]   # geometric -> arithmetic
                    if (~have).any():
                        notes.append(f"{prev.date()}: no forecast for {', '.join(f.index[~have])}; prior used")
            mu = optimiser_returns(mu, cov, rf, ips, assets)
            scen = scenarios_with_means(hist, mu)
            floor = float(mu.values @ b)
            targets = {"benchmark": b}
            for m in methods:
                try:
                    targets[m] = SOLVERS[m](ips, assets, cov, mu=mu.values, rf=rf, scenarios=scen,
                                            return_floor=floor)
                except RuntimeError as e:
                    notes.append(f"{prev.date()} {m}: {e}; kept previous weights")
                    targets[m] = current[m] if current[m] is not None else b
            for m, w in targets.items():
                turnover = 0.0 if current[m] is None else float(np.abs(w - current[m]).sum())
                current[m] = np.array(w, dtype=float)
                log.append({"date": prev, "method": m, "turnover": turnover,
                            **dict(zip(assets, np.round(w, 4)))})
                current[m + "__cost"] = turnover * cost_bps / 1e4
        r = returns.iloc[i].values
        for m in out:
            w = current[m]
            gross = float(w @ r)
            out[m].append(gross - current.pop(m + "__cost", 0.0))
            current[m] = w * (1 + r) / (1 + gross)             # drift until next rebalance
    perf = pd.DataFrame(out, index=dates[start:])
    return perf, pd.DataFrame(log), notes


def performance_table(perf, cash, cpi=None, benchmark="benchmark", ips=None, weights_log=None):
    """Realised stats per strategy (annualised), with IPS soft-target checks."""
    rows = {}
    years = len(perf) / 12
    infl = None
    if cpi is not None:
        c = cpi.reindex(perf.index).dropna()
        infl = (c.iloc[-1] / c.iloc[0]) ** (12 / (len(c) - 1)) - 1
    rf = cash.reindex(perf.index)
    for m in perf.columns:
        r = perf[m]
        cagr = (1 + r).prod() ** (1 / years) - 1
        vol = r.std() * np.sqrt(12)
        row = {"cagr": cagr, "volatility": vol,
               "sharpe": (r - rf).mean() * 12 / vol,
               "max_drawdown": h.max_drawdown(r)["max_drawdown"],
               "worst_12m": float((1 + r).rolling(12).apply(np.prod, raw=True).min() - 1),
               "tracking_error": (r - perf[benchmark]).std() * np.sqrt(12),
               "excess_vs_60_40": cagr - ((1 + perf[benchmark]).prod() ** (1 / years) - 1)}
        if infl is not None:
            row["real_cagr"] = (1 + cagr) / (1 + infl) - 1
        if weights_log is not None and len(weights_log):
            tl = weights_log[weights_log["method"] == m]["turnover"]
            row["turnover_per_year"] = tl.sum() / years
        if ips is not None:
            lo_r, _ = ips["objective"]["real_return_target"]
            lo_v, hi_v = ips["objective"]["volatility_band"]
            row["meets_real_return"] = bool(row.get("real_cagr", np.nan) >= lo_r)
            row["in_vol_band"] = bool(lo_v <= vol <= hi_v)
            row["within_max_dd"] = bool(row["max_drawdown"] >= ips["objective"]["max_drawdown"])
        rows[m] = row
    return pd.DataFrame(rows).T
