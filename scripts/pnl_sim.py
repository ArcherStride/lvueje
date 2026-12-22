# free signals: https://194-242-56-10.sslip.io/m/gh
"""Simulate portfolio PnL for the reconstructed structure.

The hedge leg is observed exactly: stop-market tranches of 50 BTC short perps at
64,202.4, each bought back at its stop trigger if price gets there. The
base-case book is the named instrument fit from fit_book.py
(results/option_leg.csv): listed Deribit puts across the 28AUG26 and
25SEP26 monthlies at their mark IVs, OI-bounded, ~3,000 BTC notional.
Smooth trigger-strike calibrations at the market tenors and at the
legacy 55-vol assumption are kept as sensitivity. Run after fit_book.py.

The combined profile is no longer flat: above the band the puts die and
the retained premium exceeds the hedge unwind cost; below the band the
book's crash delta (up to ~3,000) outruns the 1,400 hedge, so deep
downside is the losing tail. The live equity path against the
liquidation boundary shows where the path risk sat.

Outputs:
    results/pnl_summary.txt
    results/equity_path.csv
    figures/fig4_pnl_scenarios.png
    figures/fig5_equity_and_liq.png
    figures/fig7_naked_vs_hedged.png
"""
import datetime as dt
import json
import os

import numpy as np
import pandas as pd
from scipy.optimize import nnls
from scipy.stats import norm

from _paths import DATA_DIR, FIGURES_DIR, RESULTS_DIR
from _style import C1, C2, C3, C4, C8, INK2, MUTED, plt


def load(name):
    with open(os.path.join(DATA_DIR, name)) as fh:
        return json.load(fh)


def D(S, K, T, sigma):
    S = np.atleast_1d(S)[:, None]
    K = np.atleast_1d(K)[None, :]
    sq = sigma * np.sqrt(T)
    d1 = (np.log(S / K) + 0.5 * sigma ** 2 * T) / sq
    return (1 - norm.cdf(d1)).ravel()


def bs_put(S, K, T, sigma):
    sq = sigma * np.sqrt(T)
    d1 = (np.log(S / K) + 0.5 * sigma ** 2 * T) / sq
    d2 = d1 - sq
    return K * norm.cdf(-d2) - S * norm.cdf(-d1)


def calibrate(trg, days, sigma, spot_delta=1500.0, rung=50.0):
    T = days / 365
    rows, rhs = [], []
    for j in range(len(trg) - 1):
        rows.append(D(trg[j], trg, T, sigma) - D(trg[j + 1], trg, T, sigma))
        rhs.append(rung)
    rows.append(D(64500.0, trg, T, sigma))
    rhs.append(spot_delta)
    M = np.array(rows)
    b = np.array(rhs)
    # smoothness prior: NNLS alone piles all notional into one strike
    L = np.zeros((len(trg) - 2, len(trg)))
    for i in range(len(trg) - 2):
        L[i, i], L[i, i + 1], L[i, i + 2] = 1, -2, 1
    Ma = np.vstack([M, 20 * L])
    ba = np.concatenate([b, np.zeros(len(trg) - 2)])
    n, _ = nnls(Ma, ba)
    return T, n


def main():
    state = load("state.json")
    fo = sorted(load("frontend_open_orders.json"),
                key=lambda o: float(o["triggerPx"]))
    fills = load("fills.json")
    ledger = load("ledger.json")
    candles = load("candles_1h.json")

    pos = state["assetPositions"][0]["position"]
    E = float(pos["entryPx"])
    S_now = float(pos["positionValue"]) / abs(float(pos["szi"]))
    trg = np.array([float(o["triggerPx"]) for o in fo])
    step = float(fo[0]["sz"])
    ST = np.linspace(54000, 76000, 551)

    # perp leg: tranche j exits at its trigger if reached, else terminal
    exits = np.minimum(ST[None, :], trg[:, None])
    pnl_perp = (step * (E - exits)).sum(axis=0)
    unwind = step * (trg - E).sum()

    # base case: the named instrument book fitted by fit_book.py
    # (run `make report` in order; fit_book must precede this script)
    leg = pd.read_csv(os.path.join(RESULTS_DIR, "option_leg.csv"))
    prem_named = leg["premium_entry_usd"].sum()
    pay_named = (leg["notional_btc"].values[:, None]
                 * np.maximum(leg["strike"].values[:, None] - ST[None, :], 0.0)
                 ).sum(axis=0)
    pnl_named = pnl_perp + prem_named - pay_named
    pnl_naked = prem_named - pay_named  # same book, no perp hedge at all
    named_desc = " + ".join(
        f"{g['notional_btc'].sum():,.0f} BTC {exp}"
        for exp, g in leg.groupby("expiry", sort=False))

    # sensitivity: smooth trigger-strike calibrations at the market tenors
    # and at the legacy 55-vol assumption
    mkt = sorted(
        (int(round(g["days_at_snapshot"].mean())),
         round(float(np.average(g["mark_iv"], weights=g["notional_btc"])), 2),
         exp)
        for exp, g in leg.groupby("expiry"))
    variants = [(mkt[0][0], mkt[0][1], C4, f"{mkt[0][2]} tenor, mkt IV"),
                (mkt[1][0], mkt[1][1], C1, f"{mkt[1][2]} tenor, mkt IV"),
                (22, 0.55, C2, "22d, vol 55 (legacy)"),
                (35, 0.55, C3, "35d, vol 55 (legacy)")]
    curves, info = {}, {}
    for days, sigma, col, lab in variants:
        T, n = calibrate(trg, days, sigma)
        v0 = n * bs_put(E, trg, T, sigma)
        pay = np.maximum(trg[:, None] - ST[None, :], 0.0)
        pnl_book = v0.sum() - (n[:, None] * pay).sum(axis=0)
        curves[(days, sigma)] = (pnl_perp + pnl_book, col, lab)
        info[(days, sigma)] = dict(notional=n.sum(), prem=v0.sum(),
                                   downside=n.sum() - step * len(trg))

    base = dict(notional=leg["notional_btc"].sum(), prem=prem_named,
                downside=leg["notional_btc"].sum() - step * len(trg))
    above = prem_named - unwind

    # ---------------- live equity path --------------------------------------
    tr = pd.DataFrame([{
        "time": f["time"], "start": float(f["startPosition"]),
        "d": float(f["sz"]) * (1 if f["side"] == "B" else -1),
        "px": float(f["px"]), "cpnl": float(f["closedPnl"]),
        "fee": float(f["fee"]),
    } for f in fills])
    tr["pos"] = tr["start"] + tr["d"]
    tr["realized"] = (tr["cpnl"] - tr["fee"]).cumsum()
    avg_entries, cur_pos, cur_avg = [], 0.0, 0.0
    for r in tr.itertuples():
        old = cur_pos
        cur_pos = r.pos
        if abs(cur_pos) > abs(old) and old * cur_pos >= 0:
            add = abs(cur_pos) - abs(old)
            cur_avg = (cur_avg * abs(old) + r.px * add) / abs(cur_pos)
        elif cur_pos == 0:
            cur_avg = 0.0
        avg_entries.append(cur_avg)
    tr["avg_entry"] = avg_entries

    cd = pd.DataFrame([{"time": c["t"], "close": float(c["c"])} for c in candles])
    deposits = pd.DataFrame([{
        "time": u["time"], "usdc": float(u["delta"]["usdc"]),
    } for u in ledger if u["delta"]["type"] == "deposit"])

    fund_total = -float(pos["cumFunding"]["sinceOpen"])
    t_open = float(tr.loc[tr["pos"] != 0, "time"].iloc[0])
    t_end = float(state["time"])

    grid = np.arange(cd["time"].min(), int(state["time"]), 3600_000)
    eq_rows = []
    for t in grid:
        price = cd.loc[cd["time"] <= t, "close"]
        if price.empty:
            continue
        price = float(price.iloc[-1])
        dep = deposits.loc[deposits["time"] <= t, "usdc"].sum()
        hist = tr[tr["time"] <= t]
        p = float(hist["pos"].iloc[-1]) if len(hist) else 0.0
        real = float(hist["realized"].iloc[-1]) if len(hist) else 0.0
        ae = float(hist["avg_entry"].iloc[-1]) if len(hist) else 0.0
        fund = fund_total * np.clip((t - t_open) / (t_end - t_open), 0, 1)
        eq = dep + real + fund + p * (price - ae)
        m = 0.0125
        liq = (eq / abs(p) + price) / (1 + m) if p != 0 else np.nan
        eq_rows.append((t, price, p, eq, liq))
    eq = pd.DataFrame(eq_rows, columns=["time", "price", "pos", "equity", "liq"])
    eq["dt"] = pd.to_datetime(eq["time"], unit="ms")
    eq.to_csv(os.path.join(RESULTS_DIR, "equity_path.csv"), index=False)
    gap = abs(eq["equity"].iloc[-1] - float(state["marginSummary"]["accountValue"]))
    assert gap < 2e4, f"equity reconstruction off by {gap:,.0f}"

    # ---------------- summary ------------------------------------------------
    realized_now = float(tr["cpnl"].sum())
    fees_now = float(tr["fee"].sum()
)
    dep_total = deposits["usdc"].sum()
    loss56 = pnl_named[np.argmin(abs(ST - 56000))]
    lines = [
        "PNL SIMULATION SUMMARY (trigger-based ladder)",
        "",
        f"structure: {len(trg)} x {step:.0f} BTC short perps @ {E:,.1f}, unwound by",
        f"stop triggers {trg[0]:,.0f}..{trg[-1]:,.0f}",
        f"base book (named instruments, mark IV): {named_desc}",
        "  " + ", ".join(f"{r.notional_btc:.0f} {r.instrument}"
                         for r in leg.itertuples()),
        "",
        f"premium at entry (named book)  ${prem_named:,.0f}",
        f"hedge unwind cost above band  ${unwind:,.0f}",
        f"plateau above ~68.3k          ${above:,.0f}",
        f"downside slope below band     -{base['downside']:,.0f} BTC per $1 "
        f"(book crash delta outruns the 1,400 hedge)",
        f"terminal PnL at 56k           ${loss56:,.0f}",
        "",
        "same book naked (no perp hedge):",
        f"  flat +${prem_named:,.0f} above 66k, slope "
        f"-{leg['notional_btc'].sum():,.0f} BTC per $1 below the strikes,",
        f"  ${pnl_naked[np.argmin(abs(ST - 56000))]:,.0f} at 56k; "
        f"breakeven ~${ST[np.argmin(abs(pnl_naked))]:,.0f}",
        "",
        "sensitivity (smooth trigger-strike book: notional / premium /",
        "combined at 56k / at 76k):",
    ]
    for (days, sigma), d in sorted(info.items()):
        c, _, lab = curves[(days, sigma)]
        lines.append(
            f"  T={days:2d}d vol {sigma:.2f} ({lab}): {d['notional']:6,.0f} BTC, "
            f"${d['prem']:,.0f}, {c[np.argmin(abs(ST-56000))]/1e6:+.1f}M, "
            f"{c[-1]/1e6:+.1f}M")
    lines += [
        "",
        "campaign accounting at snapshot:",
        f"  deposited      ${dep_total:,.0f}",
        f"  realized pnl   ${realized_now:,.0f}",
        f"  fees           ${fees_now:,.0f}",
        f"  unrealized     ${float(pos['unrealizedPnl']):,.0f}",
        f"  equity         ${float(state['marginSummary']['accountValue']):,.0f} "
        f"({float(state['marginSummary']['accountValue']) - dep_total:+,.0f} vs deposited)",
    ]
    txt = "\n".join(lines)
    with open(os.path.join(RESULTS_DIR, "pnl_summary.txt"), "w") as fh:
        fh.write(txt + "\n")
    print(txt)

    # ---------------- fig 4 ---------------------------------------------------
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.plot(ST, pnl_perp / 1e6, color=MUTED, lw=0.9, ls="--",
            label="perp hedge leg alone")
    ax.plot(ST, pnl_named / 1e6, color=C8, lw=1.5,
            label=f"named book: {named_desc}")
    for (days, sigma), (c, col, lab) in curves.items():
        ax.plot(ST, c / 1e6, color=col, lw=0.9, label=f"combined, {lab}")
    ax.axvspan(trg[0], trg[-1], color=INK2, alpha=0.07)
    ax.axhline(above / 1e6, color=C3, lw=0.6, ls=":")
    ax.text(54300, above / 1e6 + 0.3,
            f"premium kept above the band: +${above / 1e6:.1f}M",
            fontsize=9, color=INK2)
    ax.axvline(S_now, color=MUTED, lw=0.7, ls=":")
    ax.text(S_now + 150, ax.get_ylim()[0] * 0.93, f"spot {S_now:,.0f}",
            fontsize=9, color=INK2)
    ax.set_xlabel("BTC price at option expiry, $")
    ax.set_ylabel("portfolio PnL, $M")
    ax.set_title("Figure 4. Terminal PnL scenarios")
    ax.legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES_DIR, "fig4_pnl_scenarios.png"), dpi=200)
    plt.close(fig)

    # ---------------- fig 7: hedge comparison ----------------------------------
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.plot(ST, pnl_naked / 1e6, color=C8, lw=1.5,
            label=f"naked: sell {base['notional']:,.0f} BTC of puts, no hedge")
    ax.plot(ST, pnl_named / 1e6, color=C1, lw=1.5,
            label="as run: same book + perp hedge and stop ladder")
    ax.plot(ST, pnl_perp / 1e6, color=MUTED, lw=0.9, ls="--",
            label="perp hedge leg alone")
    ax.axhline(0, color=MUTED, lw=0.6)
    ax.fill_between(ST, pnl_naked / 1e6, pnl_named / 1e6,
                    where=pnl_named > pnl_naked, color=C1, alpha=0.10)
    ax.axvspan(trg[0], trg[-1], color=INK2, alpha=0.07)
    ax.axvline(S_now, color=MUTED, lw=0.7, ls=":")
    ax.text(S_now + 150, ax.get_ylim()[1] * 0.88, f"spot {S_now:,.0f}",
            fontsize=9, color=INK2)
    ax.text(56200, (pnl_naked[np.argmin(abs(ST - 56000))] / 1e6) + 1.2,
            "hedge gives up upside\nto halve the crash tail",
            fontsize=9, color=INK2)
    ax.set_xlabel("BTC price at option expiry, $")
    ax.set_ylabel("portfolio PnL, $M")
    ax.set_title("Figure 7. The same short-put book, naked vs delta-hedged")
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES_DIR, "fig7_naked_vs_hedged.png"), dpi=200)
    plt.close(fig)

    # ---------------- fig 5 ---------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(6.4, 4.6), sharex=True,
                                   gridspec_kw={"height_ratios": [1, 1.2]})
    ax1.plot(eq["dt"], eq["equity"] / 1e6, color=C1, lw=1.1)
    ax1.axhline(dep_total / 1e6, color=MUTED, lw=0.7, ls="--")
    ax1.text(eq["dt"].iloc[2], dep_total / 1e6 + 0.02,
             f"deposited ${dep_total / 1e6:.2f}M", fontsize=9, color=INK2)
    ax1.set_ylabel("account equity, $M")
    ax1.set_title("Figure 5. Hedge-wallet equity against the liquidation boundary")

    ax2.plot(eq["dt"], eq["price"], color=INK2, lw=1.0, label="BTC price")
    ax2.plot(eq["dt"], eq["liq"], color=C8, lw=1.0, ls="--",
             label="estimated liquidation price")
    ax2.axhline(E, color=C1, lw=0.7, ls=":", label=f"entry {E:,.0f}")
    ax2.axhline(trg[0], color=C3, lw=0.7, ls=":",
                label=f"first stop trigger {trg[0]:,.0f}")
    ax2.fill_between(eq["dt"], eq["price"], eq["liq"],
                     where=(eq["liq"] - eq["price"]) < 350,
                     color=C8, alpha=0.15)
    ax2.set_ylabel("price, $")
    ax2.legend(loc="upper left")
    ax2.annotate("Aug 5 20:00 wick:\nhigh 64,986 vs liq 65,001",
                 xy=(dt.datetime(2026, 8, 5, 20, tzinfo=dt.timezone.utc), 64986),
                 xytext=(dt.datetime(2026, 8, 5, 11, 30, tzinfo=dt.timezone.utc), 65420),
                 arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.7),
                 fontsize=9, color=INK2)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES_DIR, "fig5_equity_and_liq.png"), dpi=200)
    plt.close(fig)
    print("figures written")


if __name__ == "__main__":
    main()
