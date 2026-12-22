import pandas as pd
import pytest

from hlsentiment.analysis import daily_performance, regime_intervals, sentiment_tests, summarise
from hlsentiment.data import build_dataset, load_sentiment, load_trades
from hlsentiment.synthetic import write_raw_data


def make_fills(folder, **kwargs):
    trades_path, sentiment_path = write_raw_data(folder, **kwargs)
    return build_dataset(load_trades(trades_path)[0], load_sentiment(sentiment_path))


def test_planted_effect_is_found(tmp_path):
    results = sentiment_tests(make_fills(tmp_path, effect=0.5))
    assert results["daily_spearman"] < -0.3
    assert results["daily_spearman_p"] < 0.05
    assert results["fear_minus_greed_median_bps"] > 0
    assert results["accounts_better_in_fear"] > results["paired_accounts"] / 2


def test_false_positive_rate_is_controlled(tmp_path):
    """With no real effect, about 5% of samples should fall below p = 0.05."""
    p_values = [
        sentiment_tests(make_fills(tmp_path / str(seed), days=120, fills_per_day=20, seed=seed))[
            "daily_spearman_p"
        ]
        for seed in range(40)
    ]
    assert sum(p < 0.05 for p in p_values) <= 6


def test_summary_matches_hand_calculation():
    fills = pd.DataFrame(
        {
            "regime": ["Fear"] * 3, "date": pd.to_datetime(["2024-01-01"] * 2 + ["2024-01-02"]),
            "is_close": [True, True, False], "is_win": [True, False, False],
            "closed_pnl": [30.0, -10.0, 0.0], "net_pnl": [29.0, -11.0, -1.0],
            "size_usd": [1000.0, 1000.0, 1000.0],
        }
    )
    row = summarise(fills, "regime").loc["Fear"]
    assert (row["days"], row["closing_fills"], row["win_rate"]) == (2, 2, 0.5)
    assert row["net_bps"] == pytest.approx(1e4 * 17 / 3000)


def test_intervals_contain_the_estimate(tmp_path):
    intervals = regime_intervals(daily_performance(make_fills(tmp_path)))
    assert ((intervals["low"] <= intervals["net_bps"])
            & (intervals["net_bps"] <= intervals["high"])).all()
