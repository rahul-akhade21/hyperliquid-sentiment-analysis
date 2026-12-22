# Results

110,502 orders by 195 accounts over 365 days, 2025-12-22 to 2026-12-21 (UTC).

## Performance by regime

| regime | days | closing_orders | win_rate | net_pnl | net_bps | low | high | median_trader_bps |
|---|---|---|---|---|---|---|---|---|
| Extreme Fear | 187 | 24,194 | 56.4% | -2,544,563 | -17.71 | -32.17 | -4.62 | -1.32 |
| Fear | 94 | 11,377 | 54.3% | 1,120,198 | 17.94 | -17.10 | 62.74 | -1.07 |
| Neutral | 23 | 2,366 | 62.6% | 202,186 | 12.43 | -5.29 | 37.81 | -0.90 |
| Greed | 60 | 8,000 | 54.7% | -765,750 | -16.86 | -39.66 | 5.98 | -5.38 |
| Extreme Greed | 1 | 112 | 64.3% | -12,461 | -42.85 | n/a | n/a | 21.68 |

`net_bps` is net PnL over volume; `low` and `high` bound its 95% day-bootstrap interval. `median_trader_bps` is the median day's median trader.

## Tests

| Statistic | Value |
|---|---|
| days | 365 |
| median_trader_spearman | -0.02544 |
| median_trader_p | 0.9014 |
| median_trader_given_btc_spearman | -0.02963 |
| median_trader_given_btc_p | 0.863 |
| pooled_spearman | -0.03834 |
| pooled_p | 0.5973 |
| paired_accounts | 72 |
| accounts_better_in_fear | 28 |
| paired_median_gap_bps | -26.51 |
| paired_shift_p | 0.06301 |
| paired_wilcoxon_p | 0.003852 |
| naive_order_spearman | -0.002141 |
| naive_order_p | 0.4767 |

## BTC backtest, 2023-05-14 to 2026-12-21

|  | total_return | sharpe | max_drawdown | time_in_market | annual_excess | annual_excess_low | annual_excess_high |
|---|---|---|---|---|---|---|---|
| Buy and hold | 2.7% | 0.25 | -68.0% | 100% | n/a | n/a | n/a |
| Contrarian long/short | -64.1% | -0.42 | -74.1% | 84% | -30.2% | -91.6% | 28.3% |
| Contrarian long/flat | -24.8% | -0.08 | -62.4% | 40% | -14.2% | -48.8% | 19.2% |
| Momentum long/short | 17.6% | 0.32 | -61.3% | 84% | 2.5% | -61.2% | 68.5% |

`annual_excess` is the arithmetic annual return over buy and hold, with its 95% interval.
