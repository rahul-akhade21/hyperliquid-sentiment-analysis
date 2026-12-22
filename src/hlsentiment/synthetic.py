"""Random data in the raw files' format, for tests and for trying the pipeline.

By default sentiment and performance are unrelated. `effect` plants a known relationship so the
tests can check that the statistics find one when it exists.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from hlsentiment.data import REGIMES


def make_raw_data(
    days: int = 300, accounts: int = 16, fills_per_day: int = 60, effect: float = 0.0, seed: int = 0
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (trades, sentiment) as they would be read from the raw CSV files.

    `effect` is added to a closing fill's return, in standard deviations of that return, as the
    index moves one of its standard deviations towards fear.
    """
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2024-01-01", periods=days, freq="D")
    level = np.zeros(days)
    for day in range(1, days):
        level[day] = 0.9 * level[day - 1] + rng.normal(0, 0.44)
    value = np.clip(np.round(50 + 22 * level), 0, 100).astype(int)
    labels = pd.cut(value, [-1, 24, 46, 54, 75, 100], labels=REGIMES)
    sentiment = pd.DataFrame(
        {"value": value, "classification": labels.astype(str), "date": dates.strftime("%Y-%m-%d")}
    )

    n = days * fills_per_day
    day = np.repeat(np.arange(days), fills_per_day)
    btc = 60_000 * np.exp(np.cumsum(rng.normal(0, 0.025, days)))
    coin = rng.choice(["BTC", "ETH", "HYPE"], n)
    price = np.select([coin == "BTC", coin == "ETH"], [btc[day], btc[day] / 20], btc[day] / 2_500)
    account = rng.integers(0, accounts, n)
    size = np.exp(rng.normal(6 + 4 * account / accounts, 1.2)).round(2) + 1
    direction = rng.choice(["Open Long", "Open Short", "Close Long", "Close Short"], n)
    closing = np.char.startswith(direction, "Close")
    trade_return = 0.02 * (rng.normal(size=n) - effect * level[day])
    utc = dates[day] + pd.to_timedelta(rng.integers(0, 24 * 60, n), unit="min")
    trades = pd.DataFrame(
        {
            "Account": [f"0xsynthetic{i:02d}" for i in account],
            "Coin": coin,
            "Execution Price": (price * (1 + rng.normal(0, 0.002, n))).round(4),
            "Size USD": size,
            "Direction": direction,
            "Closed PnL": np.where(closing, size * trade_return, 0).round(4),
            "Fee": (size * 0.00045).round(6),
            "Timestamp IST": (utc + pd.Timedelta(hours=5, minutes=30)).strftime("%d-%m-%Y %H:%M"),
        }
    )
    return trades, sentiment


def write_raw_data(folder: str | Path, **kwargs) -> tuple[Path, Path]:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    trades, sentiment = make_raw_data(**kwargs)
    paths = folder / "historical_data.csv", folder / "fear_greed_index.csv"
    trades.to_csv(paths[0], index=False)
    sentiment.to_csv(paths[1], index=False)
    return paths
