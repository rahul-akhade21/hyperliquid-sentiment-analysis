"""Load, validate and join the two raw datasets."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

REGIMES = ["Extreme Fear", "Fear", "Neutral", "Greed", "Extreme Greed"]

TRADE_COLUMNS = {
    "Account": "account",
    "Coin": "coin",
    "Execution Price": "price",
    "Size USD": "size_usd",
    "Direction": "direction",
    "Closed PnL": "closed_pnl",
    "Fee": "fee",
    "Timestamp IST": "timestamp_ist",
}
NUMERIC_COLUMNS = ["price", "size_usd", "closed_pnl", "fee"]

# These fills only add exposure, so their closed PnL is always zero. Counting them as
# "not profitable" is what drags a naive win rate towards 40%.
OPENING_DIRECTIONS = {"Open Long", "Open Short", "Buy"}
NON_TRADES = {"Spot Dust Conversion"}


class DataError(ValueError):
    """The input files do not have the expected shape."""


def _read(path: str | Path, required: list[str]) -> pd.DataFrame:
    path = Path(path)
    if not path.is_file():
        raise DataError(f"{path} not found. See data/README.md for the expected files.")
    frame = pd.read_csv(path)
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise DataError(f"{path} is missing columns: {', '.join(missing)}")
    return frame


def load_trades(path: str | Path) -> tuple[pd.DataFrame, dict[str, int]]:
    """Return clean fills with UTC timestamps, plus a count of every row dropped and why."""
    raw = _read(path, list(TRADE_COLUMNS))
    quality = {"raw_rows": len(raw), "exact_duplicates_kept": int(raw.duplicated().sum())}
    trades = raw[list(TRADE_COLUMNS)].rename(columns=TRADE_COLUMNS)

    for column in NUMERIC_COLUMNS:
        trades[column] = pd.to_numeric(trades[column], errors="coerce")
    local = pd.to_datetime(trades["timestamp_ist"], format="%d-%m-%Y %H:%M", errors="coerce")
    trades["timestamp"] = local.dt.tz_localize("Asia/Kolkata").dt.tz_convert("UTC")
    trades["date"] = trades["timestamp"].dt.tz_localize(None).dt.normalize()

    unusable = trades[[*NUMERIC_COLUMNS, "timestamp", "account"]].isna().any(axis=1)
    non_trade = trades["direction"].isin(NON_TRADES) & ~unusable
    empty = (trades["size_usd"] <= 0) & ~unusable & ~non_trade
    quality |= {
        "dropped_unparseable": int(unusable.sum()),
        "dropped_dust_conversions": int(non_trade.sum()),
        "dropped_zero_size": int(empty.sum()),
    }
    trades = trades[~(unusable | non_trade | empty)].drop(columns="timestamp_ist")
    if trades.empty:
        raise DataError(f"{path} has no usable rows after cleaning.")
    return trades.sort_values("timestamp", kind="stable").reset_index(drop=True), quality


def load_sentiment(path: str | Path) -> pd.DataFrame:
    """Return one row per day: date, index value (0-100) and regime label."""
    raw = _read(path, ["date", "value", "classification"])
    sentiment = pd.DataFrame(
        {
            "date": pd.to_datetime(raw["date"], format="%Y-%m-%d"),
            "value": pd.to_numeric(raw["value"]),
            "regime": raw["classification"].str.strip(),
        }
    )
    unknown = set(sentiment["regime"]) - set(REGIMES)
    if unknown:
        raise DataError(f"Unknown sentiment labels: {sorted(map(str, unknown))}")
    if not sentiment["value"].between(0, 100).all():
        raise DataError("Sentiment values must lie between 0 and 100.")
    if sentiment["date"].duplicated().any():
        raise DataError("Sentiment file has more than one row for some dates.")
    sentiment["regime"] = pd.Categorical(sentiment["regime"], REGIMES, ordered=True)
    return sentiment.sort_values("date").reset_index(drop=True)


def _session(hour: pd.Series) -> pd.Categorical:
    labels = ["Asia (00-08)", "Europe (08-13)", "US (13-21)", "Late (21-24)"]
    return pd.cut(hour, [0, 8, 13, 21, 24], right=False, labels=labels)


def build_dataset(
    trades: pd.DataFrame, sentiment: pd.DataFrame, large_account_usd: float = 10_000
) -> pd.DataFrame:
    """Attach the same-UTC-day sentiment reading and derived features to every fill."""
    fills = trades.merge(sentiment, on="date", how="inner", validate="many_to_one")
    if fills.empty:
        raise DataError("The trade and sentiment files have no dates in common.")
    fills["is_close"] = ~fills["direction"].isin(OPENING_DIRECTIONS)
    fills["is_win"] = fills["is_close"] & (fills["closed_pnl"] > 0)
    fills["net_pnl"] = fills["closed_pnl"] - fills["fee"]
    fills["session"] = _session(fills["timestamp"].dt.hour)
    fills["size_tier"] = pd.cut(
        fills["size_usd"], [0, 1_000, 10_000, np.inf], labels=["<$1k", "$1k-$10k", ">$10k"]
    )
    mean_fill = fills.groupby("account")["size_usd"].transform("mean")
    fills["account_type"] = pd.Categorical(
        np.where(mean_fill > large_account_usd, "Large", "Small"), ["Small", "Large"]
    )
    return fills
