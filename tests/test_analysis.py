import pandas as pd
import pytest

from hlsentiment.analysis import daily_performance, regime_intervals, sentiment_tests, summarise
from hlsentiment.data import build_dataset, load_market, load_orders, load_sentiment
from hlsentiment.synthetic import write_data


def make_orders(folder, **kwargs):
    write_data(folder, **kwargs)
    return build_dataset(
        load_orders(folder / "orders.csv.gz")[0],
        load_sentiment(folder / "sentiment.csv"),
        load_market(folder / "btc_daily.csv"),
    )


def test_planted_effect_is_found(tmp_path):
    results = sentiment_tests(make_orders(tmp_path, effect=0.5))
    for name in ("median_trader", "median_trader_given_btc", "pooled"):
        assert results[f"{name}_spearman"] < -0.3
        assert results[f"{name}_p"] < 0.05
    assert results["paired_shift_p"] < 0.05
    assert results["accounts_better_in_fear"] > results["paired_accounts"] / 2


def test_false_positive_rate_is_controlled(tmp_path):
    """With no real effect, about 5% of samples should fall below p = 0.05."""
    p_values = [
        sentiment_tests(make_orders(tmp_path / str(seed), days=120, orders_per_day=40, seed=seed))[
            "median_trader_p"
        ]
        for seed in range(40)
    ]
    assert sum(p < 0.05 for p in p_values) <= 6


def test_btc_control_removes_a_shared_driver(tmp_path):
    """If BTC's move drives both series, the controlled correlation should be near zero."""
    orders = make_orders(tmp_path)
    move = orders["btc_return"]
    orders["value"] = 50 + 400 * move
    orders["net_pnl"] = orders["size_usd"] * (move + orders["net_pnl"] / orders["size_usd"] / 50)
    results = sentiment_tests(orders)
    assert results["median_trader_spearman"] > 0.9
    assert abs(results["median_trader_given_btc_spearman"]) < 0.2


def test_summary_matches_hand_calculation():
    orders = pd.DataFrame(
        {
            "regime": ["Fear"] * 3, "date": pd.to_datetime(["2024-01-01"] * 2 + ["2024-01-02"]),
            "is_close": [True, True, False], "is_win": [True, False, False],
            "closed_pnl": [30.0, -10.0, 0.0], "net_pnl": [29.0, -11.0, -1.0],
            "size_usd": [1000.0, 1000.0, 1000.0],
        }
    )
    row = summarise(orders, "regime").loc["Fear"]
    assert (row["days"], row["closing_orders"], row["win_rate"]) == (2, 2, 0.5)
    assert row["net_bps"] == pytest.approx(1e4 * 17 / 3000)


def test_median_trader_counts_each_trader_once():
    orders = pd.DataFrame(
        {
            "date": pd.Timestamp("2024-01-01"), "account": ["whale", "b", "c", "opener"],
            "value": 20, "regime": "Fear", "btc_return": 0.0,
            "net_pnl": [1e6, -1.0, -2.0, -9.0], "size_usd": [1e7, 1e3, 1e3, 1e3],
            "is_close": [True, True, True, False],
        }
    )
    day = daily_performance(orders).iloc[0]
    assert day["traders"] == 3
    assert day["median_trader_bps"] == pytest.approx(-10)
    assert day["net_bps"] > 900


def test_intervals_contain_the_estimate(tmp_path):
    intervals = regime_intervals(daily_performance(make_orders(tmp_path)))
    assert ((intervals["low"] <= intervals["net_bps"])
            & (intervals["net_bps"] <= intervals["high"])).all()


def test_a_rarely_seen_regime_gets_no_interval(tmp_path):
    daily = daily_performance(make_orders(tmp_path))
    rare = daily[daily["regime"] == "Greed"].head(3)
    intervals = regime_intervals(pd.concat([daily[daily["regime"] == "Fear"], rare]))
    assert intervals["low"].isna().to_dict() == {"Fear": False, "Greed": True}
