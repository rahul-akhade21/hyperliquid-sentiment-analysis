import pandas as pd
import pytest

from hlsentiment.data import DataError, build_dataset, load_sentiment, load_trades


def trade(**changes):
    row = {
        "Account": "0xa", "Coin": "BTC", "Execution Price": 100.0, "Size USD": 500.0,
        "Direction": "Close Long", "Closed PnL": 10.0, "Fee": 1.0,
        "Timestamp IST": "02-01-2024 12:00",
    }
    return row | changes


@pytest.fixture
def load(tmp_path):
    def _load(*rows):
        path = tmp_path / "trades.csv"
        pd.DataFrame(rows).to_csv(path, index=False)
        return load_trades(path)

    return _load


@pytest.fixture
def sentiment(tmp_path):
    path = tmp_path / "sentiment.csv"
    path.write_text(
        "date,value,classification\n2024-01-01,20,Extreme Fear\n2024-01-02,80,Extreme Greed\n"
    )
    return load_sentiment(path)


def test_ist_timestamps_join_to_the_utc_day(load, sentiment):
    """02 Jan 03:00 IST is 01 Jan 21:30 UTC, so it belongs to 01 Jan's reading."""
    trades, _ = load(trade(**{"Timestamp IST": "02-01-2024 03:00"}), trade())
    fills = build_dataset(trades, sentiment)
    assert list(fills["regime"]) == ["Extreme Fear", "Extreme Greed"]
    assert list(fills["session"]) == ["Late (21-24)", "Asia (00-08)"]


def test_every_dropped_row_is_counted(load):
    trades, quality = load(
        trade(),
        trade(**{"Closed PnL": "bad"}),
        trade(Direction="Spot Dust Conversion"),
        trade(**{"Size USD": 0}),
        trade(**{"Timestamp IST": "2024/01/02"}),
    )
    assert len(trades) == 1
    dropped = sum(count for name, count in quality.items() if name.startswith("dropped"))
    assert (quality["dropped_unparseable"], dropped) == (2, 4)


def test_opening_fills_are_not_losses(load, sentiment):
    trades, _ = load(trade(), trade(Direction="Open Long", **{"Closed PnL": 0.0}))
    fills = build_dataset(trades, sentiment)
    assert fills["is_close"].sum() == 1
    assert fills.loc[fills["is_close"], "is_win"].mean() == 1
    assert fills["net_pnl"].sum() == 8


def test_missing_file_and_columns_are_explained(tmp_path):
    with pytest.raises(DataError, match="not found"):
        load_trades(tmp_path / "nope.csv")
    path = tmp_path / "short.csv"
    path.write_text("Account\n0xa\n")
    with pytest.raises(DataError, match="Closed PnL"):
        load_trades(path)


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


def test_no_shared_dates_is_an_error(load, sentiment):
    trades, _ = load(trade(**{"Timestamp IST": "02-01-2020 12:00"}))
    with pytest.raises(DataError, match="no dates in common"):
        build_dataset(trades, sentiment)
