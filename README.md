# Hyperliquid trader performance vs. market sentiment

[![CI](https://github.com/rahul-akhade21/hyperliquid-sentiment-analysis/actions/workflows/ci.yml/badge.svg)](https://github.com/rahul-akhade21/hyperliquid-sentiment-analysis/actions/workflows/ci.yml)

"Be fearful when others are greedy, and greedy when others are fearful." This project tests that
advice on a year of trades from 195 randomly sampled accounts on Hyperliquid, a crypto derivatives
exchange, matched to the daily
[Crypto Fear & Greed Index](https://alternative.me/crypto/fear-and-greed-index/).

**Finding: the index told us nothing reliable about how these traders performed, and buying fear and
selling greed did worse than simply holding BTC.**

## Results

110,502 orders, 22 December 2025 to 21 December 2026.

**1. Sentiment and performance were unrelated.** The rank correlation between the index and the
median trader's daily return was -0.03 (p = 0.90). Allowing for BTC's own move that day changes
nothing (-0.03, p = 0.86).

![Index value against the median trader's return, one dot per day](results/figures/daily_scatter.png)

**2. No clear pattern by regime.** Pooled returns were negative in both extreme fear and greed.

| Regime | Days | Win rate | Net PnL / volume (bps) | 95% interval |
|---|---:|---:|---:|---:|
| Extreme Fear | 187 | 56% | -17.7 | -32.2 to -4.6 |
| Fear | 94 | 54% | +17.9 | -17.1 to +62.7 |
| Neutral | 23 | 63% | +12.4 | -5.3 to +37.8 |
| Greed | 60 | 55% | -16.9 | -39.7 to +6.0 |
| Extreme Greed | 1 | 64% | -42.9 | too few days |

**3. "Buy fear, sell greed" lost money.** BTC perpetual, May 2023 to December 2026, after trading
costs and funding:

| Rule | Total return | Sharpe | Max drawdown |
|---|---:|---:|---:|
| Buy and hold | +2.7% | 0.25 | -68% |
| Contrarian long/short | -64.1% | -0.42 | -74% |
| Contrarian long/flat | -24.8% | -0.08 | -62% |
| Momentum long/short | +17.6% | 0.32 | -61% |

No rule's difference from buy and hold is statistically distinguishable from zero. BTC itself rose
68%, but funding payments used up nearly all of a long position's gain.

![Growth of $1 under each rule](results/figures/equity_curves.png)

**4. Most traders lost.** 52 of 195 accounts made money. Together they lost $2.0M, of which $1.0M
was fees.

All tables and figures are in [`results/`](results/summary.md).

### A false positive worth knowing about

Comparing each trader's fearful days with their own greedy days, a standard Wilcoxon test says
they did worse in fear (p = 0.004). But it assumes traders are independent, and all of them lived
through the same few greedy spells. A test that keeps that shared calendar gives p = 0.06. I added
it after seeing the first result, and I report both.

## Method

| Decision | Why |
|---|---|
| Sample wallets at random | Choosing by profit, or only accounts still active, would skew the results. The sample is drawn from 48,408 listed accounts, including emptied ones. |
| Fix the main test first | The primary test was [committed](https://github.com/rahul-akhade21/hyperliquid-sentiment-analysis/commit/b1644d6) before the download finished and any trades were analysed. |
| Test days, not orders | The index has one value per day, so thousands of orders on one day are not independent evidence. |
| Use the median trader | Pooled dollars are dominated by a few large accounts. |
| Circular-shift p-values | The index drifts slowly. Shifting it against performance keeps that drift, which an ordinary shuffle would destroy. |
| Win rate on closing orders only | An opening order realises no PnL, so it is neither a win nor a loss. |
| Trade on the next day's move | Today's index sets the position at today's close, so the backtest uses no future data. |
| Always show the opposite rule | Momentum mirrors the contrarian rule, so the better of the two is not quietly selected. |

## Run it

Requires Python 3.10+. The data is included.

```bash
git clone https://github.com/rahul-akhade21/hyperliquid-sentiment-analysis.git
cd hyperliquid-sentiment-analysis
pip install -e ".[dev]"

hlsentiment            # rebuild results/ from the included data
pytest
hlsentiment-collect    # optional: download a fresh year of data (over an hour)
```

[`analysis.ipynb`](analysis.ipynb) walks through the same steps.
[`data/README.md`](data/README.md) covers the data and how wallets were sampled.

## Layout

```
src/hlsentiment/
  collect.py     sample wallets and download data within the API's rate limit
  data.py        load, validate, join
  analysis.py    summaries, bootstrap intervals, hypothesis tests
  backtest.py    trading rules, costs, risk metrics
  plots.py       figures
  synthetic.py   random data, with an optional planted effect
  cli.py         command line entry point
tests/           includes checks that a planted effect is found and that
                 random data is not flagged more often than it should be
```

## Limitations

- **One mostly fearful year.** Greed appeared on 61 of 365 days, almost all in two spells between
  August and October 2026. A modest effect could go undetected.
- **The most active traders are missing.** The API keeps 10,000 fills per wallet, so the 70 sampled
  wallets that reached the limit were excluded.
- **Not every trader is listed.** The leaderboard file is mostly accounts with over $2M in lifetime
  volume.
- **Realised PnL only.** Profits are dated to the day a position closed. Open positions and the
  traders' own funding payments are not counted.
- **Association, not cause.** Volatility and momentum feed into the index, so it overlaps with
  recent prices.
- **Backtest.** Assumes 4.5 bps per side and no slippage.

This is a research exercise, not trading advice.

## Author

Rahul Akhade
