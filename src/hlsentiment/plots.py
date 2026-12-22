"""Figures. Every function returns a matplotlib Figure and writes nothing."""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.figure import Figure

from hlsentiment.analysis import summarise
from hlsentiment.data import REGIMES

BLUE, ORANGE, AQUA, GRID, INK, MUTED = (
    "#257de0", "#f47230", "#00b894", "#e6e6e6", "#191919", "#666666",
)
DIVERGING = LinearSegmentedColormap.from_list("loss_gain", ["#ec4647", "#efefef", BLUE])
STYLE = {
    "figure.facecolor": "white",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": GRID,
    "axes.labelcolor": MUTED,
    "axes.titlecolor": INK,
    "axes.titlelocation": "left",
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.axisbelow": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "xtick.major.size": 0,
    "ytick.major.size": 0,
    "text.parse_math": False,  # otherwise "$1k-$10k" is typeset as an equation
}


def regime_performance(intervals: pd.DataFrame, by_regime: pd.DataFrame) -> Figure:
    """Return on volume with intervals, beside the win rate of closing orders."""
    with plt.rc_context(STYLE):
        fig, (left, right) = plt.subplots(1, 2, figsize=(12, 4.6), layout="constrained")
        shown = intervals.reindex(REGIMES).dropna(subset="low")
        x = np.arange(len(shown))
        errors = np.abs(shown[["low", "high"]].to_numpy().T - shown["net_bps"].to_numpy())
        left.errorbar(x, shown["net_bps"], yerr=errors, fmt="o", ms=9, lw=2, color=BLUE)
        left.axhline(0, color=MUTED, lw=1)
        left.set_xticks(x, [f"{name}\n{int(n)} days" for name, n in shown["days"].items()])
        left.set_xlim(-0.5, len(shown) - 0.5)
        left.set_ylabel("Net PnL / volume (bps)")
        left.set_title("Return on volume, with 95% interval")
        left.grid(axis="y")

        rates = 100 * by_regime["win_rate"].reindex(shown.index)
        bars = right.bar(rates.index, rates, width=0.45, color=BLUE)
        right.bar_label(bars, fmt="%.0f%%", padding=3, color=INK)
        right.set_ylim(0, 100)
        right.set_ylabel("Closing orders in profit (%)")
        right.set_title("Win rate on closing orders")
        right.grid(axis="y")
        return fig


def daily_scatter(daily: pd.DataFrame, rho: float, p_value: float) -> Figure:
    """Each trading day's index value against the median trader's return."""
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(9, 4.8), layout="constrained")
        ax.scatter(daily["value"], daily["median_trader_bps"], s=36, color=BLUE, alpha=0.55, lw=0)
        ax.axhline(0, color=MUTED, lw=1)
        ax.set_yscale("symlog", linthresh=10)
        ax.yaxis.set_major_formatter("{x:,.0f}")
        ax.set_xlim(0, 100)
        ax.set_xlabel("Fear & Greed Index (0 = extreme fear, 100 = extreme greed)")
        ax.set_ylabel("Median trader's net PnL / volume\n(bps, log scale beyond ±10)")
        ax.set_title(
            f"Each dot is one day: Spearman {rho:+.2f}, p = {p_value:.3f}, n = {len(daily)}"
        )
        ax.grid(axis="y")
        return fig


def segment_heatmaps(orders: pd.DataFrame, min_days: int = 10) -> Figure:
    """Return on volume by regime within each segment, for regimes seen on enough days."""
    days = orders.groupby("regime", observed=True)["date"].nunique()
    regimes = [regime for regime in REGIMES if days.get(regime, 0) >= min_days]
    segments = {
        "session": "Session (UTC hours)", "size_tier": "Order size", "account_type": "Account type",
    }
    tables = {
        title: summarise(orders, [column, "regime"])["net_bps"].unstack().reindex(columns=regimes)
        for column, title in segments.items()
    }
    values = np.concatenate([table.to_numpy(float).ravel() for table in tables.values()])
    limit = max(float(np.nanmax(np.abs(values))), 1e-9)
    with plt.rc_context(STYLE):
        fig, axes = plt.subplots(
            len(tables), 1, figsize=(9, 7), layout="constrained", sharex=True,
            height_ratios=[len(table) for table in tables.values()],
        )
        for ax, (title, table) in zip(axes, tables.items(), strict=True):
            image = ax.imshow(
                table.to_numpy(float), cmap=DIVERGING, norm=TwoSlopeNorm(0, -limit, limit),
                aspect="auto",
            )
            ax.set_yticks(range(len(table)), table.index)
            ax.set_xticks(range(len(regimes)), regimes)
            ax.set_title(title)
            ax.spines[:].set_visible(False)
            for (row, column), value in np.ndenumerate(table.to_numpy(float)):
                if np.isfinite(value):
                    ink = "white" if abs(value) > 0.7 * limit else INK
                    ax.text(column, row, f"{value:+.1f}", ha="center", va="center", color=ink)
        fig.colorbar(image, ax=axes, label="Net PnL / volume (bps)", shrink=0.6)
        return fig


def account_pnl(concentration: pd.DataFrame) -> Figure:
    """Net PnL of every account, best to worst."""
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(9, 4.4), layout="constrained")
        pnl = concentration["net_pnl"] / 1e3
        ax.bar(np.arange(1, len(pnl) + 1), pnl, width=0.7, color=BLUE)
        ax.axhline(0, color=MUTED, lw=1)
        ax.set_yscale("symlog", linthresh=1)
        ax.yaxis.set_major_formatter("{x:,.0f}")
        ax.set_xlabel("Account, ranked by net PnL")
        ax.set_ylabel("Net PnL ($ thousand, log scale beyond ±1)")
        ax.set_title("Net PnL per account")
        ax.grid(axis="y")
        return fig


def equity_curves(equity: pd.DataFrame) -> Figure:
    """Growth of $1 under each rule."""
    colours = {
        "Buy and hold": MUTED, "Contrarian long/short": BLUE,
        "Contrarian long/flat": AQUA, "Momentum long/short": ORANGE,
    }
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(10, 4.8), layout="constrained")
        for name, series in equity.items():
            ax.plot(series.index, series, lw=2, color=colours[name],
                    label=f"{name} (${series.iloc[-1]:.2f})")
        ax.axhline(1, color=GRID, lw=1)
        ax.set_ylabel("Value of $1")
        ax.set_title("BTC sentiment rules, after trading costs and funding")
        ax.legend(frameon=False, labelcolor=INK)
        ax.grid(axis="y")
        return fig
