# Board memo: strategic asset allocation

As of 2026-09-30. Horizon 10 years. Outlook: bounded CMA (judged by nvidia/nemotron-3.5-super-vl:free, bounded judge, one call per asset (13/13 succeeded)).

## Decision

**100% Risk parity.**

Decided by: CIO agent (judged by nvidia/nemotron-3.5-super-vl:free (hosted, openrouter, 60s, 7857 in / 6159 out tokens) [backup used: assigned google/gemma-4-31b-it:free failed: openrouter rate limit reached — wait a minute and retry (free tiers are limited)]). This follows the committee vote (vote winner: Risk parity; 5 of 5 ballots counted).

Committee models (mixed): CRO NVIDIA Nemotron; reviewers Equal weight NVIDIA Nemotron; Risk parity Baidu ERNIE; Min variance NVIDIA Nemotron; Max Sharpe NVIDIA Nemotron; Min CVaR Baidu ERNIE; CIO NVIDIA Nemotron. The CIO call fell back to the single-model setup.

Allocate 100% to Risk parity. It won the committee vote (rank 1, 12 Borda points, 4 first-place votes, highest peer score 7.25) and is the only candidate whose 2010-26 backtest is identical under neutral and our forecasts (7.33% return, 7.82% vol, max drawdown -14.4%), which matters because regime confidence is low and probabilities are spread across expansion/late-cycle/recession/recovery. It satisfies every hard rule (long-only, tracking error 3.51% vs the 6% cap, no holding above the 35% cap; largest holding US Treasury 26.7%), sits inside the volatility band (8.55%), delivers expected real return 3.55% within CPI+3-4% (bottom edge), has the strongest viable diversification (11.7 effective bets, no dominant sector), CVaR 5.63% better than the 60/40's 6.91%, and its 21% real assets plus 26.7% Treasuries fit the inflationary-expansion macro view. Its only soft-target miss is the unseen-2008 stress drawdown of -27%, just 2 points beyond the -25% soft target, while all in-sample and 2016-26/COVID/2022 replays are well inside (-10.9% COVID, -10% 2022). The CRO's condition (confirm drawdown tolerance) is accepted by this allocation. The others fail harder: Min variance is below the vol band (6.16%) and return target (3.28% real) with only 2.2 effective bets; Equal weight and Max Sharpe breach -25% drawdown severely (-36.6% and -37.3%); Min CVaR is concentrated (1.7 effective bets, EM 35%) with tracking error 5.57% against a 6% hard limit and a -25.5% stress drawdown.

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
| 1 | Risk parity | 12 | 4 | 7.25 | approve with conditions | 100% |
| 2 | Min variance | 8 | 0 | 6.5 | approve with conditions | 0% |
| 3 | Equal weight | 5 | 1 | 5.25 | approve with conditions | 0% |
| 4 | Min CVaR | 5 | 0 | 4.75 | approve with conditions | 0% |
| 5 | Max Sharpe | 0 | 0 | 3.75 | approve with conditions | 0% |

CRO conditions on the portfolios held:
- **Risk parity**: Confirm drawdown tolerance with the investment committee; consider a modest return-seeking tilt if the real-return target is prioritized.

## Main risks

(1) Stress drawdown: unseen-2008 max drawdown of -27% slightly breaches the -25% soft target, so a 2008-style shock tests committee tolerance. (2) Thin real-return margin: expected real return of 3.55% is at the bottom edge of CPI+3-4%; higher inflation or optimistic return forecasts could push the real target out of reach. (3) Interest-rate exposure: 26.7% US Treasuries plus 22.3% credit means rising yields could hurt, partly offset by high starting yields.

## Strongest argument against

Putting 100% in one construction method concentrates method risk, and Risk parity is not perfect: it accepts a known drawdown breach (-27% vs -25%) and offers the thinnest real-return margin (3.55%) among candidates inside the volatility band. A blend could add crash protection (Min variance, -20.1% stress drawdown) or higher expected return (Equal weight/Max Sharpe, 3.75-4.56% real), but those bring worse drawdowns, concentration, tracking-error headroom, or volatility below the 8% floor, so no blend cleanly improves the overall profile.

## What would change our mind

If the CRO/committee rules the -27% stress drawdown unacceptable, shift part of the allocation to Min variance (best stress drawdown -20.1%) while watching the 8% volatility floor, or add a drawdown-control overlay. If inflation proves persistent and real return is prioritized over drawdown, tilt toward Equal weight/Max Sharpe only after capping equity/credit and adding drawdown controls. If regime confidence firms into late-cycle or recession, reduce Treasury/credit duration and raise real assets/commodities. If Min CVaR's tracking error breaches 6% in monthly monitoring or EM concentration causes stress losses, it remains at 0.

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
