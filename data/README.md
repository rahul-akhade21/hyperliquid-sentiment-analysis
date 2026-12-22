# Data

Everything here is downloaded by `hlsentiment-collect` from public APIs, using the settings in
`collection.json`.

| File | Contents | Source |
|---|---|---|
| `orders.csv.gz` | Perpetual-futures orders: account, UTC time, coin, direction, notional, realised PnL, fee | Hyperliquid API |
| `sentiment.csv` | Daily Fear & Greed value (0 to 100) and label | [alternative.me](https://alternative.me/crypto/fear-and-greed-index/) |
| `btc_daily.csv` | Daily BTC close and that day's summed funding rate | Hyperliquid API |
| `manifest.json` | Period, sample sizes and every exclusion | This project |

## How wallets were chosen

1. List every address in Hyperliquid's leaderboard file, including accounts that are now empty.
2. Draw a seeded random sample. Profit, size and recent activity play no part.
3. Drop wallets with 10,000 or more fills since the period began. The API keeps only the latest
   10,000, so their year would be incomplete. This removes the most active traders.
4. Keep the wallets that traded perpetuals during the period.

Partial fills of the same order are combined, and spot trades are left out. Wallet addresses are
replaced with labels such as `trader_001`.

`closed_pnl` excludes fees: in raw fills it equals size times the difference between the exit
price and the average entry price.

## Refreshing

Run `hlsentiment-collect`, or start the "Collect data" workflow on GitHub. It takes over an hour
because of Hyperliquid's rate limit. A later run covers a later period, so its numbers will differ.
