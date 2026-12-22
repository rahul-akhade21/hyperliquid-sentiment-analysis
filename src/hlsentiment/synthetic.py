"""Random data in the collected files' format, for tests and for trying the pipeline.

By default sentiment and performance are unrelated. `effect` plants a known relationship so the
tests can check that the statistics find one when it exists.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from hlsentiment.data import REGIMES


def write_data(
    folder: str | Path, days: int = 300, accounts: int = 30, orders_per_day: int = 100,
    effect: float = 0.0, seed: int = 0,
) -> Path:
    """Write orders, sentiment and market files to `folder` and return it.

    `effect` is added to a closing order's return, in standard deviations of that return, as the
    index moves one of its standard deviations towards fear.
    """
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2024-01-01", periods=days, freq="D")
    level = np.zeros(days)
    for day in range(1, days):
        level[day] = 0.9 * level[day - 1] + rng.normal(0, 0.44)
    value = np.clip(np.round(50 + 22 * level), 0, 100).astype(int)
    labels = pd.cut(value, [-1, 24, 46, 54, 75, 100], labels=REGIMES)

    n = days * orders_per_day
    day = np.repeat(np.arange(days), orders_per_day)
    account = rng.integers(0, accounts, n)
    size = np.exp(rng.normal(6 + 4 * account / accounts, 1.2)).round(2) + 1
    direction = rng.choice(["Open Long", "Open Short", "Close Long", "Close Short"], n)
    closing = np.char.startswith(direction, "Close")
    trade_return = 0.02 * (rng.normal(size=n) - effect * level[day])
    time = dates[day] + pd.to_timedelta(rng.integers(0, 86_400, n), unit="s")

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(
        {
            "account": [f"synthetic_{i:02d}" for i in account],
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "coin": "BTC",
            "direction": direction,
            "size_usd": size,
            "closed_pnl": np.where(closing, size * trade_return, 0).round(4),
            "fee": (size * 0.00045).round(6),
        }
    ).to_csv(folder / "orders.csv.gz", index=False)
    pd.DataFrame(
        {"date": dates.strftime("%Y-%m-%d"), "value": value, "classification": labels.astype(str)}
    ).to_csv(folder / "sentiment.csv", index=False)
    market_dates = pd.date_range(dates[0] - pd.Timedelta(days=1), dates[-1])
    pd.DataFrame(
        {
            "date": market_dates.strftime("%Y-%m-%d"),
            "close": (60_000 * np.exp(np.cumsum(rng.normal(0, 0.025, days + 1)))).round(1),
            "funding_rate": rng.normal(1e-4, 1e-4, days + 1).round(8),
        }
    ).to_csv(folder / "btc_daily.csv", index=False)
    return folder
