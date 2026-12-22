# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Dump the option-side data: Deribit book and tape, Binance options.

The hedge leg lives on Hyperliquid; the option leg can only be
bracketed from the two venues deep enough in BTC options. This script
snapshots both into the data directory so the whole analysis is
reproducible offline:

    deribit_book_summary.json   OI, mark, IV for every BTC option
    deribit_tape.json           public trades inside the retention window
    binance_tickers.json        24h stats for every BTC option symbol
    binance_itm_trades.json     trade history of the in-the-money puts
                                around the ladder zone
"""
import datetime as dt
import json
import os
import re
import time

import requests

from _paths import DATA_DIR

DERIBIT = "https://www.deribit.com/api/v2/public"
BINANCE = "https://eapi.binance.com/eapi/v1"
UA = {"User-Agent": "research-script"}


def dump(name, obj):
    path = os.path.join(DATA_DIR, name)
    with open(path, "w") as fh:
        json.dump(obj, fh)
    print(f"wrote {path}")


def main():
    r = requests.get(f"{DERIBIT}/get_book_summary_by_currency",
                     params={"currency": "BTC", "kind": "option"},
                     timeout=30, headers=UA)
    r.raise_for_status()
    dump("deribit_book_summary.json", r.json()["result"])

    # full public tape inside the retention window
    now = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
    oldest = now - 24 * 3600_000
    tape, cursor = [], oldest
    for _ in range(60):
        r = requests.get(f"{DERIBIT}/get_last_trades_by_currency_and_time",
                         params={"currency": "BTC", "kind": "option",
                                 "start_timestamp": cursor,
                                 "end_timestamp": now, "count": 1000,
                                 "sorting": "asc"},
                         timeout=30, headers=UA)
        tr = r.json().get("result", {}).get("trades", [])
        new = [t for t in tr if not tape or t["timestamp"] > tape[-1]["timestamp"]]
        tape.extend(new)
        if not tr or not r.json()["result"].get("has_more"):
            break
        cursor = tr[-1]["timestamp"] + 1
        time.sleep(0.4)
    dump("deribit_tape.json", tape)

    r = requests.get(f"{BINANCE}/ticker", timeout=30, headers=UA)
    r.raise_for_status()
    dump("binance_tickers.json", r.json())

    syms = [f"BTC-260828-{k}-P" for k in (64000, 65000, 66000, 67000, 68000)]
    syms += [f"BTC-260925-{k}-P" for k in (64000, 65000, 66000, 68000)]
    syms += [f"BTC-261030-{k}-P" for k in (65000, 66000, 68000)]
    syms += [f"BTC-261225-{k}-P" for k in (65000, 66000, 68000)]
    out = {}
    for s in syms:
        r = requests.get(f"{BINANCE}/trades",
                         params={"symbol": s, "limit": 1000},
                         timeout=30, headers=UA)
        if isinstance(r.json(), list):
            out[s] = r.json()
        time.sleep(0.1)
    dump("binance_itm_trades.json", out)


if __name__ == "__main__":
    main()
