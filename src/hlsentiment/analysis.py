"""Performance summaries and hypothesis tests.

The index has one value per day, so a day (not a fill) is the unit of observation. Testing
211k fills as if they were independent makes any difference look significant.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

FEAR = ["Extreme Fear", "Fear"]
GREED = ["Greed", "Extreme Greed"]


def summarise(fills: pd.DataFrame, by: str | list[str]) -> pd.DataFrame:
    """PnL, win rate and return on volume for each group."""
    grouped = fills.groupby(by, observed=True)
    table = pd.DataFrame(
        {
            "days": grouped["date"].nunique(),
            "fills": grouped.size(),
            "closing_fills": grouped["is_close"].sum(),
            "gross_pnl": grouped["closed_pnl"].sum(),
            "net_pnl": grouped["net_pnl"].sum(),
            "volume": grouped["size_usd"].sum(),
        }
    )
    closes = table["closing_fills"].where(table["closing_fills"] > 0)
    table["win_rate"] = grouped["is_win"].sum() / closes
    table["net_bps"] = 1e4 * table["net_pnl"] / table["volume"]
    return table


def daily_performance(fills: pd.DataFrame) -> pd.DataFrame:
    """One row per trading day: sentiment plus the pooled return on volume, in basis points."""
    daily = fills.groupby("date").agg(
        value=("value", "first"),
        regime=("regime", "first"),
        net_pnl=("net_pnl", "sum"),
        volume=("size_usd", "sum"),
    )
    daily["net_bps"] = 1e4 * daily["net_pnl"] / daily["volume"]
    return daily


def regime_intervals(
    daily: pd.DataFrame, n_boot: int = 5_000, seed: int = 0, level: float = 0.95
) -> pd.DataFrame:
    """Bootstrap interval for each regime's return on volume, resampling whole days."""
    rng = np.random.default_rng(seed)
    tail = 100 * (1 - level) / 2
    rows = {}
    for regime, group in daily.groupby("regime", observed=True):
        pnl, volume = group["net_pnl"].to_numpy(), group["volume"].to_numpy()
        picks = rng.integers(0, len(group), size=(n_boot, len(group)))
        draws = 1e4 * pnl[picks].sum(axis=1) / volume[picks].sum(axis=1)
        low, high = np.percentile(draws, [tail, 100 - tail])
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


def sentiment_tests(fills: pd.DataFrame, min_days_per_side: int = 5) -> dict[str, float]:
    """Test the link between sentiment and performance per day and per account.

    The fill-level p-value is reported only to show how misleading it is.
    """
    daily = daily_performance(fills)
    value, bps = daily["value"].to_numpy(float), daily["net_bps"].to_numpy(float)

    value_rank, bps_rank = stats.rankdata(value), stats.rankdata(bps)

    def rank_correlation(shift: int) -> float:
        return float(np.corrcoef(np.roll(value_rank, shift), bps_rank)[0, 1])

    fear, greed = daily["regime"].isin(FEAR).to_numpy(), daily["regime"].isin(GREED).to_numpy()

    def median_gap(shift: int) -> float:
        return float(np.median(bps[np.roll(fear, shift)]) - np.median(bps[np.roll(greed, shift)]))

    results: dict[str, float] = {"days": len(daily)}
    if len(daily) < 10 or np.ptp(value) == 0 or np.ptp(bps) == 0:
        raise ValueError("Need at least 10 varied trading days to test for a relationship.")
    results["daily_spearman"] = rank_correlation(0)
    results["daily_spearman_p"] = _circular_shift_p(
        results["daily_spearman"], rank_correlation, len(daily)
    )
    if fear.any() and greed.any():
        results["fear_minus_greed_median_bps"] = median_gap(0)
        results["fear_minus_greed_p"] = _circular_shift_p(median_gap(0), median_gap, len(daily))

    # Same trader, fear days versus greed days: controls for who happened to be active when.
    sided = fills.assign(
        side=np.select([fills["regime"].isin(FEAR), fills["regime"].isin(GREED)], ["fear", "greed"],
                       default="neutral")
    )
    per_account = sided.groupby(["account", "side"]).agg(
        pnl=("net_pnl", "sum"), volume=("size_usd", "sum"), days=("date", "nunique")
    )
    per_account = per_account[per_account["days"] >= min_days_per_side]
    paired = (1e4 * per_account["pnl"] / per_account["volume"]).unstack()
    paired = paired.reindex(columns=["fear", "greed"]).dropna()
    results["paired_accounts"] = len(paired)
    if len(paired) >= 6:
        gap = paired["fear"] - paired["greed"]
        results["accounts_better_in_fear"] = int((gap > 0).sum())
        results["paired_median_gap_bps"] = float(gap.median())
        results["paired_wilcoxon_p"] = float(stats.wilcoxon(gap).pvalue)

    naive = stats.spearmanr(fills["value"], fills["closed_pnl"])
    results["naive_fill_spearman"] = float(naive.statistic)
    results["naive_fill_p"] = float(naive.pvalue)
    return results


def account_concentration(fills: pd.DataFrame) -> pd.DataFrame:
    """Net PnL per account, largest first, with the running share of the total."""
    table = fills.groupby("account")["net_pnl"].sum().sort_values(ascending=False).to_frame()
    table["cumulative"] = table["net_pnl"].cumsum()
    return table.reset_index()
