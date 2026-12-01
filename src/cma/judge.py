"""
Per-asset judges — turn method candidates into one expected return per asset.

  1. Python: for each asset config (src/config/assets/*.yaml) run its methods
     -> candidates (fundamental, historical premium) + a technical tilt.
  2. Python: auto-blend = confidence-weighted average of available candidates.
  3. LLM judge (optional): ONE SMALL CALL PER ASSET. The judge does not type a
     number; it returns WEIGHTS on that asset's methods, a confidence and a
     rationale. Python computes the estimate from the weights (+ technical
     tilt). This keeps the LLM on judgment and stops it anchoring on round
     numbers (a single all-asset call put 6.00% on five different assets).
     Calls run a few at a time in parallel. Provider: see cma/llm.py.
  4. Python enforces hard rules on whatever the judge returns:
       * final estimate within [min, max] of that asset's candidates (paper's rule)
       * consistency groups: members within MAX_SPREAD of the group anchor
         (US Small/Value/Growth vs US Large: they are 0.92–0.95 correlated, so
         small arbitrary differences would drive extreme portfolio weights)
     Without the LLM, step 3 is skipped and the auto-blend is used.

Two judge modes (JUDGE_MODE in build_cma.ipynb):
  "bounded"  (default) the judge starts from the backtested weights and may
             move each by at most MAX_WEIGHT_ADJUSTMENT (0.15).
  "ai_led"   the judge chooses the weights freely and writes a fuller
             narrative; it is shown each method's backtest record. The
             backtest then acts as a tripwire instead of an anchor: see
             cma/tripwire.py (green / amber / red flags and a challenge round).
  The hard rules of step 4 apply in both modes.
"""

import json
from pathlib import Path

import numpy as np
import yaml

from cma import fundamental as f
from cma import historical as h
from cma import llm
from cma import technical as t
from cma.ips import CONFIG_DIR

CONSISTENCY_GROUPS = {
    "us_equity": {"anchor": "US_LARGE_CAP_RETURN_PCT", "max_spread": 0.02},  # replaced by calibration
}
MAX_WEIGHT_ADJUSTMENT = 0.15   # the LLM judge may move a calibrated weight by at most this much

# Which backtest group calibrates each asset's methods. Assets without their own
# backtest borrow from the closest group with history (documented per entry).
CALIBRATION_MAP = {
    "US_LARGE_CAP_RETURN_PCT": ("us_equity", {}),
    "US_SMALL_CAP_RETURN_PCT": ("us_small_cap", {}),
    "US_VALUE_RETURN_PCT": ("us_value", {}),
    "US_GROWTH_RETURN_PCT": ("us_growth", {}),
    # foreign equity: valuation/history weights from US equity, equilibrium from US styles
    "INTL_DEVELOPED_RETURN_PCT": ("us_equity", {"equilibrium_beta": ("us_value", "equilibrium_beta")}),
    "EM_RETURN_PCT": ("us_equity", {"equilibrium_beta": ("us_value", "equilibrium_beta")}),
    # REITs: dividend + growth is the inverse-Gordon analogue
    "REITS_TOTAL_RETURN_PCT": ("us_equity", {"dividend_plus_growth": ("us_equity", "inverse_gordon"),
                                             "equilibrium_beta": ("us_value", "equilibrium_beta")}),
    # credit: the yield weight is shared by the two yield-based methods
    "US_TREASURY_RETURN_PCT": ("treasury", {}),
    # credit: own groups (Baa backtest weights; ranges from real funds incl. defaults).
    # The yield weight is shared by the two yield-based methods.
    "US_IG_RETURN_PCT": ("credit_ig", {"yield_minus_credit_loss": ("credit_ig", "yield_minus_credit_loss", 0.5),
                                       "treasury_plus_spread_minus_loss": ("credit_ig", "yield_minus_credit_loss", 0.5)}),
    "US_HY_RETURN_PCT": ("credit_hy", {"yield_minus_credit_loss": ("credit_hy", "yield_minus_credit_loss", 0.5),
                                       "treasury_plus_spread_minus_loss": ("credit_hy", "yield_minus_credit_loss", 0.5)}),
    "CASH_RETURN_PCT": ("cash", {}),
    "GOLD_RETURN_PCT": ("gold", {}),
    # COMMODITIES: no 10-year backtest is possible (DBC from 2006) -> equal weights
}


def apply_calibration(entries, calibration):
    """Replace hand-set method confidences with backtest weights where the
    calibration covers the method; mark the source on every candidate."""
    if not calibration:
        return entries
    groups = calibration["groups"]
    for asset, e in entries.items():
        avail = [c for c in e["candidates"] if c["available"]]
        mapping = CALIBRATION_MAP.get(asset)
        if mapping is None:                        # no backtest possible: equal weights
            for c in avail:
                c["confidence"], c["confidence_source"] = 1.0 / len(avail), "equal (no backtest possible)"
            continue
        group, overrides = mapping
        for c in avail:
            spec = overrides.get(c["method"])
            if spec:
                g, m = spec[0], spec[1]
                share = spec[2] if len(spec) > 2 else 1.0
                w = groups[g]["methods"].get(m, {}).get("weight")
                src = f"backtest: {g}.{m}" + (f" x {share}" if share != 1.0 else "")
                w = None if w is None else w * share
            else:
                g, m = group, c["method"]
                w = groups[group]["methods"].get(c["method"], {}).get("weight")
                src = f"backtest: {group}.{c['method']}"
            if w is None:
                c["confidence_source"] = "hand-set (no backtest for this method)"
            else:
                c["confidence"], c["confidence_source"] = float(w), src
                stats = groups[g]["methods"][m]
                # the backtest record itself: the AI-led judge argues from it and
                # the tripwire (cma/tripwire.py) checks against it
                c["backtest"] = {"rmse": stats.get("rmse"), "bias": stats.get("bias"),
                                 "timing_corr": stats.get("corr_with_outcome"),
                                 "effective_n": groups[g].get("effective_n"),
                                 "sample": groups[g].get("sample")}
        e["calibration_group"] = group
    return entries


def load_asset_configs(folder=CONFIG_DIR / "assets"):
    cfgs = [yaml.safe_load(p.read_text()) for p in sorted(Path(folder).glob("*.yaml"))]
    return {c["asset"]: c for c in cfgs}


def build_candidates(ctx, configs, sig, calibrate=True):
    out = {}
    for asset, cfg in configs.items():
        cands = []
        for m in cfg["methods"]["fundamental"]:
            cands += f.run_method(m["name"], ctx, asset, **m.get("params", {}))
        if cfg["methods"]["historical_premium"]:
            cands.append(h.historical_premium_estimate(asset, ctx["cash_expected"], ctx["full_return"]))
        tech = t.technical_tilt(asset, sig, ctx["horizon"]) if cfg["methods"]["technical"] else None
        out[asset] = {"config": cfg, "candidates": cands, "technical": tech}
    if calibrate:
        out = apply_calibration(out, ctx.get("calibration"))
        if ctx.get("calibration"):
            CONSISTENCY_GROUPS["us_equity"]["max_spread"] = \
                ctx["calibration"]["parameters"]["us_equity_band"]["value"]
    return out


def forecast_interval(asset, value, vol, calibration, entry):
    """90% interval for a 10-year expected return from backtest forecast errors.
    Errors are taken from the asset's calibration group and scaled by the
    asset's volatility relative to the group's (errors grow with volatility)."""
    if not calibration:
        return None, None, "no calibration"
    group = entry.get("calibration_group")
    if group is None:                      # commodities: bootstrap interval of the excess return
        lo, hi = calibration["parameters"]["commodities"]["excess_return_ci95"]
        mid = calibration["parameters"]["commodities"]["excess_return"]
        return value + (lo - mid) * 0.84, value + (hi - mid) * 0.84, "bootstrap (DBC 2006-26), scaled to 90%"
    g = calibration["groups"][group]
    scale = 1.0 if group == "cash" else max(vol / g["reference_vol"], 0.1)
    n_eff = g.get("interval_effective_n", g["effective_n"])      # credit ranges use fund data
    sample = g.get("interval_sample", g["sample"])
    return (value + g["error_p05"] * scale, value + g["error_p95"] * scale,
            f"backtest errors of {group} ({sample}, n_eff {n_eff}) x vol ratio {scale:.2f}")


def auto_blend(entry):
    avail = [c for c in entry["candidates"] if c["available"]]
    w = np.array([c["confidence"] for c in avail])
    vals = np.array([c["value"] for c in avail])
    blend = float(np.dot(w, vals) / w.sum())
    tilt = entry["technical"]["tilt"] if entry["technical"] else 0.0
    max_conf = float(w.max())
    return {
        "auto_blend": blend + tilt,
        "technical_tilt": tilt,
        "range_min": float(vals.min()), "range_max": float(vals.max()),
        "weights": {c["method"]: round(float(c["confidence"] / w.sum()), 3) for c in avail},
        "confidence_label": "high" if max_conf >= 0.7 else "medium" if max_conf >= 0.4 else "low",
        "consistency_group": entry["config"]["consistency_group"],
    }


# ------------------------------------------------------------------ LLM judge

from concurrent.futures import ThreadPoolExecutor  # noqa: E402

MAX_PARALLEL_CALLS = 4     # free hosted models are rate limited; a few at a time

SYSTEM_PROMPT = """You are the judge for ONE asset class in a strategic asset allocation \
pipeline (10-year horizon, long-only portfolio). You receive this asset's candidate \
expected-return estimates from different methods (each with a confidence score and its \
reasoning), the macro view, and evidence from a data analysis of the history.

Your job: decide how much WEIGHT each method deserves for this asset today. Each method \
comes with a data_calibrated_weight measured from 70 years of forecast backtests; start from \
those and adjust only where today's conditions give a specific reason (you may move each \
weight by at most 0.15; larger changes are cut back in code). Weights are normalised to sum \
to 1 and the expected return is computed from them in code — do not state a final number.

Evidence to apply:
- Starting yields predict bond returns well (R² 0.78): yield-based methods deserve most of \
the weight for bonds and cash.
- CAPE predicts 10-year equity returns moderately (R² 0.25): valuation methods deserve real \
weight for equities, more when valuations are far from normal.
- Historical average returns are very uncertain (±6% over 19 years), and the 1926–2026 equity \
record includes valuation gains unlikely to repeat from high valuations: give history a small \
weight, especially when it is far from the valuation methods.
- The macro regime did NOT reliably predict next-year returns: do not shift weight just \
because the regime is late-cycle or recessionary.
- Equilibrium (beta) methods are a sensible anchor when valuation inputs are weak.
- Methods that disagree strongly with all the others need a reason to get weight.
Use only the information provided. Be specific in the rationale (two sentences)."""


AI_LED_PROMPT = """You are the judge for ONE asset class in a strategic asset allocation \
pipeline (10-year horizon, long-only portfolio). You receive this asset's candidate \
expected-return estimates from different methods, each with its reasoning and its BACKTEST \
RECORD (forecast error, bias, timing correlation with the realised 10-year outcome, and how \
many independent 10-year periods the test rests on), the macro view, and the weights a \
purely data-driven blend would use.

Your job: decide how much WEIGHT each method deserves for this asset today. You are free to \
choose any weights; you are NOT tied to the backtest weights. Use your judgment about \
today's conditions, including where you think the past is a poor guide. Weights are \
normalised to sum to 1 and the expected return is computed from them in code — do not \
state a final number.

Be aware: your result is checked afterwards against the backtest. If it departs far from \
the data-driven blend, a skeptic will challenge it and you will need specific evidence \
(not a general story) to keep it.

Evidence from our data analysis you may use:
- Starting yields predict bond returns well (R² 0.78).
- CAPE predicts 10-year equity returns moderately (R² 0.25).
- Historical average returns are very uncertain (±7.5% on US equities over 19 years).
- The macro regime did NOT reliably predict next-year returns.
- The stock–bond correlation flipped from −0.39 to +0.53 after 2022 (inflation regime).
Use only the information provided.

Write for an investment committee: the narrative is 4–6 sentences explaining the view, \
key_driver names the single most important input, what_would_change_my_mind is concrete, \
and history_is_a_good_guide says whether the backtest period is representative of today."""


def _ai_led_schema(methods):
    base = _asset_schema(methods)
    props = dict(base["properties"])
    props.pop("rationale")
    props.update({
        "narrative": {"type": "string"},
        "key_driver": {"type": "string"},
        "what_would_change_my_mind": {"type": "string"},
        "history_is_a_good_guide": {"type": "boolean"},
        "why_history_is_or_is_not_a_guide": {"type": "string"},
    })
    return {**base, "properties": props, "required": ["weights", "confidence", *props.keys() - {"weights", "confidence"}]}


def _asset_schema(methods):
    return {
        "type": "object",
        "properties": {
            "weights": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "method": {"type": "string", "enum": methods},
                        "weight": {"type": "number", "minimum": 0, "maximum": 1},
                    },
                    "required": ["method", "weight"],
                    "additionalProperties": False,
                },
            },
            "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
            "rationale": {"type": "string"},
        },
        "required": ["weights", "confidence", "rationale"],
        "additionalProperties": False,
    }


def _asset_payload(entry, blend, macro_view, with_backtest=False):
    avail = [c for c in entry["candidates"] if c["available"]]
    return {
        "asset": entry["config"]["name"],
        "asset_notes": entry["config"]["judge_notes"],
        "candidates": [{"method": c["method"], "estimate": round(c["value"], 4),
                        "data_calibrated_weight": round(c["confidence"] / sum(x["confidence"] for x in avail), 3),
                        "weight_source": c.get("confidence_source", "hand-set"),
                        "reasoning": c["rationale"],
                        **({"backtest_record": c["backtest"]} if with_backtest and c.get("backtest") else {})}
                       for c in avail],
        "skipped_methods": [{"method": c["method"], "why": c["missing"]}
                            for c in entry["candidates"] if not c["available"]],
        "confidence_weighted_blend": round(blend["auto_blend"] - blend["technical_tilt"], 4),
        "macro_view": {k: macro_view.get(k) for k in ["regime", "confidence", "probabilities"]},
        "macro_summary": macro_view.get("assessment", {}).get("summary"),
    }


def judge_one(asset, entry, blend, macro_view, provider="ollama", model=None, mode="bounded"):
    """One LLM call for one asset. Returns (decision dict, note) or (None, reason)."""
    avail = [c for c in entry["candidates"] if c["available"]]
    methods = [c["method"] for c in avail]
    ai_led = mode == "ai_led"
    user = ("Inputs:\n" + json.dumps(_asset_payload(entry, blend, macro_view, with_backtest=ai_led), indent=1) +
            f"\n\nReturn one weight for each of these methods: {', '.join(methods)}.")
    data, note = llm.structured(AI_LED_PROMPT if ai_led else SYSTEM_PROMPT, user,
                                (_ai_led_schema if ai_led else _asset_schema)(methods),
                                provider=provider, model=model, max_tokens=6000 if ai_led else 4000)
    if data is None:
        return None, note

    w = {m: 0.0 for m in methods}
    for row in data["weights"]:
        w[row["method"]] = max(0.0, float(row["weight"]))
    total = sum(w.values())
    if total <= 0:
        return None, f"judge gave zero weight to every method ({note})"
    w = {m: v / total for m, v in w.items()}
    if not ai_led:
        # keep the judge within MAX_WEIGHT_ADJUSTMENT of the data-calibrated weights
        base_total = sum(c["confidence"] for c in avail)
        base = {c["method"]: c["confidence"] / base_total for c in avail}
        w = {m: min(max(v, base[m] - MAX_WEIGHT_ADJUSTMENT), base[m] + MAX_WEIGHT_ADJUSTMENT) for m, v in w.items()}
        w = {m: max(v, 0.0) for m, v in w.items()}
        total = sum(w.values())
        w = {m: v / total for m, v in w.items()}
    value = sum(w[c["method"]] * c["value"] for c in avail) + blend["technical_tilt"]
    decision = {"asset": asset, "final_expected_return": value, "confidence": data["confidence"],
                "weights": {m: round(v, 3) for m, v in w.items()}}
    if ai_led:
        decision.update({k: data[k] for k in ["narrative", "key_driver", "what_would_change_my_mind",
                                              "history_is_a_good_guide", "why_history_is_or_is_not_a_guide"]})
        decision["rationale"] = data["narrative"]
    else:
        decision["rationale"] = data["rationale"]
    return decision, note


def llm_judge(entries, blends, macro_view, provider="ollama", model=None, mode="bounded"):
    """One call per asset, a few in parallel. Assets whose call fails keep the
    Python auto-blend (reported). Returns (decisions dict, note).
    mode: "bounded" or "ai_led" (see the module docstring)."""
    def work(asset):
        try:
            return asset, *judge_one(asset, entries[asset], blends[asset], macro_view, provider, model, mode)
        except Exception as e:      # one asset's problem must never stop the others
            return asset, None, f"{type(e).__name__}: {e}"

    decisions, failures, notes = {}, {}, []
    with ThreadPoolExecutor(max_workers=MAX_PARALLEL_CALLS) as pool:
        for asset, decision, note in pool.map(work, list(entries)):
            short = asset.replace("_RETURN_PCT", "")
            if decision is None:
                failures[asset] = note
                print(f"  {short:16s} FAILED — {note}", flush=True)
            else:
                decisions[asset] = decision
                notes.append(note)
                print(f"  {short:16s} {decision['final_expected_return']:.2%}  "
                      f"({decision['confidence']})", flush=True)
    # Free reasoning models sometimes use up their output budget thinking and return no
    # answer; the same call often succeeds the second time. Retry each failure once, one at
    # a time, before falling back to the Python blend.
    for asset in [a for a, why in failures.items() if "unavailable" not in why]:
        short = asset.replace("_RETURN_PCT", "")
        print(f"  {short:16s} retrying once...", flush=True)
        _, decision, note = work(asset)
        if decision is not None:
            failures.pop(asset)
            decisions[asset] = decision
            notes.append(note)
            print(f"  {short:16s} {decision['final_expected_return']:.2%}  ({decision['confidence']})", flush=True)
        else:
            failures[asset] = note
            print(f"  {short:16s} FAILED again — {note}", flush=True)
    if not decisions:
        return None, "every judge call failed: " + "; ".join(sorted(set(failures.values())))[:300]
    for asset, why in failures.items():           # fall back to the Python blend for that asset
        decisions[asset] = {"asset": asset, "final_expected_return": blends[asset]["auto_blend"],
                            "confidence": blends[asset]["confidence_label"], "weights": None,
                            "rationale": f"Judge call failed ({why}); confidence-weighted blend used."}
    decisions["_cross_asset_notes"] = None
    decisions["_failures"] = failures
    summary = notes[0].split(" (")[0] if notes else "judge"
    return decisions, (f"{summary}, {mode} judge, one call per asset ({len(entries) - len(failures)}/"
                       f"{len(entries)} succeeded)")


# ------------------------------------------------------------------ hard rules

def enforce_rules(final, blends):
    """Clamp to each asset's candidate range, then apply consistency groups.
    Returns (final dict, list of adjustments made)."""
    notes = []
    for a, v in final.items():
        # candidate range, widened by the technical tilt that is added on top on purpose
        tilt = abs(blends[a].get("technical_tilt", 0.0))
        lo, hi = blends[a]["range_min"] - tilt, blends[a]["range_max"] + tilt
        clipped = float(np.clip(v, lo, hi))
        if abs(clipped - v) > 1e-9:
            notes.append(f"{a}: {v:.2%} clipped into its candidate range [{lo:.2%}, {hi:.2%}]")
        final[a] = clipped
    for group, rule in CONSISTENCY_GROUPS.items():
        anchor = final[rule["anchor"]]
        for a in [x for x, b in blends.items() if b["consistency_group"] == group and x != rule["anchor"]]:
            v = final[a]
            limited = float(np.clip(v, anchor - rule["max_spread"], anchor + rule["max_spread"]))
            if abs(limited - v) > 1e-9:
                notes.append(f"{a}: {v:.2%} moved to {limited:.2%} (within "
                             f"{rule['max_spread']:.0%} of {rule['anchor']})")
            final[a] = limited
    return final, notes
