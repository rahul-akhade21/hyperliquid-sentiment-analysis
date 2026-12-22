"""Download the study's data from public APIs.

Wallets are a seeded random sample of Hyperliquid's leaderboard file, which lists tens of
thousands of accounts, including emptied ones. Profit plays no part in the choice. The API keeps
only each wallet's latest 10,000 fills, so wallets that reach that limit are excluded: their year
would be incomplete.
"""

from __future__ import annotations

import argparse
import json
import random
import time
import urllib.error
import urllib.request
from collections import Counter, deque
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

INFO_URL = "https://api.hyperliquid.xyz/info"
LEADERBOARD_URL = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"
SENTIMENT_URL = "https://api.alternative.me/fng/?limit=0"
PAGE_SIZE = 2_000
HISTORY_LIMIT = 10_000
WEIGHT_PER_MINUTE = 1_000  # the documented limit is 1,200
DOLLAR_TOKENS = {"USDC", "USDT0", "USDT", "USDE", "USDH"}
DAY_MS = 86_400_000

Post = Callable[[dict], list]


def fetch_json(url: str, body: dict | None = None, attempts: int = 6):
    """GET, or POST when there is a body, retrying rate limits and server errors."""
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body else None,
        headers={"Content-Type": "application/json", "User-Agent": "hlsentiment"},
    )
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            permanent = isinstance(error, urllib.error.HTTPError) and (
                error.code != 429 and error.code < 500
            )
            if permanent or attempt == attempts - 1:
                raise
            time.sleep(5 * 2**attempt)


class HyperliquidClient:
    """Posts to the info endpoint while staying under its per-minute weight limit."""

    def __init__(self) -> None:
        self._spent: deque[tuple[float, float]] = deque()

    def __call__(self, body: dict) -> list:
        while True:
            now = time.monotonic()
            while self._spent and now - self._spent[0][0] > 60:
                self._spent.popleft()
            if sum(weight for _, weight in self._spent) < WEIGHT_PER_MINUTE:
                break
            time.sleep(60 - (now - self._spent[0][0]) + 0.1)
        rows = fetch_json(INFO_URL, body)
        # A request weighs 20 plus 1 per 20 rows (candles are cheaper, so this is safe).
        self._spent.append((time.monotonic(), 20 + len(rows) / 20))
        return rows


def fetch_fills(post: Post, wallet: str, start_ms: int, end_ms: int) -> list[dict] | None:
    """Every fill in the period, or None if the wallet's history may be cut off."""
    fills: dict[int, dict] = {}
    cursor = start_ms
    while True:
        # No endTime: fills after the period also count towards the 10,000 the API keeps.
        page = post({"type": "userFillsByTime", "user": wallet, "startTime": cursor})
        fills |= {fill["tid"]: fill for fill in page}
        if len(fills) >= HISTORY_LIMIT:
            return None
        if len(page) < PAGE_SIZE:
            return [fill for fill in fills.values() if fill["time"] < end_ms]
        latest = max(fill["time"] for fill in page)
        cursor = latest if latest > cursor else cursor + 1


def fills_to_orders(fills: list[dict], account: str) -> tuple[pd.DataFrame, Counter]:
    """Combine partial fills into one row per order, direction and UTC day; perpetuals only."""
    counts: Counter = Counter()
    rows = []
    for fill in fills:
        if "Long" not in fill["dir"] and "Short" not in fill["dir"]:
            counts["spot_or_other_fills"] += 1
        elif fill["feeToken"] not in DOLLAR_TOKENS:
            counts["non_dollar_fee_fills"] += 1
        else:
            counts["perp_fills"] += 1
            rows.append(
                {
                    "coin": fill["coin"], "direction": fill["dir"], "oid": fill["oid"],
                    "day": fill["time"] // DAY_MS, "time": fill["time"],
                    "size_usd": float(fill["px"]) * float(fill["sz"]),
                    "closed_pnl": float(fill["closedPnl"]), "fee": float(fill["fee"]),
                }
            )
    if not rows:
        return pd.DataFrame(), counts
    orders = (
        pd.DataFrame(rows)
        .groupby(["oid", "coin", "direction", "day"], as_index=False)
        .agg(time=("time", "min"), size_usd=("size_usd", "sum"),
             closed_pnl=("closed_pnl", "sum"), fee=("fee", "sum"))
        .sort_values("time")
    )
    orders["account"] = account
    stamp = pd.to_datetime(orders["time"], unit="ms").dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    orders["timestamp"] = stamp
    columns = ["account", "timestamp", "coin", "direction", "size_usd", "closed_pnl", "fee"]
    return orders[columns].round({"size_usd": 2, "closed_pnl": 4, "fee": 4}), counts


def fetch_sentiment() -> pd.DataFrame:
    rows = pd.DataFrame(fetch_json(SENTIMENT_URL)["data"])
    dates = pd.to_datetime(rows["timestamp"].astype("int64"), unit="s").dt.strftime("%Y-%m-%d")
    frame = pd.DataFrame(
        {"date": dates, "value": rows["value"], "classification": rows["value_classification"]}
    )
    return frame.sort_values("date")


def fetch_market(post: Post, end_ms: int, coin: str = "BTC") -> pd.DataFrame:
    """Daily close and summed funding rate since the coin's first funding payment."""
    funding: dict[int, float] = {}
    cursor = 0
    while cursor < end_ms:
        page = post({"type": "fundingHistory", "coin": coin, "startTime": cursor})
        if not page:
            break
        funding |= {row["time"]: float(row["fundingRate"]) for row in page}
        cursor = page[-1]["time"] + 1
    rates = pd.Series(funding)
    daily_funding = rates.groupby(rates.index // DAY_MS).sum()

    request = {"coin": coin, "interval": "1d", "startTime": 0, "endTime": end_ms - 1}
    candles = post({"type": "candleSnapshot", "req": request})
    closes = pd.Series({row["t"] // DAY_MS: float(row["c"]) for row in candles})
    frame = pd.DataFrame({"close": closes, "funding_rate": daily_funding}).dropna(subset="close")
    frame = frame[(frame.index > daily_funding.index[0]) & (frame.index < end_ms // DAY_MS)]
    frame["funding_rate"] = frame["funding_rate"].fillna(0).round(8)
    frame.insert(0, "date", pd.to_datetime(frame.index, unit="D").strftime("%Y-%m-%d"))
    return frame


def collect(out: Path, seed: int, candidates: int, days: int) -> dict:
    end = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=days)
    start_ms, end_ms = (int(moment.timestamp() * 1000) for moment in (start, end))
    post = HyperliquidClient()
    out.mkdir(parents=True, exist_ok=True)

    fetch_sentiment().to_csv(out / "sentiment.csv", index=False)
    fetch_market(post, end_ms).to_csv(out / "btc_daily.csv", index=False)

    listed = sorted({row["ethAddress"] for row in fetch_json(LEADERBOARD_URL)["leaderboardRows"]})
    sample = random.Random(seed).sample(listed, min(candidates, len(listed)))
    outcome: Counter = Counter()
    fill_counts: Counter = Counter()
    frames = []
    for number, wallet in enumerate(sample, 1):
        fills = fetch_fills(post, wallet, start_ms, end_ms)
        if fills is None:
            outcome["excluded_history_limit"] += 1
        else:
            orders, counts = fills_to_orders(fills, f"trader_{len(frames) + 1:03d}")
            fill_counts += counts
            if orders.empty:
                outcome["no_perp_trades_in_period"] += 1
            else:
                outcome["included"] += 1
                frames.append(orders)
        if number % 20 == 0:
            print(f"{number}/{len(sample)} wallets: {dict(outcome)}", flush=True)
    if not frames:
        raise RuntimeError("No sampled wallet had a complete history.")

    orders = pd.concat(frames, ignore_index=True)
    # A fixed mtime keeps the file byte-identical when the data has not changed.
    orders.to_csv(out / "orders.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    manifest = {
        "period_start": start.date().isoformat(),
        "period_end": (end - timedelta(days=1)).date().isoformat(),
        "seed": seed,
        "wallets_listed": len(listed),
        "wallets_sampled": len(sample),
        "wallets": dict(outcome),
        "fills": dict(fill_counts),
        "orders": len(orders),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hlsentiment-collect", description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("data/collection.json"))
    parser.add_argument("--out", type=Path, default=Path("data"))
    args = parser.parse_args(argv)
    print(json.dumps(collect(args.out, **json.loads(args.config.read_text())), indent=2))
    return 0
