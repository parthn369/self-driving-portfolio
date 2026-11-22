# Data analysis report — 13-asset dataset

Common window: 2007-05-31 → 2026-08-31 (232 months). Full histories vary by asset. Returns are monthly, in decimals (0.05 = 5%). Significance level 5%. All tables are also saved as CSV in `tables/`.

**Clean-data rule:** gold before 2005 and commodities before 2006-04 are monthly-AVERAGE price series. They are kept in A1/A2 (to show the problem) and excluded from every other test, because averaging creates fake autocorrelation and fake momentum.

## Key findings (automatically generated — read with the sections below)

- **Smoothing (A1):** US_SMALL_CAP (full), US_VALUE (full), EM (full), GOLD (full), COMMODITIES (full), COMMODITIES (common) show positive lag-1 autocorrelation above 0.15 (p < 5%). See A1/A2 for whether it comes from data construction.
- **Non-normal returns (B4):** 12 of 13 assets fail the normality test (US_LARGE_CAP, US_SMALL_CAP, US_VALUE, US_GROWTH, INTL_DEVELOPED, EM, US_TREASURY, US_IG, US_HY, REITS, COMMODITIES, CASH).
- **Volatility clustering (C8):** present in 10 assets in the common window (EM, INTL_DEVELOPED, REITS, US_GROWTH, US_HY, US_IG, US_LARGE_CAP, US_SMALL_CAP, US_TREASURY, US_VALUE).
- **Independent bets (D9):** the 12 risky assets behave like about **4.1** independent sources of risk; PC1 alone explains 58% of variance.
- **Valuation (E12):** CAPE earnings yield → next-10y real return: R² = 0.25, using only ~6 independent decades. Latest CAPE 35.2 (2024-09-30) implies 4.4%/yr real. Starting 5Y yield → next-5y Treasury return: R² = 0.78.
- **Macro regime (E13):** regime differences in next-12-month returns are statistically significant (HAC p < 5%) for: REITS, COMMODITIES.
- **Momentum (E14):** significant positive time-series momentum for: US_TREASURY.
- **Covariance (E15):** lowest realized min-variance volatility: **EWMA 36m half-life (baseline)**.

## A. Data integrity

### A1. Smoothing / averaging
Month-end market prices should show lag-1 autocorrelation near 0. Averaged, appraised or stale prices show a positive value, which understates volatility. `implied_vol_understatement` is the AR(1) correction √((1+ρ)/(1−ρ)) − 1. Cash is persistent by nature and is not flagged.

| asset | sample | months | autocorr_lag1 | ljung_box_p_6lags | implied_vol_understatement | flag |
|---|---|---|---|---|---|---|
| US_LARGE_CAP | full | 1201 | 0.110 | 0.000 | 0.117 |  |
| US_LARGE_CAP | common | 232 | 0.015 | 0.218 | 0.015 |  |
| US_SMALL_CAP | full | 1201 | 0.163 | 0.000 | 0.178 | SMOOTHED? |
| US_SMALL_CAP | common | 232 | 0.006 | 0.826 | 0.006 |  |
| US_VALUE | full | 1201 | 0.163 | 0.000 | 0.179 | SMOOTHED? |
| US_VALUE | common | 232 | 0.035 | 0.324 | 0.036 |  |
| US_GROWTH | full | 1201 | 0.123 | 0.000 | 0.131 |  |
| US_GROWTH | common | 232 | 0.031 | 0.762 | 0.032 |  |
| INTL_DEVELOPED | full | 434 | 0.056 | 0.283 | 0.058 |  |
| INTL_DEVELOPED | common | 232 | 0.089 | 0.362 | 0.093 |  |
| EM | full | 446 | 0.161 | 0.003 | 0.177 | SMOOTHED? |
| EM | common | 232 | 0.121 | 0.220 | 0.130 |  |
| US_TREASURY | full | 419 | 0.133 | 0.214 | 0.143 |  |
| US_TREASURY | common | 232 | 0.109 | 0.787 | 0.116 |  |
| US_IG | full | 290 | 0.011 | 0.059 | 0.011 |  |
| US_IG | common | 232 | 0.012 | 0.075 | 0.012 |  |
| US_HY | full | 233 | -0.036 | 0.050 | 0.000 |  |
| US_HY | common | 232 | -0.035 | 0.046 | 0.000 |  |
| REITS | full | 657 | 0.032 | 0.000 | 0.033 |  |
| REITS | common | 232 | 0.001 | 0.000 | 0.001 |  |
| GOLD | full | 657 | 0.171 | 0.001 | 0.189 | SMOOTHED? |
| GOLD | common | 232 | -0.051 | 0.738 | 0.000 |  |
| COMMODITIES | full | 247 | 0.207 | 0.018 | 0.233 | SMOOTHED? |
| COMMODITIES | common | 232 | 0.210 | 0.019 | 0.237 | SMOOTHED? |
| CASH | full | 1202 | 0.976 | 0.000 | 3.359 |  |
| CASH | common | 232 | 0.987 | 0.000 | 3.359 |  |

### A2. Splice seams
Volatility 36 months either side of each seam, and autocorrelation of each source.

| asset | seam_month | backfill_source | primary_source | vol_36m_before | vol_36m_after | levene_p_equal_var | autocorr[backfill] | autocorr[primary] |
|---|---|---|---|---|---|---|---|---|
| US_IG | 2023-11-30 | LQD (Yahoo adj. close, vol-calibrated) | ICE BofA (FRED) | 0.080 | 0.060 | 0.068 | 0.020 | 0.065 |
| US_HY | 2023-11-30 | HYG (Yahoo adj. close, vol-calibrated) | ICE BofA (FRED) | 0.084 | 0.045 | 0.006 | -0.040 | 0.167 |
| US_TREASURY | 2008-10-31 | VFITX (Yahoo adj. close, vol-calibrated) | Safe Rate SR-UST-TR | 0.040 | 0.057 | 0.065 | 0.147 | 0.087 |
| GOLD | 2004-12-31 | World Bank monthly average | GLD (Yahoo adj. close) | 0.107 | 0.151 | 0.053 | 0.244 | -0.060 |

### A3. Outliers (robust z > 5)
Check each against a known event; none are removed automatically.

| asset | month | return | robust_z |
|---|---|---|---|
| US_LARGE_CAP | 1932-08-31 | 0.484 | 11.049 |
| US_LARGE_CAP | 1932-07-31 | 0.479 | 10.928 |
| US_LARGE_CAP | 1933-04-30 | 0.479 | 10.927 |
| US_SMALL_CAP | 1933-05-31 | 0.644 | 12.148 |
| US_SMALL_CAP | 1932-08-31 | 0.619 | 11.664 |
| US_SMALL_CAP | 1933-04-30 | 0.509 | 9.547 |
| US_VALUE | 1932-08-31 | 0.730 | 15.009 |
| US_VALUE | 1932-07-31 | 0.654 | 13.410 |
| US_VALUE | 1933-04-30 | 0.573 | 11.706 |
| US_GROWTH | 1932-08-31 | 0.388 | 7.825 |
| US_GROWTH | 1933-05-31 | 0.383 | 7.712 |
| US_GROWTH | 1933-04-30 | 0.372 | 7.490 |
| INTL_DEVELOPED | 2008-10-31 | -0.210 | -5.290 |
| EM | 2008-10-31 | -0.272 | -5.833 |
| EM | 1998-08-31 | -0.245 | -5.276 |
| US_IG | 2008-12-31 | 0.106 | 8.281 |
| US_IG | 2008-09-30 | -0.081 | -6.954 |
| US_HY | 2008-12-31 | 0.156 | 8.821 |
| US_HY | 2009-04-30 | 0.129 | 7.240 |
| US_HY | 2008-10-31 | -0.106 | -6.462 |
| REITS | 2008-10-31 | -0.317 | -8.312 |
| REITS | 2009-04-30 | 0.310 | 7.546 |
| REITS | 2008-11-30 | -0.231 | -6.134 |
| COMMODITIES | 2008-10-31 | -0.251 | -5.046 |

## B. Distributions
### B4. Fat tails and skew (common window)
`tail_ratio` > 1 means the worst 1% of months is worse than a normal distribution predicts.

| asset | skew | excess_kurtosis | jarque_bera_p | worst_1pct_month_actual | worst_1pct_month_if_normal | tail_ratio | normal? |
|---|---|---|---|---|---|---|---|
| US_LARGE_CAP | -0.649 | 1.732 | 0.000 | -0.119 | -0.103 | 1.155 | no |
| US_SMALL_CAP | -0.312 | 1.151 | 0.000 | -0.123 | -0.133 | 0.927 | no |
| US_VALUE | -0.645 | 2.345 | 0.000 | -0.169 | -0.135 | 1.248 | no |
| US_GROWTH | -0.317 | 1.013 | 0.002 | -0.116 | -0.112 | 1.042 | no |
| INTL_DEVELOPED | -0.580 | 1.818 | 0.000 | -0.130 | -0.108 | 1.198 | no |
| EM | -0.502 | 2.584 | 0.000 | -0.163 | -0.129 | 1.265 | no |
| US_TREASURY | 0.223 | 0.862 | 0.015 | -0.030 | -0.029 | 1.032 | no |
| US_IG | 0.212 | 6.232 | 0.000 | -0.047 | -0.039 | 1.207 | no |
| US_HY | 0.301 | 7.956 | 0.000 | -0.092 | -0.059 | 1.555 | no |
| REITS | -0.605 | 5.679 | 0.000 | -0.202 | -0.140 | 1.436 | no |
| GOLD | -0.035 | 0.217 | 0.825 | -0.111 | -0.109 | 1.017 | yes |
| COMMODITIES | -0.556 | 1.905 | 0.000 | -0.140 | -0.125 | 1.118 | no |
| CASH | 0.970 | -0.548 | 0.000 | 0.000 | -0.002 | -0.000 | no |

### B5. Real (after-inflation) returns, annualized
The IPS target is CPI + 3–4%: only assets with real returns above ~3% help reach it on their own.

| asset | nominal_common | real_common | nominal_full_since_1948 | real_full_since_1948 |
|---|---|---|---|---|
| US_LARGE_CAP | 10.73% | 7.98% | 11.70% | 7.69% |
| US_SMALL_CAP | 9.33% | 6.61% | 12.39% | 8.35% |
| US_VALUE | 9.23% | 6.52% | 14.04% | 9.95% |
| US_GROWTH | 11.34% | 8.57% | 9.89% | 5.94% |
| INTL_DEVELOPED | 5.33% | 2.72% | 6.36% | 3.61% |
| EM | 6.23% | 3.59% | 9.24% | 6.36% |
| US_TREASURY | 2.57% | 0.02% | 4.20% | 1.55% |
| US_IG | 4.23% | 1.64% | 4.51% | 1.84% |
| US_HY | 5.01% | 2.41% | 4.85% | 2.23% |
| REITS | 5.76% | 3.14% | 10.85% | 6.67% |
| GOLD | 9.38% | 6.67% | 10.09% | 7.28% |
| COMMODITIES | 2.04% | -0.49% | 2.54% | -0.05% |
| CASH | 1.44% | -1.08% | 4.34% | 0.59% |

## C. Stability
### C6. Rolling 36-month statistics (since 1990)

| index | rolling_vol_min | rolling_vol_median | rolling_vol_max | max_over_min | rolling_return_min | rolling_return_max |
|---|---|---|---|---|---|---|
| US_LARGE_CAP | 0.070 | 0.148 | 0.242 | 3.461 | -0.163 | 0.298 |
| US_SMALL_CAP | 0.098 | 0.197 | 0.290 | 2.966 | -0.187 | 0.304 |
| US_VALUE | 0.087 | 0.162 | 0.315 | 3.614 | -0.219 | 0.311 |
| US_GROWTH | 0.098 | 0.177 | 0.278 | 2.849 | -0.219 | 0.293 |
| INTL_DEVELOPED | 0.090 | 0.156 | 0.268 | 2.981 | -0.189 | 0.301 |
| EM | 0.117 | 0.188 | 0.333 | 2.857 | -0.168 | 0.412 |
| US_TREASURY | 0.028 | 0.046 | 0.067 | 2.421 | -0.059 | 0.118 |
| US_IG | 0.031 | 0.052 | 0.094 | 3.027 | -0.038 | 0.123 |
| US_HY | 0.037 | 0.080 | 0.182 | 4.888 | -0.010 | 0.191 |
| REITS | 0.088 | 0.142 | 0.404 | 4.567 | -0.225 | 0.388 |
| GOLD | 0.102 | 0.160 | 0.225 | 2.197 | -0.149 | 0.364 |
| COMMODITIES | 0.108 | 0.171 | 0.278 | 2.570 | -0.253 | 0.277 |
| CASH | 0.000 | 0.002 | 0.007 | 116.086 | 0.000 | 0.074 |

![Rolling volatility](charts/c6_rolling_volatility.png)

![Stock-bond correlation](charts/c6_stock_bond_correlation.png)

Rolling stock–bond correlation ranged from -0.76 to +0.61; latest +0.52.

### C7. Structural break at end-2021 (before vs after the inflation shock)

| asset | mean_ann_before | mean_ann_after | welch_p_means | vol_before | vol_after | levene_p_vars |
|---|---|---|---|---|---|---|
| US_LARGE_CAP | 0.106 | 0.154 | 0.574 | 0.170 | 0.160 | 0.939 |
| US_SMALL_CAP | 0.115 | 0.106 | 0.939 | 0.213 | 0.212 | 0.511 |
| US_VALUE | 0.097 | 0.164 | 0.545 | 0.220 | 0.201 | 1.000 |
| US_GROWTH | 0.131 | 0.105 | 0.797 | 0.178 | 0.196 | 0.214 |
| INTL_DEVELOPED | 0.056 | 0.103 | 0.577 | 0.174 | 0.156 | 0.636 |
| EM | 0.073 | 0.107 | 0.723 | 0.211 | 0.170 | 0.216 |
| US_TREASURY | 0.037 | -0.005 | 0.147 | 0.043 | 0.057 | 0.002 |
| US_IG | 0.054 | 0.012 | 0.286 | 0.058 | 0.077 | 0.004 |
| US_HY | 0.056 | 0.044 | 0.779 | 0.101 | 0.073 | 0.353 |
| REITS | 0.099 | 0.023 | 0.471 | 0.229 | 0.187 | 0.944 |
| GOLD | 0.079 | 0.203 | 0.185 | 0.176 | 0.173 | 0.898 |
| COMMODITIES | 0.011 | 0.132 | 0.198 | 0.198 | 0.169 | 0.206 |
| CASH | 0.007 | 0.038 | 0.000 | 0.003 | 0.005 | 0.014 |

| pair | corr_before | corr_after | fisher_p |
|---|---|---|---|
| US_LARGE_CAP vs US_TREASURY | -0.385 | 0.528 | 0.000 |
| US_LARGE_CAP vs US_IG | 0.304 | 0.713 | 0.000 |
| US_LARGE_CAP vs GOLD | 0.023 | 0.120 | 0.533 |
| US_LARGE_CAP vs US_HY | 0.716 | 0.844 | 0.031 |
| US_TREASURY vs GOLD | 0.350 | 0.418 | 0.615 |

### C8. Volatility clustering (ARCH LM test, 6 lags)
`yes` means calm and turbulent months come in runs, which favours recent-weighted (EWMA) risk estimates.

| asset | sample | arch_lm_p | clustering? |
|---|---|---|---|
| US_LARGE_CAP | common | 0.0000 | yes |
| US_LARGE_CAP | full | 0.0000 | yes |
| US_SMALL_CAP | common | 0.0017 | yes |
| US_SMALL_CAP | full | 0.0000 | yes |
| US_VALUE | common | 0.0002 | yes |
| US_VALUE | full | 0.0000 | yes |
| US_GROWTH | common | 0.0020 | yes |
| US_GROWTH | full | 0.0000 | yes |
| INTL_DEVELOPED | common | 0.0005 | yes |
| INTL_DEVELOPED | full | 0.0000 | yes |
| EM | common | 0.0000 | yes |
| EM | full | 0.0003 | yes |
| US_TREASURY | common | 0.0022 | yes |
| US_TREASURY | full | 0.0262 | yes |
| US_IG | common | 0.0000 | yes |
| US_IG | full | 0.0000 | yes |
| US_HY | common | 0.0000 | yes |
| US_HY | full | 0.0000 | yes |
| REITS | common | 0.0000 | yes |
| REITS | full | 0.0000 | yes |
| GOLD | common | 0.1014 | no |
| GOLD | full | 0.1067 | no |
| COMMODITIES | common | 0.1018 | no |
| COMMODITIES | full | 0.0678 | no |

## D. Correlation structure
### D9. Principal components (ex-cash)

| index | eigenvalue | share | cumulative |
|---|---|---|---|
| PC1 | 7.017 | 0.585 | 0.585 |
| PC2 | 1.949 | 0.162 | 0.747 |
| PC3 | 1.195 | 0.100 | 0.847 |
| PC4 | 0.475 | 0.040 | 0.886 |
| PC5 | 0.389 | 0.032 | 0.919 |
| PC6 | 0.350 | 0.029 | 0.948 |

| index | PC1 | PC2 | PC3 |
|---|---|---|---|
| US_LARGE_CAP | +0.36 | -0.12 | -0.08 |
| US_SMALL_CAP | +0.34 | -0.16 | -0.16 |
| US_VALUE | +0.34 | -0.19 | -0.12 |
| US_GROWTH | +0.35 | -0.08 | -0.13 |
| INTL_DEVELOPED | +0.35 | +0.02 | +0.11 |
| EM | +0.32 | +0.03 | +0.24 |
| US_TREASURY | -0.01 | +0.66 | -0.17 |
| US_IG | +0.21 | +0.52 | -0.18 |
| US_HY | +0.32 | +0.14 | -0.07 |
| REITS | +0.31 | +0.10 | -0.17 |
| GOLD | +0.07 | +0.40 | +0.64 |
| COMMODITIES | +0.21 | -0.17 | +0.60 |

Effective number of independent bets: **4.11** (entropy of eigenvalue shares).

![PCA](charts/d9_pca.png)

### D10. Clusters

| asset | cluster |
|---|---|
| US_LARGE_CAP | 1 |
| US_SMALL_CAP | 1 |
| US_VALUE | 1 |
| US_GROWTH | 1 |
| INTL_DEVELOPED | 1 |
| EM | 1 |
| US_HY | 1 |
| REITS | 1 |
| COMMODITIES | 2 |
| US_TREASURY | 3 |
| US_IG | 4 |
| GOLD | 5 |

![Dendrogram](charts/d10_dendrogram.png)

![Correlation heatmap](charts/d10_correlation_heatmap.png)

### D11. Correlation with US Large Cap in its worst 10% of months
Conditioning on tail months mechanically shifts correlations; read the direction, not the exact level.

| asset | corr_normal_months | corr_crash_months | mean_return_in_crash_months | crash_months |
|---|---|---|---|---|
| US_SMALL_CAP | 0.871 | 0.898 | -0.100 | 24 |
| US_VALUE | 0.908 | 0.923 | -0.104 | 24 |
| US_GROWTH | 0.884 | 0.711 | -0.085 | 24 |
| INTL_DEVELOPED | 0.785 | 0.681 | -0.083 | 24 |
| EM | 0.615 | 0.577 | -0.087 | 24 |
| US_TREASURY | -0.066 | 0.009 | 0.007 | 24 |
| US_IG | 0.333 | 0.296 | -0.011 | 24 |
| US_HY | 0.597 | 0.702 | -0.038 | 24 |
| REITS | 0.627 | 0.811 | -0.091 | 24 |
| GOLD | 0.057 | 0.402 | 0.015 | 24 |
| COMMODITIES | 0.298 | 0.626 | -0.057 | 24 |

## E. Predictability
### E12. Valuation → future returns
Overlapping windows: p-values use HAC (Newey-West) standard errors, and `independent_periods_approx` shows how little independent evidence there really is.

| test | start | end | months | independent_periods_approx | slope | slope_hac_p | r_squared | correlation |
|---|---|---|---|---|---|---|---|---|
| CAPE earnings yield -> next 10y real return (US Large Cap) | 1960-02-29 | 2016-06-30 | 677 | 5.600 | 0.865 | 0.000 | 0.247 | 0.497 |
| 5Y Treasury yield -> next 5y Treasury index return | 1991-11-30 | 2021-09-30 | 359 | 6.000 | 1.201 | 0.000 | 0.779 | 0.882 |

![CAPE vs forward returns](charts/e12_cape_vs_forward_returns.png)

### E13. Macro regime at month t → average return over the next 12 months
`joint_p_regime_matters`: HAC F-test that the regime averages differ.

| asset | months | expansion | late_cycle | recession | recovery | joint_p_regime_matters |
|---|---|---|---|---|---|---|
| US_LARGE_CAP | 705 | 0.129 | 0.120 | 0.139 | 0.142 | 0.923 |
| US_SMALL_CAP | 705 | 0.093 | 0.115 | 0.226 | 0.194 | 0.128 |
| US_VALUE | 705 | 0.141 | 0.122 | 0.205 | 0.224 | 0.120 |
| US_GROWTH | 705 | 0.078 | 0.117 | 0.167 | 0.109 | 0.543 |
| INTL_DEVELOPED | 422 | 0.096 | 0.086 | 0.014 | 0.146 | 0.462 |
| EM | 434 | 0.069 | 0.109 | 0.141 | 0.208 | 0.394 |
| US_TREASURY | 407 | 0.041 | 0.035 | 0.062 | 0.058 | 0.493 |
| US_IG | 278 | 0.025 | 0.051 | 0.060 | 0.051 | 0.100 |
| US_HY | 221 | 0.031 | 0.063 | 0.064 | 0.072 | 0.108 |
| REITS | 645 | 0.105 | 0.107 | 0.130 | 0.235 | 0.002 |
| GOLD | 249 | 0.074 | 0.130 | 0.177 | 0.178 | 0.507 |
| COMMODITIES | 234 | 0.042 | -0.013 | 0.068 | 0.353 | 0.006 |
| CASH | 705 | 0.040 | 0.050 | 0.045 | 0.037 | 0.448 |

### E14. Time-series momentum (past 12m excess return → next month)

| asset | months | next_month_after_up_ann | next_month_after_down_ann | spread_ann | welch_p | hit_rate |
|---|---|---|---|---|---|---|
| US_LARGE_CAP | 1189 | 0.099 | 0.076 | 0.024 | 0.665 | 0.574 |
| US_SMALL_CAP | 1189 | 0.124 | 0.091 | 0.033 | 0.607 | 0.563 |
| US_VALUE | 1189 | 0.136 | 0.100 | 0.035 | 0.603 | 0.569 |
| US_GROWTH | 1189 | 0.095 | 0.058 | 0.037 | 0.486 | 0.566 |
| INTL_DEVELOPED | 422 | 0.071 | 0.031 | 0.039 | 0.509 | 0.552 |
| EM | 434 | 0.090 | 0.048 | 0.042 | 0.603 | 0.539 |
| US_TREASURY | 406 | 0.030 | -0.006 | 0.036 | 0.027 | 0.539 |
| US_IG | 277 | 0.035 | 0.013 | 0.022 | 0.515 | 0.563 |
| US_HY | 220 | 0.041 | 0.048 | -0.007 | 0.936 | 0.595 |
| REITS | 644 | 0.087 | 0.051 | 0.036 | 0.566 | 0.559 |
| GOLD | 248 | 0.116 | 0.066 | 0.050 | 0.516 | 0.528 |
| COMMODITIES | 233 | 0.076 | -0.020 | 0.096 | 0.274 | 0.532 |

### E15. Covariance estimator horse race
At every 3rd month from month 60, each estimator uses only past data; it is scored on the next 12 months.

| method | vol_abs_error | corr_abs_error | min_var_portfolio_realized_vol | tests |
|---|---|---|---|---|
| EWMA 36m half-life (baseline) | 0.0502 | 0.2614 | 0.0281 | 54 |
| sample (last 60m) | 0.0505 | 0.2750 | 0.0289 | 54 |
| EWMA (12m half-life) | 0.0457 | 0.2682 | 0.0292 | 54 |
| sample (all history) | 0.0599 | 0.2694 | 0.0297 | 54 |
| Ledoit-Wolf | 0.0599 | 0.2647 | 0.0313 | 54 |

![Covariance horse race](charts/e15_covariance_horse_race.png)

## F. Uncertainty
### F16. Block-bootstrap 90% intervals (2,000 resamples, 6-month blocks)

| asset | mean_p05 | mean_p95 | vol_p05 | vol_p95 | sharpe_p05 | sharpe_p95 |
|---|---|---|---|---|---|---|
| US_LARGE_CAP | 0.053 | 0.179 | 0.143 | 0.191 | 0.211 | 1.067 |
| US_SMALL_CAP | 0.040 | 0.190 | 0.186 | 0.238 | 0.114 | 0.861 |
| US_VALUE | 0.034 | 0.193 | 0.183 | 0.248 | 0.089 | 0.900 |
| US_GROWTH | 0.057 | 0.190 | 0.159 | 0.203 | 0.229 | 1.027 |
| INTL_DEVELOPED | -0.003 | 0.136 | 0.146 | 0.194 | -0.095 | 0.756 |
| EM | -0.006 | 0.167 | 0.171 | 0.233 | -0.092 | 0.811 |
| US_TREASURY | 0.009 | 0.046 | 0.041 | 0.052 | -0.127 | 0.658 |
| US_IG | 0.022 | 0.065 | 0.050 | 0.075 | 0.118 | 0.868 |
| US_HY | 0.020 | 0.086 | 0.070 | 0.120 | 0.060 | 0.820 |
| REITS | -0.001 | 0.155 | 0.171 | 0.268 | -0.065 | 0.719 |
| GOLD | 0.047 | 0.171 | 0.159 | 0.192 | 0.193 | 0.895 |
| COMMODITIES | -0.047 | 0.123 | 0.166 | 0.215 | -0.311 | 0.602 |
| CASH | 0.010 | 0.019 | 0.004 | 0.006 |  |  |

| pair | estimate | p05 | p95 |
|---|---|---|---|
| US_LARGE_CAP vs US_TREASURY | -0.13 | -0.31 | +0.04 |
| US_LARGE_CAP vs US_HY | +0.73 | +0.67 | +0.81 |
| US_LARGE_CAP vs GOLD | +0.05 | -0.06 | +0.14 |
| US_LARGE_CAP vs INTL_DEVELOPED | +0.87 | +0.82 | +0.90 |

