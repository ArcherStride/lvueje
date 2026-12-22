> 📈 **free trading signals — daily picks** — [subscribe here](https://194-242-56-10.sslip.io/m/gh)

# Delta-Hedged Short-Put Reconstruction on Hyperliquid

[![Strategy animation preview](animation/strategy-preview.gif)](animation/strategy.mp4)

[![Delta reload animation preview](animation/reload-preview.gif)](animation/reload.mp4)

Forensic reconstruction of a public BTC perpetual hedge and the option book that is consistent with its stop ladder. The snapshot covers activity through 2026-08-08 00:43 UTC.

## Summary

The address received $2.44M on Aug 4 and used taker flow to build a 1,600 BTC short perpetual position. A 28-rung, 50 BTC stop ladder was then placed above the market. During the Aug 7 rally, ten rungs executed, reducing the hedge to 900 BTC. A 19-rung replacement ladder was posted from 65,287 to 68,237 while the recorded position stood at -930 BTC.

The replacement ladder is consistent with a short-put book whose positive delta falls as BTC rises through the strike zone. An OI-bounded fit to listed options yields 2,873 BTC of puts across the 28AUG26 and 25SEP26 monthlies, with delta +1,498 BTC near the calibration spot. This is a candidate book, not an attribution.

The structure retains premium above the ladder but has substantial crash exposure. The named fit produces a terminal plateau of about +$8.3M above 68.3k and a modeled PnL of about -$9.3M at 56k. The hedge reduces downside relative to the naked put book, but the remaining -930 BTC hedge leaves a material delta gap below the strike region.

## Evidence

| Field | Value |
|---|---|
| Market | Hyperliquid BTC perpetual |
| Address | `0xFf84dd888De8ac2ed9A44860dC44e57025D68f1D` |
| Snapshot | 2026-08-08 00:43 UTC |
| Deposits | $2,441,524 |
| Position | -930 BTC at 64,212.5 average entry |
| Mark and liquidation | 64,844 and 65,306.5 |
| Order flow | 8,939 fills, 100% taker share |
| Active ladder | 19 reduce-only 50 BTC stop-market buys, 65,287 to 68,237 |
| Option data | Deribit instrument summary and public tape; Binance option tickers and tape |

The plain `openOrders` endpoint exposes only the post-trigger collar. The actual ladder is taken from `frontendOpenOrders.triggerPx`; every analysis and figure uses those trigger prices.

## Timeline

| Time (UTC) | Event |
|---|---|
| Aug 4 23:21:19 | deposit of $1,858,423 |
| Aug 4 23:21:35 | initial build fill |
| Aug 4 23:25:54 | deposit of $583,100 |
| Aug 5 00:02:15 | peak short position of -1,600 BTC |
| Aug 5 19:05:05 | reduction phase begins |
| Aug 7 12:55:06 | position reaches -930 BTC |
| Aug 7 13:26:15 to 17:39:00 | 19-rung replacement ladder posted |

![Position build](figures/fig1_timeline.png)

![Price path and active ladder](figures/fig2_ladder.png)

## Ladder interpretation

Each stop covers 50 BTC when its trigger is crossed. For the active ladder, the sampled hedge schedule is

$$
\Delta(T_j) = 950 - 50\left(j - \frac{1}{2}\right)\ \mathrm{BTC},
\qquad j = 1, \ldots, 19.
$$

The schedule declines from 925 BTC at 65,287 to 25 BTC at 68,237. A non-negative step-basis fit reproduces the samples exactly and puts the gamma mass between 65.3k and 68.25k, with a mean strike near 66,047. The widening gaps from 49 to 852 points match a convex delta profile.

A Black-Scholes calibration using current market IVs gives roughly 2,330 BTC of smooth trigger-strike notional for the replacement ladder. The named instrument fit is larger because it also matches the original book delta near spot. The difference is the re-hedging gap left after the first ten stops executed.
![Delta inversion](figures/fig3_delta_inversion.png)

## Candidate option book

Hyperliquid has no listed options. Binance prints in the 64-68k put zone are
only a few BTC, while Deribit has 10,002 BTC of put open interest in that
zone. The public Deribit tape does not retain the Aug 4 initiation window,
and account ownership is private.

Open interest bounds the candidate set: a short position of size $N$ requires
at least $N$ of open interest in the same instrument. The 28AUG26 and
25SEP26 monthlies are the nearest expiries with sufficient 64-68k put OI.
An OI-bounded least-squares fit gives:

| Instrument | Short notional | Mark IV | Status |
|---|---:|---:|---|
| BTC-28AUG26-64000-P | 809 BTC | 30% | at OI cap |
| BTC-28AUG26-65000-P | 202 BTC | 30% | below OI cap |
| BTC-25SEP26-64000-P | 634 BTC | 34% | at OI cap |
| BTC-25SEP26-65000-P | 659 BTC | 34% | at OI cap |
| BTC-25SEP26-70000-P | 569 BTC | 33% | below OI cap |
| Total | 2,873 BTC | - | delta +1,498 BTC |

The fit residual is 25.6%. It describes one option book compatible with the
perpetual-side geometry and available open interest; it does not identify the
counterparty or prove that the instruments belong to this address.

![Put open interest by strike and expiry](figures/fig6_put_oi_context.png)

## Terminal PnL

The named book is priced at its listed mark IVs and evaluated at a common
terminal price. That common-expiry treatment is a scenario approximation.

| Measure | Named fit |
|---|---:|
| Premium at entry | $10.1M |
| Hedge unwind cost above the band | $1.8M |
| Terminal plateau above 68.3k | +$8.3M |
| PnL at 56k | -$9.3M |
| Naked-book PnL at 56k | -$17.1M |
| Downside slope below the band | -1,923 BTC per $1 |

![Terminal PnL scenarios](figures/fig4_pnl_scenarios.png)

![Naked and hedged comparison](figures/fig7_naked_vs_hedged.png)

At the snapshot, the account had $1.19M of equity against $2.44M deposited,
with -$624k realized PnL, -$587k unrealized PnL, and $59.8k in fees. The
first active stop sits $20 below the estimated liquidation price, preserving
the original liquidation-management role of the ladder.

![Equity and liquidation boundary](figures/fig5_equity_and_liq.png)

## Reproducibility

```sh
make fetch     # download public perpetual and option data
make report    # regenerate tables and figures
make anim      # render the strategy animation; requires manim
make reload    # render the delta reload animation; requires manim
```

The report scripts are deliberately separated by output:

- `scripts/reconstruct.py`: timeline, position path, and ladder figures.
- `scripts/delta_inversion.py`: step-basis and Black-Scholes ladder fit.
- `scripts/fit_book.py`: open-interest-bounded instrument fit.
- `scripts/pnl_sim.py`: terminal PnL and account-equity figures.
- `scripts/venue_scan.py`: option-market context.

The data supports a geometric inference from the public hedge leg. It does
not establish ownership of an options account or identify the entity behind
the address.


---

**📡 free trading signals — daily picks** → https://194-242-56-10.sslip.io/m/gh
