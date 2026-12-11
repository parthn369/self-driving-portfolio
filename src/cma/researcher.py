# Researcher agent: proposes ONE extra portfolio-construction method for the committee.
#
# Follows the paper's PC-researcher (Ang, Azimbayev & Kim 2026, sections 3.4 and 4.3),
# with one change so it fits this project's rule (the AI judges, code computes):
#
#   paper  the researcher searches the literature, invents a method not yet in the
#          registry (in their run: maximum entropy) and new code is written for it.
#   ours   the researcher chooses from a LIBRARY of well-known methods already written
#          and tested in code (portfolio.LIBRARY: max diversification, hierarchical risk
#          parity, inverse volatility, max entropy). No AI-written code enters the pipeline,
#          and the new candidate can be replayed in the walk-forward backtest like the others.
#
#   1. Researcher (one LLM call). Sees the five current candidates (their idea and a short
#      risk summary: groups, concentration, volatility, tracking error) and the library
#      (idea and reference of each method). It does NOT see how the library methods would
#      score today or in the backtest: it must argue from a gap in the current set, not
#      pick the best-looking result. It names the gap, picks one method, and says what
#      result would show the pick was a bad idea.
#   2. Code builds that portfolio under the same IPS rules and runs the same evidence as
#      for the five: out-of-sample crash tests and the 2010-26 walk-forward (neutral
#      assumption and our point-in-time forecasts).
#   3. The candidate joins the review as a sixth portfolio (cma/review.py): the CRO judges
#      it, its own portfolio manager reviews the others, everyone ranks it, and the CIO may
#      hold it. Nothing is forced: it can win, be blended in, or lose.
#
# How the test is judged (written BEFORE the first researcher run, 2026-11-28):
#   Q1 committee  Does the committee take it up (vote rank, any share in the CIO's blend)?
#   Q2 evidence   Code only, no AI: is the proposed method's portfolio better than the
#                 current choice (Risk Parity) on the evidence the committee sees? Walk-forward
#                 2010-26 Sharpe ratio and max drawdown (both return assumptions), worst
#                 out-of-sample drawdown, IPS soft targets met.
#   The researcher run replaces the main result only if the committee holds the new method
#   AND the final portfolio meets at least as many IPS soft targets as the current final
#   portfolio AND its worst out-of-sample drawdown is no worse. Otherwise the result is
#   reported as it is ("proposed X, the committee did / did not take it up") and the main
#   result stays. One run only: the vote also moves a little from run to run.

import json

import pandas as pd

from cma import llm
from cma import portfolio as P
from cma.review import PHILOSOPHY

CURRENT_IDEAS = {
    "equal_weight": "as close to 1/N as the IPS allows (risk only)",
    "risk_parity": "each asset contributes equally to portfolio risk (risk only)",
    "min_variance": "lowest volatility (risk only)",
    "max_sharpe": "highest expected return per unit of risk (uses our forecasts)",
    "min_cvar": "smallest average loss in the worst 5% of months, at least the 60/40's return (uses our forecasts)",
}

RESEARCHER_PROMPT = """You are the research analyst on the portfolio-construction team of a \
long-only multi-asset fund (10-year horizon). Five construction methods already produced \
candidate portfolios. Your job is to find what kind of portfolio the current set is MISSING \
and propose ONE extra method from the library to fill that gap.

You get each current method's idea and a short risk summary of its portfolio, and the \
library of methods already implemented in code (idea and reference). You do not get \
results for the library methods: argue from the gap in the current set (what objectives, \
risk views or diversification ideas none of the five represents), not from performance.

Every candidate is built under the same policy: long-only, tracking error <= 6% vs the \
60/40, asset caps and equity/bond bands; targets real return CPI+3-4%, volatility 8-12%, \
max drawdown -25%.

Answer briefly: the gap, the method you propose and why it fills the gap, its most likely \
weakness, and what result in the committee's evidence would show your proposal was a bad idea."""


def _schema(keys):
    return {
        "type": "object",
        "properties": {
            "gap": {"type": "string"},
            "method": {"type": "string", "enum": keys},
            "why": {"type": "string"},
            "expected_weakness": {"type": "string"},
            "what_would_prove_it_wrong": {"type": "string"},
        },
        "required": ["gap", "method", "why", "expected_weakness", "what_would_prove_it_wrong"],
        "additionalProperties": False,
    }


def _summary(rep):
    keep = ["groups_pct", "expected_real_return", "volatility", "tracking_error_vs_60_40",
            "effective_bets", "largest_holding", "worst_5pct_month_avg_loss_cvar"]
    return {k: rep[k] for k in keep if k in rep}


def payload(report, macro_view):
    # What the researcher sees: current methods (idea + risk summary) and the library.
    current = {P.LABELS[m]: {"idea": CURRENT_IDEAS.get(m, ""), "portfolio": _summary(report[m])}
               for m in report if m != "benchmark"}
    library = {k: {"name": v["label"], "idea": v["idea"], "reference": v["reference"],
                   "uses_our_forecasts": v["uses_returns"]} for k, v in P.LIBRARY.items()}
    return {"macro_view": {"regime": macro_view.get("regime"), "confidence": macro_view.get("confidence")},
            "benchmark_60_40": _summary(report["benchmark"]),
            "current_methods": current, "library": library}


def propose(report, macro_view, provider="openrouter", model=None):
    # One LLM call. Returns (proposal dict or None, note).
    keys = list(P.LIBRARY)
    data, note = llm.structured_with_backup(RESEARCHER_PROMPT,
                                            "Current set and library:\n" + json.dumps(payload(report, macro_view), indent=1),
                                            _schema(keys), provider=provider, model=model, max_tokens=8000)
    if data is None or data.get("method") not in P.LIBRARY:
        return None, note
    return data, note


def evaluate(method, ips, mu, cov, rf, history, pit=None, cpi=None):
    # The same evidence as for the five methods, for the proposed one (plain Python).
    # Returns {weights: Series, stress: DataFrame, backtest: Series, backtest_forecasts: Series or None, notes}.
    W, notes = P.build_all(ips, mu, cov, rf, history, methods=[method])
    if method not in W.columns:
        raise RuntimeError(f"{method} could not be built: {'; '.join(notes)}")
    stress, _ = P.out_of_sample_stress(ips, mu, rf, history, methods=[method])
    stress = stress[stress["method"] == method].reset_index(drop=True)
    cash = history["CASH_RETURN_PCT"]
    perf, wlog, n1 = P.walk_forward(history, ips, methods=[method])
    bt = P.performance_table(perf, cash, cpi, ips=ips, weights_log=wlog).loc[method]
    bt_fc = None
    if pit is not None:
        perf_fc, wlog_fc, n2 = P.walk_forward(history, ips, methods=[method], forecasts=pit)
        bt_fc = P.performance_table(perf_fc, cash, cpi, ips=ips, weights_log=wlog_fc).loc[method]
        notes += n2
    return {"weights": W[method], "stress": stress, "backtest": bt, "backtest_forecasts": bt_fc,
            "notes": notes + n1}


def philosophy(method):
    # Investment philosophy of a method's portfolio manager (for its peer review).
    return PHILOSOPHY.get(method) or P.LIBRARY[method]["philosophy"]


def evidence_table(methods, report, backtest, backtest_forecasts, stress):
    # Q2: the evidence the committee sees, side by side, code only.
    rows = {}
    for m in methods:
        r = report[m]
        row = {"real_return": r["expected_real_return"], "volatility": r["volatility"],
               "effective_bets": r["effective_bets"], "soft_targets_met": 3 - len(r["soft_targets_missed"]),
               "worst_oos_drawdown": float(stress[stress["method"] == m]["test_max_drawdown"].min())}
        for tag, tab in [("neutral", backtest), ("forecasts", backtest_forecasts)]:
            if tab is not None and m in tab.index:
                row[f"wf_sharpe_{tag}"] = float(tab.loc[m, "sharpe"])
                row[f"wf_max_dd_{tag}"] = float(tab.loc[m, "max_drawdown"])
        rows[P.LABELS[m]] = row
    return pd.DataFrame(rows).T
