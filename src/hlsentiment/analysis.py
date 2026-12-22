"""Performance summaries and hypothesis tests.

The index has one value per day, so a day (not a fill) is the unit of observation. Testing
thousands of orders as if they were independent makes any difference look significant.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

FEAR = ["Extreme Fear", "Fear"]
GREED = ["Greed", "Extreme Greed"]


def summarise(orders: pd.DataFrame, by: str | list[str]) -> pd.DataFrame:
    """PnL, win rate and return on volume for each group."""
    grouped = orders.groupby(by, observed=True)
    table = pd.DataFrame(
        {
            "days": grouped["date"].nunique(),
            "orders": grouped.size(),
            "closing_orders": grouped["is_close"].sum(),
            "gross_pnl": grouped["closed_pnl"].sum(),
            "net_pnl": grouped["net_pnl"].sum(),
            "volume": grouped["size_usd"].sum(),
        }
    )
    closes = table["closing_orders"].where(table["closing_orders"] > 0)
    table["win_rate"] = grouped["is_win"].sum() / closes
    table["net_bps"] = 1e4 * table["net_pnl"] / table["volume"]
    return table


def daily_performance(orders: pd.DataFrame) -> pd.DataFrame:
    """One row per trading day: sentiment, BTC's move and two views of performance.

    `median_trader_bps` is the median net return on volume among traders who closed something
    that day, so every trader counts equally. `net_bps` pools all volume, so large ones dominate.
    """
    daily = orders.groupby("date").agg(
        value=("value", "first"),
        regime=("regime", "first"),
        btc_return=("btc_return", "first"),
        net_pnl=("net_pnl", "sum"),
        volume=("size_usd", "sum"),
    )
    daily["net_bps"] = 1e4 * daily["net_pnl"] / daily["volume"]
    trader_days = orders.groupby(["date", "account"]).agg(
        pnl=("net_pnl", "sum"), volume=("size_usd", "sum"), closed=("is_close", "any")
    )
    trader_days = trader_days[trader_days["closed"]]
    by_day = (1e4 * trader_days["pnl"] / trader_days["volume"]).groupby("date")
    daily["median_trader_bps"] = by_day.median()
    daily["traders"] = by_day.size()
    return daily.dropna(subset="median_trader_bps")


def regime_intervals(
    daily: pd.DataFrame, n_boot: int = 5_000, seed: int = 0, level: float = 0.95,
    min_days: int = 10,
) -> pd.DataFrame:
    """Bootstrap interval for each regime's return on volume, resampling whole days.

    Regimes seen on fewer than `min_days` days get no interval.
    """
    rng = np.random.default_rng(seed)
    tail = 100 * (1 - level) / 2
    rows = {}
    for regime, group in daily.groupby("regime", observed=True):
        pnl, volume = group["net_pnl"].to_numpy(), group["volume"].to_numpy()
        picks = rng.integers(0, len(group), size=(n_boot, len(group)))
        draws = 1e4 * pnl[picks].sum(axis=1) / volume[picks].sum(axis=1)
        low, high = np.percentile(draws, [tail, 100 - tail])
        if len(group) < min_days:
            low = high = np.nan
        rows[regime] = {
            "net_bps": 1e4 * pnl.sum() / volume.sum(),
            "low": low,
            "high": high,
            "days": len(group),
        }
    return pd.DataFrame(rows).T


def _circular_shift_p(observed: float, statistic, n: int) -> float:
    """Two-sided p-value from every circular shift of the sentiment series.

    Shifting keeps each series' own autocorrelation and breaks only their alignment, which an
    ordinary permutation test does not do for a slow-moving index.
    """
    null = np.array([statistic(shift) for shift in range(1, n)])
    null = null[np.isfinite(null)]
    return float((1 + np.sum(np.abs(null) >= abs(observed) - 1e-12)) / (1 + len(null)))


def _without(ranks: np.ndarray, control: np.ndarray) -> np.ndarray:
    """The part of `ranks` that a straight line in `control` does not explain."""
    slope, intercept = np.polyfit(control, ranks, 1)
    return ranks - (slope * control + intercept)


def _shift_correlation(value: np.ndarray, outcome: np.ndarray) -> tuple[float, float]:
    def correlation(shift: int) -> float:
        return float(np.corrcoef(np.roll(value, shift), outcome)[0, 1])

    observed = correlation(0)
    return observed, _circular_shift_p(observed, correlation, len(value))


def _paired_test(orders: pd.DataFrame, daily: pd.DataFrame, min_days: int) -> dict[str, float]:
    """Compare each account's fear days with its own greed days.

    This controls for who happened to be active when. The Wilcoxon p-value assumes accounts are
    independent, but they all share the same few fearful and greedy spells, so it is too small.
    The shift p-value keeps that shared calendar.
    """
    pnl, volume = (
        orders.pivot_table(index="date", columns="account", values=column, aggfunc="sum")
        .reindex(daily.index).fillna(0).to_numpy()
        for column in ("net_pnl", "size_usd")
    )
    fear, greed = (daily["regime"].isin(side).to_numpy() for side in (FEAR, GREED))

    def gaps(shift: int) -> np.ndarray:
        returns, enough = [], []
        for side in (fear, greed):
            days = np.roll(side, shift)
            enough.append((volume[days] > 0).sum(axis=0) >= min_days)
            with np.errstate(invalid="ignore"):
                returns.append(1e4 * pnl[days].sum(axis=0) / volume[days].sum(axis=0))
        return (returns[0] - returns[1])[enough[0] & enough[1]]

    def median_gap(shift: int) -> float:
        gap = gaps(shift)
        return float(np.median(gap)) if len(gap) else np.nan

    observed = gaps(0)
    results: dict[str, float] = {"paired_accounts": len(observed)}
    if len(observed) >= 6:
        results["accounts_better_in_fear"] = int((observed > 0).sum())
        results["paired_median_gap_bps"] = median_gap(0)
        results["paired_shift_p"] = _circular_shift_p(median_gap(0), median_gap, len(daily))
        results["paired_wilcoxon_p"] = float(stats.wilcoxon(observed).pvalue)
    return results


def sentiment_tests(orders: pd.DataFrame, min_days_per_side: int = 5) -> dict[str, float]:
    """Test the link between sentiment and performance per day and per account.

    The primary test is `median_trader_spearman`; the others are checks on it. The order-level
    p-value is reported only to show how misleading it is.
    """
    daily = daily_performance(orders)
    if len(daily) < 10 or daily["value"].nunique() < 2 or daily["median_trader_bps"].nunique() < 2:
        raise ValueError("Need at least 10 varied trading days to test for a relationship.")
    value = stats.rankdata(daily["value"])
    median_trader = stats.rankdata(daily["median_trader_bps"])
    btc = stats.rankdata(daily["btc_return"])

    results: dict[str, float] = {"days": len(daily)}
    for name, left, right in [
        ("median_trader", value, median_trader),
        ("median_trader_given_btc", _without(value, btc), _without(median_trader, btc)),
        ("pooled", value, stats.rankdata(daily["net_bps"])),
    ]:
        results[f"{name}_spearman"], results[f"{name}_p"] = _shift_correlation(left, right)

    results |= _paired_test(orders, daily, min_days_per_side)

    naive = stats.spearmanr(orders["value"], orders["closed_pnl"])
    results["naive_order_spearman"] = float(naive.statistic)
    results["naive_order_p"] = float(naive.pvalue)
    return results


def account_concentration(orders: pd.DataFrame) -> pd.DataFrame:
    """Net PnL per account, largest first, with the running share of the total."""
    table = orders.groupby("account")["net_pnl"].sum().sort_values(ascending=False).to_frame()
    table["cumulative"] = table["net_pnl"].cumsum()
    return table.reset_index()
