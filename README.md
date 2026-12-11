# The Self-Driving Portfolio — agentic strategic asset allocation for 13 assets

A course project (Practice of Quantitative and Computational Finance) that adapts
*The Self-Driving Portfolio* (Ang, Azimbayev & Kim, 2026) into a working pipeline.
It builds 10-year capital market assumptions for 13 asset classes, turns them into
candidate portfolios, has those portfolios reviewed and voted on, and ends with a
final portfolio and a board memo.

**Design rule: AI judges, Python computes.** Language models decide how much to trust
each forecasting method and how to blend candidate portfolios. Every number (forecasts,
weights, risk, IPS checks) is computed in Python, and Python can overrule the models.

Author: Parth Nimbalkar

---

## Pipeline

```
data ──► macro agent ──► forecasting methods ──► 13 asset judges (LLM) ──► capital market assumptions
                                                      │
                                         tripwire vs backtest record
                                                      ▼
            5 portfolio methods ──► risk report + CRO agent + peer review ──► Borda vote ──► CIO + board memo
  (equal weight, risk parity, min variance,
       max Sharpe, min CVaR; long-only)
```

| Stage | What happens | Code |
|---|---|---|
| Data | 13 monthly return series (US large/small/value/growth, international, EM, Treasuries, IG, HY, REITs, gold, commodities, cash) plus macro and valuation data. US equity, bond and cash history goes back to 1871–1885 through Shiller's data and the NBER commercial paper series. | `src/data/download_final.ipynb`, `cma/backtest.py` |
| Forecasting methods | Per asset: CAPE earnings yield, CAPE regression, inverse Gordon, historical premium, starting yield, yield minus credit loss, equilibrium beta, and more. | `cma/fundamental.py`, `cma/historical.py`, `cma/technical.py` |
| Method trust weights | Inverse-MSE (Bates–Granger) weights from rolling 10-year backtests, using only outcomes that finished by April 2007. | `cma/calibration.py`, `config/method_calibration.yaml` |
| Asset judges | One LLM call per asset re-weights the methods. **Bounded** mode: each weight within ±0.15 of the backtest. **AI-led** mode: free choice, then a tripwire flags large departures (green/amber/red) and red flags go to a challenge round. | `cma/judge.py`, `cma/tripwire.py` |
| Portfolios | Five construction methods under IPS hard limits (long-only, position caps). | `cma/portfolio.py` |
| Review | Code-built risk report, a CRO agent, anonymised peer reviews, Borda vote. | `cma/review.py` |
| CIO | An LLM chooses a blend of the candidates; Python enforces the IPS, falls back to a rule-based blend if needed, and writes the board memo. | `cma/cio.py` |

**IPS** (`config/ips.yaml`): 10-year horizon, long-only, CPI + 3–4% real return,
volatility 8–12%, maximum drawdown −25%, tracking error ≤ 6% against a 60/40 reference.

## Guarding against look-ahead bias

- Method trust weights use only 10-year outcomes that ended by **April 2007**, so
  2007–2026 is a true test period.
- **Out-of-sample crash tests**: portfolios are rebuilt from data that excludes the
  crash window, then tested on it (May 2007 – Jun 2009, and Sep 2016 – Aug 2026).
- **Point-in-time replay** (`cma/pit_forecasts.py`): a quarterly walk-forward from
  Jul 2010 to Aug 2026, 10 bp trading costs, where each rebalance uses only the
  forecasts that could have been made that month.
- The LLM judges are not replayed historically, because the models already know how
  2007–2026 turned out.

## Final decision: 100% risk parity

The full LLM committee ran end to end. Risk parity won the Borda vote with the maximum
12 points (4 first places, top peer score), and the CIO agent allocated **100% to risk
parity**. Python re-checked the result: no hard-rule violations.

| Final portfolio (forward-looking, as of Sep 2026) | |
|---|---|
| Expected real return | 3.5% (target CPI + 3–4%) ✓ |
| Volatility | 8.6% (band 8–12%) ✓ |
| Tracking error vs 60/40 | 3.5% (cap 6%) ✓ |
| Effective bets | 11.7 of 13 (most diversified candidate) |
| Largest holding | US Treasuries 27% |
| Crash test, unseen 2008 | −27.0% (goal −25%: small miss, reported) |
| Forward test, built on 2007–16, run 2016–26 | 8.2% a year, worst drop −14.1% |

Mix: about 30% equities, 49% bonds and credit, 21% real assets (gold, commodities, REITs).
The result held up when the committee was rerun with mixed models and with a sixth
candidate from the researcher agent: risk parity took the maximum points and the CIO
chose 100% risk parity every time. Why it wins: it is the most diversified and does
not depend on our return forecasts.

## Walk-forward replay (Jul 2010 – Aug 2026, point-in-time forecasts)

| Method | Annual return | Real return | Volatility | Max drawdown | Sharpe |
|---|---|---|---|---|---|
| Equal weight | 8.8% | 5.9% | 9.9% | −16.9% | 0.76 |
| Risk parity | 7.3% | 4.5% | 7.8% | −14.4% | 0.76 |
| Min variance | 6.2% | 3.4% | 5.6% | −15.9% | 0.86 |
| Max Sharpe | 8.0% | 5.2% | 9.8% | −17.2% | 0.69 |
| Min CVaR | 8.1% | 5.2% | 9.5% | −18.4% | 0.72 |

All five met the real-return goal and stayed well inside the −25% drawdown limit.
Risk parity and min variance ran below the 8–12% volatility band; the other three sat
inside it. An honest finding: the point-in-time forecasts did **not** beat a neutral
assumption (cash + 0.30 × volatility) over this period, which matches the paper's
caution about forecast-driven tilts.

Risk parity made 7.3% a year with the smallest worst drop (−14.4%); it trailed on
return mainly because 2010–26 was US large caps' best run, where it held little.

## How to run

```bash
pip install -r requirements.txt
```

Run the notebooks from `src/` in JupyterLab, in this order:

1. `data/download_final.ipynb` — downloads and cleans the data (needs a free FRED key
   in the `FRED_API_KEY` environment variable; processed data is already included).
2. `cma/calibrate_methods.ipynb` — method backtests and trust weights.
3. `cma/build_cma.ipynb` — macro agent, asset judges, capital market assumptions.
4. `cma/build_portfolios.ipynb` — candidate portfolios, crash tests, walk-forward.
5. `cma/review_portfolios.ipynb` — risk report, CRO, peer review, vote.
6. `cma/cio_memo.ipynb` — final blend and board memo.

The LLM stages use free models on [OpenRouter](https://openrouter.ai) with automatic
fallback between models. The key is entered at a hidden prompt and never saved.
Set `DRY_RUN = True` in a notebook to run it without any LLM calls.

## Repository layout

```
src/
  cma/          pipeline code (.py) and stage notebooks
  config/       IPS, asset definitions, method weights, tripwire thresholds
  analysis/     side studies: hold-out test, sensitivity, Black–Litterman, tactical tilts
  data/         download notebooks and data (raw + processed)
presentation/   final presentation slides (final_slides.pdf)
```

## Reference

Ang, A., Azimbayev, N., & Kim, A. (2026). *The Self-Driving Portfolio.*

Data sources: Kenneth French Data Library, Robert Shiller's online data, FRED,
NBER Macrohistory Database, and others listed in `src/data/data/metadata/`.
