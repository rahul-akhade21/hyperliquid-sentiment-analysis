# Hyperliquid trader performance vs. market sentiment

[![CI](https://github.com/rahul-akhade21/hyperliquid-sentiment-analysis/actions/workflows/ci.yml/badge.svg)](https://github.com/rahul-akhade21/hyperliquid-sentiment-analysis/actions/workflows/ci.yml)

"Be fearful when others are greedy, and greedy when others are fearful." This project tests that
advice on 211,000 fills from Hyperliquid, a crypto derivatives exchange, matched to the daily
[Crypto Fear & Greed Index](https://alternative.me/crypto/fear-and-greed-index/).

It asks two questions:

1. Did these traders perform differently on fearful days than on greedy days?
2. Would a simple rule that trades on the index have beaten holding BTC?

## Results so far

The first full-data run ([saved notebook output](https://github.com/rahul-akhade21/hyperliquid-sentiment-analysis/blob/fc843c64b0aac14d7638782cd295a630d9e4a22a/analysis.ipynb))
**does not support the contrarian idea**. Traders made money on average in every regime, and the
highest average came in extreme greed.

| Regime | Fills | Mean closed PnL per fill |
|---|---:|---:|
| Extreme Fear | 21,397 | $34.54 |
| Fear | 61,795 | $54.33 |
| Neutral | 37,676 | $34.32 |
| Greed | 50,248 | $42.79 |
| Extreme Greed | 39,960 | $67.95 |

The rank correlation between sentiment and PnL was +0.03, which is close to nothing.

That run treated every fill as independent, ignored fees and joined on Indian rather than UTC
dates. The pipeline in this repository fixes those problems. **Its full-data results are not
published here yet**; the table above is from the earlier method.

## Method

| Decision | Why |
|---|---|
| Test days, not fills | The index has one value per day. Thousands of fills on one day are not thousands of independent observations, and treating them that way makes any difference look significant. |
| Circular-shift p-values | The index drifts slowly. Shifting it against performance keeps that drift in the null distribution, which an ordinary shuffle would destroy. |
| Compare each account with itself | Different traders are active at different times. A paired Wilcoxon test removes that mix effect. |
| Win rate on closing fills only | An opening fill has zero realised PnL by definition. Counting it as a loss understates the win rate. |
| Return on volume, net of fees | Dollar PnL is dominated by the largest accounts. |
| Convert IST to UTC before joining | Otherwise the 5.5-hour offset gives some fills the wrong day's reading. |
| Backtest on prices | Rules hold BTC, using prices taken from the fills. Today's index sets the position at today's close, which earns the next day's move, with 4.5 bps cost per side. |
| Always show the opposite rule | The momentum rule mirrors the contrarian one, so the better of the two is not quietly selected. |

## Run it

Requires Python 3.10+.

```bash
git clone https://github.com/rahul-akhade21/hyperliquid-sentiment-analysis.git
cd hyperliquid-sentiment-analysis
pip install -e ".[dev]"

hlsentiment --synthetic   # try it now on random data
hlsentiment               # full run; put the two CSV files in data/raw/ first
pytest
```

The full run writes `summary.md`, `metrics.json`, CSV tables and five figures to `results/`.
[`data/README.md`](data/README.md) describes the input files.
[`analysis.ipynb`](analysis.ipynb) walks through the same steps.

## Layout

```
src/hlsentiment/
  data.py        load, validate, convert time zones, join
  analysis.py    summaries, bootstrap intervals, hypothesis tests
  backtest.py    trading rules, costs, risk metrics
  plots.py       figures
  synthetic.py   random data, with an optional planted effect
  cli.py         command line entry point
tests/           includes checks that a planted effect is found and that
                 random data is not flagged more often than it should be
```

## Limitations

- **Few traders.** The sample is a small set of accounts and may not represent the exchange.
- **Association, not cause.** Volatility and momentum feed into the index, so sentiment and
  recent prices overlap.
- **Realised PnL only.** Open positions are not marked to market, so a profit is dated to the day
  it was closed.
- **Fees.** `Closed PnL` is assumed to exclude fees, and all fees are assumed to be in USD.
- **Backtest.** Funding payments and slippage are not modelled. Days without BTC fills have no
  price, and gaps over three days are sat out.

This is a research exercise, not trading advice.

## Author

Rahul Akhade
