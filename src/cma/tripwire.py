"""
Tripwire for the AI-led judge: the backtest as a red flag, not an anchor.

In "ai_led" mode (cma/judge.py) the LLM judge chooses method weights freely.
This module then checks each answer against the backtest, in plain Python:

  GREEN  close to the backtest blend                         -> accepted
  AMBER  a move of 1 pp, a quarter of the 90% range, or a    -> accepted, flagged in
         result the bounded judge could not have reached        the memo with the narrative
  (a weight moved past ±0.15 with little effect on the forecast is only an info note)
  RED    a large departure (half the 90% range, or 3 pp),  -> challenge round
         or heavy weight on a method with no timing skill

Challenge round (red only, two extra LLM calls):
  1. a SKEPTIC sees the estimate, the judge's narrative and the backtest
     evidence, and writes the strongest objection;
  2. the JUDGE replies once: hold or revert. To hold it must name a reason the
     backtest cannot know about (regime break, policy change, structural shift,
     valuation outside the backtest range) and cite specific evidence (a number).
  Python checks the reply. Upheld -> the AI estimate stands with "low" confidence
  and a 1.5x wider 90% range. Not upheld (or the call fails) -> the estimate
  reverts to the backtest blend. Every step is logged.

A cross-asset check also warns when the judge pushes the same method the same
way in almost every asset (a blanket prior rather than asset-specific judgment;
the first real run cut the historical method in 13 of 13 assets).

Thresholds: src/config/tripwire.yaml. The hard rules (candidate range, US
style band) are applied afterwards by judge.enforce_rules in both modes.
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor

import yaml

from cma import judge, llm
from cma.ips import CONFIG_DIR

TRIPWIRE_CONFIG = CONFIG_DIR / "tripwire.yaml"


def load_thresholds(path=TRIPWIRE_CONFIG):
    return yaml.safe_load(path.read_text())


def backtest_weights(entry):
    avail = [c for c in entry["candidates"] if c["available"]]
    total = sum(c["confidence"] for c in avail)
    return {c["method"]: c["confidence"] / total for c in avail}


def half_width(asset, value, vol, calibration, entry):
    lo, hi, _ = judge.forecast_interval(asset, value, vol, calibration, entry)
    return None if lo is None else (hi - lo) / 2


def bounded_envelope(entry, blend, cap=judge.MAX_WEIGHT_ADJUSTMENT):
    """Lowest and highest estimate the BOUNDED judge could produce for this
    asset: each weight within ±cap of its backtest weight, weights >= 0 and
    summing to 1 (a small linear programme), plus the technical tilt."""
    from scipy.optimize import linprog
    avail = [c for c in entry["candidates"] if c["available"]]
    base = backtest_weights(entry)
    v = [c["value"] for c in avail]
    bounds = [(max(0.0, base[c["method"]] - cap), min(1.0, base[c["method"]] + cap)) for c in avail]
    out = []
    for sign in (1, -1):
        r = linprog([sign * x for x in v], A_eq=[[1.0] * len(v)], b_eq=[1.0], bounds=bounds)
        out.append(sign * r.fun if r.success else (min(v) if sign == 1 else max(v)))
    tilt = blend.get("technical_tilt", 0.0)
    return out[0] + tilt, out[1] + tilt


def grade(asset, decision, blend, entry, vol, calibration, th):
    """Flag one AI-led decision on what it does to the FORECAST.
    Returns a dict with flag, gap, reasons and info notes."""
    ai, ref = decision["final_expected_return"], blend["auto_blend"]
    hw = half_width(asset, ref, vol, calibration, entry) or 0.05
    gap = abs(ai - ref) / hw
    move = abs(ai - ref)
    base = backtest_weights(entry)
    weights = decision.get("weights") or base
    shifts = {m: weights.get(m, 0.0) - base[m] for m in base}
    timing = {c["method"]: (c.get("backtest") or {}).get("timing_corr")
              for c in entry["candidates"] if c["available"]}
    lo, hi = bounded_envelope(entry, blend)
    outside = max(lo - ai, ai - hi, 0.0)

    reasons, info, flag = [], [], "green"
    if gap >= th["amber_gap"] or move >= th["amber_abs"]:
        reasons.append(f"{ai:.2%} vs backtest blend {ref:.2%}: {move * 100:.1f} pp, "
                       f"{gap:.2f} of the half 90% range")
        flag = "amber"
    if outside > th["envelope_tol"]:
        reasons.append(f"outside what the bounded judge could reach ({lo:.2%} to {hi:.2%}) "
                       f"by {outside * 100:.1f} pp")
        flag = "amber"
    if gap >= th["red_gap"] or move >= th["red_abs"]:
        flag = "red"
    for m, s in shifts.items():
        tc = timing.get(m)
        if tc is not None and abs(tc) < th["low_timing_corr"] and s > th["red_low_timing_excess"]:
            reasons.append(f"{m} has little timing skill (corr {tc:.2f}) but got {s:+.2f} extra weight")
            flag = "red"
    big = {m: s for m, s in shifts.items() if abs(s) > th["info_weight_shift"]}
    if big:
        info.append("weights moved beyond the bounded cap (forecast effect counted above): " +
                    ", ".join(f"{m} {s:+.2f}" for m, s in big.items()))
    return {"flag": flag, "gap": round(gap, 3), "move_pp": round((ai - ref) * 100, 2),
            "ai_estimate": ai, "backtest_blend": ref,
            "bounded_envelope": [lo, hi], "weight_shifts": {m: round(s, 3) for m, s in shifts.items()},
            "reasons": reasons, "info": info}


def systematic_tilts(graded, th):
    """Cross-asset check: does the judge push the same method the same way
    almost everywhere? (A blanket prior, not asset-specific judgment.)"""
    by_method = {}
    for a, g in graded.items():
        for m, s in (g.get("weight_shifts") or {}).items():
            by_method.setdefault(m, []).append(s)
    out = []
    for m, xs in by_method.items():
        if len(xs) < 5:
            continue
        mean = sum(xs) / len(xs)
        for sign, word in ((-1, "cut"), (1, "raised")):
            n = sum(sign * x > 0.02 for x in xs)          # moved this way (ignoring tiny moves)
            if n / len(xs) >= th["systematic_share"] and sign * mean >= th["systematic_shift"]:
                out.append({"method": m, "direction": word, "assets": n, "of": len(xs),
                            "mean_shift": round(mean, 3)})
    return out


def regrade(decisions, entries, blends, vol, calibration, thresholds=None):
    """Re-flag saved AI-led decisions with the current thresholds (no LLM calls).
    Uses the judge's own weights; red flags are reported, not challenged."""
    th = thresholds or load_thresholds()
    graded = {}
    for a in entries:
        d = dict(decisions[a])
        if d.get("ai_estimate_before_revert") is not None:
            d["final_expected_return"] = d["ai_estimate_before_revert"]
        if d.get("weights") is None:
            continue
        graded[a] = grade(a, d, blends[a], entries[a], float(vol[a]), calibration, th)
    return graded, systematic_tilts(graded, th)


# ------------------------------------------------------------------ challenge round

SKEPTIC_PROMPT = """You are a skeptical risk reviewer on an investment committee. An AI \
judge has produced a 10-year expected return for one asset class that departs from what \
70 years of method backtests support. You receive the judge's estimate, its weights and \
narrative, the backtest-driven blend, and each method's backtest record.

Write the strongest specific objection to the judge's estimate, grounded in the backtest \
evidence (errors, bias, timing skill, sample size). Then state what evidence would \
genuinely justify the judge's departure. Be concrete and brief (at most 4 sentences each)."""

SKEPTIC_SCHEMA = {
    "type": "object",
    "properties": {"objection": {"type": "string"},
                   "what_would_justify_it": {"type": "string"}},
    "required": ["objection", "what_would_justify_it"],
    "additionalProperties": False,
}

REBUTTAL_PROMPT = """You are the AI judge for one asset class. A skeptic has challenged \
your expected-return view because it departs from the backtest evidence. Reply once.

Choose "hold" only if you can name a reason the backtest CANNOT capture and support it \
with specific evidence from the inputs (cite numbers). Valid categories: regime_break, \
policy_change, structural_shift, valuation_outside_backtest_range. A general story, a \
restatement of your view, or "markets are different now" is not enough — in that case \
choose "revert" (category "none"), which sets your estimate back to the backtest blend. \
Being willing to revert is a sign of good judgment, not failure."""

REBUTTAL_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["hold", "revert"]},
        "category": {"type": "string", "enum": ["regime_break", "policy_change", "structural_shift",
                                                "valuation_outside_backtest_range", "none"]},
        "specific_evidence": {"type": "string"},
        "reply": {"type": "string"},
    },
    "required": ["decision", "category", "specific_evidence", "reply"],
    "additionalProperties": False,
}


def _evidence_payload(entry, decision, grade_result, macro_view):
    avail = [c for c in entry["candidates"] if c["available"]]
    return {
        "asset": entry["config"]["name"],
        "judge_estimate": round(decision["final_expected_return"], 4),
        "backtest_blend": round(grade_result["backtest_blend"], 4),
        "why_flagged": grade_result["reasons"],
        "judge_weights": decision.get("weights"),
        "backtest_weights": {m: round(v, 3) for m, v in backtest_weights(entry).items()},
        "judge_narrative": decision.get("narrative") or decision.get("rationale"),
        "judge_says_history_is_a_good_guide": decision.get("history_is_a_good_guide"),
        "methods": [{"method": c["method"], "estimate": round(c["value"], 4),
                     "backtest_record": c.get("backtest"), "reasoning": c["rationale"]} for c in avail],
        "macro_view": {k: macro_view.get(k) for k in ["regime", "confidence", "probabilities"]},
    }


def check_rebuttal(reply, th):
    """Python's check on the judge's reply. Returns (upheld, why)."""
    if reply["decision"] != "hold":
        return False, "judge chose to revert"
    if reply["category"] not in th["new_information_categories"]:
        return False, f"category '{reply['category']}' is not information the backtest lacks"
    ev = reply["specific_evidence"].strip()
    if len(ev) < th["min_evidence_chars"] or not re.search(r"\d", ev):
        return False, "evidence is not specific (too short or cites no number)"
    return True, f"{reply['category']}: {ev}"


def challenge(asset, entry, decision, grade_result, macro_view, th, provider, model):
    """Skeptic objection + one judge rebuttal. Returns a log dict with 'upheld'."""
    payload = json.dumps(_evidence_payload(entry, decision, grade_result, macro_view), indent=1)
    objection, note = llm.structured(SKEPTIC_PROMPT, "Inputs:\n" + payload, SKEPTIC_SCHEMA,
                                     provider=provider, model=model, max_tokens=3000)
    if objection is None:
        return {"upheld": False, "why": f"skeptic call failed ({note}); reverted to be safe"}
    user = ("Inputs:\n" + payload + "\n\nSkeptic's objection:\n" + json.dumps(objection, indent=1))
    reply, note = llm.structured(REBUTTAL_PROMPT, user, REBUTTAL_SCHEMA,
                                 provider=provider, model=model, max_tokens=3000)
    if reply is None:
        return {"upheld": False, "objection": objection, "why": f"rebuttal call failed ({note}); reverted"}
    upheld, why = check_rebuttal(reply, th)
    return {"upheld": upheld, "why": why, "objection": objection, "rebuttal": reply}


# ------------------------------------------------------------------ full AI-led run

def ai_led_judge(entries, blends, macro_view, vol, calibration, provider="openrouter", model=None,
                 thresholds=None):
    """Run the AI-led judge, grade every asset, challenge the red ones.
    Returns (decisions, note) in the same shape as judge.llm_judge, with a
    'tripwire' entry per asset, or (None, reason) if every call failed."""
    th = thresholds or load_thresholds()
    decisions, note = judge.llm_judge(entries, blends, macro_view, provider, model, mode="ai_led")
    if decisions is None:
        return None, note
    failures = decisions.get("_failures", {})
    graded = {}
    for asset in entries:
        if asset in failures:
            graded[asset] = {"flag": "n/a", "reasons": ["judge call failed; backtest blend used"],
                             "gap": 0.0, "ai_estimate": None, "backtest_blend": blends[asset]["auto_blend"]}
        else:
            graded[asset] = grade(asset, decisions[asset], blends[asset], entries[asset],
                                  float(vol[asset]), calibration, th)

    red = [a for a, g in graded.items() if g["flag"] == "red"]
    if red:
        print(f"  challenge round for {len(red)} red flag(s): "
              + ", ".join(a.replace('_RETURN_PCT', '') for a in red), flush=True)

    def work(asset):
        try:
            return asset, challenge(asset, entries[asset], decisions[asset], graded[asset],
                                    macro_view, th, provider, model)
        except Exception as e:      # never let one challenge stop the run
            return asset, {"upheld": False, "why": f"{type(e).__name__}: {e}; reverted"}

    with ThreadPoolExecutor(max_workers=judge.MAX_PARALLEL_CALLS) as pool:
        for asset, log in pool.map(work, red):
            graded[asset]["challenge"] = log
            d = decisions[asset]
            if log["upheld"]:
                d["confidence"] = "low"
                d["interval_widen"] = th["upheld_interval_widen"]
                graded[asset]["outcome"] = "upheld: AI estimate kept, low confidence, wider range"
            else:
                d["ai_estimate_before_revert"] = d["final_expected_return"]
                d["final_expected_return"] = blends[asset]["auto_blend"]
                d["weights"] = {m: round(v, 3) for m, v in backtest_weights(entries[asset]).items()}
                graded[asset]["outcome"] = "reverted to the backtest blend"
            print(f"  {asset.replace('_RETURN_PCT', ''):16s} {graded[asset]['outcome']} — {log['why'][:120]}",
                  flush=True)
    for asset, g in graded.items():
        g.setdefault("outcome", {"green": "accepted", "amber": "accepted, flagged",
                                 "n/a": "backtest blend (judge call failed)"}.get(g["flag"], ""))
        decisions[asset]["tripwire"] = g

    counts = {f: sum(g["flag"] == f for g in graded.values()) for f in ["green", "amber", "red"]}
    tilts = systematic_tilts({a: g for a, g in graded.items() if g.get("weight_shifts")}, th)
    decisions["_systematic_tilts"] = tilts
    for t in tilts:
        print(f"  SYSTEMATIC TILT: {t['method']} {t['direction']} in {t['assets']} of {t['of']} assets "
              f"(mean {t['mean_shift']:+.2f})", flush=True)
    return decisions, (f"{note}; tripwire green {counts['green']}, amber {counts['amber']}, "
                       f"red {counts['red']}" + (f"; {len(tilts)} systematic tilt(s)" if tilts else ""))
