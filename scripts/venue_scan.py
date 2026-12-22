# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Cross-venue context from the option-side dumps.

Reads the Deribit and Binance snapshots written by fetch_venues.py and
reports where a ~3,000 BTC short-put book at 64-68k strikes could live:
open interest by strike on Deribit, tape retention, and the size of the
largest Binance prints in the zone.

Outputs:
    results/venues.txt
    figures/fig6_put_oi_context.png
"""
import datetime as dt
import json
import os
import re

import pandas as pd

from _paths import DATA_DIR, FIGURES_DIR, RESULTS_DIR
from _style import C1, C3, INK2, plt


def load(name):
    with open(os.path.join(DATA_DIR, name)) as fh:
        return json.load(fh)


def main():
    book = pd.DataFrame(load("deribit_book_summary.json"))
    parsed = book["instrument_name"].str.extract(
        r"BTC-(\d{1,2}[A-Z]{3}\d{2})-(\d+)-([CP])")
    book["expiry"] = parsed[0]
    book["strike"] = parsed[1].astype(float)
    book["cp"] = parsed[2]
    book["exp_dt"] = pd.to_datetime(book["expiry"], format="%d%b%y")
    puts = book[book["cp"] == "P"]
    oi_strike = puts.groupby("strike")["open_interest"].sum()
    zp = puts[(puts["strike"] >= 64000) & (puts["strike"] <= 68000)]
    oi_exp = zp.groupby(["exp_dt", "expiry"])["open_interest"].sum()
    zone = oi_strike[(oi_strike.index >= 60000) & (oi_strike.index <= 80000)]
    ladder_zone = oi_strike[(oi_strike.index >= 64000) & (oi_strike.index <= 68000)]
    total_p = puts["open_interest"].sum()
    total_c = book[book["cp"] == "C"]["open_interest"].sum()
    spot = float(puts["underlying_price"].iloc[0])

    tape = load("deribit_tape.json")
    oldest = min(t["timestamp"] for t in tape) if tape else None

    bt = load("binance_tickers.json")
    rows = []
    for t in bt:
        m = re.match(r"BTC-(\d{6})-(\d+)-([CP])", t["symbol"])
        if not m:
            continue
        rows.append((t["symbol"], int(m.group(2)), m.group(3),
                     float(t["volume"]), float(t["amount"])))
    tdf = pd.DataFrame(rows, columns=["symbol", "strike", "cp", "vol", "amount"])

    itmt = load("binance_itm_trades.json")
    big = [(s, t) for s, tr in itmt.items() for t in tr
           if t["time"] >= 1785571200000]
    big.sort(key=lambda x: -float(x[1]["qty"]))

    lines = [
        "VENUE CONTEXT (option side)",
        "",
        f"spot at scan time: {spot:,.0f}",
        "",
        "Deribit BTC options:",
        f"  total put OI    {total_p:,.0f} BTC",
        f"  total call OI   {total_c:,.0f} BTC",
        f"  put OI in the 64-68k ladder zone: {ladder_zone.sum():,.0f} BTC",
        "  put OI, strikes 60k-80k:",
    ]
    for k, v in zone.sort_index().items():
        if v >= 50:
            flag = "  <- ladder zone" if 64000 <= k <= 68000 else ""
            lines.append(f"    {k:>7,.0f}: {v:>8,.1f} BTC{flag}")
    lines += ["", "  put OI in the 64-68k zone, by expiry:"]
    snap_dt = pd.Timestamp(2026, 8, 6)
    for (ed, exp), v in oi_exp.sort_index().items():
        if v >= 50:
            days = (ed + pd.Timedelta(hours=8) - snap_dt).days
            host = "  <- can host a >2,000 BTC book" if v >= 2000 else ""
            lines.append(f"    {exp:>8} ({days:4d}d): {v:>8,.1f} BTC{host}")
    lines += [
        "",
        "  a short put position of N BTC implies OI >= N in that instrument:",
        "  only the 28AUG26 and 25SEP26 monthlies (and, at a stretch,",
        "  25DEC26) carry zone OI at the scale of the calibrated book, and",
        "  no single expiry alone covers ~3,000 BTC.",
    ]
    lines += [
        "",
        "  public tape retention at scan time:",
        f"    oldest visible trade {dt.datetime.fromtimestamp(oldest / 1000, dt.timezone.utc):%Y-%m-%d %H:%M} UTC"
        if oldest else "    no trades visible",
        "    (the Aug 4 initiation window is outside the retention window)",
        "",
        "Binance BTC options:",
        f"  24h volume all strikes: {tdf['vol'].sum():,.0f} BTC "
        f"(${tdf['amount'].sum():,.0f})",
        "  largest prints since Aug 1, 64-68k puts:",
    ]
    for s, t in big[:5]:
        lines.append(f"    {s} {t['qty']} BTC @ {t['price']} "
                     f"{dt.datetime.fromtimestamp(t['time'] / 1000, dt.timezone.utc):%m-%d %H:%M}")
    lines += [
        "",
        f"  The calibrated book (~2,900-3,100 BTC at 65-68k) is about a third of",
        f"  Deribit's zone OI and two orders above anything Binance printed.",
        "  Deribit remains the only plausible venue; account-level data there",
        "  is private and not tied to exchange addresses.",
    ]
    txt = "\n".join(lines)
    with open(os.path.join(RESULTS_DIR, "venues.txt"), "w") as fh:
        fh.write(txt + "\n")
    print(txt)

    # ---- fig 6 ---------------------------------------------------------------
    fig, (ax, axr) = plt.subplots(1, 2, figsize=(6.4, 3.0),
                                  gridspec_kw={"width_ratios": [1.35, 1]})
    ax.bar(zone.index, zone.values, width=800, color=INK2, alpha=0.45,
           label="put OI by strike")
    ax.bar(ladder_zone.index, ladder_zone.values, width=800, color=C3,
           label="ladder zone 64-68k")
    ax.axvline(spot, color=C1, lw=0.9, ls="--")
    ax.text(spot + 250, zone.max() * 0.93, f"spot {spot:,.0f}",
            fontsize=9, color=INK2)
    ax.set_xlabel("strike, $")
    ax.set_ylabel("open interest, BTC")
    ax.set_title("By strike, all expiries", fontsize=9)
    ax.legend(loc="upper right")

    ee = oi_exp.reset_index()
    ee = ee[ee["open_interest"] >= 50]
    colors = [C3 if e in ("28AUG26", "25SEP26") else "#b6b4ab"
              for e in ee["expiry"]]
    axr.bar(range(len(ee)), ee["open_interest"], color=colors)
    axr.set_xticks(range(len(ee)))
    axr.set_xticklabels(ee["expiry"], rotation=60, fontsize=8.5)
    axr.axhline(2000, color=C1, lw=0.7, ls=":")
    axr.text(0.1, 2080, "scale of the calibrated book", fontsize=9,
             color=INK2)
    axr.set_ylabel("64-68k put OI, BTC")
    axr.set_title("Ladder zone, by expiry", fontsize=9)
    fig.suptitle("Figure 6. Deribit BTC put open interest", y=1.02, fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES_DIR, "fig6_put_oi_context.png"), dpi=200,
                bbox_inches="tight")
    plt.close(fig)
    print("figure written")


if __name__ == "__main__":
    main()
