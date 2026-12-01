# Phase 2 — portfolios and backtest

CMA judge: judged by nvidia/nemotron-3.5-super-vl:free, bounded judge, one call per asset (13/13 succeeded). Expected inflation 2.36%, cash 4.22%.

## Today's portfolios (bounded CMA)

| Method | Expected | Real | Vol | Sharpe | TE | Max DD out-of-sample | Max DD in-sample replay | Soft misses |
|---|---|---|---|---|---|---|---|---|
| 60/40 benchmark | 6.28% | 3.83% | 10.49% | 0.25 | 0.00% | -34.7% | -34.7% | max_drawdown (out-of-sample stress) |
| Equal weight | 6.20% | 3.75% | 11.21% | 0.23 | 2.80% | -36.6% | -36.6% | max_drawdown (out-of-sample stress) |
| Risk parity | 5.99% | 3.55% | 8.55% | 0.25 | 3.51% | -27.0% | -25.3% | max_drawdown (out-of-sample stress) |
| Min variance | 5.72% | 3.28% | 6.16% | 0.27 | 4.76% | -20.1% | -16.1% | volatility_band |
| Max Sharpe | 7.03% | 4.56% | 10.49% | 0.32 | 2.53% | -37.3% | -32.3% | max_drawdown (out-of-sample stress) |
| Min CVaR | 6.28% | 3.83% | 10.49% | 0.25 | 5.57% | -25.5% | -25.4% | max_drawdown (out-of-sample stress) |

## Walk-forward backtest Jul 2010 – Aug 2026

| Method | CAGR | Real | Vol | Sharpe | Max DD | vs 60/40 | Turnover/yr |
|---|---|---|---|---|---|---|---|
| Equal weight | 8.80% | 5.92% | 9.94% | 0.76 | -16.9% | -0.62% | 16% |
| Risk parity | 7.33% | 4.49% | 7.82% | 0.76 | -14.4% | -2.09% | 33% |
| Min variance | 6.23% | 3.42% | 5.57% | 0.86 | -15.9% | -3.19% | 31% |
| Max Sharpe | 7.74% | 4.89% | 9.06% | 0.71 | -15.0% | -1.68% | 37% |
| Min CVaR | 8.24% | 5.38% | 9.46% | 0.73 | -18.2% | -1.18% | 65% |
| 60/40 benchmark | 9.42% | 6.53% | 9.30% | 0.86 | -17.9% | +0.00% | 13% |

Backtest returns use a no-view prior (cash + 0.30 x volatility); it tests construction, not the CMAs.

## Same backtest driven by our point-in-time forecasts

| Method | CAGR | Vol | Sharpe | Max DD | vs 60/40 |
|---|---|---|---|---|---|
| Equal weight | 8.80% | 9.94% | 0.76 | -16.9% | -0.62% |
| Risk parity | 7.33% | 7.82% | 0.76 | -14.4% | -2.09% |
| Min variance | 6.23% | 5.57% | 0.86 | -15.9% | -3.19% |
| Max Sharpe | 8.02% | 9.84% | 0.69 | -17.2% | -1.40% |
| Min CVaR | 8.09% | 9.49% | 0.72 | -18.4% | -1.33% |
| 60/40 benchmark | 9.42% | 9.30% | 0.86 | -17.9% | +0.00% |
