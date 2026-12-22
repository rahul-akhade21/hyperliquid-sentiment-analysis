import pandas as pd
import pytest

from hlsentiment.data import DataError, build_dataset, load_market, load_orders, load_sentiment


def order(**changes):
    row = {
        "account": "a", "timestamp": "2024-01-02T06:30:00Z", "coin": "BTC",
        "direction": "Close Long", "size_usd": 500.0, "closed_pnl": 10.0, "fee": 1.0,
    }
    return row | changes


@pytest.fixture
def load(tmp_path):
    def _load(*rows):
        path = tmp_path / "orders.csv"
        pd.DataFrame(rows).to_csv(path, index=False)
        return load_orders(path)

    return _load


@pytest.fixture
def context(tmp_path):
    sentiment, market = tmp_path / "sentiment.csv", tmp_path / "market.csv"
    sentiment.write_text(
        "date,value,classification\n2024-01-01,20,Extreme Fear\n2024-01-02,80,Extreme Greed\n"
    )
    market.write_text(
        "date,close,funding_rate\n2023-12-31,100,0\n2024-01-01,110,0\n2024-01-02,99,0\n"
    )
    return load_sentiment(sentiment), load_market(market)


def test_orders_join_to_their_utc_day(load, context):
    orders, _ = load(order(), order(timestamp="2024-01-01T23:59:59Z"))
    merged = build_dataset(orders, *context)
    assert list(merged["regime"]) == ["Extreme Fear", "Extreme Greed"]
    assert list(merged["btc_return"]) == pytest.approx([0.1, -0.1])
    assert list(merged["session"]) == ["Late (21-24)", "Asia (00-08)"]


def test_every_dropped_row_is_counted(load):
    orders, quality = load(
        order(), order(closed_pnl="bad"), order(size_usd=0), order(timestamp="02-01-2024 12:00")
    )
    assert len(orders) == 1
    assert quality == {"raw_rows": 4, "dropped_unparseable": 2, "dropped_zero_size": 1}


def test_opening_orders_are_not_losses(load, context):
    orders, _ = load(order(), order(direction="Open Long", closed_pnl=0.0))
    merged = build_dataset(orders, *context)
    assert merged["is_close"].sum() == 1
    assert merged.loc[merged["is_close"], "is_win"].mean() == 1
    assert merged["net_pnl"].sum() == 8


def test_missing_file_and_columns_are_explained(tmp_path):
    with pytest.raises(DataError, match="not found"):
        load_orders(tmp_path / "nope.csv")
    path = tmp_path / "short.csv"
    path.write_text("account\na\n")
    with pytest.raises(DataError, match="closed_pnl"):
        load_orders(path)


@pytest.mark.parametrize(
    "row, message",
    [("2024-01-02,50,Panic", "Unknown"), ("2024-01-02,150,Greed", "between"),
     ("2024-01-01,30,Fear", "more than one")],
)
def test_bad_sentiment_is_rejected(tmp_path, row, message):
    path = tmp_path / "sentiment.csv"
    path.write_text(f"date,value,classification\n2024-01-01,20,Fear\n{row}\n")
    with pytest.raises(DataError, match=message):
        load_sentiment(path)


def test_market_with_a_missing_day_is_rejected(tmp_path):
    path = tmp_path / "market.csv"
    path.write_text("date,close,funding_rate\n2024-01-01,100,0\n2024-01-03,100,0\n")
    with pytest.raises(DataError, match="every day"):
        load_market(path)


def test_no_shared_dates_is_an_error(load, context):
    orders, _ = load(order(timestamp="2020-01-01T00:00:00Z"))
    with pytest.raises(DataError, match="no dates in common"):
        build_dataset(orders, *context)
