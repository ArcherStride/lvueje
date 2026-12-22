# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Fetch all public Hyperliquid data for the address under study.

Writes raw JSON snapshots into the data directory:

    state.json          clearinghouse state (perp position, margin, liquidation)
    open_orders.json    resting orders
    fills.json          complete fill history since account birth (paginated)
    ledger.json         deposits, withdrawals, transfers
    candles_1h.json     BTC 1h candles covering the life of the account
    asset_ctx.json      snapshot of core perp market context (mark, funding)

Everything comes from the public info endpoint; no authentication is needed.
"""
import json
import os
import time

import requests

from _paths import ADDRESS, DATA_DIR

API = "https://api.hyperliquid.xyz/info"
PAGE = 2000


def info(payload):
    r = requests.post(API, json=payload, timeout=60)
    r.raise_for_status()
    return r.json()


def dump(name, obj):
    path = os.path.join(DATA_DIR, name)
    with open(path, "w") as fh:
        json.dump(obj, fh)
    print(f"wrote {path}")


def main():
    state = info({"type": "clearinghouseState", "user": ADDRESS})
    dump("state.json", state)
    now = int(state["time"])

    dump("open_orders.json", info({"type": "openOrders", "user": ADDRESS}))
    dump("order_history.json", info({"type": "historicalOrders", "user": ADDRESS,
                                     "startTime": now - 120 * 86400_000,
                                     "endTime": now}))
    # openOrders omits trigger fields for stop orders; frontendOpenOrders
    # exposes orderType and triggerPx, which carry the real ladder prices
    dump("frontend_open_orders.json",
         info({"type": "frontendOpenOrders", "user": ADDRESS}))
    dump("asset_ctx.json", info({"type": "metaAndAssetCtxs"}))

    ledger = info({"type": "userNonFundingLedgerUpdates", "user": ADDRESS,
                   "startTime": now - 120 * 86400_000, "endTime": now})
    dump("ledger.json", ledger)
    birth = min(u["time"] for u in ledger) if ledger else now - 30 * 86400_000

    # paginate the whole fill history forward from account birth
    fills, cursor, seen = [], birth, set()
    for _ in range(500):
        page = info({"type": "userFillsByTime", "user": ADDRESS,
                     "startTime": cursor, "endTime": now})
        fresh = [f for f in page if f["tid"] not in seen]
        for f in fresh:
            seen.add(f["tid"])
        fills.extend(fresh)
        if len(page) < PAGE:
            break
        cursor = page[-1]["time"]
        time.sleep(0.15)
    fills.sort(key=lambda f: f["time"])
    dump("fills.json", fills)

    start = birth - 3 * 86400_000
    candles = info({"type": "candleSnapshot", "req": {
        "coin": "BTC", "interval": "1h", "startTime": start, "endTime": now}})
    dump("candles_1h.json", candles)


if __name__ == "__main__":
    main()
