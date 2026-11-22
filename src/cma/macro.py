"""
Macro scoring module — the quantitative half of the macro agent.

Turns the macro panel into four dimension scores and a regime:

  growth     (+ = economy stronger than usual)
  inflation  (+ = inflation hotter than usual / above the 2% target)
  policy     (+ = monetary policy tighter than usual)
  financial  (+ = more financial stress than usual)

  regime     expansion / late_cycle / recession / recovery, with a
             probability for each (so later steps can blend instead of
             switching hard between regimes)

Design choices (all deliberate, all adjustable below):
  * Point-in-time: every z-score uses only the trailing 10 years up to that
    month, and each series is lagged by its typical publication delay, so
    the historical regime series never "sees" data that was not out yet.
    (Values are still the latest revised data, not first-release vintages.)
  * The regime comes from the growth LEVEL and its 6-month DIRECTION
    (the OECD "business-cycle clock"), tilted by inflation, policy and
    financial stress:
        growth above normal & rising   -> expansion
        growth above normal & falling  -> late_cycle   (more so if policy tight / inflation hot)
        growth below normal & falling  -> recession    (more so if financial stress)
        growth below normal & rising   -> recovery
  * NBER recession dates are NOT an input; they are only used to validate.
"""

from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "data"
MACRO_FILE = DATA_DIR / "processed" / "macro_monthly_extended.csv"

Z_WINDOW = 120        # months of history for each z-score (10 years)
Z_MIN_PERIODS = 60    # need at least 5 years before a z-score is produced
SMOOTH_MONTHS = 3     # dimension scores are averaged over 3 months
DIRECTION_MONTHS = 6  # growth direction = change over 6 months
SOFTMAX_SCALE = 1.5   # higher = more decisive regime probabilities
TILT_THRESHOLD = 0.5  # inflation/policy/stress only tilt the regime once they are
                      # this many standard deviations above normal (0 made "late_cycle"
                      # 52% of all months; 0.5 gives a balanced split, see validation)
INFLATION_TARGET = 2.0

# Months between the end of a data month and when the number is published.
PUBLICATION_LAG = {
    "REAL_GDP_YOY": 2, "PAYROLLS_3M_CHANGE_K": 1, "INDUSTRIAL_PROD_YOY": 1,
    "CFNAI": 1, "UNEMPLOYMENT": 1,
    "CPI_YOY": 1, "CORE_CPI_YOY": 1, "CORE_PCE_YOY": 1,
    "REAL_FED_FUNDS": 1,   # uses CPI, so it inherits CPI's lag
}
# Everything else (yields, VIX, NFCI, spreads, oil, dollar) is market data: lag 0.

# Indicators per dimension. sign=-1 flips an indicator so that "+" always
# means "more of the dimension". zscore=False uses the value as-is (already
# on a comparable scale).
INDICATORS = {
    "growth": [
        ("CFNAI", +1, True),
        ("PAYROLLS_3M_CHANGE_K", +1, True),
        ("INDUSTRIAL_PROD_YOY", +1, True),
        ("REAL_GDP_YOY", +1, True),
        ("UNEMPLOYMENT_RISE", -1, True),      # Sahm-style: rising unemployment = weaker
    ],
    "inflation": [
        ("CORE_CPI_YOY", +1, True),
        ("CPI_YOY", +1, True),
        ("CORE_PCE_YOY", +1, True),
        ("BREAKEVEN_10Y", +1, True),
        ("WTI_OIL_YOY", +1, True),
        ("CORE_CPI_GAP_TO_TARGET", +1, False), # anchors the score to the 2% target
    ],
    "policy": [
        ("REAL_FED_FUNDS", +1, True),
        ("TERM_SPREAD_10Y_3M", -1, True),     # inverted curve = tight
        ("FED_FUNDS_12M_CHANGE", +1, True),   # hiking = tightening
    ],
    "financial": [
        ("NFCI", +1, True),
        ("VIX", +1, True),
        ("BAA_10Y_SPREAD", +1, True),
        ("USD_BROAD_YOY", +1, True),          # strong dollar tightens global conditions
    ],
}

REGIMES = ["expansion", "late_cycle", "recession", "recovery"]


# ============================================================
# Features
# ============================================================

def load_macro():
    return pd.read_csv(MACRO_FILE, parse_dates=["Month"]).set_index("Month").sort_index()


def build_features(macro):
    """Derived indicators not already in the macro panel, then publication lags."""
    f = macro.copy()
    if "UNEMPLOYMENT" in f:
        u3 = f["UNEMPLOYMENT"].rolling(3).mean()
        f["UNEMPLOYMENT_RISE"] = u3 - u3.shift(1).rolling(12).min()   # Sahm-rule style
    if "CORE_CPI_YOY" in f:
        f["CORE_CPI_GAP_TO_TARGET"] = f["CORE_CPI_YOY"] - INFLATION_TARGET
    if "FED_FUNDS" in f:
        f["FED_FUNDS_12M_CHANGE"] = f["FED_FUNDS"] - f["FED_FUNDS"].shift(12)

    lagged = {"UNEMPLOYMENT_RISE": 1, "CORE_CPI_GAP_TO_TARGET": 1}
    for col, lag in {**PUBLICATION_LAG, **lagged}.items():
        if col in f:
            f[col] = f[col].shift(lag)
    return f


def rolling_z(series):
    """Point-in-time z-score: uses only the trailing Z_WINDOW months."""
    mean = series.rolling(Z_WINDOW, min_periods=Z_MIN_PERIODS).mean()
    std = series.rolling(Z_WINDOW, min_periods=Z_MIN_PERIODS).std()
    return ((series - mean) / std).clip(-3, 3)


# ============================================================
# Scores and regime
# ============================================================

def dimension_scores(features):
    """Returns (scores DataFrame, indicator contributions DataFrame)."""
    contributions = {}
    scores = {}
    for dim, items in INDICATORS.items():
        parts = []
        for name, sign, use_z in items:
            if name not in features:
                continue
            x = features[name].ffill(limit=2)      # carry a value across short gaps
            v = (rolling_z(x) if use_z else x.clip(-3, 3)) * sign
            contributions[f"{dim}:{name}"] = v
            parts.append(v)
        raw = pd.concat(parts, axis=1).mean(axis=1, skipna=True)
        scores[dim] = raw.rolling(SMOOTH_MONTHS, min_periods=1).mean()
    scores = pd.DataFrame(scores)
    scores["growth_direction"] = scores["growth"] - scores["growth"].shift(DIRECTION_MONTHS)
    return scores, pd.DataFrame(contributions)


def regime_probabilities(scores):
    """Softmax over four regime 'affinities'. Each affinity is a simple,
    readable formula of the scores (g = growth, d = growth direction,
    i = inflation, p = policy, f = financial stress)."""
    g, d = scores["growth"], scores["growth_direction"]
    i, p, f = scores["inflation"], scores["policy"], scores["financial"]
    above = lambda s: (s - TILT_THRESHOLD).clip(lower=0)  # noqa: E731

    affinity = pd.DataFrame({
        "expansion":  g + d - 0.5 * above(p) - 0.5 * above(i) - 0.5 * above(f),
        "late_cycle": g - d + 0.5 * above(p) + 0.5 * above(i),
        "recession":  -g - d + 0.5 * above(f),
        "recovery":   -g + d - 0.5 * above(f),
    })
    e = np.exp(SOFTMAX_SCALE * (affinity - affinity.max(axis=1).values[:, None]))
    probs = e.div(e.sum(axis=1), axis=0)
    probs[affinity.isna().any(axis=1)] = np.nan
    return probs


def classify(scores):
    probs = regime_probabilities(scores)
    out = scores.join(probs.add_prefix("p_"))
    valid = probs.notna().all(axis=1)
    out["regime"] = None
    out.loc[valid, "regime"] = probs[valid].idxmax(axis=1)
    out["confidence"] = probs.max(axis=1)
    out["confidence_label"] = pd.cut(
        out["confidence"], [0, 0.45, 0.65, 1.0], labels=["low", "medium", "high"]
    ).astype(object)
    return out


def run_scoring(macro=None):
    macro = load_macro() if macro is None else macro
    features = build_features(macro)
    scores, contributions = dimension_scores(features)
    regimes = classify(scores)
    return regimes, contributions, features


# ============================================================
# Validation and the latest view
# ============================================================

def validate_against_nber(regimes, macro, start="1970-01-31"):
    """How well the point-in-time regime lines up with official NBER recessions."""
    df = regimes[["regime"]].join(macro["NBER_RECESSION"]).loc[start:].dropna()
    in_rec = df["NBER_RECESSION"] == 1
    flagged = df["regime"] == "recession"
    weak = df["regime"].isin(["recession", "late_cycle"])

    # Did the model flag "recession" at any point during each NBER recession?
    episodes = (in_rec != in_rec.shift()).cumsum()[in_rec]
    caught = [bool(flagged.loc[idx.index].any()) for _, idx in episodes.groupby(episodes)]

    switches = (df["regime"] != df["regime"].shift()).sum() - 1
    years = len(df) / 12
    return {
        "period": f"{df.index.min().date()} → {df.index.max().date()}",
        "months": len(df),
        "nber_recession_months": int(in_rec.sum()),
        "share_of_recession_months_labeled_recession": float(flagged[in_rec].mean()),
        "share_of_recession_months_labeled_recession_or_late_cycle": float(weak[in_rec].mean()),
        "share_of_non_recession_months_labeled_recession": float(flagged[~in_rec].mean()),
        "nber_recessions": len(caught),
        "nber_recessions_flagged_at_least_once": int(sum(caught)),
        "regime_switches_per_year": float(switches / years),
        "regime_share": df["regime"].value_counts(normalize=True).round(3).to_dict(),
    }


def top_drivers(contributions, month, n=3):
    """Indicators pushing each dimension score the most in `month`."""
    row = contributions.loc[month].dropna()
    drivers = {}
    for dim in INDICATORS:
        r = row[[c for c in row.index if c.startswith(dim + ":")]]
        r = r.reindex(r.abs().sort_values(ascending=False).index)[:n]
        drivers[dim] = {k.split(":", 1)[1]: round(float(v), 2) for k, v in r.items()}
    return drivers


def latest_view(regimes, contributions, features, macro):
    """The quantitative macro view for the most recent month with a regime."""
    month = regimes["regime"].last_valid_index()
    r = regimes.loc[month]

    def last_obs(col):
        s = macro[col].dropna() if col in macro else pd.Series(dtype=float)
        return (s.index[-1].date().isoformat(), round(float(s.iloc[-1]), 3)) if len(s) else (None, None)

    headline = {
        col: dict(zip(["as_of", "value"], last_obs(col)))
        for col in ["REAL_GDP_YOY", "PAYROLLS_3M_CHANGE_K", "UNEMPLOYMENT", "CFNAI",
                    "CORE_CPI_YOY", "CPI_YOY", "BREAKEVEN_10Y", "WTI_OIL_YOY",
                    "FED_FUNDS", "TBILL_3M", "TREASURY_10Y", "TERM_SPREAD_10Y_3M",
                    "NFCI", "VIX", "BAA_10Y_SPREAD", "HY_OAS"]
    }

    prev = regimes["regime"].loc[:month].dropna()
    changed = prev[prev != prev.iloc[-1]]
    since = (changed.index[-1] + pd.offsets.MonthEnd(1)) if len(changed) else prev.index[0]

    return {
        "as_of": month.date().isoformat(),
        "regime": r["regime"],
        "regime_since": since.date().isoformat(),
        "confidence": round(float(r["confidence"]), 3),
        "confidence_label": r["confidence_label"],
        "probabilities": {k: round(float(r[f"p_{k}"]), 3) for k in REGIMES},
        "scores": {k: round(float(r[k]), 3)
                   for k in ["growth", "growth_direction", "inflation", "policy", "financial"]},
        "score_meaning": {
            "growth": "+ stronger than the trailing 10-year norm",
            "growth_direction": "+ growth score improving over the last 6 months",
            "inflation": "+ hotter than norm / above the 2% target",
            "policy": "+ tighter than norm",
            "financial": "+ more stress than norm",
        },
        "top_drivers": top_drivers(contributions, month),
        "headline_data": headline,
        # For the covariance step: high inflation weakens the stock-bond cushion.
        "inflation_regime_for_covariance": "high" if r["inflation"] > 0.5 else "normal",
    }
