# A Self-Driving Portfolio: speaker notes

22 slides · about 12 minutes of talking at a relaxed pace; about 16 minutes with pauses and slide changes.

Words in [square brackets] are delivery cues: don’t read them out.

---

## Title and agenda

### Slide 1. A Self-Driving Portfolio
_about 30 seconds_

[Smile, relaxed pace] Hi everyone, I’m Parth. [pause] My project is a “self-driving portfolio”. Basically, a team of AI agents that does the job of an investment team. It figures out what markets might return over the next ten years… and then decides how to invest.

### Slide 2. What I’ll cover
_about 20 seconds_

[Point to each box] Three parts. What I’m building, and why. What the data told me. And then what’s been hard, and what’s next.

---

## Part A: understanding of the project, problem definition and background literature

### Slide 3. Every portfolio starts with a guess about the future
_about 54 seconds_

[Conversational] So, here’s the problem. [pause] Every portfolio starts with a guess about the future. How much will each asset return? How much will it swing? And how do they move together? [pause] Those guesses are hard. History doesn’t help much: nineteen years of US stocks gives you 11.7 percent a year… give or take seven and a half points. [slight smile] That’s a huge range. Relationships change too. Stocks and bonds used to protect each other. Since 2022? They’ve fallen together. And most teams run one model, once a quarter. Agents can run many, and argue.

### Slide 4. The paper behind our project
_about 51 seconds_

This is based on a paper from this year, by Andrew Ang and two co-authors. [point to “44”] They use forty-four AI agents. One reads the economy, one forecasts each asset, a bunch of portfolio agents propose portfolios and vote, and a CIO agent makes the final call. [pause] The idea I kept is simple: the AI makes judgment calls… but every number is calculated in code. [point to the right box] And what I changed: thirteen assets, a ten-year view, trust in each method measured on history, and two ways of running the AI.

### Slide 5. How it all fits together
_about 58 seconds_

[Slow down, this is the key slide] So, here’s the whole system on one page. Each arrow says what gets passed along. [point top left] Data comes in. The economic data goes to the macro agent, which works out where we are in the cycle. [move right] The forecast methods turn yields, valuations and history into a few candidate returns for each asset. [point to the judges] Then, for each of the thirteen assets, an AI judge decides how much to trust each method. Code keeps it within limits. [point down] That gives the market outlook… which feeds five ways of building a portfolio. [pause] Solid boxes are built. Dashed ones are next: a review stage, and a CIO.

### Slide 6. 13 assets and one rulebook
_about 36 seconds_

[Quicker] Thirteen assets: six kinds of stocks, three kinds of bonds, REITs, gold, commodities, and cash. [pause] And a rulebook, like a pension fund would have. Goals, like beating inflation by three to four percent. And hard rules it can never break: no short selling, stay close to a 60/40, and caps on the riskier stuff.

---

## Part B: data sources, descriptive statistics and the analysis done so far

### Slide 7. Free, public data, cleaned and refreshed monthly
_about 45 seconds_

All the data is free and public, and it updates every month. [point to the table] Some of it goes back a hundred years. [point to the orange box] The catch: all thirteen assets only overlap for nineteen years. And at first? Just thirty-three months. [pause] So I had to fix things. Short bond histories, extended with matching funds. Gold was a monthly average, which hid a lot of its swings. And “international” stocks… actually included the US. [slight laugh] That one surprised me.

### Slide 8. US stocks and gold had a great run
_about 43 seconds_

[Point to the table] Here are those nineteen years. US stocks and gold did really well, about ten to eleven percent a year. Bonds and cash look weak, but that’s mostly because rates were near zero for a decade. [point to the first box] But this is the real lesson. [pause] Even after nineteen years, the average for US stocks could be off by seven and a half points either way. So, we can’t just assume the past repeats.

### Slide 9. Crashes are worse than the bell curve says
_about 44 seconds_

Three things from my tests. [count on fingers] One: crashes are worse than a bell curve says. For high-yield bonds, the worst months are about one and a half times worse. Two: markets have calm spells and stormy spells. [point to the chart] And three, this chart. For twenty years, when stocks fell, bonds went up. [pause] Since 2022, they fall together. When inflation is the worry, rising rates hurt both. So my risk model takes that into account.

### Slide 10. 13 assets, but really only about 4 bets
_about 32 seconds_

[Point to the heatmap] This shows how things move together. Stocks, high-yield bonds and REITs move as one big block. [point to the chart on the right] One “risk-on, risk-off” factor explains almost sixty percent of everything. [pause] So thirteen assets… are really about four bets. Holding a lot of assets isn’t the same as being diversified.

### Slide 11. For bonds, yes. For stocks, a little.
_about 44 seconds_

So, can we actually predict ten-year returns? [pause] For bonds, yes. Today’s yield explains almost eighty percent, because a bond basically tells you what it’ll pay. For stocks… only a little. [point to the chart] Cheaper markets do tend to do better, but it explains about a quarter, and there’s a lot of noise. And the state of the economy? It didn’t predict next year at all. So I built the forecasts around what actually works.

### Slide 12. Reading the economic cycle
_about 40 seconds_

The macro agent reads the economic cycle: growth, inflation, interest rates and stress. And it only uses data that existed at the time, so its track record is honest. [point to the box] Since 1970, it caught all eight recessions. [point to the bars] Right now? Probably expansion… but honestly, it’s close to a coin toss. Its main job is setting how much crash risk goes into the risk model.

### Slide 13. We let 50 years of history decide the weights
_about 55 seconds_

Each asset has a few forecasting methods. So how much should I trust each one? [pause] Instead of guessing, I tested them. For every month from 1946 to 1997, what would each method have predicted, and how close was it to the next ten years? And I stop in 1997 on purpose, so nothing overlaps the years I test portfolios on later. [point to the table] Methods with smaller errors get more weight. [point to the history row] The surprise was history. I’d given it ten percent by hand. The test says twenty. It can’t time anything… but it was almost as accurate.

### Slide 14. Every forecast only sees the past
_about 46 seconds_

[Point to the table] This slide is about honesty. Every forecast only sees the past. Here’s what each part was tested on. [pause] And I also checked the weights on years they’d never seen: fit on 1946 to 1970, then tested on 1981 to 2016. [point to the bars] My weights beat my original guess. But plain equal weights did best. [small shrug] That’s actually a well-known result: with only a few decades of data, measured weights are noisy. So next, I’ll pull them partway towards equal.

### Slide 15. Bonds now pay as much as stocks, or more
_about 48 seconds_

So, here’s the ten-year outlook. [pause] Headline: bonds now pay as much as stocks, or more. [point to the box] Why? Treasuries yield about five percent today. US stocks are so expensive that they earn only about two and a half percent of their price in profits. [point to the table] So Treasuries come out around 5.4, corporate bonds about 6, US large caps about 5.2. Gold, close to zero; it’s really expensive right now. [point to the orange box] A normal 60/40 should make about 6 percent a year. Just inside my target.

### Slide 16. More freedom for the AI barely changed the answer
_about 52 seconds_

The paper gives the AI more freedom than I did, so I tried both ways. [point left] Bounded: the AI starts from the tested weights and can only nudge them. AI-led: it picks anything, but if it strays too far, code flags it and makes it defend the choice. [point right] Result? Almost the same answer, about 6 percent for a 60/40. [pause] But every judge said history is a poor guide… even though my tests say it isn’t. That’s a blanket belief, not judgment. So now the code checks for it.

### Slide 17. Five portfolios, all within the rules, none perfect
_about 48 seconds_

Next, I turn the outlook into actual portfolios, five different ways. [point to the chart] Same outlook… very different portfolios. All of them follow the hard rules. [pause] But here’s something I had to be careful about. If you build a portfolio using 2008 and then test it on 2008, it looks great. That’s cheating. So I also tested each one on crashes it had never seen. [point to the last box] Max Sharpe then falls twenty-seven percent, not twenty-two, which breaks my limit. And no portfolio hits every target.

### Slide 18. Since 2010, nothing beat a plain 60/40
_about 47 seconds_

Then I replayed history from 2010. Every quarter, the portfolios only see data up to that date. [pause] And… nothing beat a plain 60/40. [point to the chart] Nine point four percent a year. Two reasons: optimizers depend on estimates, and noisy estimates eat the gains. And it was an amazing period for US large caps, which the 60/40 holds a lot of. [pause] But this version gives every asset the same expected reward. So, next slide: what happens with my own forecasts?

### Slide 19. Our forecasts didn’t beat the neutral view
_about 51 seconds_

[Slow down] So, do my forecasts actually help? I replayed it again. This time, every quarter uses the forecasts my methods would have made at that date, with no peeking. [point to the table] Honest answer: no. Max Sharpe made a bit more, 7.4 percent instead of 6.8, but took a lot more risk. Min CVaR, slightly worse. [pause] Why? The whole time, valuations said US stocks were expensive. So the forecasts leaned towards small caps and bonds… and US large caps just kept winning. [slight smile] Expensive can stay expensive for a long time.

---

## Part C: challenges, roadmap and next steps

### Slide 20. The hard parts are about trust, not code
_about 30 seconds_

[Reflective] So what’s been hard? Mostly trust, not code. Only nineteen years of shared history. Forecasts that are genuinely uncertain, which is why I always show a range. An AI that needs watching. And simple portfolios that are really hard to beat.

### Slide 21. From a market outlook to an actual portfolio
_about 26 seconds_

Where am I now? [point left] The outlook and the portfolios are done, and replayed through history. [point right] Next: a review stage, where portfolios get checked and ranked. Then a CIO that makes the final call.

### Slide 22. Three things to get done
_about 30 seconds_

So, before the final: build the review stage, add the macro view and the AI judges to the replay, and add the CIO, so the system can explain why it chose what it chose. [pause, smile] Thanks for listening. Happy to take questions.
