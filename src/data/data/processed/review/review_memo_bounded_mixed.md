# Portfolio review (bounded outlook)

Ballots counted: 5 of 5. CRO: judged by nvidia/nemotron-3.5-super-vl:free (hosted, openrouter, 25s, 4282 in / 2568 out tokens).

| Rank | Portfolio | Borda points | 1st-place votes | Avg score | CRO verdict |
|---|---|---|---|---|---|
| 1 | Risk parity | 12 | 4 | 7.25 | approve with conditions |
| 2 | Min CVaR | 8 | 1 | 5.5 | approve with conditions |
| 3 | Min variance | 7 | 0 | 6.0 | approve with conditions |
| 4 | Equal weight | 3 | 0 | 5.0 | approve with conditions |
| 5 | Max Sharpe | 0 | 0 | 4.25 | approve with conditions |
## Committee models

CRO: NVIDIA Nemotron. Reviewers: Equal weight NVIDIA Nemotron; Risk parity Baidu ERNIE; Min variance NVIDIA Nemotron; Max Sharpe NVIDIA Nemotron; Min CVaR Baidu ERNIE.
Reviewer ballots came from Baidu ERNIE, NVIDIA Nemotron models.
Backup (single-model setup) used for: equal_weight, max_sharpe.


## CRO

All five candidates pass hard rules (long-only, TE <= 6%, asset caps) but each misses at least one soft target; approve all with conditions, reject none.

- **Equal weight** — approve with conditions: 2008 max drawdown -36.6% breaches -25% soft target; CVaR 7.71% above benchmark 6.91%; expected real return 3.75% at lower end of CPI+3-4% target. Conditions: Add drawdown controls or reduce equity/real-asset exposure; monitor tail loss versus benchmark.
- **Risk parity** — approve with conditions: 2008 max drawdown -27% breaches -25% soft target; expected real return 3.55% below CPI+4% upper target; vol 8.55% inside band but leaves little upside buffer. Conditions: Implement drawdown mitigation; confirm real-return objective over 10-year horizon.
- **Min variance** — approve with conditions: Volatility 6.16% below 8% minimum band; expected real return 3.28% below CPI+3% lower target; concentrated 2.2 effective bets with US_Large_Cap 27%. Conditions: Increase risk assets to meet 8% vol and return targets; diversify beyond Treasuries and US large cap.
- **Max Sharpe** — approve with conditions: 2008 max drawdown -37.3% well beyond -25% soft target; concentrated 2.5 effective bets with US_IG 35%; in-sample 2022 replay -9.6% masks stress. Conditions: Cap credit concentration and add drawdown protection before approval.
- **Min CVaR** — approve with conditions: EM 35% single-asset concentration; effective bets only 1.7; tracking error 5.57% close to 6% hard limit; 2008 drawdown -25.5% breaches soft target. Conditions: Reduce EM weight and raise effective bets; maintain TE headroom below 6%.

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
- **Risk parity** (7/10) — + Best diversification of the four with 11.7 effective bets and a 27% Treasury largest holding; volatility 8.55% is inside the 8-12% band and tracking error is only 3.51%. — − Unseen 2008 crash test max drawdown of -27% breaches the -25% soft target, and expected real return of 3.55% is below the CPI+4% upper target.
- **Min CVaR** (5/10) — + Expected real return of 3.83% sits squarely in the CPI+3-4% target and volatility of 10.49% is within the 8-12% band. — − Only 1.7 effective bets with a 35% EM weight; unseen 2008 drawdown of -25.5% breaches the -25% soft target and tracking error is 5.57%, close to the 6% limit.
- **Min variance** (6/10) — + Best crash resilience: unseen 2008 max drawdown of -20.1% is inside the -25% limit and CVaR is the lowest at 3.84%. — − Volatility of 6.16% is below the 8% minimum band and expected real return of 3.28% is at the lower edge of the CPI+3-4% range; only 2.2 effective bets.
- **Max Sharpe** (4/10) — + Low tracking error of 2.53% and the highest expected return at 7.03% (real 4.56%). — − Unseen 2008 max drawdown of -37.3% far exceeds the -25% soft target; concentrated with only 2.5 effective bets and US_IG at 35%.

### Reviewed by Risk parity
Ranking: Min CVaR > Min variance > Equal weight > Max Sharpe
- **Min variance** (6/10) — + Best crash resilience: unseen 2008 max drawdown -20.1% is inside the -25% limit, with CVaR 3.84% and 2016-26 drawdown -13.1%. — − Volatility 6.16% is below the 8-12% policy band, expected real return 3.28% is at the low end, and only 2.2 effective bets with 35% Treasuries and 27.4% US large cap.
- **Min CVaR** (7/10) — + Expected real return 3.83% and volatility 10.49% are within policy, while the unseen 2008 drawdown of -25.5% is only 0.5pp beyond -25% and CVaR 5.47% is below the 6.91% benchmark. — − EM is 35% of assets with only 1.7 effective bets, and tracking error 5.57% is close to the 6% limit.
- **Equal weight** (6/10) — + Best diversification: 9.5 effective bets, largest holding 8%, real assets 23.1%, volatility 11.21% and expected real return 3.75% within policy. — − Unseen 2008 max drawdown -36.6% and CVaR 7.71% show severe tail risk, breaching the -25% drawdown target and exceeding benchmark tail loss.
- **Max Sharpe** (5/10) — + Highest expected return 7.03% and real return 4.56%, with Sharpe 0.32 and CVaR 6.82% slightly below the 6.91% benchmark. — − Unseen 2008 max drawdown -37.3%, US_IG 35% concentration, no real assets, and only 2.5 effective bets.

### Reviewed by Min variance
Ranking: Risk parity > Min CVaR > Equal weight > Max Sharpe
- **Risk parity** (7/10) — + Most diversified (11.7 effective bets) with the lowest volatility (8.55%) and best tail-risk metrics (CVaR 5.63%), plus the mildest 2016-26 drawdown (-14.1%). — − 2008 max drawdown -27% breaches the -25% soft target, and expected real return 3.55% falls below the CPI+4% upper target.
- **Min CVaR** (5/10) — + Expected real return 3.83% meets the CPI+3-4% target at 10.49% volatility, with CVaR 5.47% better than the benchmark. — − Extremely concentrated (1.7 effective bets; EM 35%), tracking error 5.57% close to the 6% limit, and 2008 drawdown -25.5% breaches the soft target.
- **Max Sharpe** (3/10) — + Highest expected return (7.03%) and real return (4.56%) with low tracking error (2.53%). — − 2008 max drawdown -37.3% is the worst of all candidates and far beyond -25%; only 2.5 effective bets with US_IG 35%.
- **Equal weight** (4/10) — + Broad equal-weight diversification (9.5 effective bets) with no dominant holding and tracking error comfortably inside the limit (2.8%). — − 2008 max drawdown -36.6% breaches the soft target badly, and CVaR 7.71% is the worst of the group.

### Reviewed by Max Sharpe
Ranking: Risk parity > Min CVaR > Min variance > Equal weight
- **Risk parity** (7/10) — + Highly diversified with 11.7 effective bets, volatility 8.55% inside the 8-12% band, expected real return 3.55% within CPI+3-4%, and tracking error only 3.51%. — − Unseen 2008 max drawdown -27% breaches the -25% soft target, and expected real return 3.55% is below the CPI+4% upper target.
- **Min CVaR** (5/10) — + Expected real return 3.83% fits the CPI+3-4% target and volatility 10.49% is inside the 8-12% band, with a neutral backtest return of 8.24%. — − Extremely concentrated: EM is 35% of the portfolio with only 1.7 effective bets, tracking error 5.57% is close to the 6% limit, and unseen 2008 drawdown -25.5% breaches the soft target.
- **Min variance** (5/10) — + Best crash protection: unseen 2008 max drawdown -20.1% and COVID replay -6.9% are the mildest among candidates, with CVaR 3.84% well below the benchmark. — − Misses policy return and risk targets: expected real return 3.28% is below CPI+3% and volatility 6.16% is under the 8% minimum band, with only 2.2 effective bets.
- **Equal weight** (4/10) — + Broadly diversified at 9.5 effective bets with no dominant holding, tracking error only 2.80%, and the highest neutral backtest return at 8.8%. — − Unseen 2008 max drawdown -36.6% is the worst of the group and far breaches the -25% soft target; CVaR 7.71% exceeds the benchmark's 6.91% and Sharpe 0.23 trails the benchmark.

### Reviewed by Min CVaR
Ranking: Risk parity > Min variance > Equal weight > Max Sharpe
- **Max Sharpe** (5/10) — + Highest expected real return at 4.56% and CVaR of 6.82% is slightly better than the 60/40 benchmark's 6.91%, with volatility 10.49% inside the 8-12% band and tracking error 2.53%. — − Unseen 2008 max drawdown of -37.3% is far beyond the -25% target, and concentration is high at 2.5 effective bets with US_IG at 35%.
- **Equal weight** (6/10) — + Broad diversification with 9.5 effective bets, 23.1% real assets, 7.7% cash, volatility 11.21% inside the band, expected real return 3.75% within target, and tracking error 2.8%. — − Tail loss is worse than the benchmark: CVaR 7.71% versus 6.91%, and unseen 2008 max drawdown -36.6% is far beyond -25%; expected real return is at the low end.
- **Min variance** (7/10) — + Best crash behaviour: CVaR 3.84% versus benchmark 6.91%, unseen 2008 max drawdown -20.1% inside -25%, and 2016-26 drawdown -13.1%; backtest Sharpe 0.86. — − Volatility 6.16% is below the 8% minimum band, concentration is high at 2.2 effective bets, and expected real return 3.28% is at the low end.
- **Risk parity** (8/10) — + Most diversified at 11.7 effective bets with 21.0% real assets, CVaR 5.63% below the benchmark's 6.91%, volatility 8.55% inside the band, expected real return 3.55% within target, and tracking error 3.51%. — − Unseen 2008 max drawdown of -27.0% just breaches the -25% soft target, and the portfolio holds no cash.

