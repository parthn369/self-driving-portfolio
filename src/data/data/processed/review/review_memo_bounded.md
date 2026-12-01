# Portfolio review (bounded outlook)

Ballots counted: 5 of 5. CRO: judged by nvidia/nemotron-3.5-super-vl:free (hosted, openrouter, 39s, 4282 in / 5541 out tokens).

| Rank | Portfolio | Borda points | 1st-place votes | Avg score | CRO verdict |
|---|---|---|---|---|---|
| 1 | Risk parity | 12 | 4 | 7.0 | approve with conditions |
| 2 | Min variance | 8 | 0 | 5.75 | approve with conditions |
| 3 | Equal weight | 7 | 1 | 5.25 | approve with conditions |
| 4 | Max Sharpe | 1 | 0 | 3.5 | approve with conditions |
| 5 | Min CVaR | 2 | 0 | 3.5 | reject |

## CRO

Approve four portfolios with conditions; reject Min CVaR for extreme concentration and no tracking-error headroom.

- **Equal weight** — approve with conditions: Unseen 2008 crash max drawdown -36.6% breaches the -25% soft target (worse than benchmark -34.7%); CVaR 7.71% exceeds benchmark 6.91%. Conditions: Add a drawdown trigger (e.g., de-risk at -15% DD) and cap equity/growth allocation; review CVaR vs benchmark before funding.
- **Risk parity** — approve with conditions: Unseen 2008 crash max drawdown -27% breaches the -25% soft target; expected real return 3.55% sits at the low end of the CPI+3-4% target. Conditions: Install a drawdown control rule; monitor real return and tilt toward return-seeking assets if persistently below 3%.
- **Min variance** — approve with conditions: Volatility 6.16% is below the 8-12% band; only 2.2 effective bets with 35% concentrated in US Treasuries. Conditions: Raise the risk budget to bring volatility into band; diversify the Treasury concentration before approval.
- **Max Sharpe** — approve with conditions: Unseen 2008 crash max drawdown -37.3% is the worst of all candidates and breaches -25%; concentrated 2.5 effective bets with 35% in US_IG. Conditions: Impose a strict drawdown limit and reduce single-sector credit concentration.
- **Min CVaR** — reject: 35% EM single-asset concentration with only 1.7 effective bets; tracking error 5.57% leaves almost no headroom vs the 6% hard limit; 2008 crash drawdown -25.5% breaches the soft target. Conditions: Rejected: reduce EM concentration, increase effective bets, and restore tracking-error headroom before resubmission.

## Red flags from code

- **Equal weight**: misses soft target: max_drawdown (out-of-sample stress)
- **Risk parity**: misses soft target: max_drawdown (out-of-sample stress)
- **Min variance**: concentrated: 2.2 effective bets; US_LARGE_CAP is 27% of the portfolio; misses soft target: volatility_band
- **Max Sharpe**: concentrated: 2.5 effective bets; US_IG is 35% of the portfolio; misses soft target: max_drawdown (out-of-sample stress)
- **Min CVaR**: concentrated: 1.7 effective bets; EM is 35% of the portfolio; tracking error 5.6% close to the 6% limit; misses soft target: max_drawdown (out-of-sample stress)
- **60/40 benchmark**: concentrated: 2.1 effective bets; US_LARGE_CAP is 45% of the portfolio; misses soft target: max_drawdown (out-of-sample stress)

## Peer reviews

### Reviewed by Equal weight
Ranking: Risk parity > Min variance > Min CVaR > Max Sharpe
- **Risk parity** (7/10) — + Most diversified candidate with 11.7 effective bets and no single asset above 27%, plus low tracking error (3.51%) and the best 2016-26 crash drawdown (-14.1%) among the equity-heavy portfolios. — − Unseen 2008 crash max drawdown of -27% breaches the -25% soft target, and expected real return of 3.55% sits at the low end of the CPI+3-4% range.
- **Min CVaR** (4/10) — + Expected real return of 3.83% meets the CPI+3-4% target and volatility of 10.49% sits inside the 8-12% band. — − Only 1.7 effective bets with 35% in EM and 35% in Treasuries; tracking error of 5.57% leaves almost no headroom vs the 6% limit, and 2008 drawdown of -25.5% breaches the soft target.
- **Min variance** (6/10) — + Best crash resilience with a -20.1% unseen 2008 max drawdown (inside the -25% limit) and the lowest CVaR (3.84%), built with a simple, low-turnover mix. — − Volatility of 6.16% is below the 8-12% band, and only 2.2 effective bets with 35% concentrated in US Treasuries.
- **Max Sharpe** (3/10) — + Highest expected real return at 4.56% and low tracking error (2.53%) with a simple four-asset construction. — − Worst crash test of all candidates: unseen 2008 max drawdown of -37.3%, far breaching the -25% soft target, with only 2.5 effective bets and 35% concentrated in US_IG.

### Reviewed by Risk parity
Ranking: Equal weight > Min variance > Max Sharpe > Min CVaR
- **Min variance** (5/10) — + Controls losses best: -20.1% max drawdown in unseen 2008 stress and only 3.84% CVaR, with tracking error 4.76% well inside the 6% limit. — − Volatility 6.16% is below the 8-12% band and expected real return 3.28% sits at the lower edge, while only 2.2 effective bets and 35% in US Treasuries leave it rate-exposed and unlikely to compound to CPI+3-4% over 10 years.
- **Min CVaR** (3/10) — + Hits the return and volatility targets (expected real return 3.83%, volatility 10.49%) and improves on benchmark CVaR (5.47% vs 6.91%). — − Extreme concentration: 35% in EM with only 1.7 effective bets, unseen 2008 drawdown -25.5% breaches the -25% soft target, and tracking error 5.57% leaves almost no headroom versus the 6% cap.
- **Equal weight** (6/10) — + Best risk balance: 9.5 effective bets, no holding above ~8%, 23.1% real assets, and return/volatility/tracking error (6.2%, 11.21%, 2.8%) all within policy bands. — − Crash protection is poor: unseen 2008 max drawdown -36.6% breaches -25% and is worse than the benchmark (-34.7%), with CVaR 7.71% above the benchmark's 6.91%.
- **Max Sharpe** (4/10) — + Highest expected real return (4.56%) and Sharpe (0.32) with low tracking error (2.53%). — − Worst crash test of the group: unseen 2008 max drawdown -37.3% breaches -25%, zero real assets, and only 2.5 effective bets with 35% concentrated in US_IG.

### Reviewed by Min variance
Ranking: Risk parity > Equal weight > Min CVaR > Max Sharpe
- **Risk parity** (7/10) — + Most diversified and calmest option: 11.7 effective bets, 8.55% volatility, and 5.63% CVaR, all better than the benchmark, with a 3.51% tracking error well inside the limit. — − Unseen 2008 crash max drawdown of -27% breaches the -25% soft target, and expected real return of 3.55% sits at the low end of the CPI+3-4% range.
- **Min CVaR** (3/10) — + Meets the real return target (3.83%) and showed the best COVID replay resilience (-7.7% drawdown). — − Extremely concentrated with only 1.7 effective bets and 35% in EM, plus tracking error of 5.57% leaves almost no headroom versus the 6% hard limit.
- **Max Sharpe** (3/10) — + Highest expected real return (4.56%) and low tracking error (2.53%). — − Worst 2008 crash drawdown of all candidates at -37.3%, far breaching the -25% soft target, with only 2.5 effective bets and 35% in US_IG.
- **Equal weight** (5/10) — + Broad diversification (9.5 effective bets, no holding above 7.7%) and expected real return of 3.75% falls within the CPI+3-4% target. — − Unseen 2008 max drawdown of -36.6% is worse than the benchmark (-34.7%), and CVaR of 7.71% is the highest of all portfolios.

### Reviewed by Max Sharpe
Ranking: Risk parity > Min variance > Equal weight > Min CVaR
- **Risk parity** (7/10) — + Broadest diversification (11.7 effective bets) with volatility 8.55% inside the 8-12% band and tracking error only 3.51%. — − Unseen 2008 crash max drawdown -27.0% breaches the -25% soft target, and expected real return 3.55% sits at the low end of CPI+3-4%.
- **Min CVaR** (4/10) — + Expected return 6.28% and real return 3.83% match the benchmark and fall inside the CPI+3-4% target, with low CVaR 5.47%. — − Only 1.7 effective bets with 35% in EM; tracking error 5.57% leaves almost no headroom vs the 6% limit, and 2008 drawdown -25.5% breaches the soft target (CRO verdict: reject).
- **Min variance** (6/10) — + Best crash resilience with 2008 max drawdown -20.1% (inside the -25% limit) and lowest CVaR 3.84%; backtest Sharpe 0.86 matches the benchmark. — − Volatility 6.16% is below the 8-12% band, and only 2.2 effective bets with 35% concentrated in US Treasuries.
- **Equal weight** (5/10) — + Expected return 6.2% (real 3.75%) inside target, volatility 11.21% inside band, tracking error 2.8%, 9.5 effective bets, and best backtest return 8.8%. — − Unseen 2008 crash max drawdown -36.6% is the worst of all portfolios and breaches the -25% soft target; CVaR 7.71% exceeds the benchmark 6.91%.

### Reviewed by Min CVaR
Ranking: Risk parity > Min variance > Equal weight > Max Sharpe
- **Max Sharpe** (4/10) — + Expected real return of 4.56% fits the CPI+3-4% target with volatility at 10.49% (inside the 8-12% band) and low tracking error of 2.53%. — − Unseen 2008 crash max drawdown of -37.3% is the worst of all candidates and far breaches the -25% soft target, with only 2.5 effective bets and 35% concentrated in US_IG.
- **Equal weight** (5/10) — + Strong diversification with 9.5 effective bets and no dominant holding, while volatility of 11.21% and tracking error of 2.8% stay within policy bands. — − Unseen 2008 max drawdown of -36.6% breaches the -25% soft target and is worse than the benchmark's -34.7%, with CVaR of 7.71% above the benchmark's 6.91%.
- **Min variance** (6/10) — + Best crash behaviour of the group: unseen 2008 max drawdown of -20.1% is the only candidate inside the -25% soft target, and CVaR of 3.84% is well below the benchmark's 6.91%. — − Volatility of 6.16% falls below the 8-12% policy band and the portfolio holds only 2.2 effective bets with 35% concentrated in US Treasuries.
- **Risk parity** (7/10) — + Best diversification with 11.7 effective bets, volatility of 8.55% inside the 8-12% band, and CVaR of 5.63% better than the benchmark's 6.91%. — − Unseen 2008 max drawdown of -27% still breaches the -25% soft target, and expected real return of 3.55% sits at the low end of the CPI+3-4% target.

