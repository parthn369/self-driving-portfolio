"""
Review layer (Phase 3): risk report, CRO review, peer review and vote.

  1. Risk report (Python). For every candidate portfolio: IPS hard rules and
     soft targets, concentration (effective bets, largest holding), stress
     tests on the real 2008, 2020 and 2022 months, tail loss (CVaR), tracking
     error, and how the same construction method did in the 2010-26
     walk-forward backtest. Deterministic red flags come from code.
  2. CRO agent (one LLM call). Reads the risk report and gives each portfolio a
     verdict (approve / approve with conditions / reject) with its concerns.
     A rejection only stands if the portfolio breaks a hard rule or has at
     least two red flags from code; otherwise it is recorded as "approve with
     conditions" (the LLM judges, code keeps the authority).
  3. Peer review (one LLM call per method). Each method's portfolio manager
     reviews the OTHER portfolios (four, or five with the researcher's candidate) — anonymised and shuffled differently
     for each reviewer, so it judges the portfolio and not the method's name
     or its position in the list — scores each 1-10 and ranks them.
  4. Vote (Python). Borda count over the rankings: best of four gets 3 points,
     then 2, 1, 0 (with a sixth candidate: 4, 3, 2, 1, 0). Nobody votes on their own portfolio. Ties are broken by the
     average review score. Portfolios the CRO rejected (and code upheld) are
     not eligible to win.

The CIO stage (Phase 4) takes the vote, the reviews and the CRO report and
decides the final portfolio.

Committee models (COMMITTEE = "mixed" or "single" in the notebooks):
  single  every call uses the same model (provider default with its fallback chain),
          as in the original runs.
  mixed   the CRO, each peer reviewer and the CIO are assigned models from different
          families (COMMITTEE_MODELS). Reason, written before any mixed run: the paper
          warns that if every agent shares one base model "their errors may be
          correlated in unanticipated ways" and suggests "multiple foundation models"
          (Ang, Azimbayev & Kim 2026, section 5), and voting is more robust when agents
          hold diverse priors (Chen et al. 2025, cited in the paper). A model that gives
          no usable answer is replaced by the single-model setup for that call
          (llm.structured_with_backup), and the models that actually answered are saved.
  The 13 asset judges stay on one model on purpose: there consistency matters, since a
  forecast gap between, say, US value and US large must not come from using two models.
"""

import json
import random

import numpy as np
import pandas as pd

from cma import llm
from cma import portfolio as P

PHILOSOPHY = {
    "equal_weight": "forecasts are unreliable, so simple and robust portfolios beat clever ones",
    "risk_parity": "no asset should dominate the risk; balance risk across stocks, bonds and real assets",
    "min_variance": "protect capital first; the calmest portfolio that meets the rules",
    "max_sharpe": "use the capital market assumptions to earn the most return per unit of risk",
    "min_cvar": "what matters is how badly a portfolio loses in a crash, not its everyday volatility",
}
# Mixed-model committee: three model families that are free on OpenRouter and support
# structured (JSON-schema) answers, checked against the OpenRouter catalogue on 2026-11-27.
# The CRO keeps the model of the earlier single-model runs; the CIO uses a different family
# from the CRO (the decision-maker should not share the risk officer's blind spots); the
# five peer reviewers are spread over all three families.
NVIDIA = "nvidia/nemotron-3.5-super-vl:free"
GOOGLE = "google/gemma-4-31b-it:free"
BAIDU = "baidu/ernie-5.5-flash-preview:free"
COMMITTEE_MODELS = {
    "cro": NVIDIA,
    "peer": {"equal_weight": GOOGLE, "risk_parity": BAIDU, "min_variance": NVIDIA,
             "max_sharpe": GOOGLE, "min_cvar": BAIDU},
    "cio": GOOGLE,
}
MODEL_FAMILY = {NVIDIA: "NVIDIA Nemotron", GOOGLE: "Google Gemma", BAIDU: "Baidu ERNIE"}


def committee_models(committee="single"):
    """Model per role: {"cro": m, "peer": {method: m}, "cio": m}; None = original setup."""
    if committee == "mixed":
        return {"cro": COMMITTEE_MODELS["cro"], "peer": dict(COMMITTEE_MODELS["peer"]),
                "cio": COMMITTEE_MODELS["cio"]}
    if committee != "single":
        raise ValueError(f"COMMITTEE must be 'mixed' or 'single', not {committee!r}")
    return {"cro": None, "peer": {m: None for m in COMMITTEE_MODELS["peer"]}, "cio": None}


def drop_unavailable(models, provider="openrouter"):
    """Probe every assigned model once; a model that fails is set to None (the
    single-model backup) for its roles. Returns (models, probe results)."""
    assigned = [models["cro"], models["cio"], *models["peer"].values()]
    results = llm.probe([m for m in assigned if m], provider=provider)
    bad = {m for m, (ok, _) in results.items() if not ok}
    swap = lambda m: None if m in bad else m  # noqa: E731
    return ({"cro": swap(models["cro"]), "cio": swap(models["cio"]),
             "peer": {k: swap(v) for k, v in models["peer"].items()}}, results)


def family(model):
    """Model family label for the memo (the model id itself if unknown)."""
    if model is None:
        return "n/a"
    for m, fam in MODEL_FAMILY.items():
        if model == m or model.split("/")[-1] == m.split("/")[-1]:
            return fam
    return model


GROUPS = {
    "US stocks": ["US_LARGE_CAP_RETURN_PCT", "US_SMALL_CAP_RETURN_PCT", "US_VALUE_RETURN_PCT", "US_GROWTH_RETURN_PCT"],
    "Intl + EM stocks": ["INTL_DEVELOPED_RETURN_PCT", "EM_RETURN_PCT"],
    "Treasuries": ["US_TREASURY_RETURN_PCT"],
    "Credit": ["US_IG_RETURN_PCT", "US_HY_RETURN_PCT"],
    "Real assets": ["REITS_TOTAL_RETURN_PCT", "GOLD_RETURN_PCT", "COMMODITIES_RETURN_PCT"],
    "Cash": ["CASH_RETURN_PCT"],
}
FLAG_RULES = {               # deterministic red flags from code
    "min_effective_bets": 3.0,         # fewer independent bets than this -> concentrated
    "max_single_risky_asset": 0.25,    # any asset other than Treasuries/cash above this
    "te_warning": 0.05,                # tracking error close to the 6% limit
}
short = lambda a: a.replace("_RETURN_PCT", "").replace("_TOTAL", "")  # noqa: E731


# ------------------------------------------------------------------ 1. risk report

def _period_return(path, start, end):
    return float((1 + path.loc[start:end]).prod() - 1)


def risk_report(weights, mu, cov, rf, inflation, ips, history, backtest=None, stress=None,
                backtest_forecasts=None):
    """weights: DataFrame [asset x method] (from portfolio.build_all).
    stress: out-of-sample crash tests (portfolio.out_of_sample_stress), used for the
    drawdown target; backtest / backtest_forecasts: walk-forward results by method
    with the neutral assumption and with our point-in-time forecasts.
    Returns {method: report dict}."""
    assets = list(mu.index)
    out = {}
    for m in [c for c in weights.columns if c != "benchmark"] + ["benchmark"]:
        w = weights[m].reindex(assets).fillna(0)
        s = P.portfolio_stats(w.values, mu, cov, rf, inflation, ips, history)
        oos = None
        if stress is not None and m in set(stress["method"]):
            st = stress[stress["method"] == m].set_index("split")
            oos = float(st["test_max_drawdown"].min())
        r = P.ips_report(w.values, s, ips, assets, cov.loc[assets, assets].values, drawdown=oos)
        path = P.historical_path(w, history)
        risky = w.drop(["US_TREASURY_RETURN_PCT", "CASH_RETURN_PCT"], errors="ignore")
        flags = list(r["hard_violations"])
        if s["effective_bets"] < FLAG_RULES["min_effective_bets"]:
            flags.append(f"concentrated: {s['effective_bets']:.1f} effective bets")
        if risky.max() > FLAG_RULES["max_single_risky_asset"]:
            flags.append(f"{short(risky.idxmax())} is {risky.max():.0%} of the portfolio")
        if s["tracking_error"] > FLAG_RULES["te_warning"]:
            flags.append(f"tracking error {s['tracking_error']:.1%} close to the 6% limit")
        flags += [f"misses soft target: {x}" for x in r["soft_misses"]]
        rep = {
            "weights_pct": {short(a): round(100 * x, 1) for a, x in w.items() if x >= 0.005},
            "groups_pct": {g: round(100 * w.reindex(a).sum(), 1) for g, a in GROUPS.items()},
            "expected_return": round(s["expected_return"], 4),
            "expected_real_return": round(s["expected_real_return"], 4),
            "volatility": round(s["volatility"], 4), "sharpe": round(s["sharpe"], 2),
            "tracking_error_vs_60_40": round(s["tracking_error"], 4),
            "worst_5pct_month_avg_loss_cvar": round(s["cvar_95_monthly"], 4),
            "effective_bets": round(s["effective_bets"], 1),
            "largest_holding": f"{short(w.idxmax())} {w.max():.0%}",
            # crash tests on months the portfolio was NOT built from (honest)
            **({"crash_test_unseen_2008_max_drawdown": round(float(st.loc["unseen_2008", "test_max_drawdown"]), 3),
                "crash_test_unseen_2016_26_max_drawdown": round(float(st.loc["unseen_2016_26", "test_max_drawdown"]), 3)}
               if oos is not None else {"stress_2008_09_drawdown_in_sample": round(s["hist_max_drawdown"], 3)}),
            # replays on months the portfolio WAS built from (flattering; for colour only)
            "replay_covid_feb_mar_2020_in_sample": round(_period_return(path, "2020-02", "2020-03"), 3),
            "replay_2022_in_sample": round(s["hist_2022"], 3),
            "hard_rule_violations": r["hard_violations"],
            "soft_targets_missed": r["soft_misses"],
            "red_flags": flags,
        }
        for key, bt_tab in [("method_backtest_2010_26_neutral", backtest),
                            ("method_backtest_2010_26_our_forecasts", backtest_forecasts)]:
            if bt_tab is not None and m in bt_tab.index:
                b = bt_tab.loc[m]
                rep[key] = {"return": round(b["cagr"], 4), "volatility": round(b["volatility"], 4),
                            "sharpe": round(b["sharpe"], 2), "max_drawdown": round(b["max_drawdown"], 3)}
        out[m] = rep
    return out


# ------------------------------------------------------------------ 2. CRO

CRO_PROMPT = """You are the Chief Risk Officer of a long-only multi-asset fund with a \
10-year horizon. You receive a risk report on the candidate portfolios and the 60/40 \
benchmark: weights, expected return and risk from our capital market assumptions, tail \
loss, concentration, crash tests on periods each portfolio was NOT built from (the honest \
ones; "in_sample" replays flatter optimised portfolios), 2010-26 walk-forward results of each \
construction method, tracking error, and red flags computed in code. The investment policy: real return CPI+3-4%, volatility \
8-12%, max drawdown -25% (soft targets); long-only, tracking error <= 6% vs the 60/40 and \
asset caps (hard rules, already checked in code).

For each candidate portfolio give a verdict: "approve", "approve_with_conditions" or \
"reject", the two or three most important risk concerns (cite numbers), and any \
conditions for approval. Reject only for serious problems. You do not choose the winner \
and do not suggest new weights. Be specific and brief."""


def _cro_schema(labels):
    return {
        "type": "object",
        "properties": {
            "portfolios": {"type": "array", "items": {
                "type": "object",
                "properties": {"portfolio": {"type": "string", "enum": labels},
                               "verdict": {"type": "string", "enum": ["approve", "approve_with_conditions", "reject"]},
                               "concerns": {"type": "string"},
                               "conditions": {"type": "string"}},
                "required": ["portfolio", "verdict", "concerns", "conditions"],
                "additionalProperties": False}},
            "overall": {"type": "string"},
        },
        "required": ["portfolios", "overall"],
        "additionalProperties": False,
    }


def cro_review(report, macro_view, provider, model=None):
    methods = [m for m in report if m != "benchmark"]
    payload = {"macro_view": {"regime": macro_view.get("regime"), "confidence": macro_view.get("confidence"),
                              "summary": (macro_view.get("assessment") or {}).get("summary")},
               "benchmark_60_40": report["benchmark"],
               "candidates": {P.LABELS[m]: report[m] for m in methods}}
    labels = [P.LABELS[m] for m in methods]
    data, note = llm.structured_with_backup(CRO_PROMPT, "Risk report:\n" + json.dumps(payload, indent=1),
                                            _cro_schema(labels), provider=provider, model=model, max_tokens=12000)
    verdicts = {}
    if data is None:
        for m in methods:     # no LLM: verdict from code flags alone
            hard = report[m]["hard_rule_violations"]
            verdicts[m] = {"verdict": "reject" if hard else ("approve_with_conditions" if report[m]["red_flags"] else "approve"),
                           "concerns": "; ".join(report[m]["red_flags"]) or "none", "conditions": "",
                           "source": f"code only (CRO call failed: {note})"}
        return verdicts, None, note
    by_label = {r["portfolio"]: r for r in data["portfolios"]}
    for m in methods:
        r = by_label.get(P.LABELS[m])
        if r is None:
            verdicts[m] = {"verdict": "approve_with_conditions", "concerns": "; ".join(report[m]["red_flags"]),
                           "conditions": "", "source": "code (CRO skipped this portfolio)"}
            continue
        v = dict(r, source="CRO agent")
        n_flags = len(report[m]["red_flags"])
        if v["verdict"] == "reject" and not report[m]["hard_rule_violations"] and n_flags < 2:
            v["verdict"] = "approve_with_conditions"
            v["source"] = (f"CRO agent rejected, overruled in code: no hard-rule breach and only "
                           f"{n_flags} red flag(s)")
        verdicts[m] = v
    return verdicts, data.get("overall"), note


# ------------------------------------------------------------------ 3. peer review

PEER_PROMPT = """You are the portfolio manager behind one portfolio-construction method \
at a long-only multi-asset fund (10-year horizon). Your investment philosophy: {philosophy}.

You are reviewing {n_other} other candidate portfolios, labelled anonymously. For each you get \
its weights, expected return and risk from our capital market assumptions, tail loss, \
concentration, crash tests on periods it was NOT built from (trust these over the \
"in_sample" replays), how its construction method did in a 2010-26 walk-forward backtest \
(with a neutral return assumption and with our own forecasts), the Chief Risk Officer's \
verdict, and the 60/40 benchmark for reference. \
The investment policy: real return CPI+3-4%, volatility 8-12%, max drawdown -25%, tracking \
error <= 6% vs the 60/40.

Judge each portfolio on how well it serves this fund over 10 years: meeting the policy \
targets, robustness if our forecasts are wrong, diversification, and crash behaviour. Your \
philosophy is your lens, but be fair: credit strengths that differ from your own approach. \
For each: one strength, one weakness (cite numbers), and a score from 1 to 10. Then rank \
all {n_other_lower} from best to worst."""


def _peer_schema(labels):
    return {
        "type": "object",
        "properties": {
            "reviews": {"type": "array", "items": {
                "type": "object",
                "properties": {"portfolio": {"type": "string", "enum": labels},
                               "strength": {"type": "string"}, "weakness": {"type": "string"},
                               "score": {"type": "integer", "minimum": 1, "maximum": 10}},
                "required": ["portfolio", "strength", "weakness", "score"],
                "additionalProperties": False}},
            "ranking_best_to_worst": {"type": "array", "items": {"type": "string", "enum": labels},
                                      "minItems": len(labels), "maxItems": len(labels)},
        },
        "required": ["reviews", "ranking_best_to_worst"],
        "additionalProperties": False,
    }


def peer_review(reviewer, report, verdicts, provider, model=None, seed=0):
    """One reviewer reviews the other methods' portfolios, anonymised and shuffled."""
    others = [m for m in report if m not in ("benchmark", reviewer)]
    rng = random.Random(f"{seed}-{reviewer}")
    rng.shuffle(others)
    labels = [f"Portfolio {chr(65 + i)}" for i in range(len(others))]
    key = dict(zip(labels, others))
    payload = {"benchmark_60_40": {k: v for k, v in report["benchmark"].items() if k != "red_flags"},
               "candidates": {lab: {**{k: v for k, v in report[m].items()},
                                    "cro_verdict": verdicts[m]["verdict"], "cro_concerns": verdicts[m]["concerns"]}
                              for lab, m in key.items()}}
    words = {2: "TWO", 3: "THREE", 4: "FOUR", 5: "FIVE", 6: "SIX"}
    n_word = words.get(len(others), str(len(others)))
    prompt = PEER_PROMPT.format(philosophy=PHILOSOPHY.get(reviewer) or P.LIBRARY[reviewer]["philosophy"],
                                n_other=n_word, n_other_lower=n_word.lower())
    data, note = llm.structured_with_backup(prompt,
                                            "Portfolios to review:\n" + json.dumps(payload, indent=1),
                                            _peer_schema(labels), provider=provider, model=model,
                                            max_tokens=12000)
    if data is None:
        return None, note
    reviews = {key[r["portfolio"]]: {k: r[k] for k in ["strength", "weakness", "score"]} for r in data["reviews"]}
    ranking = [key[x] for x in data["ranking_best_to_worst"]]
    if sorted(ranking) != sorted(others):           # not a proper ranking: fall back to the scores
        ranking = sorted(others, key=lambda m: -reviews.get(m, {}).get("score", 0))
        note += " (ranking invalid; derived from scores)"
    return {"reviews": reviews, "ranking": ranking, "labels": key}, note


# ------------------------------------------------------------------ 4. vote

def borda(ballots, verdicts):
    """ballots: {reviewer: ranking list}. Returns a DataFrame sorted by result."""
    methods = list(verdicts)
    pts = {m: 0 for m in methods}
    firsts = {m: 0 for m in methods}
    for ranking in ballots.values():
        n = len(ranking)
        for i, m in enumerate(ranking):
            pts[m] += n - 1 - i
        if ranking:
            firsts[ranking[0]] += 1
    return pd.DataFrame({"borda_points": pts, "first_place_votes": firsts}).astype(int)


def run_review(weights, mu, cov, rf, inflation, ips, history, macro_view, backtest=None,
               provider="openrouter", model=None, seed=0, stress=None, backtest_forecasts=None,
               models=None):
    """models: committee_models(...) output for a mixed-model committee; None = every
    call uses `model` (the original single-model setup)."""
    report = risk_report(weights, mu, cov, rf, inflation, ips, history, backtest, stress, backtest_forecasts)
    models = models or {"cro": model, "peer": {}, "cio": model}
    print("  CRO review ...", flush=True)
    verdicts, overall, cro_note = cro_review(report, macro_view, provider, models["cro"])
    methods = [m for m in report if m != "benchmark"]
    peer, notes = {}, {}
    for m in methods:
        print(f"  peer review by {P.LABELS[m]} ...", flush=True)
        try:
            res, note = peer_review(m, report, verdicts, provider, models["peer"].get(m, model), seed)
        except Exception as e:                       # one reviewer failing must not stop the vote
            res, note = None, f"{type(e).__name__}: {e}"
        notes[m] = note
        if res is None:
            print(f"    failed: {note}", flush=True)
        else:
            peer[m] = res
    ballots = {m: r["ranking"] for m, r in peer.items()}
    vote = borda(ballots, {m: verdicts[m] for m in methods})
    scores = {m: [peer[r]["reviews"][m]["score"] for r in peer if m in peer[r]["reviews"]] for m in methods}
    vote["avg_score"] = pd.Series({m: (np.mean(s) if s else np.nan) for m, s in scores.items()}).round(2)
    vote["cro_verdict"] = pd.Series({m: verdicts[m]["verdict"] for m in methods})
    vote["eligible"] = vote["cro_verdict"] != "reject"
    vote = vote.sort_values(["eligible", "borda_points", "avg_score"], ascending=False)
    vote["rank"] = range(1, len(vote) + 1)
    answered = {"cro": llm.model_of(cro_note) if overall is not None else None,
                "peer": {m: llm.model_of(notes[m]) for m in peer}}
    families = {family(x) for x in answered["peer"].values() if x}
    committee = {"assigned": models, "answered": answered,
                 "peer_families": sorted(families),
                 "backups_used": [r for r, n in [("cro", cro_note), *notes.items()] if "[backup used" in (n or "")],
                 "mixed": len(families) >= 2}
    return {"report": report, "cro": {"verdicts": verdicts, "overall": overall, "note": cro_note},
            "peer": peer, "peer_notes": notes, "vote": vote, "committee": committee,
            "winner": vote.index[vote["eligible"]][0] if vote["eligible"].any() else None,
            "ballots_counted": len(ballots)}


def review_memo(result, title="Portfolio review"):
    v = result["vote"]
    lines = [f"# {title}", "", f"Ballots counted: {result['ballots_counted']} of {len(result['peer_notes'])}. "
             f"CRO: {result['cro']['note']}.", "",
             "| Rank | Portfolio | Borda points | 1st-place votes | Avg score | CRO verdict |",
             "|---|---|---|---|---|---|"]
    for m, r in v.iterrows():
        lines.append(f"| {r['rank']} | {P.LABELS[m]} | {r.borda_points} | {r.first_place_votes} | "
                     f"{r.avg_score} | {r.cro_verdict.replace('_', ' ')} |")
    com = result.get("committee")
    if com:
        ans = com["answered"]
        lines += ["## Committee models", "",
                  f"CRO: {family(ans['cro'])}. Reviewers: " + "; ".join(
                      f"{P.LABELS[m]} {family(x)}" for m, x in ans["peer"].items()) + ".",
                  ("Reviewer ballots came from " + ", ".join(com["peer_families"]) + " models."
                   if com["mixed"] else "All ballots came from one model family (single-model committee)."),
                  *([f"Backup (single-model setup) used for: {', '.join(com['backups_used'])}."]
                    if com["backups_used"] else []), ""]
    lines += ["", "## CRO", "", result["cro"]["overall"] or "(no overall comment)", ""]
    for m, x in result["cro"]["verdicts"].items():
        lines.append(f"- **{P.LABELS[m]}** — {x['verdict'].replace('_', ' ')}: {x['concerns']}"
                     + (f" Conditions: {x['conditions']}" if x.get("conditions") else "")
                     + (f" _({x['source']})_" if x.get("source") != "CRO agent" else ""))
    lines += ["", "## Red flags from code", ""]
    for m, r in result["report"].items():
        lines.append(f"- **{P.LABELS[m]}**: " + ("; ".join(r["red_flags"]) or "none"))
    lines += ["", "## Peer reviews", ""]
    for reviewer, res in result["peer"].items():
        lines.append(f"### Reviewed by {P.LABELS[reviewer]}")
        lines.append("Ranking: " + " > ".join(P.LABELS[m] for m in res["ranking"]))
        for m, rv in res["reviews"].items():
            lines.append(f"- **{P.LABELS[m]}** ({rv['score']}/10) — + {rv['strength']} — − {rv['weakness']}")
        lines.append("")
    return "\n".join(lines) + "\n"
