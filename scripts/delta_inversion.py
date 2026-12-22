# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Invert the stop ladder into the option delta curve it unwinds.

The ladder is read from triggerPx. Each stop buys 50 BTC when price
crosses its trigger, so the triggers sample the book's delta profile:
Delta(T_j) ~ 1400 - 50 (j - 1/2), anchored by the observed 1,600 BTC
hedge at the build price and 1,400 after the 65k trims.

Two calibrations are reported:

1. Model-free step basis: a unit of delta dies exactly at each trigger.
   Non-negative least squares on step functions recovers where the
   book's gamma lives.

2. Black-Scholes calibration: per-rung notionals n_j chosen so that the
   delta shed between consecutive triggers equals 50 BTC and the delta
   at spot equals 1,500. This converts the delta schedule into a put
   book (notional, premium) under explicit expiry and vol assumptions.

Outputs:
    results/delta_fit.txt
    figures/fig3_delta_inversion.png
"""
import datetime as dt
import json
import os
import re

import numpy as np
from scipy.optimize import nnls
from scipy.stats import norm

from _paths import DATA_DIR, FIGURES_DIR, RESULTS_DIR
from _style import C1, C2, C3, C8, INK2, MUTED, plt

# candidate expiries: the two monthlies whose 64-68k put OI can host the
# book (see venue_scan / fit_book step 5)
CAND_EXPIRIES = ("28AUG26", "25SEP26")


def market_tenors(snap):
    """(days, near-ATM put mark IV, expiry label) per candidate expiry"""
    with open(os.path.join(DATA_DIR, "deribit_book_summary.json")) as fh:
        book = json.load(fh)
    out = []
    for exp in CAND_EXPIRIES:
        ivs, days = [], None
        for b in book:
            m = re.match(rf"BTC-{exp}-(\d+)-P$", b["instrument_name"])
            if not m or not b["mark_iv"]:
                continue
            if 64000 <= float(m.group(1)) <= 66000:
                ivs.append(b["mark_iv"] / 100)
            e = dt.datetime.strptime(exp, "%d%b%y").replace(
                hour=8, tzinfo=dt.timezone.utc)
            days = (e - snap).total_seconds() / 86400
        out.append((days, float(np.mean(ivs)), exp))
    return out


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


def main():
    with open(os.path.join(DATA_DIR, "frontend_open_orders.json")) as fh:
        fo = sorted(json.load(fh), key=lambda o: float(o["triggerPx"]))
    with open(os.path.join(DATA_DIR, "state.json")) as fh:
        snap = dt.datetime.fromtimestamp(
            int(json.load(fh)["time"]) / 1000, dt.timezone.utc)
    tenors = market_tenors(snap)
    label = {(round(d), round(s, 2)): exp for d, s, exp in tenors}
    trg = np.array([float(o["triggerPx"]) for o in fo])
    step_sz = float(fo[0]["sz"])
    total = step_sz * len(trg)
    E = 64202.4
    obs = total - step_sz * (np.arange(1, len(trg) + 1) - 0.5)

    # ---- 1) step basis -----------------------------------------------------
    Kf = np.arange(64500, 69001, 50.0)
    step = (trg[:, None] < Kf[None, :]).astype(float)
    w, _ = nnls(step, obs)
    fit = step @ w
    rel = np.abs(fit - obs).sum() / obs.sum()
    mean_k = (Kf * w).sum() / w.sum()

    # ---- 2) BS calibration --------------------------------------------------
    # market rows first (candidate expiries at their own mark IV), then a
    # high-vol sensitivity block at the legacy 45-65 grid
    grid = [(round(d), round(s, 2)) for d, s, _ in tenors]
    grid += [(14, 0.55), (22, 0.55), (35, 0.55), (22, 0.45), (22, 0.65)]
    cal = {}
    for days, sigma in grid:
        T = days / 365
        rows, rhs = [], []
        for j in range(len(trg) - 1):
            rows.append(D(trg[j], trg, T, sigma) - D(trg[j + 1], trg, T, sigma))
            rhs.append(step_sz)
        rows.append(D(64500.0, trg, T, sigma))
        rhs.append(1500.0)
        M = np.array(rows)
        b = np.array(rhs)
        L = np.zeros((len(trg) - 2, len(trg)))
        for i in range(len(trg) - 2):
            L[i, i], L[i, i + 1], L[i, i + 2] = 1, -2, 1
        n, _ = nnls(np.vstack([M, 20 * L]),
                    np.concatenate([b, np.zeros(len(trg) - 2)]))
        pred = M @ n
        r = np.abs(pred - b).sum() / b.sum()
        prem = (n * bs_put(E, trg, T, sigma)).sum()
        cal[(days, sigma)] = (r, n.sum(), prem, n)

    lines = [
        "DELTA INVERSION OF THE STOP LADDER (trigger prices)",
        "",
        f"rungs                 {len(trg)} stop-markets x {step_sz:.0f} BTC = {total:.0f} BTC",
        f"triggers              {trg[0]:,.0f} to {trg[-1]:,.0f}, gaps {np.diff(trg).min():.0f} to {np.diff(trg).max():.0f}",
        f"implied delta range   {obs.max():.0f} at {trg[0]:,.0f} to {obs.min():.0f} at {trg[-1]:,.0f}",
        f"anchors               1,600 at 64,200 (build), 1,400 at 64,920 (after trims)",
        "",
        "step basis (delta dies at the trigger):",
        f"  relative error      {rel:.2%}",
        f"  delta mass          {w.sum():.0f} BTC-units, mean strike {mean_k:,.0f}",
        "",
        "Black-Scholes calibration (notional per rung, delta shed = 50/rung):",
    ]
    for (days, sigma), (r, notl, prem, n) in sorted(cal.items()):
        tag = f"  <- {label[(days, sigma)]} at market IV" \
            if (days, sigma) in label else ""
        lines.append(f"  T={days:2d}d vol {sigma:.2f}: rel err {r:.0%}, "
                     f"notional {notl:,.0f} BTC, premium ${prem:,.0f}{tag}")
    lines += [
        "",
        "The BS book that reproduces the schedule carries about 3,000 BTC of",
        "short puts at 65-68k strikes, delta ~1,500 at spot: the ladder",
        "unwinds delta, not notional one-for-one. Notional is stable across",
        "the grid; premium scales with vol, and the market rows (mark IV",
        "~30-35, half the legacy 55-vol assumption) are the honest pricing.",
        "Residuals of a third say the desk's stops are tighter near the",
        "bottom than smooth gamma implies, i.e. part of the spacing is",
        "liquidation management, part delta decay.",
    ]
    txt = "\n".join(lines)
    with open(os.path.join(RESULTS_DIR, "delta_fit.txt"), "w") as fh:
        fh.write(txt + "\n")
    print(txt)

    # option-side dump: per-rung notionals, deltas, premium, greeks at the
    # nearest-monthly market tenor (28AUG26 at its mark IV)
    import csv
    days, sigma = grid[0]
    T, n = days / 365, cal[grid[0]][3]
    with open(os.path.join(RESULTS_DIR, "book.csv"), "w", newline="") as fh:
        wcsv = csv.writer(fh, lineterminator="\n")
        wcsv.writerow(["rung", "strike", "notional_btc", "delta_at_spot",
                       "premium_usd", "gamma_at_spot", "vega_usd_per_vol"])
        sq = sigma * np.sqrt(T)
        for j, (k, nj) in enumerate(zip(trg, n), 1):
            d1 = (np.log(64202.4 / k) + 0.5 * sigma ** 2 * T) / sq
            d2 = d1 - sq
            wcsv.writerow([
                j, f"{k:.0f}", f"{nj:.1f}",
                f"{nj * (1 - norm.cdf(d1)):.1f}",
                f"{nj * (k * norm.cdf(-d2) - 64202.4 * norm.cdf(-d1)):.0f}",
                f"{nj * norm.pdf(d1) / (64202.4 * sq):.5f}",
                f"{nj * 64202.4 * norm.pdf(d1) * np.sqrt(T) / 100:.0f}"])
    print("wrote results/book.csv")

    # ---- fig 3 --------------------------------------------------------------
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(6.4, 2.9),
                                  gridspec_kw={"width_ratios": [1.4, 1]})
    ax.plot(trg, obs, "o-", color=C1, ms=3, lw=1.0, label="ladder-implied delta")
    ax.plot([64200, 64920], [1600, 1400], "o", mfc="none", mec=C8, ms=5,
            mew=1.2, label="observed anchors (build, 65k trims)")
    ax.plot([64920, trg[0]], [1400, obs[0]], color=MUTED, lw=0.7, ls=":")
    ax.plot(trg, fit, color=C2, lw=1.2, ls="--", label="step-basis fit")
    ax.axhline(1600, color=MUTED, lw=0.7, ls=":")
    ax.text(64300, 1650, "initial hedge: -1,600 BTC; 200 BTC trimmed near 65k",
            fontsize=9, color=INK2)
    ax.set_xlabel("BTC price, $")
    ax.set_ylabel("book delta, BTC")
    ax.set_ylim(-40, 1750)
    ax.legend(loc="lower right", fontsize=8)
    ax.set_title("Implied delta curve")

    keep = w > 0.5
    ax2.bar(Kf[keep], w[keep], width=45, color=C3)
    ax2.axvline(mean_k, color=INK2, lw=0.8, ls="--")
    ax2.text(mean_k + 80, w.max() * 0.9, f"mean {mean_k:,.0f}", fontsize=9,
             color=INK2)
    ax2.set_xlabel("put strike, $")
    ax2.set_ylabel("delta units, BTC")
    ax2.set_title("Where the book's gamma lives")
    fig.suptitle("Figure 3. The ladder as a sampled delta curve", y=1.02,
                 fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES_DIR, "fig3_delta_inversion.png"), dpi=200,
                bbox_inches="tight")
    plt.close(fig)
    print("figure written")


if __name__ == "__main__":
    main()
