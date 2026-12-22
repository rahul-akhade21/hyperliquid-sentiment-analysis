"""Load, validate and join the collected data files."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

REGIMES = ["Extreme Fear", "Fear", "Neutral", "Greed", "Extreme Greed"]

ORDER_COLUMNS = [
    "account", "timestamp", "coin", "direction", "size_usd", "closed_pnl", "fee",
]
NUMERIC_COLUMNS = ["size_usd", "closed_pnl", "fee"]

# These orders only add exposure, so they realise no PnL and can be neither a win nor a loss.
OPENING_DIRECTIONS = {"Open Long", "Open Short"}


class DataError(ValueError):
    """The input files do not have the expected shape."""


def _read(path: str | Path, required: list[str]) -> pd.DataFrame:
    path = Path(path)
    if not path.is_file():
        raise DataError(f"{path} not found. See data/README.md for how to collect the data.")
    frame = pd.read_csv(path)
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise DataError(f"{path} is missing columns: {', '.join(missing)}")
    return frame


def load_orders(path: str | Path) -> tuple[pd.DataFrame, dict[str, int]]:
    """Return clean orders in time order, plus a count of every row dropped and why."""
    orders = _read(path, ORDER_COLUMNS)[ORDER_COLUMNS]
    quality = {"raw_rows": len(orders)}
    for column in NUMERIC_COLUMNS:
        orders[column] = pd.to_numeric(orders[column], errors="coerce")
    orders["timestamp"] = pd.to_datetime(
        orders["timestamp"], format="%Y-%m-%dT%H:%M:%SZ", errors="coerce", utc=True
    )
    orders["date"] = orders["timestamp"].dt.tz_localize(None).dt.normalize()

    unusable = orders[ORDER_COLUMNS].isna().any(axis=1)
    empty = (orders["size_usd"] <= 0) & ~unusable
    quality |= {"dropped_unparseable": int(unusable.sum()), "dropped_zero_size": int(empty.sum())}
    orders = orders[~(unusable | empty)]
    if orders.empty:
        raise DataError(f"{path} has no usable rows after cleaning.")
    return orders.sort_values("timestamp", kind="stable").reset_index(drop=True), quality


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


def load_market(path: str | Path) -> pd.DataFrame:
    """Return daily close, funding rate and return, indexed by consecutive UTC days."""
    raw = _read(path, ["date", "close", "funding_rate"])
    market = raw.assign(date=pd.to_datetime(raw["date"], format="%Y-%m-%d")).set_index("date")
    market = market[["close", "funding_rate"]].astype(float).sort_index()
    if market.isna().any(axis=None) or (market["close"] <= 0).any():
        raise DataError(f"{path} has missing or non-positive prices.")
    if (market.index.to_series().diff().dropna() != pd.Timedelta(days=1)).any():
        raise DataError(f"{path} must have exactly one row for every day.")
    market["btc_return"] = market["close"].pct_change()
    return market


def _session(hour: pd.Series) -> pd.Categorical:
    labels = ["Asia (00-08)", "Europe (08-13)", "US (13-21)", "Late (21-24)"]
    return pd.cut(hour, [0, 8, 13, 21, 24], right=False, labels=labels)


def build_dataset(
    orders: pd.DataFrame, sentiment: pd.DataFrame, market: pd.DataFrame,
    large_account_usd: float = 10_000,
) -> pd.DataFrame:
    """Attach the same UTC day's sentiment and BTC return, and derived features, to each order."""
    merged = orders.merge(sentiment, on="date", how="inner", validate="many_to_one").merge(
        market["btc_return"].dropna(), on="date", how="inner", validate="many_to_one"
    )
    if merged.empty:
        raise DataError("The order, sentiment and market files have no dates in common.")
    merged["is_close"] = ~merged["direction"].isin(OPENING_DIRECTIONS)
    merged["is_win"] = merged["is_close"] & (merged["closed_pnl"] > 0)
    merged["net_pnl"] = merged["closed_pnl"] - merged["fee"]
    merged["session"] = _session(merged["timestamp"].dt.hour)
    merged["size_tier"] = pd.cut(
        merged["size_usd"], [0, 1_000, 10_000, np.inf], labels=["<$1k", "$1k-$10k", ">$10k"]
    )
    mean_order = merged.groupby("account")["size_usd"].transform("mean")
    merged["account_type"] = pd.Categorical(
        np.where(mean_order > large_account_usd, "Large", "Small"), ["Small", "Large"]
    )
    return merged
