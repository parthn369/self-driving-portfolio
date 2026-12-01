# Board memo: strategic asset allocation

As of 2026-09-30. Horizon 10 years. Outlook: bounded CMA (judged by nvidia/nemotron-3.5-super-vl:free, bounded judge, one call per asset (13/13 succeeded)).

## Decision

**100% Risk parity.**

Decided by: CIO agent (judged by nvidia/nemotron-3.5-super-vl:free (hosted, openrouter, 104s, 9406 in / 10109 out tokens)). This follows the committee vote (vote winner: Risk parity; 6 of 6 ballots counted).

I allocate 100% to Risk parity, the committee's clear first choice (rank 1; 5 first-place votes; 20 Borda points; top peer score 7.4). It is the only eligible candidate that simultaneously meets the volatility band (8.55% vs 8-12%), the real-return target (3.55% vs CPI+3-4%), the 6% tracking-error cap (3.51%), and hard asset caps, while offering the best diversification (11.7 effective bets; largest holding US Treasuries 27%). Its only soft-target miss is a marginal -27% unseen-2008 drawdown versus -25% - far better than Max entropy (-36.9%) and Equal weight (-36.6%), which also carry the highest CVaR (7.77% and 7.71%). Risk parity's backtest drawdown is -14.4% and its 2016-26 drawdown is -14.1%, and its method backtest is identical under neutral and our forecasts, showing forecast robustness. Its 26.7% Treasuries, 13.8% IG, 7.3% commodities and 9.2% gold fit the macro view (high starting yields; inflation-sensitive real assets). Max Sharpe and Min CVaR are ineligible (CRO reject: concentration and stress failures). I considered blending in Min variance for its better drawdown (-20.1%) and CVaR (3.84%), but it falls below the volatility band (6.16%) and real-return floor (3.28%) and is concentrated (2.2 effective bets; 35% Treasuries), so it weakens rather than strengthens the policy fit. Per the CRO condition, we will enforce an explicit drawdown limit and treat 3.55% real return (the low end of the target) as acceptable.

## Final weights

| Asset | Final | 60/40 | Active | Expected return (10y) | Confidence |
|---|---|---|---|---|---|
| US_TREASURY | 26.7% | 25.0% | +1.7% | 5.4% | high |
| US_IG | 13.8% | 15.0% | -1.2% | 6.0% | high |
| GOLD | 9.2% | 0.0% | +9.2% | 0.2% | medium |
| US_HY | 8.5% | 0.0% | +8.5% | 5.9% | high |
| COMMODITIES | 7.3% | 0.0% | +7.3% | 4.9% | medium |
| US_LARGE_CAP | 5.8% | 45.0% | -39.2% | 5.9% | medium |
| INTL_DEVELOPED | 5.4% | 10.0% | -4.6% | 6.4% | medium |
| US_VALUE | 5.1% | 0.0% | +5.1% | 7.2% | medium |
| US_GROWTH | 5.0% | 0.0% | +5.0% | 5.2% | medium |
| US_SMALL_CAP | 4.6% | 0.0% | +4.6% | 6.7% | low |
| REITS | 4.5% | 0.0% | +4.5% | 6.7% | medium |
| EM | 4.1% | 5.0% | -0.9% | 6.9% | medium |

| Group | Final | 60/40 |
|---|---|---|
| US stocks | 20.5% | 45.0% |
| Intl + EM stocks | 9.5% | 15.0% |
| Treasuries | 26.7% | 25.0% |
| Credit | 22.3% | 15.0% |
| Real assets | 21.0% | 0.0% |
| Cash | 0.0% | 0.0% |

## Against the investment policy

| Measure | Final | 60/40 | Policy | Met? |
|---|---|---|---|---|
| Expected return (nominal) | 5.99% | 6.28% |  |  |
| Expected real return | 3.55% | 3.83% | CPI + 3% to 4% (soft) | yes |
| Volatility | 8.55% | 10.49% | 8% to 12% (soft) | yes |
| Worst drawdown, unseen periods | -27.0% | -34.7% | -25% (soft) | **no** |
| Tracking error vs 60/40 | 3.51% | 0.00% | <= 6% (hard) | yes |
| Sharpe ratio | 0.25 | 0.25 |  |  |
| Avg loss in worst 5% of months | 5.6% | 6.9% |  |  |
| Effective bets | 11.7 | 2.1 |  |  |

Hard rules (long-only, fully invested, asset caps, equity 30-70%, bonds 20-60%, tracking error): **all pass**.
Soft targets missed: max_drawdown (out-of-sample stress).

## Crash tests on months the portfolio was not built from

| Test | Final: return | Final: max drawdown | 60/40: return | 60/40: max drawdown |
|---|---|---|---|---|
| 2008 crisis, built on Jul 2009 – Aug 2026 only | -6.1% | -27.0% | -17.1% | -34.7% |
| Sep 2016 – Aug 2026, built on May 2007 – Aug 2016 only | +119.8% | -14.1% | +143.1% | -17.8% |

## Macro backdrop

Regime: expansion (confidence low). expansion 27%, late cycle 26%, recession 23%, recovery 24%.

The economy shows modestly positive growth with improving momentum, but inflation is running hot while policy remains loose and financial conditions are easy. This mix supports an expansion regime, though confidence is low because the probabilities are close across regimes. Over a 10‑year horizon, high starting yields make Treasuries and investment‑grade bonds attractive, while commodities benefit from inflation pressure; equities and most other assets are best kept neutral given offsetting forces.

## How the committee got here

| Rank | Portfolio | Borda points | 1st-place votes | Avg score | CRO verdict | In final |
|---|---|---|---|---|---|---|
| 1 | Risk parity | 20 | 5 | 7.4 | approve with conditions | 100% |
| 2 | Max entropy | 14 | 1 | 5.4 | approve with conditions | 0% |
| 3 | Min variance | 11 | 0 | 5.2 | approve with conditions | 0% |
| 4 | Equal weight | 9 | 0 | 4.6 | approve with conditions | 0% |
| 5 | Min CVaR | 4 | 0 | 3.4 | reject | 0% |
| 6 | Max Sharpe | 2 | 0 | 3.2 | reject | 0% |

CRO conditions on the portfolios held:
- **Risk parity**: Enforce explicit drawdown limit; confirm return target is achievable or formally accept lower real return.

## Main risks

1) Tail/drawdown risk: Risk parity still breaches the -25% soft drawdown target (-27% in unseen 2008), and with low regime confidence and a 23% recession probability a 2008-style stress could test capital. 2) Return is at the low end: 3.55% real is only the bottom of CPI+3-4%, leaving little margin if inflation or yields surprise. 3) Interest-rate/inflation sensitivity: 26.7% Treasuries plus 9.2% gold and 7.3% commodities can underperform if growth persists and rates rise, partly offset by credit and equity exposure.

## Strongest argument against

The strongest case against is to blend in or switch to Min variance, the only eligible candidate that actually satisfies the -25% drawdown target (-20.1% unseen 2008) with the best CVaR (3.84%), or to Max entropy/Equal weight for higher real returns (3.92%/3.75%). Critics will say accepting a -27% drawdown and a 3.55% low-end real return settles for weak capital protection and weak return when a drawdown-compliant alternative exists.

## What would change our mind

A verified drawdown-control overlay (for example a trend or volatility trigger, or an options hedge) that brings Risk parity's expected stress drawdown inside -25% without pushing volatility below 8%, or new evidence that inflation and rate risks are receding so regime confidence rises and Max entropy's higher return is worth its -36.9% stress drawdown. Conversely, a confirmed recession signal or a backtest showing Risk parity breaching -25% in-sample would push us toward Min variance or an explicit hedge.

## Monitoring between reviews

Full review quarterly. Between reviews: rebalance if any asset drifts more than 5 points from target; flag a risk review at -15% from the peak; move to the Min Variance portfolio at -20%, and return once the loss has recovered to -10%.

Today's readings (drawdown and realised volatility replay these weights over the last 36 months):

| Check | Limit | Reading | Status |
|---|---|---|---|
| Hard rules (caps, groups, tracking error) | all pass | all pass | ok |
| Largest drift from target | <= 5% | 0.0% | ok |
| Drawdown from peak (review) | > -15% | 0.0% | ok |
| Drawdown from peak (de-risk) | > -20% | 0.0% | ok |
| Expected volatility | 8% to 12% | 8.6% | ok |
| Realised volatility, last 12 months | 8% to 12% | 6.5% | **outside band** |
| Tracking error vs benchmark | <= 6% (warn at 5%) | 3.5% | ok |

_All numbers in this memo are computed in code from the capital market assumptions and the return history. Only the reasoning text is written by the AI._
