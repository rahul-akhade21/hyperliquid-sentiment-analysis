from hlsentiment.collect import DAY_MS, HISTORY_LIMIT, PAGE_SIZE, fetch_fills, fills_to_orders


def fill(tid, time, **changes):
    base = {
        "tid": tid, "time": time, "coin": "BTC", "px": "100", "sz": "2", "dir": "Close Long",
        "closedPnl": "5", "fee": "0.1", "feeToken": "USDC", "oid": 1,
    }
    return base | changes


def fake_api(fills):
    """Serves pages the way Hyperliquid does: oldest first, inclusive start, 2,000 rows."""
    return lambda body: [f for f in fills if f["time"] >= body["startTime"]][:PAGE_SIZE]


def test_paging_keeps_fills_that_share_a_timestamp_across_pages():
    fills = [fill(i, i // 3) for i in range(5_000)]
    found = fetch_fills(fake_api(fills), "0xa", 0, 10**9)
    assert [f["tid"] for f in found] == list(range(5_000))


def test_wallet_at_the_history_limit_is_excluded():
    fills = [fill(i, i) for i in range(HISTORY_LIMIT)]
    assert fetch_fills(fake_api(fills), "0xa", 0, 10**9) is None


def test_fills_after_the_period_are_dropped():
    assert len(fetch_fills(fake_api([fill(1, 5), fill(2, 50)]), "0xa", 0, 10)) == 1


def test_partial_fills_become_one_order_and_spot_is_dropped():
    fills = [
        fill(1, 10), fill(2, 20), fill(3, DAY_MS + 1),
        fill(4, 30, dir="Buy"), fill(5, 40, feeToken="HYPE"),
    ]
    orders, counts = fills_to_orders(fills, "trader_001")
    assert list(orders["size_usd"]) == [400, 200]
    assert list(orders["closed_pnl"]) == [10, 5]
    assert orders["timestamp"].iloc[0] == "1970-01-01T00:00:00Z"
    assert counts == {"perp_fills": 3, "spot_or_other_fills": 1, "non_dollar_fee_fills": 1}
