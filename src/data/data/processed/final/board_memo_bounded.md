# Board memo: strategic asset allocation

As of 2026-09-30. Horizon 10 years. Outlook: bounded CMA (judged by nvidia/nemotron-3.5-super-vl:free, bounded judge, one call per asset (13/13 succeeded)).

## Decision

**100% Risk parity.**

Decided by: CIO agent (judged by nvidia/nemotron-3.5-super-vl:free (hosted, openrouter, 68s, 7549 in / 7436 out tokens)). This follows the committee vote (vote winner: Risk parity; 5 of 5 ballots counted).

Allocate 100 percent to Risk parity. It is the committee's clear choice (rank 1, 12 Borda points, 4 first-place votes, top peer score 7.0) and the best fit for a 10-year horizon with low regime confidence: most diversified (11.7 effective bets, largest holding US Treasuries 27 percent, no asset above about 27 percent), volatility 8.55 percent inside the 8-12 percent band, tracking error 3.51 percent well under the 6 percent hard cap, no hard-rule violations, and the best out-of-sample 2016-26 crash drawdown (-14.1 percent) plus a mild 2010-26 backtest (-14.4 percent max drawdown, 7.82 percent vol, 0.76 Sharpe). Expected real return 3.55 percent is inside CPI+3-4 percent though at the low end, and the unseen-2008 drawdown of -27 percent marginally breaches the -25 percent soft target. I accept the CRO conditions: install a drawdown-control rule, monitor real return, and tilt toward return-seeking assets if it persists below 3 percent. I did not blend in Min variance (vol 6.16 percent below band, 35 percent Treasuries, 2.2 effective bets), Equal weight (2008 drawdown -36.6 percent, CVaR 7.71 percent), or Max Sharpe (2008 drawdown -37.3 percent, 35 percent US IG, 2.5 effective bets), because each adds concentration or tail risk without a reliable drawdown fix.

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
| 1 | Risk parity | 12 | 4 | 7.0 | approve with conditions | 100% |
| 2 | Min variance | 8 | 0 | 5.75 | approve with conditions | 0% |
| 3 | Equal weight | 7 | 1 | 5.25 | approve with conditions | 0% |
| 4 | Max Sharpe | 1 | 0 | 3.5 | approve with conditions | 0% |
| 5 | Min CVaR | 2 | 0 | 3.5 | reject | 0% |

CRO conditions on the portfolios held:
- **Risk parity**: Install a drawdown control rule; monitor real return and tilt toward return-seeking assets if persistently below 3%.

## Main risks

1) Drawdown and tail risk: unseen-2008 stress is -27 percent, just outside the -25 percent soft target, so a 2008-style shock tests the drawdown-control rule. 2) Real-return shortfall: 3.55 percent real is at the low end of CPI+3-4 percent; higher inflation or weaker-than-forecast returns could leave compounding below target over 10 years. 3) Regime and forecast risk: macro confidence is low (regime probabilities 23 to 27 percent), and the sizable Treasury and credit mix could underperform if inflation persists or growth shocks hit equities and credit together; diversification across 11.7 effective bets is the main buffer.

## Strongest argument against

The strongest case against 100 percent Risk parity is that it accepts a soft-target breach (-27 percent versus -25 percent in unseen 2008) for only 3.55 percent expected real return, meaning little return compensation for the drawdown risk. Min variance is the only candidate with a 2008 drawdown inside the limit (-20.1 percent) and the lowest CVaR (3.84 percent), so a critic would argue for allocating to Min variance or blending it in to protect capital, accepting its below-band volatility (6.16 percent) and Treasury concentration as a lesser evil than breaching the drawdown soft target.

## What would change our mind

We would reduce or exit Risk parity if: 1) the drawdown-control rule is not implemented or backtested to keep stress drawdowns at or above -25 percent; 2) updated forecasts put expected real return persistently below 3 percent, triggering the CRO tilt condition, or inflation expectations rise materially; 3) regime confidence hardens into late-cycle or recession, favoring less duration and credit and more real assets; or 4) Min variance is resubmitted with volatility raised into the 8-12 percent band and Treasury concentration diversified, making it a credible crash-protection blend. Any hard-rule violation in the code re-check, such as tracking error above 6 percent, an asset-cap breach, or a long-only breach, would also force reallocation.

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
