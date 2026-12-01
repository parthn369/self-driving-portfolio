# Speaker notes: Self-Driving Portfolio

About 13 minutes in total. Each slide: what to say, a few extra facts, and where the result comes from.


## 1. A Self-Driving Portfolio

**SAY (40 s)**  
Hi everyone. At the midterm I showed the data, the macro agent and the 10-year outlook. Today is the finished system: a committee of AI agents that forecasts 13 asset classes, builds portfolios, reviews them, votes, and has a CIO make the final call. One rule runs through it: the AI makes judgment calls, code computes every number.

**KEY POINTS**  
• 10-year (strategic) mix, reviewed every quarter. Not a trading strategy.  
• Our version: our own 13 assets and policy, free models, plus monitoring rules, a mixed-model test and a researcher agent.



## 2. Since the midterm: from an outlook to a decision

**SAY (40 s)**  
At the midterm I had the forecasting half: data, the macro agent, an AI judge per asset, the outlook, and five portfolio methods with a replay. Since then I built the decision half: a risk officer, blind peer review and a vote, and a CIO agent with a board memo and monitoring rules. Then I stress-tested the committee with different models and a new researcher agent. Today's question: can AI agents choose a long-term allocation, and does it hold up?

**KEY POINTS**  
• US stock data goes back to 1871; other assets start later.  
• The eight ideas were tested outside the main pipeline (slide 12).



## 3. The AI judges, the code computes

**SAY (60 s)**  
The whole system on one slide. Dark boxes are AI, light boxes are code. Top row forecasts: the macro agent reads the cycle, 13 judges decide how much to trust each forecasting method, and code builds the outlook. Bottom row decides: code builds five portfolios, the risk officer checks them, the managers review each other blind and vote, the CIO picks the mix, and code rechecks every rule. Why split it? Language models weigh evidence well but are bad at maths: in an early test one gave five assets exactly 6.00%.

**KEY POINTS**  
• Macro agent today: expansion, but low confidence (each phase about 23–27% likely).  
• A judge can move a trust weight by at most 0.15, and must give a reason.  
• Fallbacks: a judge fails → backtested weights; the CIO fails → vote points become the weights; a mix breaks a rule → hold the vote winner.

**FROM** build_cma (top row), then build_portfolios, review_portfolios, cio_memo.



## 4. Who decides what, and on which AI model

**SAY (45 s)**  
Everything runs on free models through OpenRouter, about 21 AI calls a run. Most agents use NVIDIA Nemotron. The peer review uses three model families so the voters don't share one model's blind spots. The 13 judges stay on one model on purpose, so a gap between forecasts is a market difference, not a model difference. If a model fails, the next one in a backup chain takes over.

**KEY POINTS**  
• 21 calls = 1 macro + 13 judges + 1 risk officer + 5 reviewers + 1 CIO (the researcher adds 1).  
• Every answer comes back in a fixed format that code checks before using it.

**FROM** llm.py (models and backups), review.py (which model each reviewer uses).



## 5. Bonds now pay about as much as stocks

**SAY (45 s)**  
This is the outlook, the input to everything after. Bonds now pay about as much as stocks: Treasuries 5.4%, investment grade 6.0%, and US large caps only 5.9% because they're expensive, with a CAPE near 40. Value, small caps and emerging look better, around 7%. Gold is near zero because its real price is far above normal. Each number blends two to four forecasting methods, weighted by how accurate they were in the past.

**KEY POINTS**  
• Per year over the next 10 years, before inflation (the market expects about 2.4%).  
• Code keeps US small, value and growth close to US large; this moved US value from 8.8% to 7.2%.

**FROM** build_cma.



## 6. All inside the hard rules, none meets every goal

**SAY (60 s)**  
Code builds five portfolios, all inside the hard rules. Three use only risk: equal weight, risk parity and min variance. Two use our forecasts: max Sharpe and min CVaR. In the grid, darker means more weight. Risk parity is spread across everything; the other three put 27–35% into one or two assets. No portfolio meets every goal. In an unseen 2008 only min variance stays inside −25%, but its volatility is too low. The risk officer rejected min CVaR for its concentration.

**KEY POINTS**  
• Effective bets: how many assets really carry the risk, out of 13. Under 3 is a red flag.  
• "Approved, conditions": acceptable only with safeguards, e.g. a drawdown rule for risk parity.  
• A rejection stands only with a rule breach or two red flags. Min CVaR had four.  
• Unseen 2008: built on Jul 2009–Aug 2026 data, then run through May 2007–Jun 2009.

**FROM** build_portfolios (weights, numbers, crash test); review_portfolios (risk officer).



## 7. A risk check, a blind review, then a vote

**SAY (50 s)**  
Three layers. The risk officer can approve, add conditions or reject, but a rejection needs code's backing. Then each manager ranks the other four blind, never its own. Code counts the ballots. Risk parity won clearly: 12 points, the maximum, and the best average score. Min variance came second.

**KEY POINTS**  
• Five ballots because there is one manager per portfolio.  
• Each portfolio is on four ballots, so 12 is the maximum.  
• "4 first places": the fifth ballot was risk parity's own manager, who can't vote for it.

**FROM** review_portfolios, main run on NVIDIA Nemotron.



## 8. The CIO’s decision: 100% Risk Parity

**SAY (50 s)**  
The CIO followed the vote: 100% risk parity. About 30% stocks, 49% bonds and 21% real assets, with Treasuries the largest at 27%. Real return and volatility are inside the goals, both at the low end. In an unseen 2008 it falls 27% against a 25% goal, a small miss we report. Why risk parity: it's the most diversified, and it doesn't depend on our return forecasts.

**KEY POINTS**  
• The CIO could blend portfolios; it chose one.  
• Tracking error 3.5%, limit 6%.  
• Monitoring rules: rebalance at 5 points of drift; review at −15% from the peak; move to min variance at −20%; return at −10%.  
• It would change its mind if real return stays below 3%, the cycle turns, or min variance comes back inside the volatility band.

**FROM** cio_memo.



## 9. Changing the committee didn’t change the answer

**SAY (45 s)**  
Is this one model's opinion? I reran the committee with mixed models, and again with a sixth candidate from the researcher agent. Risk parity got the maximum points every time, and the CIO chose 100% risk parity every time. What moved is the order below first. Even on the same model, the risk officer rejected min CVaR once and approved it once. So we only trust the top of the vote.

**KEY POINTS**  
• With six candidates first place is worth 4, so 20 is the maximum.  
• Hatched bars were rejected by the risk officer.

**FROM** review_portfolios and cio_memo, rerun.



## 10. Researcher agent: can it find a better sixth portfolio?

**SAY (60 s)**  
A new agent I designed. It looks for what's missing in the five methods and proposes one more. Two choices keep it honest: it picks from a library we coded, so no AI-written code gets in, and it never sees the scores, so it argues from the gap. It picked max entropy. The chart shows why that wasn't new: every weight sits near equal weight's 7.7%. The committee ranked it second, but the CIO gave it nothing because it lost 36.9% in the unseen 2008. Not adopted.

**KEY POINTS**  
• Pass rule, written before the run: the committee keeps it, the final portfolio meets as many goals, and its crash loss is no worse.

**FROM** researcher_agent, then review and CIO rerun with six candidates.



## 11. Smaller losses, lower return

**SAY (50 s)**  
We replay July 2010 to August 2026, rebuilding every quarter with only what was known then, with trading costs. Risk parity made 7.3% a year with the smallest worst drop, −14.4%. It trailed on return because it held only 6% in US large caps, and 2010–26 was their best run ever. This replays the methods, not the AI committee.

**KEY POINTS**  
• Max Sharpe and min CVaR here use a neutral return assumption; with our forecasts they did no better.  
• Risk parity: about 4.5% a year after inflation, volatility 7.8%, traded about 33% a year.  
• Forward test, built on 2007–16 only, then run through 2016–26 (2020 and 2022 included): risk parity 8.2% a year, worst drop −14.1%. Max Sharpe and min CVaR, with forecasts known in 2016: 7.8–8.1%, worst drop −17.3%.

**FROM** build_portfolios.



## 12. Eight ideas tested, two kept

**SAY (60 s)**  
We tested eight ideas and kept two. Kept: a risk floor, because the optimisers were hiding below the client's 8% volatility; and monitoring rules, because the risk officer's drawdown condition wasn't enforced. Dropped: the regime tilt became one constant bet. Similar months forecast better but earned less, the most interesting result. Black-Litterman and the trend tilt added trading without real gain. The min CVaR cap and the researcher didn't help.

**KEY POINTS**  
• In an unseen 2008 the monitoring rules cost 2.4 points of return.

**FROM** one analysis notebook per idea; the two kept ideas are built into the portfolio and CIO steps.



## 13. Four guards against fooling ourselves

**SAY (45 s)**  
Four guards against fooling ourselves. No peeking: trust weights use only outcomes before 2007, and replay forecasts use only data known at the time. No cherry-picking: about 20 variants, each with a reason written first, and failures reported. Six layers of checks, from code rules to monitoring. And code checks the AI's words: the CIO's prose slipped twice, which is why code writes every number.

**KEY POINTS**  
• Example slip: it called risk parity's crash loss the best, but min variance's was smaller (−20.1% vs −27.0%). Neither changed the decision.



## 14. What we can’t claim

**SAY (40 s)**  
Four things we can't claim. One test period, and a great one for US large caps. The AI committee can't be replayed: it would take over a thousand calls, and the models already know how 2010–26 went. Free models vary between runs and can change. And even from 1901, ten-year outcomes give only about 7–10 independent decades.



## 15. Where this could go next

**SAY (50 s)**  
Where this could go. Portfolio maths has barely moved, because markets are close to efficient: our own eight ideas showed a cleverer formula rarely adds return. The open problems: risk parity that adapts when stocks and bonds fall together, as in 2022; balancing crash risk; aiming at the client's real goal; and AI that reads text, not just numbers. For our system: agents with memory, a red-team agent, and one committee per client.

**KEY POINTS**  
• In our replay, risk parity lost 9.9% in 2022.

**LIKELY QUESTIONS**  
• Why not borrow to scale up risk parity? Our policy rules out leverage, and a quick check at 1.3× only matched equal weight's return, with a deeper worst drop (−18.7%).

**FROM** build_portfolios (replay returns).



## 16. What we learned

**SAY (40 s)**  
Three takeaways. AI agents can run the whole process, as long as code does the maths and enforces the rules. The committee chose robustness: risk parity meets the goals with smaller losses, at the cost of return in 2010–26. And cleverer forecasts and extra agents didn't beat simple. Thank you, happy to take questions.

**LIKELY QUESTIONS**  
• Why not the 60/40? A deeper worst drop, about −35% in an unseen 2008, and 45% in one expensive asset.  
• Is it one model's opinion? No: the same answer with three model families and with a sixth candidate.

