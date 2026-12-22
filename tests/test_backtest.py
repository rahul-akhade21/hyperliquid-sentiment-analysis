import numpy as np
import pandas as pd
import pytest

from hlsentiment.backtest import run_backtest
from hlsentiment.data import REGIMES


def make_inputs(prices, regimes, dates=None):
    dates = pd.date_range("2024-01-01", periods=len(prices)) if dates is None else dates
    sentiment = pd.DataFrame(
        {"date": dates, "value": 50, "regime": pd.Categorical(regimes, REGIMES, ordered=True)}
    )
    return pd.Series(prices, index=dates, dtype=float), sentiment


def test_buy_and_hold_equals_the_price_change():
    prices = np.linspace(100, 150, 60)
    result = run_backtest(*make_inputs(prices, ["Neutral"] * 60), cost_bps=0)
    assert result.metrics.loc["Buy and hold", "total_return"] == pytest.approx(0.5)
    assert result.metrics.loc["Contrarian long/short", "total_return"] == 0


def test_signal_earns_the_next_move_not_the_same_day():
    """Fear appears on the day of a 10% drop. The rule must not be charged for that drop."""
    prices = [100.0] * 20 + [90.0] * 20 + [99.0] * 20
    regimes = ["Neutral"] * 20 + ["Fear"] + ["Neutral"] * 18 + ["Fear"] + ["Neutral"] * 20
    result = run_backtest(*make_inputs(prices, regimes), cost_bps=0)
    assert result.metrics.loc["Contrarian long/flat", "total_return"] == pytest.approx(0.1)
    earned = result.returns["Contrarian long/flat"]
    assert earned[earned != 0].index.tolist() == [pd.Timestamp("2024-02-10")]


def test_costs_cover_entry_flips_and_exit():
    regimes = ["Fear"] * 20 + ["Greed"] * 20
    metrics = run_backtest(*make_inputs([100.0] * 40, regimes), cost_bps=10).metrics
    assert metrics.loc["Buy and hold", "turnover"] == 2
    assert metrics.loc["Contrarian long/short", "turnover"] == 4
    assert metrics.loc["Contrarian long/short", "total_return"] == pytest.approx(-0.004, abs=1e-5)


def test_long_price_gaps_are_sat_out():
    dates = pd.date_range("2024-01-01", periods=30).append(
        pd.date_range("2024-06-01", periods=30)
    )
    prices = [100.0] * 30 + [300.0] * 30
    result = run_backtest(*make_inputs(prices, ["Fear"] * 60, dates), cost_bps=0)
    assert result.metrics["total_return"].abs().max() == 0
    assert result.metrics.attrs["tradable_intervals"] == 58
