# AMZN-only test plan, written before any of these rules were run (2026-12-03)

## The problem with testing on AMZN alone

AMZN from Dec 2016 to Dec 2026 has already been used to explore about 600 rule variants, so any new rule that "wins" there may just fit that one price path. Two kinds of AMZN data are still untouched:

1. **AMZN from Oct 2011 to Nov 2016.** None of my runs have used it. No real option quotes exist for these years, so options are priced from Cboe's VXAZN index (AMZN's real 30-day implied volatility, available from Jan 2011), using the same calibration as the 2016–19 runs. The spreads assumed are the 2019–21 medians, which may be tighter than they really were in 2011–16.
2. **AMZN from Dec 2026 on,** by paper trading.

## Rules fixed now (no tuning)

**Shared by all three:**
- 2-week calls, sized at floor(shares/100) contracts.
- 100% of premium into shares the same day.
- Decisions on the previous close.
- Fill at the bid plus 25% of the spread.
- **Cash phase after a call-away** (the user's version): sell 1-week at-the-money puts until assigned, with every spare dollar in shares.
- No R1 pause and no 14-day blackout, unless a rule says otherwise.

| Rule | When a call is sold | Call delta | Reason |
|---|---|---|---|
| **A. Sell only when options are expensive** | VXAZN at the previous close ≥ 1.2 × AMZN's realized volatility over the previous 21 trading days | 0.20 | Premium is only worth selling when it is well above recent moves. |
| **B. Sell only into earnings** | An earnings report falls before the call's expiry | 0.20 | Earnings weeks carried the most premium (implied ÷ realized variance 1.06 on AMZN, 2019–26). |
| **C. Thin overlay** | Always | 0.10 | Sells as little upside as possible. This was the region closest to buy-and-hold in earlier tests, so it was chosen after seeing results, and the untouched years are its first fair test. |

**References:**
- Buy-and-hold.
- An AMZN + T-bills mix with the same beta.
- The spec as written.
- The spec with the user's cash phase.

## Pass mark

A rule passes only if it beats buy-and-hold CAGR in **both** of these periods:
- the untouched period, 2011-10-03 to 2016-12-01;
- the seen period, 2016-12-02 to 2026-12-01.

**Settings varied only after the single run, as robustness checks:**
- **Rules A and B:** delta 0.15 and 0.25.
- **Rule A:** a threshold of 1.1 or 1.3.

These can't change the pass/fail verdict.

---

## Addendum, 2026-12-03 (written before running): regime versions of rule C

The user asked whether the spec's regimes help. Two regime versions of rule C are fixed below. Everything else is as in rule C: 2-week calls, no blackout, the at-the-money put loop after a call-away, and all spare cash in shares. As in the spec, regimes are read from the previous close.

| Rule | Call delta by regime |
|---|---|
| **C-R1. Rule C with the spec's R1 pause** | No call when the previous close is in R1 (price > EMA10 > EMA50); re-check daily. Otherwise 0.10. |
| **C-T. Rule C with the spec's table scaled down** | The spec's regime deltas divided by 3, so the table keeps its shape at about rule C's level: R1 none, R2 0.10, R3 0.083, R4A 0.06 (0.05 if VIX ≥ 22), deep capitulation 0.067, confirmed bear 0.167. Days matching no regime use 0.167, the bear row, as in the headline runs. |

**Pass marks**, each required in **both** 2011-10-03..2016-12-01 and 2016-12-02..2026-12-01:
1. Beat buy-and-hold.
2. Beat rule C itself. This is the test of whether the regimes add anything.

This is the second use of the 2011–16 period. It is no longer completely untouched.

---

## Addendum, 2026-12-03 (written before running): Gemini's Combo A and Combo B

These are the rules as Gemini wrote them, with the user's answers to two gaps.

**Regime order and calls**, top to bottom as in the original spec. All calls are 14 DTE and held to expiry.

| Regime | Combo A | Combo B |
|---|---|---|
| R1 (price > EMA10 > EMA50) | no call | no call |
| R2 | 30Δ | 30Δ |
| R3 | 25Δ | 25Δ |
| R4A | no call | no call |
| R4B deep (price ≤ 0.9 × SMA200) | 20Δ | no call |
| R4B bear | 50Δ if SMA50 < SMA200, else 25Δ | 25Δ |
| Days matching no regime (user: 30Δ; 20Δ as a sensitivity check) | 30Δ | 30Δ |

**Shared rules:**
- **Earnings:** the 14-day blackout before earnings, then wait 5 trading days.
- **Calls and premium:** N = floor(shares/100) calls, and 100% of every premium into shares the same day.
- **Cash phase** (Gemini): a 1-week 70Δ put with the Rocket Guard, cash collateral earning the actual daily 13-week T-bill rate.

**Cash-phase versions** (user):
- Combo A as written.
- Combo A with a spare sweep: all cash not needed as collateral, and any leftover after the put settles, goes into shares.
- Combo A with the at-the-money 1-week put loop and the spare sweep.
- Combo B as written.

**Evaluation:**
- **Gemini's pricing model** (Black-Scholes, IV = max(20%, 1.1 × RV21), same-close), to check the claimed numbers:
  - Combo A: 22.28% median CAGR, −39.0% max DD, Sharpe 0.90.
  - Combo B: 25.73% base / 22.12% median, −50.1%, 0.86.
- **Real option data, 2016-12-02..2026-12-01:** the first start day, plus the median over 10 start days.
- **Real option data, 2011-10-03..2016-12-01:** Gemini did not use these years.

**Comparison:** buy-and-hold, and an AMZN + T-bills mix with the same beta.
