"""Backtest sentiment rules on an actual price series.

A position chosen from day t's index is entered at day t's close and earns day t+1's move, so no
future data is used. Longs pay the perpetual's funding rate and shorts receive it.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

STRATEGIES: dict[str, dict[str, int]] = {
    "Buy and hold": dict.fromkeys(["Extreme Fear", "Fear", "Neutral", "Greed", "Extreme Greed"], 1),
    "Contrarian long/short": {
        "Extreme Fear": 1, "Fear": 1, "Neutral": 0, "Greed": -1, "Extreme Greed": -1,
    },
    "Contrarian long/flat": {
        "Extreme Fear": 1, "Fear": 1, "Neutral": 0, "Greed": 0, "Extreme Greed": 0,
    },
    "Momentum long/short": {
        "Extreme Fear": -1, "Fear": -1, "Neutral": 0, "Greed": 1, "Extreme Greed": 1,
    },
}


@dataclass(frozen=True)
class BacktestResult:
    metrics: pd.DataFrame
    returns: pd.DataFrame

    @property
    def equity(self) -> pd.DataFrame:
        return (1 + self.returns).cumprod()


def _max_drawdown(returns: pd.Series) -> float:
    equity = np.concatenate([[1.0], (1 + returns).cumprod()])
    return float((equity / np.maximum.accumulate(equity) - 1).min())


def _block_bootstrap_mean(
    values: np.ndarray, block: int, n_boot: int, seed: int
) -> tuple[float, float]:
    """95% interval for a mean from a circular block bootstrap."""
    rng = np.random.default_rng(seed)
    n = len(values)
    starts = rng.integers(0, n, size=(n_boot, -(-n // block)))
    picks = (starts[..., None] + np.arange(block)).reshape(n_boot, -1)[:, :n] % n
    low, high = np.percentile(values[picks].mean(axis=1), [2.5, 97.5])
    return float(low), float(high)


def run_backtest(
    market: pd.DataFrame,
    sentiment: pd.DataFrame,
    cost_bps: float = 4.5,
    block: int = 10,
    n_boot: int = 5_000,
    seed: int = 0,
) -> BacktestResult:
    """Run every rule in STRATEGIES over the same days.

    Costs are charged on turnover, including the first entry and last exit. A day without a
    reading uses the last one, for at most three days.
    """
    regime = sentiment.set_index("date")["regime"].astype(str)
    regime = regime.reindex(market.index).ffill(limit=3)
    # Everything below is indexed by the day a return is earned, one day after the signal.
    signal = regime.shift(1).dropna()
    earned = market.loc[signal.index]
    if len(signal) < 30:
        raise ValueError("Fewer than 30 days have both a price and a sentiment reading.")

    returns, metrics = {}, {}
    for name, rule in STRATEGIES.items():
        position = signal.map(rule)
        turnover = position.diff().abs().fillna(position.abs())
        turnover.iloc[-1] += abs(position.iloc[-1])
        net = position * (earned["btc_return"] - earned["funding_rate"])
        net -= turnover * cost_bps / 1e4
        returns[name] = net
        volatility = net.std(ddof=1) * np.sqrt(365)
        metrics[name] = {
            "total_return": (1 + net).prod() - 1,
            "annual_volatility": volatility,
            "sharpe": net.mean() * 365 / volatility if volatility > 0 else np.nan,
            "max_drawdown": _max_drawdown(net),
            "time_in_market": float((position != 0).mean()),
            "turnover": turnover.sum(),
        }
        if name != "Buy and hold":
            excess = (net - returns["Buy and hold"]).to_numpy()
            low, high = _block_bootstrap_mean(excess, block, n_boot, seed)
            metrics[name] |= {
                "annual_excess": excess.mean() * 365,
                "annual_excess_low": low * 365,
                "annual_excess_high": high * 365,
            }
    return BacktestResult(pd.DataFrame(metrics).T, pd.DataFrame(returns))
