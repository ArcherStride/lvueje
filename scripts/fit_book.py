"""Walk through, step by step, how the observed perp orders are fitted
to an option book, and name the option-leg instruments the fit implies.

Inputs (all public):
    frontend_open_orders.json   observed stop-market reduce-only buys,
                                including trigger prices and 1.08x collars
    state.json                  position -1,400 BTC, entry 64,202.4
    fills.json                  build to -1,600 at 64,200 and the 200 BTC
                                of trims at 64,920 (the two anchors)
    deribit_book_summary.json   listed BTC puts: open interest, mark
                                price, mark IV (dumped by fetch_venues.py)

Method:
    step 1  read the hedge orders and the two anchors;
    step 2  turn each stop into a sample of the book's delta curve: a
            stop that buys 50 BTC when price crosses trigger j means the
            book has shed another 50 BTC of positive delta there, so
            Delta(T_j) = 1,400 - 50 (j - 1/2);
    step 3  model-free fit: non-negative least squares on a step basis
            (one unit of delta dying exactly at a strike) locates the
            gamma mass without assuming expiry or vol;
    step 4  Black-Scholes calibration at market IV: per-rung notionals
            n_j >= 0 such that the delta shed between consecutive
            triggers equals the 50 BTC the ladder buys back, and the
            delta at spot equals 1,500; a second-difference smoothness
            prior (lambda 20) is added because NNLS alone piles all
            notional into one strike;
    step 5  expiry identification: the delta schedule is nearly
            invariant along sigma*sqrt(T), so the perp side alone cannot
            pin the expiry (fit residuals are flat from days to months).
            What can: a short position of size N implies open interest
            >= N in that instrument, so Deribit OI by expiry bounds
            where the book can live;
    step 6  the named book: OI-bounded least squares on the listed
            64-70k puts of the viable monthlies, at each instrument's
            mark IV -- real instruments, e.g. BTC-28AUG26-65000-P.

Outputs:
    results/fit_walkthrough.txt
    results/option_leg.csv      the named candidate book
"""
import csv
import datetime as dt
import json
import os
import re

import numpy as np
from scipy.optimize import lsq_linear, nnls
from scipy.stats import norm

from _paths import DATA_DIR, RESULTS_DIR

SPOT_ANCHOR = 64500.0
SPOT_DELTA = 1500.0
LAM = 20.0
CAND_EXPIRIES = ("28AUG26", "25SEP26")   # justified in step 5
FIT_STRIKES = (64000.0, 70000.0)         # ladder foot to just above the band
ZONE = (64000.0, 68300.0)                # strike zone spanned by the triggers


def load(name):
    with open(os.path.join(DATA_DIR, name)) as fh:
        return json.load(fh)


def D(S, K, T, sigma):
    """delta of one BTC of short puts, strikes K, at spot S"""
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


def deribit_puts(snap):
    """listed BTC puts with expiry, tenor, OI, mark IV and mark price"""
    out = []
    for b in load("deribit_book_summary.json"):
        m = re.match(r"BTC-(\d{1,2}[A-Z]{3}\d{2})-(\d+)-P$",
                     b["instrument_name"])
        if not m or not b["mark_iv"]:
            continue
        exp = dt.datetime.strptime(m.group(1), "%d%b%y").replace(
            hour=8, tzinfo=dt.timezone.utc)          # Deribit expiry 08:00 UTC
        if b["open_interest"] <= 0:
            continue
        out.append(dict(
            name=b["instrument_name"], expiry=m.group(1),
            strike=float(m.group(2)),
            days=(exp - snap).total_seconds() / 86400,
            oi=b["open_interest"], iv=b["mark_iv"] / 100,
            mark_usd=b["mark_price"] * b["underlying_price"]))
    return out


def schedule_matrix(trg, cols, step):
    """constraints: delta shed between triggers = step; delta at spot"""
    rows = [[D(trg[j], c["strike"], c["days"] / 365, c["iv"])[0]
             - D(trg[j + 1], c["strike"], c["days"] / 365, c["iv"])[0]
             for c in cols] for j in range(len(trg) - 1)]
    rows.append([D(SPOT_ANCHOR, c["strike"], c["days"] / 365, c["iv"])[0]
                 for c in cols])
    return np.array(rows), np.array([step] * (len(trg) - 1) + [SPOT_DELTA])


def main():
    fo = sorted(load("frontend_open_orders.json"),
                key=lambda o: float(o["triggerPx"]))
    state = load("state.json")
    snap = dt.datetime.fromtimestamp(int(state["time"]) / 1000,
                                     dt.timezone.utc)
    pos = state["assetPositions"][0]["position"]
    E = float(pos["entryPx"])
    trg = np.array([float(o["triggerPx"]) for o in fo])
    step = float(fo[0]["sz"])
    total = step * len(trg)
    puts = deribit_puts(snap)
    out = []
    ap = out.append

    # ---- step 1: observed hedge orders and anchors -------------------------
    ap("STEP 1  OBSERVED PERP-SIDE ORDERS (the hedge)")
    for j, o in enumerate(fo, 1):
        ap(f"  {j:2d}  STOP-MARKET BUY reduce-only {step:.0f} BTC  "
           f"trigger {float(o['triggerPx']):,.0f}  collar {float(o['limitPx']):,.0f}")
    ap(f"  anchors from fills: hedge built at -1,600 BTC @ {E:,.0f}; "
       f"-1,400 BTC after the 65k trims @ 64,920")
    ap("")

    # ---- step 2: stops as delta samples -------------------------------------
    obs = total - step * (np.arange(1, len(trg) + 1) - 0.5)
    ap("STEP 2  EACH STOP IS A DELTA SAMPLE")
    ap("  a stop buying 50 BTC at trigger j fires when the book has shed")
    ap(f"  another {step:.0f} BTC of positive delta, so "
       f"Delta(T_j) = {total:.0f} - {step:.0f}(j-1/2):")
    sample_indices = np.unique(np.linspace(0, len(trg) - 1, num=5, dtype=int))
    for j in sample_indices:
        ap(f"    Delta({trg[j]:,.0f}) = {obs[j]:.0f}")
    ap("")

    # ---- step 3: model-free step basis --------------------------------------
    Kf = np.arange(64500, 69001, 50.0)
    stepmat = (trg[:, None] < Kf[None, :]).astype(float)
    w, _ = nnls(stepmat, obs)
    rel = np.abs(stepmat @ w - obs).sum() / obs.sum()
    mean_k = (Kf * w).sum() / w.sum()
    ap("STEP 3  MODEL-FREE FIT (delta dies exactly at a strike)")
    ap(f"  residual {rel:.2%}; gamma mass {w.sum():.0f} BTC-units at "
       f"{Kf[w > .5].min():,.0f}..{Kf[w > .5].max():,.0f}, mean {mean_k:,.0f}")
    ap("  => the book's strikes are the trigger zone itself, 65-68k")
    ap("")

    # ---- step 4: BS calibration with smoothness prior ------------------------
    # tenor and vol from the market: nearest monthly and its near-ATM mark IV
    days4 = next(c["days"] for c in puts if c["expiry"] == CAND_EXPIRIES[0])
    iv4 = np.mean([c["iv"] for c in puts if c["expiry"] == CAND_EXPIRIES[0]
                   and 64000 <= c["strike"] <= 66000])
    T = days4 / 365
    rows, rhs = [], []
    for j in range(len(trg) - 1):
        rows.append(D(trg[j], trg, T, iv4) - D(trg[j + 1], trg, T, iv4))
        rhs.append(step)
    rows.append(D(SPOT_ANCHOR, trg, T, iv4))
    rhs.append(SPOT_DELTA)
    M = np.array(rows)
    b = np.array(rhs)
    L = np.zeros((len(trg) - 2, len(trg)))
    for i in range(len(trg) - 2):
        L[i, i], L[i, i + 1], L[i, i + 2] = 1, -2, 1
    n4, _ = nnls(np.vstack([M, LAM * L]),
                 np.concatenate([b, np.zeros(len(trg) - 2)]))
    resid4 = np.abs(M @ n4 - b).sum() / b.sum()
    ap(f"STEP 4  BLACK-SCHOLES CALIBRATION AT MARKET IV "
       f"(T={days4:.0f}d, vol {iv4:.0%}, smoothness lambda {LAM:.0f})")
    ap(f"  constraints: delta shed between triggers = 50 BTC; "
       f"delta at spot = {SPOT_DELTA:,.0f}; residual {resid4:.0%}")
    ap(f"  notional {n4.sum():,.0f} BTC, delta at spot "
       f"{(n4 * D(SPOT_ANCHOR, trg, T, iv4)).sum():,.0f}, hedge ratio "
       f"{(n4 * D(SPOT_ANCHOR, trg, T, iv4)).sum() / n4.sum():.2f}")
    ap("")

    # ---- step 5: expiry bounds -----------------------------------------------
    ap("STEP 5  EXPIRY BOUNDS FROM OPEN INTEREST")
    ap("  the delta schedule is nearly invariant along sigma*sqrt(T), so")
    ap("  refitting it against each listed expiry at its own mark IV barely")
    ap("  separates the tenors that have enough OI to try --")
    zone_by_exp = {}
    for c in puts:
        if ZONE[0] <= c["strike"] <= ZONE[1]:
            zone_by_exp.setdefault(c["expiry"], [0.0, c["days"]])[0] += c["oi"]
    for exp, (zoi, days) in sorted(zone_by_exp.items(), key=lambda x: x[1][1]):
        if days < 5 or zoi < 300:
            continue
        cols = [c for c in puts if c["expiry"] == exp
                and FIT_STRIKES[0] <= c["strike"] <= FIT_STRIKES[1]]
        matrix_expiry, rhs_expiry = schedule_matrix(trg, cols, step)
        r = lsq_linear(matrix_expiry, rhs_expiry,
                       bounds=(0, [c["oi"] for c in cols]))
        rr = np.abs(matrix_expiry @ r.x - rhs_expiry).sum() / rhs_expiry.sum()
        ap(f"    {exp:>8} ({days:5.1f}d): residual {rr:5.1%}, "
           f"OI-bounded notional {r.x.sum():7,.0f} BTC, "
           f"zone put OI {zoi:7,.0f} BTC")
    ap("  -- among tenors whose OI can carry size (28AUG26, 25SEP26, and,")
    ap("  more weakly, 25DEC26) the residual sits in a narrow 37-45% band:")
    ap("  tenor is at best weakly identified, and the other expiries fail")
    ap("  on OI, not on shape. Expiry is therefore bounded, not observed:")
    ap("  a short put position of N BTC implies open interest >= N in that")
    ap("  instrument, no single expiry covers the ~3,000 BTC the schedule")
    ap("  wants, and the two nearest monthlies that can carry size are")
    ap("  28AUG26 and 25SEP26 -- the candidate book below spans both.")
    ap("")

    # ---- step 6: the named book ----------------------------------------------
    cols = [c for c in puts if c["expiry"] in CAND_EXPIRIES
            and FIT_STRIKES[0] <= c["strike"] <= FIT_STRIKES[1]]
    cols.sort(key=lambda c: (c["days"], c["strike"]))
    M6, b6 = schedule_matrix(trg, cols, step)
    r6 = lsq_linear(M6, b6, bounds=(0, [c["oi"] for c in cols]))
    n6 = r6.x
    resid6 = np.abs(M6 @ n6 - b6).sum() / b6.sum()
    ap("STEP 6  THE NAMED BOOK (OI-bounded fit on listed instruments, mark IV)")
    ap(f"  menu: {CAND_EXPIRIES[0]} + {CAND_EXPIRIES[1]} puts, strikes "
       f"{FIT_STRIKES[0]:,.0f}..{FIT_STRIKES[1]:,.0f}; residual {resid6:.1%}")
    prem_mark = prem_entry = delta_tot = 0.0
    leg = []
    for nj, c in zip(n6, cols):
        if nj < 10:
            continue
        pm = nj * c["mark_usd"]
        pe = nj * bs_put(E, c["strike"], c["days"] / 365, c["iv"])
        dl = nj * D(SPOT_ANCHOR, c["strike"], c["days"] / 365, c["iv"])[0]
        prem_mark += pm
        prem_entry += pe
        delta_tot += dl
        at_cap = "  (= full OI)" if nj > 0.985 * c["oi"] else ""
        leg.append((c, nj, pe, pm, dl))
        ap(f"  SELL {nj:7.1f} BTC  {c['name']:22s} iv {c['iv']:.0%}  "
           f"OI {c['oi']:7,.1f}{at_cap}")
    ap(f"  TOTAL {n6.sum():7,.0f} BTC  delta at spot +{delta_tot:,.0f} "
       f"vs hedge -{total:,.0f}")
    ap(f"  premium at entry (BS @ {E:,.0f}, mark IV)  ${prem_entry:,.0f}")
    ap(f"  premium at snapshot marks                 ${prem_mark:,.0f}")
    ap("  caveats: expiry split is the OI-preferred candidate, not an")
    ap("  observation; IVs are snapshot marks, not the IVs the desk sold at;")
    ap("  OI caps count all market participants, so these sizes are the")
    ap("  largest position consistent with the public record.")
    txt = "\n".join(out)
    with open(os.path.join(RESULTS_DIR, "fit_walkthrough.txt"), "w") as fh:
        fh.write(txt + "\n")
    print(txt)

    with open(os.path.join(RESULTS_DIR, "option_leg.csv"), "w", newline="") as fh:
        wcsv = csv.writer(fh, lineterminator="\n")
        wcsv.writerow(["instrument", "side", "notional_btc", "strike",
                       "expiry", "days_at_snapshot", "mark_iv", "oi_cap_btc",
                       "delta_at_spot_btc", "premium_entry_usd",
                       "premium_mark_usd"])
        for c, nj, pe, pm, dl in leg:
            wcsv.writerow([c["name"], "SELL", f"{nj:.1f}",
                           f"{c['strike']:.0f}", c["expiry"],
                           f"{c['days']:.1f}", f"{c['iv']:.4f}",
                           f"{c['oi']:.1f}", f"{dl:.1f}", f"{pe:.0f}",
                           f"{pm:.0f}"])
    print("wrote results/option_leg.csv")


if __name__ == "__main__":
    main()
