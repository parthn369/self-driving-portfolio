"""
CIO stage (Phase 4): the final portfolio and the board memo.

Same split of work as the rest of the system: the LLM judges, Python computes
and keeps the authority.

  1. CIO agent (one LLM call). Reads the vote, the CRO verdicts, the peer
     reviews and the risk report, then decides HOW MUCH of each candidate
     portfolio to hold (a blend, or 100% in one). It never writes asset
     weights itself. It also writes the reasoning: why this blend, the main
     risks, the strongest argument against, and what would change its mind.
  2. Guardrails (Python). Portfolios the CRO rejected get zero. Slivers below
     MIN_SLICE are dropped. The blend is renormalised, turned into asset
     weights and checked against every IPS hard rule. Because the hard rules
     describe a convex set, a blend of compliant portfolios is compliant; the
     check is still run, and a failure falls back to the vote winner.
  3. No LLM (or an unusable answer): a rule-based blend, Borda points as
     weights over the eligible portfolios. The memo says which one was used.
  4. Final checks (Python). Forward-looking stats from the CMA, IPS soft
     targets, and the crash test on months the blend was NOT built from.
  5. Board memo (Python). Every number in the memo comes from code; only the
     reasoning text comes from the LLM.
"""

import json

import numpy as np
import pandas as pd

from cma import llm
from cma import monitor as M
from cma import portfolio as P
from cma.review import GROUPS, short

MIN_SLICE = 0.05          # a candidate holding below 5% of the blend is dropped
LABELS = {**P.LABELS, "final": "CIO final"}

CIO_PROMPT = """You are the Chief Investment Officer of a long-only multi-asset fund with a \
10-year horizon. The candidate portfolios were built by different construction methods \
from the same capital market assumptions. You receive: the macro view, each candidate's \
risk report (weights, expected return and risk, tail loss, concentration, crash tests on \
periods it was NOT built from, walk-forward results of its method, red flags from code), \
the Chief Risk Officer's verdicts, the peer reviews, and the result of the committee vote.

The investment policy: real return CPI+3-4%, volatility 8-12%, max drawdown -25% (soft \
targets); long-only, tracking error <= 6% vs the 60/40, asset caps (hard rules, checked \
in code).

Decide the final portfolio as an allocation across the ELIGIBLE candidates: percentages \
that sum to 100. You may put 100 in one candidate or blend several; use 0 for the ones \
you leave out. You do not write asset weights; code builds them from your allocation and \
re-checks every rule. The vote is advice, not an order: depart from it if you can say \
why. Weigh the soft targets the candidates miss, robustness if our forecasts are wrong, \
and the CRO's conditions.

Then explain the decision for the board, briefly and with numbers: the rationale, the two \
or three main risks, the strongest argument against your decision, and what evidence \
would make you change it."""


def _schema(labels):
    return {
        "type": "object",
        "properties": {
            "allocation": {"type": "array", "items": {
                "type": "object",
                "properties": {"portfolio": {"type": "string", "enum": labels},
                               "percent": {"type": "number", "minimum": 0, "maximum": 100}},
                "required": ["portfolio", "percent"], "additionalProperties": False}},
            "rationale": {"type": "string"},
            "main_risks": {"type": "string"},
            "strongest_argument_against": {"type": "string"},
            "what_would_change_our_mind": {"type": "string"},
        },
        "required": ["allocation", "rationale", "main_risks", "strongest_argument_against",
                     "what_would_change_our_mind"],
        "additionalProperties": False,
    }


# ------------------------------------------------------------------ blend rules

def rule_blend(vote):
    """No-LLM decision: Borda points as weights over the eligible portfolios.
    vote: DataFrame indexed by method with borda_points and eligible."""
    ok = vote[vote["eligible"].astype(bool)]
    if ok.empty:
        return {}
    pts = ok["borda_points"].astype(float)
    if pts.sum() <= 0:                      # no ballots counted: hold the top-ranked one
        return {ok.index[0]: 1.0}
    return clean_blend((pts / pts.sum()).to_dict(), list(ok.index))


def clean_blend(raw, eligible, min_slice=MIN_SLICE):
    """Guardrails on a proposed blend {method: share}. Returns {} if unusable."""
    b = {m: float(x) for m, x in raw.items() if m in eligible and np.isfinite(x) and x > 0}
    total = sum(b.values())
    if total <= 0:
        return {}
    b = {m: x / total for m, x in b.items()}
    b = {m: x for m, x in b.items() if x >= min_slice}
    total = sum(b.values())
    return {m: x / total for m, x in b.items()} if total > 0 else {}


def blend_weights(weights, blend):
    """Asset weights of the blend. weights: DataFrame [asset x method]."""
    w = sum(weights[m] * x for m, x in blend.items())
    w = w.where(w.abs() > 1e-9, 0.0)
    return w / w.sum()


# ------------------------------------------------------------------ the decision

def _payload(review, macro_view, eligible):
    vote = review["vote"]
    peer = review["peer"]
    digest = {}
    for m in vote.index:
        got = [(P.LABELS[r], peer[r]["reviews"][m]) for r in peer if m in peer[r]["reviews"]]
        digest[P.LABELS[m]] = {
            "eligible": m in eligible,
            "vote_rank": int(vote.loc[m, "rank"]), "borda_points": int(vote.loc[m, "borda_points"]),
            "first_place_votes": int(vote.loc[m, "first_place_votes"]),
            "avg_peer_score": None if pd.isna(vote.loc[m, "avg_score"]) else float(vote.loc[m, "avg_score"]),
            "cro_verdict": review["cro"]["verdicts"][m]["verdict"],
            "cro_concerns": review["cro"]["verdicts"][m]["concerns"],
            "cro_conditions": review["cro"]["verdicts"][m].get("conditions", ""),
            "peer_strengths": [f"{who}: {rv['strength']}" for who, rv in got],
            "peer_weaknesses": [f"{who}: {rv['weakness']}" for who, rv in got],
            "risk_report": review["report"][m],
        }
    return {"macro_view": {"regime": macro_view.get("regime"), "confidence": macro_view.get("confidence"),
                           "probabilities": macro_view.get("probabilities"),
                           "summary": (macro_view.get("assessment") or {}).get("summary")},
            "cro_overall": review["cro"].get("overall"),
            "ballots_counted": review["ballots_counted"],
            "benchmark_60_40": review["report"]["benchmark"],
            "candidates": digest}


def decide(review, weights, ips, cov, macro_view, provider="openrouter", model=None):
    """review: the dict from review.run_review. Returns the decision dict:
    blend {method: share}, weights (Series), source, text fields, notes."""
    vote = review["vote"]
    eligible = list(vote.index[vote["eligible"].astype(bool)])
    assets = list(weights.index)
    S = cov.loc[assets, assets].values
    notes = []
    if not eligible:
        raise RuntimeError("The CRO rejected every candidate (and code upheld it): there is no "
                           "portfolio to choose from. Revisit the CMAs or the IPS.")
    labels = [P.LABELS[m] for m in eligible]
    by_label = dict(zip(labels, eligible))
    data, note = llm.structured_with_backup(CIO_PROMPT, "Committee file:\n" + json.dumps(
        _payload(review, macro_view, eligible), indent=1, default=str),
        _schema(labels), provider=provider, model=model, max_tokens=12000)
    text = {k: None for k in ["rationale", "main_risks", "strongest_argument_against",
                              "what_would_change_our_mind"]}
    blend, source = {}, None
    if data is None:
        notes.append(f"CIO call failed ({note}); rule-based blend used")
    else:
        raw = {}
        for row in data["allocation"]:
            raw[by_label[row["portfolio"]]] = raw.get(by_label[row["portfolio"]], 0) + row["percent"]
        asked = sum(raw.values())
        blend = clean_blend(raw, eligible)
        if not blend:
            notes.append("CIO allocation was empty; rule-based blend used")
        else:
            if abs(asked - 100) > 1:
                notes.append(f"CIO allocation summed to {asked:.0f}%, rescaled to 100%")
            dropped = [P.LABELS[m] for m, x in raw.items() if x > 0 and m not in blend]
            if dropped:
                notes.append("slices under 5% dropped: " + ", ".join(dropped))
            source = f"CIO agent ({note})"
            text = {k: data[k] for k in text}
    if not blend:
        blend, source = rule_blend(vote), "rule: Borda points as weights (no usable CIO answer)"
    w = blend_weights(weights, blend)
    broken = P.hard_violations(w.values, ips, assets, S)
    if broken:                                   # should be impossible (convex rules); never ship it
        notes.append("blend broke a hard rule (" + "; ".join(broken) + "); vote winner held instead")
        blend, source = {review["winner"]: 1.0}, "fallback: vote winner (blend broke a hard rule)"
        w = blend_weights(weights, blend)
        broken = P.hard_violations(w.values, ips, assets, S)
    return {"blend": blend, "weights": w, "source": source, "hard_violations": broken,
            "followed_vote": max(blend, key=blend.get) == review["winner"], "notes": notes,
            "cio_model": llm.model_of(note) if data is not None else None,
            "cio_backup_used": "[backup used" in (note or ""), **text}


# ------------------------------------------------------------------ final checks

def blend_stress(blend, ips, mu, rf, history):
    """Crash test of the blend on months it was NOT built from: every candidate is
    rebuilt without the test window (portfolio.out_of_sample_stress) and the same
    blend of those rebuilt portfolios is held through the test window."""
    methods = list(dict.fromkeys([*P.METHODS, *blend]))     # includes a researcher candidate if held
    _, split_weights = P.out_of_sample_stress(ips, mu, rf, history, methods=methods)
    rows = []
    for key, W in split_weights.items():
        missing = [m for m in blend if m not in W.columns]
        if missing:
            continue
        sp = P.STRESS_SPLITS[key]
        test = history.loc[sp["test"][0]:sp["test"][1]]
        for name, w in [("final", blend_weights(W, blend)), ("benchmark", W["benchmark"])]:
            path = P.historical_path(w, test)
            rows.append({"split": key, "portfolio": name, "label": sp["label"],
                         "test_return": float((1 + path).prod() - 1),
                         "test_max_drawdown": P.h.max_drawdown(path)["max_drawdown"],
                         "test_worst_month": float(path.min())})
    return pd.DataFrame(rows)


def final_check(decision, mu, cov, rf, inflation, ips, history):
    """Stats, IPS report and out-of-sample stress for the final portfolio and the 60/40."""
    assets = list(mu.index)
    S = cov.loc[assets, assets].values
    stress = blend_stress(decision["blend"], ips, mu, rf, history)
    out = {"stress": stress}
    b = pd.Series(P.benchmark_weights(ips, assets), index=assets)
    for name, w in [("final", decision["weights"].reindex(assets).fillna(0)), ("benchmark", b)]:
        s = P.portfolio_stats(w.values, mu, cov, rf, inflation, ips, history)
        st = stress[stress["portfolio"] == name]
        dd = float(st["test_max_drawdown"].min()) if len(st) else None
        s["oos_max_drawdown"] = dd
        out[name] = {"stats": s, "ips": P.ips_report(w.values, s, ips, assets, S, drawdown=dd)}
    # monthly monitoring report: today's weights replayed over the last 36 months
    out["monitoring"] = M.check(decision["weights"].reindex(assets).fillna(0), ips, cov,
                                history[assets], peak_window=36)
    return out


# ------------------------------------------------------------------ board memo

def _pct(x, d=1):
    return "n/a" if x is None or pd.isna(x) else f"{x:.{d}%}"


def _committee_lines(review, decision):
    """One memo line naming the model family behind each committee role (mixed runs)."""
    com = review.get("committee")
    if not com:
        return []
    if not com.get("mixed"):
        if (review.get("inputs") or {}).get("committee") == "mixed":
            return ["", "Committee models: a mixed committee was requested, but every ballot came from one "
                        "model family (the other models failed and the single-model backup answered)."]
        return []
    from cma.review import family
    ans = com["answered"]
    peers = "; ".join(f"{P.LABELS[m]} {family(x)}" for m, x in ans["peer"].items())
    cio = family(decision.get("cio_model")) if decision.get("cio_model") else "rule (no AI answer)"
    return ["", f"Committee models (mixed): CRO {family(ans['cro'])}; reviewers {peers}; CIO {cio}."
            + (" The CIO call fell back to the single-model setup." if decision.get("cio_backup_used") else "")]


def board_memo(decision, check, review, weights, cma_table, macro_view, ips, meta):
    """meta: {as_of, cma_judge, cma_mode, dry_run}. Returns markdown."""
    w = decision["weights"]
    b = weights["benchmark"].reindex(w.index).fillna(0)
    f, k = check["final"], check["benchmark"]
    fs, ks = f["stats"], k["stats"]
    lo_r, hi_r = ips["objective"]["real_return_target"]
    lo_v, hi_v = ips["objective"]["volatility_band"]
    blend_txt = " + ".join(f"{x:.0%} {P.LABELS[m]}" for m, x in sorted(decision["blend"].items(), key=lambda t: -t[1]))
    L = ["# Board memo: strategic asset allocation", "",
         f"As of {meta.get('as_of', 'n/a')}. Horizon {ips['horizon_years']} years. "
         f"Outlook: {meta.get('cma_mode', 'bounded')} CMA ({meta.get('cma_judge', 'n/a')}).",
         *(["", "**DRY RUN: the AI answers in this memo are placeholders, not real judgments.**"]
           if meta.get("dry_run") else []),
         "", "## Decision", "",
         f"**{blend_txt}.**", "",
         f"Decided by: {decision['source']}. "
         + ("This follows the committee vote" if decision["followed_vote"] else "This departs from the committee vote")
         + f" (vote winner: {P.LABELS.get(review['winner'], review['winner'])}; "
           f"{review['ballots_counted']} of {len(review.get('peer_notes') or {}) or 5} ballots counted).",
         *_committee_lines(review, decision),
         "", decision["rationale"] or "_No written rationale: the decision was made by rule._", "",
         "## Final weights", "",
         "| Asset | Final | 60/40 | Active | Expected return (10y) | Confidence |", "|---|---|---|---|---|---|"]
    order = w.sort_values(ascending=False).index
    for a in order:
        if w[a] < 0.0005 and b[a] < 0.0005:
            continue
        row = cma_table.loc[a] if a in cma_table.index else None
        L.append(f"| {short(a)} | {w[a]:.1%} | {b[a]:.1%} | {w[a] - b[a]:+.1%} | "
                 f"{_pct(row['expected_return']) if row is not None else 'n/a'} | "
                 f"{row['confidence'] if row is not None else 'n/a'} |")
    L += ["", "| Group | Final | 60/40 |", "|---|---|---|"]
    for g, members in GROUPS.items():
        L.append(f"| {g} | {w.reindex(members).sum():.1%} | {b.reindex(members).sum():.1%} |")
    L += ["", "## Against the investment policy", "",
          "| Measure | Final | 60/40 | Policy | Met? |", "|---|---|---|---|---|"]
    met = f["ips"]["soft_targets_met"]
    dd_key = next(x for x in met if x.startswith("max_drawdown"))
    rows = [("Expected return (nominal)", _pct(fs["expected_return"], 2), _pct(ks["expected_return"], 2), "", ""),
            ("Expected real return", _pct(fs["expected_real_return"], 2), _pct(ks["expected_real_return"], 2),
             f"CPI + {lo_r:.0%} to {hi_r:.0%} (soft)", "yes" if met["real_return_target"] else "**no**"),
            ("Volatility", _pct(fs["volatility"], 2), _pct(ks["volatility"], 2),
             f"{lo_v:.0%} to {hi_v:.0%} (soft)", "yes" if met["volatility_band"] else "**no**"),
            ("Worst drawdown, unseen periods", _pct(fs["oos_max_drawdown"]), _pct(ks["oos_max_drawdown"]),
             f"{ips['objective']['max_drawdown']:.0%} (soft)", "yes" if met[dd_key] else "**no**"),
            ("Tracking error vs 60/40", _pct(fs["tracking_error"], 2), "0.00%",
             f"<= {ips['constraints']['max_tracking_error']:.0%} (hard)",
             "yes" if not f["ips"]["hard_violations"] else "**no**"),
            ("Sharpe ratio", f"{fs['sharpe']:.2f}", f"{ks['sharpe']:.2f}", "", ""),
            ("Avg loss in worst 5% of months", _pct(fs["cvar_95_monthly"]), _pct(ks["cvar_95_monthly"]), "", ""),
            ("Effective bets", f"{fs['effective_bets']:.1f}", f"{ks['effective_bets']:.1f}", "", "")]
    L += [f"| {a} | {x} | {y} | {p} | {ok} |" for a, x, y, p, ok in rows]
    L += ["", "Hard rules (long-only, fully invested, asset caps, equity 30-70%, bonds 20-60%, tracking error): "
          + ("**all pass**." if not f["ips"]["hard_violations"] else "**BROKEN: " + "; ".join(f["ips"]["hard_violations"]) + "**."),
          "Soft targets missed: " + ("; ".join(f["ips"]["soft_misses"]) or "none") + "."]
    st = check["stress"]
    if len(st):
        L += ["", "## Crash tests on months the portfolio was not built from", "",
              "| Test | Final: return | Final: max drawdown | 60/40: return | 60/40: max drawdown |", "|---|---|---|---|---|"]
        for key, g in st.groupby("split", sort=False):
            x, y = g[g["portfolio"] == "final"].iloc[0], g[g["portfolio"] == "benchmark"].iloc[0]
            L.append(f"| {x['label']} | {x.test_return:+.1%} | {x.test_max_drawdown:.1%} | "
                     f"{y.test_return:+.1%} | {y.test_max_drawdown:.1%} |")
    L += ["", "## Macro backdrop", "",
          f"Regime: {macro_view.get('regime')} (confidence {macro_view.get('confidence')}). "
          + ", ".join(f"{r.replace('_', ' ')} {p:.0%}" for r, p in (macro_view.get("probabilities") or {}).items()) + "."]
    summary = (macro_view.get("assessment") or {}).get("summary")
    if summary:
        L += ["", summary]
    L += ["", "## How the committee got here", "",
          "| Rank | Portfolio | Borda points | 1st-place votes | Avg score | CRO verdict | In final |", "|---|---|---|---|---|---|---|"]
    for m, r in review["vote"].iterrows():
        L.append(f"| {r['rank']} | {P.LABELS[m]} | {r.borda_points} | {r.first_place_votes} | {r.avg_score} | "
                 f"{str(r.cro_verdict).replace('_', ' ')} | {decision['blend'].get(m, 0):.0%} |")
    conds = [(P.LABELS[m], v["conditions"]) for m, v in review["cro"]["verdicts"].items()
             if m in decision["blend"] and v.get("conditions")]
    if conds:
        L += ["", "CRO conditions on the portfolios held:"] + [f"- **{n}**: {c}" for n, c in conds]
    for title, key in [("Main risks", "main_risks"), ("Strongest argument against", "strongest_argument_against"),
                       ("What would change our mind", "what_would_change_our_mind")]:
        if decision.get(key):
            L += ["", f"## {title}", "", decision[key]]
    if decision["notes"]:
        L += ["", "## Process notes", ""] + [f"- {n}" for n in decision["notes"]]
    rules = M.rules_from_ips(ips)
    L += ["", "## Monitoring between reviews", "",
          f"Full review {ips['process']['review_frequency']}. Between reviews: rebalance if any asset drifts more "
          f"than {rules['drift'] * 100:.0f} points from target; flag a risk review at {rules['dd_review']:.0%} from the peak; "
          f"move to the Min Variance portfolio at {rules['dd_derisk']:.0%}, and return once the loss has "
          f"recovered to {rules['dd_recover']:.0%}."]
    mon = check.get("monitoring")
    if mon is not None:
        L += ["", "Today's readings (drawdown and realised volatility replay these weights over the last 36 months):", "",
              "| Check | Limit | Reading | Status |", "|---|---|---|---|"]
        L += [f"| {r.check} | {r.limit} | {r.reading} | {'**' + r.status + '**' if r.status != 'ok' else 'ok'} |"
              for r in mon.itertuples()]
    L += ["",
          "_All numbers in this memo are computed in code from the capital market assumptions and the return "
          "history. Only the reasoning text is written by the AI._"]
    return "\n".join(L) + "\n"
