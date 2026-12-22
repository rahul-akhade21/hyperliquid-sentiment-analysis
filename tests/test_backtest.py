import pandas as pd
import pytest

from hlsentiment.backtest import run_backtest
from hlsentiment.data import REGIMES


def make_inputs(prices, regimes, funding=0.0):
    dates = pd.date_range("2024-01-01", periods=len(prices), name="date")
    market = pd.DataFrame({"close": prices, "funding_rate": funding}, index=dates, dtype=float)
    market["btc_return"] = market["close"].pct_change()
    regime = pd.Categorical(regimes, REGIMES, ordered=True)
    return market, pd.DataFrame({"date": dates, "value": 50, "regime": regime})


def test_buy_and_hold_equals_the_price_change():
    prices = [100 + i for i in range(51)]
    metrics = run_backtest(*make_inputs(prices, ["Neutral"] * 51), cost_bps=0).metrics
    assert metrics.loc["Buy and hold", "total_return"] == pytest.approx(0.5)
    assert metrics.loc["Contrarian long/short", "total_return"] == 0


def test_signal_earns_the_next_move_not_the_same_day():
    """Fear appears on the day of a 10% drop. The rule must not be charged for that drop."""
    prices = [100.0] * 20 + [90.0] * 20 + [99.0] * 20
    regimes = ["Neutral"] * 20 + ["Fear"] + ["Neutral"] * 18 + ["Fear"] + ["Neutral"] * 20
    result = run_backtest(*make_inputs(prices, regimes), cost_bps=0)
    assert result.metrics.loc["Contrarian long/flat", "total_return"] == pytest.approx(0.1)
    earned = result.returns["Contrarian long/flat"]
    assert earned[earned != 0].index.tolist() == [pd.Timestamp("2024-02-10")]


def test_costs_cover_entry_flips_and_exit():
    regimes = ["Fear"] * 20 + ["Greed"] * 21
    metrics = run_backtest(*make_inputs([100.0] * 41, regimes), cost_bps=10).metrics
    assert metrics.loc["Buy and hold", "turnover"] == 2
    assert metrics.loc["Contrarian long/short", "turnover"] == 4
    assert metrics.loc["Contrarian long/short", "total_return"] == pytest.approx(-0.004, abs=1e-5)


def test_longs_pay_funding_and_shorts_receive_it():
    inputs = make_inputs([100.0] * 41, ["Greed"] * 41, funding=0.001)
    metrics = run_backtest(*inputs, cost_bps=0).metrics["total_return"]
    assert metrics["Buy and hold"] < 0 < metrics["Contrarian long/short"]


def test_a_missing_reading_uses_the_last_one():
    market, sentiment = make_inputs([100.0] * 41, ["Fear"] * 41)
    result = run_backtest(market, sentiment.drop(index=[10, 11]))
    assert len(result.returns) == 40
    assert result.metrics.loc["Contrarian long/flat", "time_in_market"] == 1
