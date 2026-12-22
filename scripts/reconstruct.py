# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Reconstruct the account timeline, position path and execution profile.

The resting ladder is read from frontendOpenOrders. Trigger prices define
the ladder; limit prices are the 1.08x post-trigger collars.

Outputs:
    results/timeline.txt       event log and key summary numbers
    results/trajectory.csv     position after every fill
    results/ladder.csv         the observed stops: trigger, collar, gaps
    figures/fig1_timeline.png  position build and price
    figures/fig2_ladder.png    price path with triggers, collars, liq
"""
import datetime as dt
import json
import os

import numpy as np
import pandas as pd

from _paths import DATA_DIR, FIGURES_DIR, RESULTS_DIR
from _style import C1, C2, C3, C8, INK2, MUTED, plt


def load(name):
    with open(os.path.join(DATA_DIR, name)) as fh:
        return json.load(fh)


def utc(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).replace(tzinfo=None)


def main():
    state = load("state.json")
    fo = sorted(load("frontend_open_orders.json"),
                key=lambda o: float(o["triggerPx"]))
    fills = load("fills.json")
    ledger = load("ledger.json")
    candles = load("candles_1h.json")
    now = int(state["time"])

    pos = state["assetPositions"][0]["position"]
    entry = float(pos["entryPx"])
    liq = float(pos["liquidationPx"])
    size = abs(float(pos["szi"]))
    mark = float(pos["positionValue"]) / size

    trg = np.array([float(o["triggerPx"]) for o in fo])
    col = np.array([float(o["limitPx"]) for o in fo])
    step = float(fo[0]["sz"])

    # ---- trajectory -------------------------------------------------------
    rows = []
    for f in fills:
        d = float(f["sz"]) * (1 if f["side"] == "B" else -1)
        rows.append((f["time"], float(f["startPosition"]) + d, float(f["px"]),
                     f["side"], float(f["sz"]), float(f["closedPnl"]),
                     float(f["fee"]), bool(f["crossed"])))
    traj = pd.DataFrame(rows, columns=["time", "position", "px", "side",
                                       "sz", "closed_pnl", "fee", "crossed"])
    traj["dt"] = pd.to_datetime(traj["time"], unit="ms")
    traj.to_csv(os.path.join(RESULTS_DIR, "trajectory.csv"), index=False)

    realized = traj["closed_pnl"].sum()
    fees = traj["fee"].sum()
    taker = traj["crossed"].mean()
    build_end = traj.loc[traj["position"] <= -1399.99, "time"].min()
    deposits = sum(float(u["delta"]["usdc"]) for u in ledger
                   if u["delta"]["type"] == "deposit")

    lad = pd.DataFrame({
        "i": np.arange(1, len(fo) + 1),
        "trigger": trg, "collar": col, "size": step,
        "placed": [utc(int(o["timestamp"])).strftime("%H:%M:%S") for o in fo],
    })
    lad["gap"] = lad["trigger"].diff()
    lad.to_csv(os.path.join(RESULTS_DIR, "ladder.csv"), index=False)

    # ---- event log --------------------------------------------------------
    peak = traj["position"].min()
    peak_t = traj.loc[traj["position"].idxmin(), "time"]
    events = []
    for u in ledger:
        events.append((u["time"],
                       f"deposit ${float(u['delta']['usdc']):,.0f}"))
    events.append((fills[0]["time"], "first fill, build starts"))
    events.append((build_end, "position first reaches -1400 BTC (build continues)"))
    events.append((peak_t, f"peak short reached: {peak:.0f} BTC"))
    order_times = [int(o["timestamp"]) for o in fo]
    events.append((min(order_times),
                   f"ladder placement starts ({len(fo)} stop-markets)"))
    events.append((max(order_times), "ladder placement ends"))
    trims = traj[traj["side"] == "B"]
    if len(trims):
        events.append((trims["time"].iloc[0],
                       f"de-risk starts ({trims['sz'].sum():.0f} BTC bought back)"))
        events.append((trims["time"].iloc[-1],
                       f"de-risk ends, position -{size:.0f} BTC"))
    events.sort()
    lines = []
    ap = lines.append
    ap("EVENT TIMELINE (UTC)")
    for t, msg in events:
        ap(f"  {utc(t):%m-%d %H:%M:%S}  {msg}")
    ap("")
    ap("SUMMARY AT SNAPSHOT")
    ap(f"  server time          {utc(now):%Y-%m-%d %H:%M:%S}")
    ap(f"  position             {pos['szi']} BTC (entry {entry:,.1f}, mark {mark:,.0f})")
    ap(f"  notional             ${float(pos['positionValue']):,.0f}")
    ap(f"  account value        ${float(state['marginSummary']['accountValue']):,.0f}")
    ap(f"  deposited            ${deposits:,.0f}")
    ap(f"  unrealized pnl       ${float(pos['unrealizedPnl']):,.0f}")
    ap(f"  realized pnl         ${realized:,.0f}")
    ap(f"  fees paid            ${fees:,.0f}")
    ap(f"  liquidation price    {liq:,.1f} ({(liq / mark - 1) * 100:+.2f}% vs mark)")
    ap(f"  taker share of fills {taker:.1%}")
    ap(f"  fills recorded       {len(traj):,}")
    ap(f"  ladder               {len(fo)} stop-market buys x {step:.0f} BTC, "
       f"triggers {trg[0]:,.0f}..{trg[-1]:,.0f}")
    ap(f"  first trigger        {trg[0]:,.0f} vs liq {liq:,.1f} "
       f"({trg[0] - liq:+,.0f})")
    ap(f"  limit collars        {col[0]:,.0f}..{col[-1]:,.0f} (1.08x triggers)")
    txt = "\n".join(lines)
    with open(os.path.join(RESULTS_DIR, "timeline.txt"), "w") as fh:
        fh.write(txt + "\n")
    print(txt)

    # ---- fig 1: build phase ----------------------------------------------
    t0 = pd.Timestamp("2026-08-04 23:00")
    t1 = pd.Timestamp("2026-08-05 02:00")
    b = traj[(traj["dt"] >= t0) & (traj["dt"] <= t1)]
    cd = pd.DataFrame([{
        "dt": dt.datetime.fromtimestamp(c["t"] / 1000, dt.timezone.utc).replace(tzinfo=None),
        "close": float(c["c"]), "high": float(c["h"]), "low": float(c["l"]),
    } for c in candles])
    cd["dt"] = pd.to_datetime(cd["dt"])
    cd = cd[(cd["dt"] >= t0) & (cd["dt"] <= t1)]

    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    ax.step(b["dt"], b["position"], where="post", color=C1, lw=1.2,
            label="position, BTC")
    ax.axhline(0, color=MUTED, lw=0.6)
    ax.set_ylabel("position, BTC")
    ax.set_ylim(-1750, 100)
    ax2 = ax.twinx()
    ax2.plot(cd["dt"], cd["close"], color=C2, lw=1.0, label="BTC close")
    ax2.set_ylabel("BTC price, $")
    ax2.grid(False)
    ax2.spines["right"].set_visible(False)
    ax.set_title("Figure 1. Position build after funding, Aug 4 23:21 to Aug 5 02:00 UTC")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="lower left")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES_DIR, "fig1_timeline.png"), dpi=200)
    plt.close(fig)

    # ---- fig 2: price path with ladder ------------------------------------
    t1 = pd.Timestamp(utc(now))
    cd = pd.DataFrame([{
        "dt": dt.datetime.fromtimestamp(c["t"] / 1000, dt.timezone.utc).replace(tzinfo=None),
        "close": float(c["c"]), "high": float(c["h"]), "low": float(c["l"]),
    } for c in candles])
    cd["dt"] = pd.to_datetime(cd["dt"])
    cd = cd[cd["dt"] <= t1]

    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.plot(cd["dt"], cd["close"], color=INK2, lw=1.0, label="BTC 1h close")
    ax.fill_between(cd["dt"], cd["low"], cd["high"], color=INK2, alpha=0.10,
                    label="1h range")
    ax.axhline(entry, color=C1, lw=0.9, ls="--", label=f"short entry {entry:,.0f}")
    ax.axhline(liq, color=C8, lw=0.9, ls=":", label=f"liquidation {liq:,.0f}")
    order_placed = [utc(int(o["timestamp"])) for o in fo]
    for i, (trigger, placed_at) in enumerate(zip(trg, order_placed)):
        ax.hlines(trigger, placed_at, t1, color=C3, lw=0.9, alpha=0.8,
                  label="active stop triggers" if i == 0 else None)
    first_trigger_placed = order_placed[0]
    ax.annotate(f"{len(fo)} stop-market buys of {step:.0f} BTC\n"
                f"{trg[0]:,.0f} to {trg[-1]:,.0f}; first stop $"
                f"{abs(trg[0] - liq):,.0f} below liquidation",
                xy=(first_trigger_placed, trg[0]),
                xytext=(first_trigger_placed - dt.timedelta(hours=3), 68100),
                arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.7),
                fontsize=9, color=INK2, ha="right")
    buys = traj[traj["side"] == "B"].groupby("time").agg(
        px=("px", "mean"), sz=("sz", "sum")).reset_index()
    buys["dt"] = pd.to_datetime(buys["time"], unit="ms")
    buy_total = buys["sz"].sum()
    ax.scatter(buys["dt"], buys["px"], marker="^", color=C8,
               s=buys["sz"] * 0.35, zorder=6,
               label=f"buybacks ({buy_total:.0f} BTC)")
    ymin = 1000 * np.floor(min(cd["low"].min(), entry, liq, trg.min()) / 1000)
    ymax = 1000 * np.ceil(max(cd["high"].max(), entry, liq, trg.max()) / 1000) + 1000
    ax.set_ylim(ymin, ymax)
    ax.set_ylabel("BTC price, $")
    ax.set_title("Figure 2. Price path against the stop ladder", pad=12)
    ax.legend(loc="upper left")
    fig.autofmt_xdate()
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(os.path.join(FIGURES_DIR, "fig2_ladder.png"), dpi=200)
    plt.close(fig)
    print("figures written")


if __name__ == "__main__":
    main()
