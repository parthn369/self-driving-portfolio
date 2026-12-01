# Portfolio review (bounded outlook)

Ballots counted: 6 of 6. CRO: judged by nvidia/nemotron-3.5-super-vl:free (hosted, openrouter, 35s, 4939 in / 4278 out tokens).

| Rank | Portfolio | Borda points | 1st-place votes | Avg score | CRO verdict |
|---|---|---|---|---|---|
| 1 | Risk parity | 20 | 5 | 7.4 | approve with conditions |
| 2 | Max entropy | 14 | 1 | 5.4 | approve with conditions |
| 3 | Min variance | 11 | 0 | 5.2 | approve with conditions |
| 4 | Equal weight | 9 | 0 | 4.6 | approve with conditions |
| 5 | Min CVaR | 4 | 0 | 3.4 | reject |
| 6 | Max Sharpe | 2 | 0 | 3.2 | reject |
## Committee models

CRO: NVIDIA Nemotron. Reviewers: Equal weight NVIDIA Nemotron; Risk parity NVIDIA Nemotron; Min variance NVIDIA Nemotron; Max Sharpe NVIDIA Nemotron; Min CVaR NVIDIA Nemotron; Max entropy NVIDIA Nemotron.
All ballots came from one model family (single-model committee).


## CRO

Four candidates pass hard rules but miss drawdown soft targets; approve Equal weight, Risk parity, Min variance, and Max entropy with conditions. Reject Max Sharpe and Min CVaR for severe concentration and stress-drawdown failures.

- **Equal weight** — approve with conditions: 2008 unseen max drawdown -36.6% breaches -25% soft target; CVaR 7.71% exceeds benchmark 6.91%; in-sample COVID replay -16.4% Conditions: Add drawdown hedge or reduce risky-asset allocation; cap monthly CVaR at 8% and review stress results quarterly.
- **Risk parity** — approve with conditions: 2008 unseen max drawdown -27% slightly breaches -25% soft target; expected real return 3.55% at low end of CPI+3-4%; volatility 8.55% near lower band Conditions: Enforce explicit drawdown limit; confirm return target is achievable or formally accept lower real return.
- **Min variance** — approve with conditions: Volatility 6.16% below 8-12% band; concentrated 2.2 effective bets with US_Large_Cap 27%; expected real return 3.28% may not meet CPI+3-4% Conditions: Raise risk budget to bring volatility into 8-12% range or document lower-return mandate; monitor concentration.
- **Max Sharpe** — reject: 2008 unseen max drawdown -37.3% far beyond -25% soft target; concentrated 2.5 effective bets with US_IG 35%; in-sample COVID replay -15.7% Conditions: Rejected — no conditions.
- **Min CVaR** — reject: EM 35% single-asset concentration; effective bets only 1.7; tracking error 5.57% close to 6% hard limit; 2008 drawdown -25.5% breaches soft target Conditions: Rejected — no conditions.
- **Max entropy** — approve with conditions: 2008 unseen max drawdown -36.9% breaches -25% soft target; CVaR 7.77% highest among candidates; in-sample COVID replay -16.6% Conditions: Add drawdown protection/hedging; cap tail-loss exposure and review stress results quarterly.

## Red flags from code

- **Equal weight**: misses soft target: max_drawdown (out-of-sample stress)
- **Risk parity**: misses soft target: max_drawdown (out-of-sample stress)
- **Min variance**: concentrated: 2.2 effective bets; US_LARGE_CAP is 27% of the portfolio; misses soft target: volatility_band
- **Max Sharpe**: concentrated: 2.5 effective bets; US_IG is 35% of the portfolio; misses soft target: max_drawdown (out-of-sample stress)
- **Min CVaR**: concentrated: 1.7 effective bets; EM is 35% of the portfolio; tracking error 5.6% close to the 6% limit; misses soft target: max_drawdown (out-of-sample stress)
- **Max entropy**: misses soft target: max_drawdown (out-of-sample stress)
- **60/40 benchmark**: concentrated: 2.1 effective bets; US_LARGE_CAP is 45% of the portfolio; misses soft target: max_drawdown (out-of-sample stress)

## Peer reviews

### Reviewed by Equal weight
Ranking: Risk parity > Max entropy > Min variance > Min CVaR > Max Sharpe
- **Risk parity** (8/10) — + Most diversified candidate with 11.7 effective bets and no dominant holding (largest is US Treasuries at 27%), while keeping tracking error low at 3.51% and volatility inside the 8-12% band at 8.55%. — − Unseen 2008 crash test max drawdown of -27% breaches the -25% soft target, and expected real return of 3.55% is at the low end of CPI+3-4%.
- **Min CVaR** (3/10) — + Expected real return of 3.83% and volatility of 10.49% sit inside policy targets, with a solid neutral backtest return of 8.24%. — − Extremely concentrated with only 1.7 effective bets and a 35% EM single-asset weight; tracking error is 5.57%, close to the 6% limit, and unseen 2008 drawdown is -25.5%.
- **Min variance** (5/10) — + Very defensive with the best tail protection (CVaR 3.84%) and an unseen 2008 drawdown of just -20.1%, well inside the -25% limit. — − Volatility of 6.16% is below the 8-12% band and expected real return of 3.28% may not meet CPI+3-4%, with only 2.2 effective bets.
- **Max Sharpe** (2/10) — + Strong expected return profile (7.03% nominal, 4.56% real) and low tracking error of 2.53% with a reasonable Sharpe of 0.32. — − Unseen 2008 crash test max drawdown of -37.3% far exceeds the -25% soft target, and the portfolio is concentrated with only 2.5 effective bets and US_IG at 35%.
- **Max entropy** (6/10) — + Well-diversified across 13 assets with 9.3 effective bets and no holding above 9%, meeting return (3.92% real) and volatility (11.17%) targets with low tracking error of 2.65%. — − Unseen 2008 crash test max drawdown of -36.9% breaches the -25% soft target, and CVaR of 7.77% is the highest among candidates.

### Reviewed by Risk parity
Ranking: Max entropy > Equal weight > Min variance > Max Sharpe > Min CVaR
- **Max entropy** (6/10) — + Best diversification (9.3 effective bets, max holding 9%) with real return 3.92%, volatility 11.17%, and tracking error 2.65% all inside policy targets. — − 2008 unseen max drawdown of -36.9% breaches the -25% soft target, and CVaR of 7.77% is the highest among candidates.
- **Equal weight** (5/10) — + Maximum diversification (9.5 effective bets, equal 7.7% weights) with real return 3.75% in the CPI+3-4% range and tracking error only 2.8%. — − 2008 unseen max drawdown of -36.6% breaches the -25% soft target, and equal weighting still produces CVaR of 7.71% above the benchmark.
- **Min variance** (5/10) — + Lowest risk profile: 6.16% volatility, -20.1% 2008 drawdown, and 3.84% CVaR, with tracking error 4.76% inside the 6% limit. — − Volatility of 6.16% is below the 8-12% band and expected real return of 3.28% may miss CPI+3-4%, with only 2.2 effective bets.
- **Max Sharpe** (4/10) — + Highest expected return (7.03%) and real return (4.56%) with best Sharpe (0.32) and low tracking error (2.53%). — − US_IG is 35% with only 2.5 effective bets, zero real assets, and 2008 drawdown of -37.3% far beyond -25%.
- **Min CVaR** (3/10) — + Matches benchmark return (6.28%) and volatility (10.49%) with real return 3.83% in target and tracking error 5.57% just under the cap. — − EM is 35% of the portfolio with only 1.7 effective bets, and 2008 drawdown of -25.5% breaches the -25% soft target.

### Reviewed by Min variance
Ranking: Risk parity > Min CVaR > Max entropy > Equal weight > Max Sharpe
- **Risk parity** (7/10) — + Calmest and most diversified option: lowest volatility (8.55%), best 2016-26 drawdown (-14.1%), 11.7 effective bets, CVaR 5.63%, and tracking error 3.51% while meeting return and volatility bands. — − 2008 max drawdown of -27% slightly breaches the -25% soft target, and expected real return of 3.55% sits at the low end of the CPI+3-4% range.
- **Min CVaR** (5/10) — + Meets return (6.28%), volatility (10.49%), and tracking error (5.57%) targets with the best tail resilience of the concentrated portfolios—CVaR 5.47% and COVID drawdown only -7.7%. — − Extreme concentration: EM is 35% and effective bets only 1.7, while the 2008 max drawdown of -25.5% breaches the -25% capital-protection soft target.
- **Max entropy** (5/10) — + Well diversified (9.3 effective bets, largest holding just 9%) with low tracking error (2.65%) and expected returns on target (6.38% nominal, 3.92% real). — − Weak capital protection in stress: 2008 max drawdown -36.9%, COVID replay -16.6%, and the highest CVaR among candidates at 7.77%.
- **Equal weight** (4/10) — + Maximum forecast-error robustness through near-equal weighting (13 assets, 9.5 effective bets, largest holding 8%) with low tracking error (2.8%). — − Poor crisis performance despite diversification: 2008 max drawdown -36.6%, CVaR 7.71% above the benchmark, and COVID replay -16.4%.
- **Max Sharpe** (3/10) — + Highest expected return (7.03%) and real return (4.56%) with low tracking error (2.53%) and CVaR 6.82% slightly below the benchmark. — − Concentrated (2.5 effective bets, US_IG 35%) with the worst 2008 crash test at -37.3% and a -15.7% COVID replay, failing capital protection.

### Reviewed by Max Sharpe
Ranking: Risk parity > Max entropy > Min variance > Equal weight > Min CVaR
- **Max entropy** (6/10) — + Highly diversified with 9.3 effective bets and no holding above 9%, while keeping volatility at 11.17% inside the 8-12% band and tracking error low at 2.65%. — − 2008 unseen max drawdown of -36.9% far breaches the -25% limit, and CVaR of 7.77% is the highest among all candidates.
- **Min CVaR** (3/10) — + Strong recent stress resilience (COVID replay -7.7%, CVaR 5.47%) while matching the benchmark's expected return of 6.28%. — − Severely concentrated with only 1.7 effective bets and a 35% EM weight; 2008 drawdown of -25.5% breaches -25% and tracking error is 5.57%, close to the 6% cap.
- **Min variance** (5/10) — + Best crash protection with a -20.1% 2008 drawdown inside the -25% limit, lowest CVaR at 3.84%, and the highest backtest Sharpe of 0.86. — − Volatility of 6.16% falls below the 8-12% band and effective bets are just 2.2, leaving it under-diversified and potentially underpowered for the return objective.
- **Risk parity** (7/10) — + Best diversification at 11.7 effective bets, with volatility of 8.55% inside the band, tracking error of 3.51%, and the mildest backtest drawdown at -14.4%. — − 2008 unseen max drawdown of -27% slightly breaches the -25% soft target, and expected real return of 3.55% sits at the low end of the CPI+3-4% range.
- **Equal weight** (5/10) — + Broad equal-weight diversification (9.5 effective bets, largest holding 7.7%) with low tracking error of 2.8% and expected real return of 3.75%. — − 2008 unseen max drawdown of -36.6% severely breaches the -25% limit, and CVaR of 7.71% exceeds the benchmark's 6.91%.

### Reviewed by Min CVaR
Ranking: Risk parity > Min variance > Max entropy > Equal weight > Max Sharpe
- **Max Sharpe** (3/10) — + Expected real return of 4.56% clears the CPI+3-4% target with volatility 10.49% inside the 8-12% band and low tracking error of 2.53%. — − Unseen 2008 max drawdown of -37.3% breaches the -25% soft target and is worse than the 60/40 benchmark (-34.7%), with only 2.5 effective bets and US_IG concentrated at 35%.
- **Min variance** (6/10) — + Best crash resilience of the candidates: unseen 2008 max drawdown -20.1% (better than the 60/40's -34.7%) and the lowest CVaR at 3.84%. — − Expected real return 3.28% falls below the CPI+3-4% target and volatility 6.16% is below the 8-12% band.
- **Max entropy** (4/10) — + Well diversified with 9.3 effective bets, expected real return 3.92% inside CPI+3-4%, volatility 11.17% inside the band, and tracking error 2.65% under the 6% limit. — − Unseen 2008 max drawdown -36.9% breaches -25% and CVaR 7.77% is the highest of all candidates versus the benchmark's 6.91%.
- **Equal weight** (3/10) — + Broad diversification (9.5 effective bets, largest holding only ~8%) with expected real return 3.75% and volatility 11.21% inside policy bands. — − Unseen 2008 max drawdown -36.6% breaches -25% and CVaR 7.71% exceeds the benchmark 6.91%.
- **Risk parity** (7/10) — + Best crash behavior among diversified portfolios: unseen 2008 max drawdown -27.0% (only a slight breach of -25%), CVaR 5.63% below the benchmark 6.91%, and 11.7 effective bets. — − Unseen 2008 max drawdown -27.0% still slightly breaches the -25% soft target, and expected real return 3.55% sits at the low end of CPI+3-4%.

### Reviewed by Max entropy
Ranking: Risk parity > Equal weight > Min variance > Max Sharpe > Min CVaR
- **Risk parity** (8/10) — + Highest diversification at 11.7 effective bets while matching the 60/40's Sharpe ratio of 0.25, with tracking error of only 3.51% and CVaR of 5.63% below the benchmark. — − Unseen 2008 max drawdown of -27% breaches the -25% soft target, and expected real return of 3.55% is at the low end of CPI+3-4%.
- **Min CVaR** (3/10) — + Matches the 60/40's expected return, volatility, and Sharpe ratio of 0.25 exactly, with CVaR of 5.47% better than the benchmark. — − Only 1.7 effective bets with 35% concentrated in EM, tracking error of 5.57% near the 6% limit, and a CRO reject verdict.
- **Equal weight** (6/10) — + Broad diversification across 13 assets (9.5 effective bets) with expected return of 6.2% close to the 60/40 and low tracking error of 2.8%. — − Sharpe of 0.23 falls short of the 60/40's 0.25, and the unseen 2008 drawdown of -36.6% far breaches -25% with CVaR of 7.71% above the benchmark.
- **Min variance** (5/10) — + Sharpe of 0.27 exceeds the 60/40, with the best crash resilience (2008 drawdown -20.1%) and lowest CVaR of 3.84%. — − Volatility of 6.16% is below the 8-12% band, only 2.2 effective bets, and expected real return of 3.28% may not meet CPI+3-4%.
- **Max Sharpe** (4/10) — + Highest Sharpe ratio at 0.32 with strong expected return of 7.03% and low tracking error of 2.53%. — − Unseen 2008 drawdown of -37.3% is the worst of the group and far beyond -25%, with only 2.5 effective bets and 35% concentrated in US_IG.

