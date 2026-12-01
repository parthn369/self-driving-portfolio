# Portfolio review (bounded outlook)

Ballots counted: 5 of 5. CRO: judged by nvidia/nemotron-3.5-super-vl:free (hosted, openrouter, 19s, 4282 in / 3336 out tokens).

| Rank | Portfolio | Borda points | 1st-place votes | Avg score | CRO verdict |
|---|---|---|---|---|---|
| 1 | Risk parity | 12 | 4 | 7.25 | approve with conditions |
| 2 | Min variance | 8 | 0 | 6.5 | approve with conditions |
| 3 | Equal weight | 5 | 1 | 5.25 | approve with conditions |
| 4 | Min CVaR | 5 | 0 | 4.75 | approve with conditions |
| 5 | Max Sharpe | 0 | 0 | 3.75 | approve with conditions |
## Committee models

CRO: NVIDIA Nemotron. Reviewers: Equal weight NVIDIA Nemotron; Risk parity Baidu ERNIE; Min variance NVIDIA Nemotron; Max Sharpe NVIDIA Nemotron; Min CVaR Baidu ERNIE.
Reviewer ballots came from Baidu ERNIE, NVIDIA Nemotron models.


## CRO

All five candidates satisfy the hard rules (long-only, TE <= 6%, asset caps) but each misses at least one soft target. None warrant outright rejection; Max Sharpe and Min CVaR need the most stringent conditions due to severe drawdown stress and concentration/TE headroom, respectively.

- **Equal weight** — approve with conditions: Unseen 2008 max drawdown -36.6% breaches the -25% soft target; CVaR 7.71% is above the 60/40 benchmark's 6.91%. Conditions: Add a drawdown-control overlay or reduce equity/real-asset exposure before funding; re-evaluate if 2008-style stress is unacceptable.
- **Risk parity** — approve with conditions: Unseen 2008 max drawdown -27% slightly breaches the -25% soft target; expected real return 3.55% sits at the bottom edge of the CPI+3-4% range. Conditions: Confirm drawdown tolerance with the investment committee; consider a modest return-seeking tilt if the real-return target is prioritized.
- **Min variance** — approve with conditions: Volatility 6.16% is below the 8-12% band; only 2.2 effective bets, with US Treasury 35% and US Large Cap 27%. Conditions: Raise risk allocation to reach at least 8% volatility; diversify beyond the two dominant holdings.
- **Max Sharpe** — approve with conditions: Unseen 2008 max drawdown -37.3% severely breaches the -25% soft target; only 2.5 effective bets with US_IG at 35%. Conditions: Require a drawdown-mitigation overlay or position limits before approval; reduce single-sector concentration.
- **Min CVaR** — approve with conditions: EM is 35% of the portfolio with only 1.7 effective bets; tracking error 5.57% is close to the 6% hard limit. Conditions: Impose an EM position cap; monitor tracking error monthly to ensure it remains under 6%.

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
- **Risk parity** (7/10) — + Highly diversified with 11.7 effective bets, tracking error of just 3.51%, and a backtest identical under neutral and our forecasts (7.33% return, 7.82% vol), so it does not depend on forecast accuracy. — − Unseen 2008 max drawdown of -27% breaches the -25% soft target, and expected real return of 3.55% sits at the bottom edge of the CPI+3-4% range.
- **Min variance** (6/10) — + Best crash resilience with unseen 2008 max drawdown of -20.1% and COVID replay of -6.9%, plus a backtest identical under neutral and our forecasts (6.23% return, 5.57% vol), showing forecast robustness. — − Volatility of 6.16% is below the 8-12% band and only 2.2 effective bets, with US Treasuries at 35% and US Large Cap at 27%, leaving it under-diversified and likely underpowered for the return objective.
- **Min CVaR** (4/10) — + Expected real return of 3.83% meets the CPI+3-4% target with volatility of 10.49% inside the 8-12% band, and CVaR of 5.47% is better than the benchmark. — − Only 1.7 effective bets with EM at 35%, tracking error of 5.57% close to the 6% limit, and unseen 2008 max drawdown of -25.5% breaches the -25% soft target.
- **Max Sharpe** (3/10) — + Highest expected real return at 4.56% with low tracking error of 2.53% and a Sharpe of 0.32 above the benchmark. — − Unseen 2008 max drawdown of -37.3% severely breaches the -25% soft target, only 2.5 effective bets with US_IG at 35%, and the backtest worsens under our forecasts (vol 9.06% to 9.84%, drawdown -15.0% to -17.2%), showing forecast sensitivity.

### Reviewed by Risk parity
Ranking: Equal weight > Min variance > Min CVaR > Max Sharpe
- **Equal weight** (8/10) — + Best diversification: 9.5 effective bets, no holding above 8%, real assets 23.1%, expected real return 3.75% and volatility 11.21% within the 8-12% band. — − Unseen 2008 max drawdown -36.6% breaches the -25% target and CVaR 7.71% is worse than the 60/40 benchmark's 6.91%.
- **Min variance** (7/10) — + Best crash resilience: unseen 2008 drawdown -20.1%, CVaR 3.84%, and backtest Sharpe 0.86. — − Volatility 6.16% is below the 8-12% band and only 2.2 effective bets, with 35% US Treasuries and 27.4% US large cap.
- **Min CVaR** (6/10) — + Meets return and risk targets: expected real return 3.83%, volatility 10.49%, and tracking error 5.57% under the 6% limit. — − EM is 35% with only 1.7 effective bets; unseen 2008 drawdown -25.5% breaches -25% and tracking error 5.57% is near the limit.
- **Max Sharpe** (5/10) — + Highest expected return 7.03% (real 4.56%), Sharpe 0.32, volatility 10.49%, and tracking error 2.53%. — − Unseen 2008 max drawdown -37.3% severely breaches -25%, with only 2.5 effective bets, 35% US IG, and no real assets.

### Reviewed by Min variance
Ranking: Risk parity > Min CVaR > Equal weight > Max Sharpe
- **Risk parity** (7/10) — + Best diversification (11.7 effective bets) and lowest volatility (8.55%) with the best tail risk (CVaR 5.63%), making it the calmest option. — − Unseen 2008 max drawdown of -27% breaches the -25% soft target, and expected real return of 3.55% sits at the bottom edge of the CPI+3-4% range.
- **Min CVaR** (4/10) — + Meets the real return target exactly (3.83%) and shows the best COVID resilience (-7.7% replay) with CVaR (5.47%) better than the 60/40. — − Extremely concentrated with only 1.7 effective bets and a 35% EM weight; unseen 2008 drawdown of -25.5% still breaches the -25% soft target and tracking error is 5.57%, near the 6% limit.
- **Max Sharpe** (2/10) — + Highest expected real return (4.56%) and best Sharpe ratio (0.32) with low tracking error (2.53%). — − Unseen 2008 max drawdown of -37.3% severely breaches the -25% soft target, only 2.5 effective bets with US_IG at 35%, and the backtest deteriorates under our forecasts (vol up to 9.84%, MDD to -17.2%).
- **Equal weight** (3/10) — + Completely robust to forecast error (identical backtest under neutral and our forecasts) and broadly diversified across 13 assets (9.5 effective bets). — − Worst tail risk among candidates—CVaR of 7.71% above the 60/40 benchmark and unseen 2008 max drawdown of -36.6% severely breaches the -25% soft target.

### Reviewed by Max Sharpe
Ranking: Risk parity > Min variance > Min CVaR > Equal weight
- **Risk parity** (7/10) — + Most diversified candidate with 11.7 effective bets and a 3.51% tracking error, while volatility of 8.55% sits inside the 8-12% band and CVaR of 5.63% is well below the 60/40's 6.91%. — − Unseen 2008 max drawdown of -27% breaches the -25% soft target, and expected real return of 3.55% is at the bottom edge of the CPI+3-4% range.
- **Min CVaR** (5/10) — + Expected return of 6.28% and expected real return of 3.83% match the benchmark and fall inside the CPI+3-4% target, with CVaR of 5.47% better than the 60/40. — − Only 1.7 effective bets with EM at 35% creates severe concentration; unseen 2008 max drawdown of -25.5% breaches the -25% soft target and tracking error of 5.57% is close to the 6% limit.
- **Min variance** (6/10) — + Best crash resilience of the candidates: unseen 2008 max drawdown of -20.1% is the only one inside the -25% limit, CVaR is 3.84% (lowest), and Sharpe of 0.27 is highest. — − Volatility of 6.16% is below the 8-12% band, expected real return of 3.28% is below CPI+3-4%, and only 2.2 effective bets leaves it concentrated in Treasuries and US large cap.
- **Equal weight** (4/10) — + Expected return of 6.2% and real return of 3.75% meet policy targets, volatility of 11.21% is inside the band, tracking error is just 2.8%, and 9.5 effective bets with no dominant holding provide broad diversification. — − Unseen 2008 max drawdown of -36.6% severely breaches the -25% soft target, CVaR of 7.71% is the worst of all portfolios and above the 60/40's 6.91%, and Sharpe of 0.23 is the lowest.

### Reviewed by Min CVaR
Ranking: Risk parity > Min variance > Equal weight > Max Sharpe
- **Risk parity** (8/10) — + Best diversification with 11.7 effective bets, 21.0% real assets and 9.2% gold; volatility 8.55% and tracking error 3.51% are within policy, and CVaR 5.63% beats the 60/40 benchmark's 6.91%. — − Unseen 2008 max drawdown of -27.0% still breaches the -25% soft target, and expected real return of 3.55% sits at the bottom edge of the CPI+3-4% range.
- **Min variance** (7/10) — + Best crash protection: unseen 2008 drawdown -20.1%, 2016-26 drawdown -13.1%, COVID replay -6.9%, and CVaR 3.84% are all better than the 60/40 benchmark and inside the -25% drawdown limit. — − Volatility of 6.16% is below the 8-12% policy band, and with only 2.2 effective bets plus 35.0% US Treasuries and 27.4% US large cap, diversification and expected real return (3.28%) are weak.
- **Equal weight** (6/10) — + Strong diversification with 9.5 effective bets, no holding above 8%, 23.1% real assets and 7.7% cash; expected real return 3.75% and volatility 11.21% are within policy. — − Crash behavior is poor: unseen 2008 max drawdown -36.6% and CVaR 7.71% are worse than the 60/40 benchmark's 6.91%, with a COVID replay drawdown of -16.4%.
- **Max Sharpe** (5/10) — + Highest expected real return at 4.56% with volatility 10.49% and tracking error 2.53% inside policy; CVaR 6.82% is slightly better than 60/40 and the 2016-26 drawdown of -16.0% beats the benchmark's -17.8%. — − Severe crash risk and concentration: unseen 2008 max drawdown -37.3% breaches the -25% soft target, with only 2.5 effective bets and US_IG at 35.0%.

