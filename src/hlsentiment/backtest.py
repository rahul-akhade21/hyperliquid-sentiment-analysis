"""Backtest sentiment rules on an actual price series.

Prices are the last fill of each UTC day for one coin. A position chosen from day t's index is
entered at day t's close and earns the move to the next close, so no future data is used.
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


def daily_closes(trades: pd.DataFrame, coin: str = "BTC") -> pd.Series:
    """Last traded price per UTC day. Expects trades sorted by timestamp."""
    closes = trades.loc[trades["coin"] == coin].groupby("date")["price"].last()
    if len(closes) < 30:
        raise ValueError(f"Only {len(closes)} days of {coin} prices; need at least 30.")
    return closes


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
    closes: pd.Series,
    sentiment: pd.DataFrame,
    cost_bps: float = 4.5,
    max_gap_days: int = 3,
    block: int = 10,
    n_boot: int = 5_000,
    seed: int = 0,
) -> BacktestResult:
    """Run every rule in STRATEGIES over the same days.

    Costs are charged on turnover, including the first entry and last exit. Where the coin has
    no price for more than `max_gap_days`, every rule sits in cash. Funding is not modelled.
    """
    frame = closes.rename("close").to_frame().join(sentiment.set_index("date"), how="inner")
    if len(frame) < 30:
        raise ValueError("Fewer than 30 days have both a price and a sentiment reading.")
    gap = frame.index.to_series().diff().shift(-1).dt.days
    move = frame["close"].shift(-1) / frame["close"] - 1
    frame, gap, move = frame.iloc[:-1], gap.iloc[:-1], move.iloc[:-1]
    tradable = gap <= max_gap_days
    if tradable.sum() < 20:
        raise ValueError("Too few consecutive days of prices to backtest.")
    years = gap[tradable].sum() / 365
    periods_per_year = tradable.sum() / years

    returns, metrics = {}, {}
    for name, rule in STRATEGIES.items():
        position = frame["regime"].astype(str).map(rule).where(tradable, 0)
        turnover = position.diff().abs().fillna(position.abs())
        turnover.iloc[-1] += abs(position.iloc[-1])
        net = position * move - turnover * cost_bps / 1e4
        returns[name] = net
        active = net[tradable]
        volatility = active.std(ddof=1) * np.sqrt(periods_per_year)
        metrics[name] = {
            "total_return": (1 + net).prod() - 1,
            "annual_volatility": volatility,
            "sharpe": active.mean() * periods_per_year / volatility if volatility > 0 else np.nan,
            "max_drawdown": _max_drawdown(net),
            "time_in_market": float((position[tradable] != 0).mean()),
            "turnover": turnover.sum(),
        }
        if name != "Buy and hold":
            excess = (net - returns["Buy and hold"])[tradable].to_numpy()
            low, high = _block_bootstrap_mean(excess, block, n_boot, seed)
            metrics[name] |= {
                "annual_excess": excess.mean() * periods_per_year,
                "annual_excess_low": low * periods_per_year,
                "annual_excess_high": high * periods_per_year,
            }
    table = pd.DataFrame(metrics).T
    table.attrs = {"tradable_intervals": int(tradable.sum()), "years": float(years)}
    # Stamp each return on the day it is earned, not the day the position was opened.
    out = pd.DataFrame(returns)
    out.index = out.index + pd.to_timedelta(gap.to_numpy(), unit="D")
    return BacktestResult(table, out)
