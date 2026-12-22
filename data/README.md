# Data

Put these two files in `data/raw/`. They are git-ignored because the trade file is large and
contains third-party wallet addresses.

### `historical_data.csv`: Hyperliquid fills (211,224 rows in the original run)

| Column | Use |
|---|---|
| `Account` | Trader wallet |
| `Coin` | Market symbol. `BTC` supplies the backtest's price series |
| `Execution Price`, `Size USD` | Fill price and notional |
| `Direction` | `Open Long`, `Close Short`, `Buy`, ... Separates opening from closing fills |
| `Closed PnL`, `Fee` | Realised PnL and fee |
| `Timestamp IST` | `DD-MM-YYYY HH:MM`, Indian Standard Time |

The remaining columns are ignored.

### `fear_greed_index.csv`: Crypto Fear & Greed Index (2,644 rows in the original run)

| Column | Use |
|---|---|
| `date` | `YYYY-MM-DD`, treated as a UTC day |
| `value` | 0 (extreme fear) to 100 (extreme greed) |
| `classification` | `Extreme Fear`, `Fear`, `Neutral`, `Greed`, `Extreme Greed` |

The index is published by [alternative.me](https://alternative.me/crypto/fear-and-greed-index/).

No data to hand? `hlsentiment --synthetic` generates random data in the same format.
