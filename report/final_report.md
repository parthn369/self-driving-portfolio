---
title: "The Self-Driving Portfolio: An AI Committee for Strategic Asset Allocation"
subtitle: "Practice of Quantitative and Computational Finance, Final Project Report"
author: "Parth (GT ID 904083413)"
date: "December 2026"
---

## Abstract

I built a pipeline in which a team of language-model agents sets a 10-year asset allocation across 13 asset classes. The design follows one rule: the AI makes judgment calls, and Python computes every number and enforces every policy limit. A macro agent reads the business cycle, 13 judge agents decide how much to trust each forecasting method, code builds the 10-year outlook and five candidate portfolios, a risk officer agent screens them, five manager agents review each other blind and vote, and a CIO agent picks the final mix and writes a board memo. The committee chose 100% risk parity: 3.55% expected real return, 8.55% volatility, 3.51% tracking error and 11.7 effective bets. The decision did not change when the committee was rerun with three model families or with an extra candidate proposed by a researcher agent. In a quarterly walk-forward replay from July 2010 to August 2026, risk parity earned 7.3% a year with the smallest worst drop of any method (-14.4%), but trailed a 60/40 portfolio on return. Of eight extensions I tested, two were kept. The main lesson is that agents can run the full allocation process, provided code does the maths, and that simple, forecast-free construction held up better than the clever alternatives.

## 1. Introduction

Strategic asset allocation decides how a long-term portfolio is split across asset classes. It is usually done by a committee: analysts forecast returns for each asset class, someone builds candidate portfolios, the committee debates them and a chief investment officer signs off. The process is slow, hard to repeat the same way every quarter, and the reasoning behind the final decision is often lost.

Ang, Azimbayev and Kim (2026) propose replacing that committee with AI agents. This project adapts their idea into a working pipeline with my own asset universe, my own investment policy, free language models and several additions: monitoring rules, a mixed-model test and a researcher agent that proposes new portfolio methods.

The question I set out to answer is simple: can a committee of AI agents choose a sensible long-term allocation, and does the choice hold up when tested? Answering it required solving a practical problem first. Language models are good at weighing evidence and explaining a decision, but they are unreliable with numbers. In an early test, one model returned exactly 6.00% as the expected return for five different assets. So the system is split: agents choose between options and explain why, and Python produces every forecast, weight and risk figure and checks every rule.

The rest of the report covers the data (Section 2), the investment policy (Section 3), the system (Section 4), the results (Section 5), the extensions I tested (Section 6), how I guarded against fooling myself (Section 7), limitations (Section 8) and future work (Section 9).

## 2. Data

The universe has 13 asset classes. Monthly total returns run to August or September 2026. Table 1 lists where each series comes from and when it starts.

| Asset | Source | Monthly data from |
|---|---|---|
| US large cap, small cap, value, growth | Kenneth French Data Library | 1926 |
| International developed (ex-US) | Kenneth French Data Library | 1990 |
| Emerging markets | Kenneth French Data Library | 1989 |
| US Treasuries | Treasury index, backfilled with an intermediate Treasury fund | 1991 |
| US investment grade | ICE BofA index (FRED), backfilled with an ETF before 2023 | 2002 |
| US high yield | ICE BofA index (FRED), backfilled with an ETF before 2023 | 2007 |
| REITs | US REIT index | 1972 |
| Gold | Gold price (month-end from 2004) | 1833 |
| Commodities | Investable commodity index fund (includes futures roll) | 2006 |
| Cash | One-month T-bill | 1926 |

: Table 1. Asset universe and data sources.

Three data problems needed fixing. First, FRED now serves only about three years of the ICE BofA credit indices, so I backfilled investment grade and high yield with ETF total returns, scaled to match the index volatility where the two overlap. Second, the original gold series was a monthly average price, which smooths returns (lag-1 autocorrelation of +0.27), so I switched to month-end prices. Third, the original commodity series was a spot index that leaves out the futures roll an investor actually earns, so I used an investable commodity fund from 2006.

The forecasting methods also need valuation and macro data: Robert Shiller's S&P 500 data (prices, dividends, earnings, CPI and CAPE back to 1871), Treasury yields, credit spreads, inflation, unemployment, industrial production, financial conditions indices and NBER recession dates from FRED. The long US history matters because it is the only way to backtest a 10-year forecast over more than a handful of independent periods.

## 3. Investment policy

Every agent works inside an investment policy statement (IPS) stored in a config file. The IPS separates hard constraints, which code never lets anyone break, from soft targets, which are aimed for and reported honestly when missed.

| Rule | Type | Value |
|---|---|---|
| Horizon | | 10 years, reviewed quarterly |
| Real return | Soft | CPI + 3-4% a year |
| Volatility | Soft | 8-12% a year |
| Maximum drawdown | Soft | -25% from peak |
| Long only, fully invested | Hard | No short selling, no leverage |
| Tracking error vs 60/40 | Hard | At most 6% |
| Equity / bond groups | Hard | Equities 30-70%, bonds 20-60% |
| Asset caps | Hard | 35% each; US large cap 45%; cash 15%; high yield, REITs, gold, commodities 10% |

: Table 2. Investment policy. The 60/40 benchmark is 45% US large cap, 10% international, 5% emerging markets, 25% Treasuries and 15% investment grade.

The 10-year horizon is deliberate. Starting valuations explain a meaningful share of 10-year equity returns and starting yields explain most of the next five years of bond returns, while almost nothing predicts returns over one to three years.

## 4. System design

Figure 1 shows the pipeline. Dark boxes are agents; light boxes are code. One full run makes about 21 model calls: 1 macro agent, 13 asset judges, 1 risk officer, 5 reviewers and 1 CIO.

![The pipeline. Agents (dark) make judgment calls; code (light) computes every number and enforces the hard rules.](figures/pipeline.png)

### 4.1 Macro agent

Code turns the macro data into four scores (growth, inflation, monetary policy and financial stress) and a probability for each phase of the cycle: expansion, late cycle, recession and recovery. The agent reads the scores and writes a regime call with its reasoning. As a check, the code-based regime flagged all 8 NBER recessions since 1970, labelled 86% of recession months correctly and had a 13% false-alarm rate. As of September 2026 the call was expansion with low confidence, because the four phases were all between 23% and 27% likely.

### 4.2 Forecasting methods and trust weights

Each asset has two to four forecasting methods, chosen to fit the asset. Equities use the CAPE earnings yield, a CAPE regression, an inverse Gordon (dividend) model, an equilibrium beta model and the historical premium. Bonds use the starting yield, yield minus expected credit loss and the historical premium. US small, value and growth are forecast relative to US large cap. REITs use dividend yield plus growth. Commodities use collateral return plus an expected excess return. Gold uses inflation plus a real return and a real-price reversion model. Cash uses the current T-bill and the average short rate implied by the yield curve.

Each method gets a starting trust weight from inverse mean squared error (Bates and Granger, 1969) in rolling 10-year backtests. Only 10-year outcomes that finished by April 2007 are used, so that 2007-2026 stays a genuine test period.

### 4.3 Asset judges

One judge agent per asset can move each method's trust weight by at most 0.15 from the backtest weight, and must give a reason. Code then combines the methods into the expected return, a 90% interval and a confidence label. I also built an AI-led mode in which the judge chooses freely and a tripwire flags large departures from the backtest (green, amber or red), with red flags sent to a challenge round. The main run uses the bounded mode because each move is small, explained and easy to audit. In the AI-led comparison, 10 assets were green, 2 amber and none red.

Code also enforces a few consistency rules after the judges. One example: US small, value and growth must stay within 1 percentage point of US large cap, because they are 0.92-0.95 correlated with it. This moved US value from 8.8% to 7.2%.

### 4.4 Candidate portfolios

Code builds five candidates, all inside the hard rules. Three use only risk estimates: equal weight (DeMiguel, Garlappi and Uppal, 2009), risk parity, where each asset contributes the same share of risk (Maillard, Roncalli and Teiletche, 2010), and minimum variance. Two also use the return forecasts: maximum Sharpe ratio (Markowitz, 1952) and minimum CVaR (Rockafellar and Uryasev, 2000). The forward covariance blends recent (exponentially weighted) and long-run volatilities and correlations, since volatility shocks fade within a year or two but correlation regimes last longer. It also leans toward high-inflation correlations when the macro agent reads inflation as elevated.

I measure diversification with effective bets, defined as one divided by the sum of squared risk contributions. With 13 assets it ranges from 1 (all risk in one asset) to 13 (risk spread perfectly evenly).

### 4.5 Risk officer, peer review and vote

The risk officer agent receives a code-built risk report for each candidate and gives a verdict: approve, approve with conditions, or reject. A rejection only stands if code backs it with a hard-rule breach or at least two red flags (for example, fewer than 3 effective bets). Then each of five manager agents, one per candidate, scores and ranks the other four without seeing which manager built which portfolio, and never ranks its own. Code counts the ballots with a Borda count (3, 2, 1 and 0 points), so the maximum is 12. The reviewers run on three model families (NVIDIA Nemotron, Baidu ERNIE and Google Gemma) so they do not share one model's blind spots.

### 4.6 CIO, board memo and monitoring

The CIO agent sees the vote, the risk officer's verdicts and all the numbers, and chooses the final mix. It may blend candidates. Code re-checks the result against every hard rule and writes all numbers into the board memo; the agent writes only the reasoning. The CIO also sets monitoring rules that code enforces between quarterly reviews: rebalance if any asset drifts more than 5 points, flag a risk review at -15% from the peak, move to the minimum variance portfolio at -20%, and move back once the loss recovers to -10%.

### 4.7 Fallbacks

Every agent has a fallback, so a failed call never stops the pipeline. If a judge fails, the backtest weights are used (this happened once, for US large cap in the AI-led run). If the CIO fails, the Borda points become the weights. If the CIO's mix breaks a hard rule, the vote winner is held. Each model answer comes back in a fixed format that code validates before use, and a chain of backup models takes over when one is unavailable.

## 5. Results

### 5.1 The 10-year outlook

Table 3 shows the capital market assumptions as of 30 September 2026. The striking feature is that bonds now offer about as much as stocks. Treasuries are expected to return 5.4% and investment grade 6.0%, while US large caps are expected to return only 5.9% because they are expensive, with a CAPE near 40. Value, small caps and emerging markets look better at around 7%. Gold is near zero because its real price is about 3.3 times its long-run median.

| Asset | Expected return | Real | Volatility | Confidence |
|---|---|---|---|---|
| US large cap | 5.9% | 3.5% | 16.2% | medium |
| US small cap | 6.7% | 4.2% | 21.1% | low |
| US value | 7.2% | 4.8% | 19.5% | medium |
| US growth | 5.2% | 2.8% | 19.6% | medium |
| International developed | 6.4% | 4.0% | 16.9% | medium |
| Emerging markets | 6.9% | 4.4% | 23.6% | medium |
| US Treasuries | 5.4% | 3.0% | 4.9% | high |
| US investment grade | 6.0% | 3.6% | 6.1% | high |
| US high yield | 5.9% | 3.4% | 8.8% | high |
| REITs | 6.7% | 4.3% | 18.4% | medium |
| Gold | 0.2% | -2.2% | 17.4% | medium |
| Commodities | 4.9% | 2.5% | 18.6% | medium |
| Cash | 4.1% | 1.7% | 0.9% | high |
| 60/40 benchmark | 6.3% | 3.8% | 10.5% | |

: Table 3. Capital market assumptions, 10-year horizon, nominal unless stated. Expected inflation is 2.4%.

The judges' reasoning was sensible and consistent. Almost every judge cut the weight on the historical premium, because long-run averages include valuation gains that are unlikely to repeat from today's prices, and almost every judge declined to use the low-confidence macro call to change the weights, because regime calls have not reliably predicted returns.

### 5.2 Candidate portfolios

| Portfolio | Real return | Volatility | Effective bets | Tracking error | Unseen 2008 drawdown |
|---|---|---|---|---|---|
| Equal weight | 3.75% | 11.2% | 9.5 | 2.8% | -36.6% |
| Risk parity | 3.55% | 8.6% | 11.7 | 3.5% | -27.0% |
| Min variance | 3.28% | 6.2% | 2.2 | 4.8% | -20.1% |
| Max Sharpe | 4.56% | 10.5% | 2.5 | 2.5% | -37.3% |
| Min CVaR | 3.83% | 10.5% | 1.7 | 5.6% | -25.5% |
| 60/40 benchmark | 3.83% | 10.5% | 2.1 | 0.0% | -34.7% |

: Table 4. Today's candidates. "Unseen 2008" means the portfolio was built from July 2009 - August 2026 data only and then run through May 2007 - June 2009.

![Candidate portfolios by asset group (weights in %).](figures/today_weights.png)

No candidate meets every goal (Table 4 and Figure 2). Risk parity spreads its holdings across everything and equal weight holds 7.7% of each asset, while the three optimised portfolios put 27-35% into one or two assets. Only minimum variance stays inside the -25% drawdown limit in the unseen 2008 test, but its volatility of 6.2% is below the 8-12% band. Equal weight looks diversified but its risk is not: stocks cause about 71% of its swings, while Treasuries and cash together contribute less than 1%. Maximum Sharpe has the best expected return on paper but holds only 2.5 effective bets.

### 5.3 The committee's decision

| Rank | Portfolio | Borda points | First places | Avg. score (of 10) | Risk officer |
|---|---|---|---|---|---|
| 1 | Risk parity | 12 | 4 | 7.0 | approve with conditions |
| 2 | Min variance | 8 | 0 | 5.75 | approve with conditions |
| 3 | Equal weight | 7 | 1 | 5.25 | approve with conditions |
| 4 | Max Sharpe | 1 | 0 | 3.5 | approve with conditions |
| 5 | Min CVaR | 2 | 0 | 3.5 | reject |

: Table 5. Risk officer verdicts and the vote (main run). Risk parity received the maximum 12 points; the fifth ballot was its own manager's, which cannot vote for it. A rejected portfolio ranks last whatever its points.

The risk officer rejected minimum CVaR for concentration (four red flags; it held 35% in emerging markets and had 1.7 effective bets) and approved risk parity on condition that a drawdown-control rule be put in place. Risk parity then won the vote with the maximum possible points.

The CIO followed the vote and allocated 100% to risk parity. Its stated reasons were that risk parity is the most diversified candidate and that its weights do not depend on the return forecasts, which matters when regime confidence is low. It considered and rejected blending in minimum variance (volatility below the band, 35% Treasuries, 2.2 effective bets) and equal weight or maximum Sharpe (unseen 2008 losses of -36.6% and -37.3%). It turned the risk officer's condition into the monitoring rules described in Section 4.6.

| Measure | Final portfolio | 60/40 | Policy | Met |
|---|---|---|---|---|
| Expected real return | 3.55% | 3.83% | CPI + 3-4% | Yes |
| Volatility | 8.55% | 10.49% | 8-12% | Yes |
| Unseen 2008 drawdown | -27.0% | -34.7% | -25% | No, small miss |
| Tracking error | 3.51% | 0.00% | at most 6% | Yes |
| Effective bets | 11.7 | 2.1 | | |
| Hard rules | all pass | | | Yes |

: Table 6. The final portfolio against the policy.

The final mix is about 30% stocks, 49% bonds and credit, and 21% real assets. The largest holdings are Treasuries (26.7%), investment grade (13.8%), gold (9.2%), high yield (8.5%) and commodities (7.3%); each of the six stock assets is 4-6%. The memo reports the one soft-target miss openly instead of forcing it away.

### 5.4 Does the answer depend on the model?

I reran the committee twice more: once with the reviewers spread across three model families, and once with a sixth candidate proposed by the researcher agent (Section 6). Risk parity received the maximum points in every run, and the CIO chose 100% risk parity every time. What changed between runs was the order below first place. Even on the same model, the risk officer rejected minimum CVaR in one run and approved it in another. My reading is that the top of the vote is stable and the rest is noise, so only the winner should be trusted.

### 5.5 Walk-forward replay, July 2010 - August 2026

The AI committee cannot be replayed historically: it would take over a thousand model calls, and the models already know how 2010-2026 turned out. What can be replayed is the construction methods. I rebuilt every portfolio each quarter from July 2010 to August 2026 using only data available at the time, with an exponentially weighted covariance (36-month half-life) and 10 basis points of trading cost per unit of turnover.

| Method | Return / yr | Real / yr | Volatility | Sharpe | Worst drop | Turnover / yr |
|---|---|---|---|---|---|---|
| Equal weight | 8.8% | 5.9% | 9.9% | 0.76 | -16.9% | 16% |
| Risk parity | 7.3% | 4.5% | 7.8% | 0.76 | -14.4% | 33% |
| Min variance | 6.2% | 3.4% | 5.6% | 0.86 | -15.9% | 31% |
| Max Sharpe | 7.7% | 4.9% | 9.1% | 0.71 | -15.0% | 37% |
| Min CVaR | 8.2% | 5.4% | 9.5% | 0.73 | -18.2% | 65% |
| 60/40 benchmark | 9.4% | 6.5% | 9.3% | 0.86 | -17.9% | 13% |

: Table 7. Walk-forward replay. Max Sharpe and min CVaR use a neutral return assumption here (cash + 0.30 times volatility); with point-in-time forecasts they did no better (Sharpe 0.69 and 0.72).

![Growth of $1 in the walk-forward replay, quarterly rebalancing, 10 bp costs.](figures/backtest_growth.png)

Risk parity had the smallest worst drop of any method (-14.4%) and met the real-return goal, but it trailed the 60/40 by about 2 percentage points a year (Table 7, Figure 3). The reason is clear from its holdings: it held about 6% in US large caps against the 60/40's 45%, and 2010-2026 was the best run for US large caps on record. In 2022, when stocks and bonds fell together, risk parity and equal weight each lost 9.9% and the 60/40 lost 11.9%.

The replay also shows why maximum Sharpe lost the vote. It has the highest Sharpe ratio on paper (0.32 against 0.25 for risk parity) because it is built to maximise exactly that number from the forecasts. Out of sample it had the lowest realised Sharpe of the five methods. Optimisers turn small forecast errors into large positions (Michaud, 1989), and with 2.5 effective bets there is little to absorb those errors. Using my point-in-time forecasts instead of the neutral assumption made it slightly worse, not better.

### 5.6 Crash tests on data the portfolios never saw

Two tests build each portfolio from one period and run it through another. The unseen 2008 test (Table 4) builds from July 2009 - August 2026 and runs through May 2007 - June 2009; risk parity lost 27.0% at worst, against 34.7% for the 60/40. The forward test builds from May 2007 - August 2016 only, using the forecasts available in August 2016, and runs through September 2016 - August 2026, which includes 2020 and 2022. Risk parity returned 8.2% a year with a worst drop of -14.1%. Maximum Sharpe and minimum CVaR returned 7.8% and 8.1% a year with a worst drop of -17.3%; equal weight and the 60/40 returned 9.5% and 9.3% with worst drops near -18%; minimum variance returned 6.1% with the smallest drop (-13.1%).

## 6. Extensions tested

I tested eight further ideas, one notebook each. For every idea I wrote down the reason and the pass rule before running it, and I report the failures as well as the successes.

| Idea | Research basis | Why I tried it | Result | Kept |
|---|---|---|---|---|
| Risk floor | Markowitz (1952) | Optimisers sat below the 8-12% volatility goal (7.9% in the replay) | Now inside the band, at about 10% | Yes |
| Monitoring rules | Grossman and Zhou (1993) | The risk officer's drawdown condition was not enforced | Unseen 2008 loss -27.0% to -25.5%, at a cost of 2.4 points of return; never triggered in 2010-26 | Yes |
| Regime tilt | Chava, Hsu and Zeng (2020) | Assets behave differently above and below trend | The economy read "below trend" every month 2009-25, so it became one fixed bet, not timing | No |
| Similar months | Chen, Hoberg and Zhang (2025) | Learn from the past months most like today | Better forecasts, but the signal jumped month to month: turnover 3-4 times higher, return 0.5-1.8% a year lower | No |
| Black-Litterman | Black and Litterman (1992) | Tame extreme positions | Positions no less extreme; turnover 52% to 148% a year, return 0.5% a year lower | No |
| Trend tilt | Moskowitz, Ooi and Pedersen (2012) | Assets that rose tend to keep rising | +0.2% a year, within noise, for double the turnover | No |
| Min CVaR, 20% cap | Jagannathan and Ma (2003) | Fix its concentration | Still relied on a few assets: 3.2 effective bets | No |
| Researcher agent | Bera and Park (2008) | Fill a gap in the five methods | Near copy of equal weight; lost 36.9% in unseen 2008, so the CIO gave it 0% | No |

: Table 8. Eight extensions and what happened.

The similar-months result is the most interesting one. Choosing the 25 past months whose macro state was closest to today did produce better return forecasts by the usual out-of-sample test (Welch and Goyal, 2008). But the forecasts changed so much from one month to the next that the portfolios traded heavily, and the trading cost more than the better forecasts earned. A forecast can be more accurate and still not be more useful.

The researcher agent was designed to look for what the five methods miss and propose a sixth. Two choices kept it honest. It chooses from a library of methods I coded (maximum diversification, hierarchical risk parity, inverse volatility and maximum entropy), so no AI-written code enters the pipeline, and it never sees the candidates' scores, so it has to argue from the gap rather than from the results. It picked maximum entropy. Every weight came out close to equal weight's 7.7%, so in practice it added a second equal-weight portfolio. The committee ranked it second of six, but the CIO gave it nothing because of its unseen 2008 loss. The pass rule set before the run was not met, so it was not adopted.

## 7. Guarding against fooling myself

Four guards run through the project.

**No peeking.** Trust weights use only outcomes that finished by April 2007, and the replay forecasts use only data known at each date. Late in the project I found that the forward crash test was using today's forecasts for the 2016 build. I fixed it so the forward test uses the forecast made at the end of the build window, and reran everything. Risk parity did not change, because it uses no forecasts. Maximum Sharpe's forward return rose from +102% to +113% in total and its worst drop moved from -16.0% to -17.3%. None of the conclusions changed.

**No cherry-picking.** I tried about 20 variants in total. Each had a reason written down before the test, and the failures are reported in Section 6 alongside the successes.

**Six layers of checks.** Hard rules in code, the code-built risk report, the risk officer, the blind vote, the CIO's final check by code, and the monitoring rules between reviews.

**Code checks the AI's words.** The CIO's prose slipped twice. For example, it described risk parity's crash loss as the best, when minimum variance's was smaller (-20.1% against -27.0%). Neither slip changed the decision, but both show why code writes every number in the memo and the agent writes only the reasoning.

## 8. Limitations

There is one test period, and it was an unusually good one for US large caps, which flatters any portfolio that holds a lot of them and penalises one that does not. The AI committee itself cannot be backtested, for the reasons in Section 5.5, so the replay tests the construction methods rather than the agents. Free models vary between runs and can change without notice; retries and backup models handle outages, but the answers are not perfectly repeatable. Finally, even with US data from 1871, 10-year outcomes give only about 7-10 independent decades, so the accuracy estimates behind the trust weights are fuzzy.

## 9. Future work

Portfolio construction has changed little in decades, and my own results suggest why: markets are close to efficient, so a cleverer formula rarely adds return. Most of the room left is in lower costs, lower taxes, better behaviour in a crisis and better decisions. Four open problems seem worth working on: risk parity that adapts when stocks and bonds fall together, as they did in 2022; balancing crash risk rather than everyday volatility; aiming at the client's real goal (for example, "can we still pay for this in 2040?") instead of a volatility band; and agents that read text such as Fed minutes and earnings calls, not just numbers.

For this system specifically, the next steps are agents that remember past calls and learn from their mistakes, a red-team agent whose only job is to break the chosen portfolio, and one committee tailored to each client. Leverage is another option: professional risk parity funds borrow to reach a higher risk level. My policy rules out borrowing, and a quick check at 1.3 times leverage only matched equal weight's return, with a deeper worst drop (-18.7%).

## 10. Conclusion

A committee of AI agents can run the whole strategic allocation process end to end, from reading the economy to writing the board memo, as long as code does the maths and enforces the rules. Given that structure, the committee chose robustness: risk parity meets the client's goals with smaller losses, at the cost of return over a period that favoured US large caps. The choice was stable across models and candidates. And the broader lesson from the eight extensions is that cleverer forecasts and extra agents did not produce better portfolios. Simple held up.

## References

Ang, A., Azimbayev, N. and Kim, A. (2026). The Self-Driving Portfolio: Agentic Architecture for Institutional Asset Management. arXiv:2604.02279.

Bates, J. M. and Granger, C. W. J. (1969). The combination of forecasts. Operational Research Quarterly, 20(4), 451-468.

Bera, A. K. and Park, S. Y. (2008). Optimal portfolio diversification using the maximum entropy principle. Econometric Reviews, 27(4-6), 484-512.

Black, F. and Litterman, R. (1992). Global portfolio optimization. Financial Analysts Journal, 48(5), 28-43.

Chava, S., Hsu, A. and Zeng, L. (2020). Does history repeat itself? Business cycle and industry returns. Journal of Monetary Economics, 116, 201-218.

Chen, Hoberg and Zhang (2025). Working paper.

Choueifaty, Y. and Coignard, Y. (2008). Toward maximum diversification. Journal of Portfolio Management, 35(1), 40-51.

DeMiguel, V., Garlappi, L. and Uppal, R. (2009). Optimal versus naive diversification: How inefficient is the 1/N portfolio strategy? Review of Financial Studies, 22(5), 1915-1953.

Grossman, S. J. and Zhou, Z. (1993). Optimal investment strategies for controlling drawdowns. Mathematical Finance, 3(3), 241-276.

Jagannathan, R. and Ma, T. (2003). Risk reduction in large portfolios: Why imposing the wrong constraints helps. Journal of Finance, 58(4), 1651-1683.

Kirby, C. and Ostdiek, B. (2012). It's all in the timing: Simple active portfolio strategies that outperform naive diversification. Journal of Financial and Quantitative Analysis, 47(2), 437-467.

López de Prado, M. (2016). Building diversified portfolios that outperform out of sample. Journal of Portfolio Management, 42(4), 59-69.

Maillard, S., Roncalli, T. and Teiletche, J. (2010). The properties of equally weighted risk contribution portfolios. Journal of Portfolio Management, 36(4), 60-70.

Markowitz, H. (1952). Portfolio selection. Journal of Finance, 7(1), 77-91.

Michaud, R. O. (1989). The Markowitz optimization enigma: Is "optimized" optimal? Financial Analysts Journal, 45(1), 31-42.

Moskowitz, T. J., Ooi, Y. H. and Pedersen, L. H. (2012). Time series momentum. Journal of Financial Economics, 104(2), 228-250.

Rockafellar, R. T. and Uryasev, S. (2000). Optimization of conditional value-at-risk. Journal of Risk, 2(3), 21-41.

Welch, I. and Goyal, A. (2008). A comprehensive look at the empirical performance of equity premium prediction. Review of Financial Studies, 21(4), 1455-1508.

Data: Kenneth French Data Library; Robert Shiller, online stock market data; Federal Reserve Bank of St. Louis (FRED); NBER business cycle dates.

## Author contributions (CRediT)

Parth: Conceptualization, Methodology, Software, Validation, Formal analysis, Investigation, Resources, Data curation, Writing - original draft, Writing - review and editing, Visualization, Project administration.

Code and data: https://github.com/parthn369/self-driving-portfolio
