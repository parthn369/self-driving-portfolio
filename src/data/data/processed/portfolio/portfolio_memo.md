# Phase 2 — portfolios and backtest

CMA judge: judged by nvidia/nemotron-3.5-super-vl:free, bounded judge, one call per asset (12/13 succeeded). Expected inflation 2.36%, cash 4.22%.

## Today's portfolios (bounded CMA)

| Method | Expected | Real | Vol | Sharpe | TE | Max DD out-of-sample | Max DD in-sample replay | Soft misses |
|---|---|---|---|---|---|---|---|---|
| 60/40 benchmark | 6.01% | 3.57% | 10.49% | 0.22 | 0.00% | -34.7% | -34.7% | max_drawdown (out-of-sample stress) |
| Equal weight | 6.11% | 3.66% | 11.21% | 0.22 | 2.80% | -36.6% | -36.6% | max_drawdown (out-of-sample stress) |
| Risk parity | 5.95% | 3.51% | 8.55% | 0.25 | 3.51% | -27.0% | -25.3% | max_drawdown (out-of-sample stress) |
| Min variance | 5.57% | 3.13% | 6.16% | 0.25 | 4.76% | -20.1% | -16.1% | volatility_band |
| Max Sharpe | 6.49% | 4.03% | 7.55% | 0.34 | 3.96% | -27.1% | -21.6% | volatility_band; max_drawdown (out-of-sample stress) |
| Min CVaR | 6.28% | 3.83% | 7.54% | 0.31 | 5.26% | -18.7% | -18.8% | volatility_band |

## Walk-forward backtest Jul 2010 – Aug 2026

| Method | CAGR | Real | Vol | Sharpe | Max DD | vs 60/40 | Turnover/yr |
|---|---|---|---|---|---|---|---|
| Equal weight | 8.80% | 5.92% | 9.94% | 0.76 | -16.9% | -0.62% | 16% |
| Risk parity | 7.33% | 4.49% | 7.82% | 0.76 | -14.4% | -2.09% | 33% |
| Min variance | 6.23% | 3.42% | 5.57% | 0.86 | -15.9% | -3.19% | 31% |
| Max Sharpe | 6.83% | 4.00% | 6.23% | 0.86 | -12.8% | -2.59% | 39% |
| Min CVaR | 7.15% | 4.32% | 7.56% | 0.76 | -14.7% | -2.27% | 69% |
| 60/40 benchmark | 9.42% | 6.53% | 9.30% | 0.86 | -17.9% | +0.00% | 13% |

Backtest returns use a no-view prior (cash + 0.30 x volatility); it tests construction, not the CMAs.

## Same backtest driven by our point-in-time forecasts

| Method | CAGR | Vol | Sharpe | Max DD | vs 60/40 |
|---|---|---|---|---|---|
| Equal weight | 8.80% | 9.94% | 0.76 | -16.9% | -0.62% |
| Risk parity | 7.33% | 7.82% | 0.76 | -14.4% | -2.09% |
| Min variance | 6.23% | 5.57% | 0.86 | -15.9% | -3.19% |
| Max Sharpe | 7.39% | 8.15% | 0.74 | -14.3% | -2.03% |
| Min CVaR | 7.07% | 7.96% | 0.72 | -16.5% | -2.35% |
| 60/40 benchmark | 9.42% | 9.30% | 0.86 | -17.9% | +0.00% |
