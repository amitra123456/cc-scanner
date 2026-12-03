# Covered Calls Advisor rebuild: backtest rules, fixed before running (2026-12-03)

## Setup

- **Data:**
  - Real end-of-day call quotes: DoltHub, 2019-02-08 to 2026-12-01. Chain days are weekly in 2019, Mon/Wed/Fri in 2020–24, and near-daily from 2025.
  - Prices, dividends, splits and earnings dates: Yahoo.
  - The rebuilt Overall Market Meter (`METER_RULES.md`).
- **Universe:** stocks in the S&P 500 on each date (fja05680/sp500 membership history), with quotes that day and Yahoo prices. Former members missing from Yahoo are counted and reported.
- **Capital:** $1,000,000. No margin. Idle cash earns the 13-week T-bill rate. No taxes (IRA).
- **Timing:** signals use the previous close, and trades fill at the day's close and closing quotes. Trades happen only on chain days.
- **Fills:**
  - Stock at the close + 2 bp.
  - Calls at the bid + 25% of the spread, plus $0.65 per contract.
- **Positions:** at most 10. Each new position targets equity ÷ 10. Contracts = floor(target ÷ (100 × price)); skip if that is zero.

## Base strategy (the blog as described)

**Entry.** A stock not already held qualifies when all of these hold:
1. **Oversold** (edge #6, the author's wording): RSI(14) < 30 or RSI(2) < 30.
2. **Volatility:** at-the-money implied vol of the nearest listed expiry above the previous day's VIX (options checklist, edge #6).
3. **No earnings** after today and on or before expiry (edge #13, checklist).
4. **Liquidity:** the chosen call has bid > 0 and spread ≤ 10% of mid. This stands in for his 150-contract open-interest rule; DoltHub has no open interest.

Qualifying stocks are ranked by at-the-money IV ÷ VIX (higher first) and fill the free slots.

**Option.**
- **Expiry** (edge #7): the nearest listed expiry 10–35 days out. In practice this is the ~2-week expiry, because the data's nearest expiry is always 10–18 days out.
- **Strike:** set by the meter band at the latest third-Friday update. Target strike = price × (1 + m), then the listed strike nearest the target; on a tie, the lower strike (edge #9).

| Meter band | m |
|---|---:|
| Very Bearish | −9% |
| Bearish | −5.5% |
| Slightly Bearish | −3.5% |
| Neutral | −0.5% |
| Slightly Bullish | +2% |
| Bullish | +4% |
| Very Bullish | +6% |

The middle bands use the midpoint of his published ranges; the three outer bands are extrapolated.

**Holding.**
- **Dividends:** credited on the ex-date.
- **Early assignment:** on the trading day before an ex-date, an in-the-money call is assigned early (at its strike, with no dividend) when its time value is below the dividend. Time value is estimated by Black-Scholes at the entry IV.

**Expiry** (settled at the close on the last trading day on or before expiration):
- **Price above the strike:** the shares are called away and cash is returned.
- **Otherwise:** on the next chain day, sell a new call by the same strike rule, unless one of these holds, in which case sell the shares at the close:
  - earnings fall before the new expiry;
  - the stock has left the S&P 500;
  - there is no valid quote.

Oversold and IV checks are not required to re-sell.

**Missing price data while held** (for example after an acquisition): the position is closed at the last available price.

## Variants

Each is run once, on the same data.

| | Change from base |
|---|---|
| V2 | Fixed neutral strike (−0.5%) at all times (meter off) |
| V3 | Strike from the meter's price-trend factor alone (its 0–6 score taken as the band) |
| V4 | Strike from the author's published meter readings (Slightly Bearish Jan 2019–May 2022, Bearish Jun–Dec 2022, Slightly Bearish Jan–Oct 2023, Neutral from Nov 2023) |
| V5 | Oversold = RSI(14) < 30 only |
| V6 | No oversold filter: any member passing the IV, earnings and liquidity checks |
| V7 | Enter only after a sharp drop: 5-day return ≤ −5% and close within 2% of the 20-day low. This was the best filter in the earlier CSP study. |
| V8 | About 1-month calls: the listed expiry nearest 28 days, within 21–35 |

## Benchmarks and placebos

**Benchmarks:**
- SPY total return.
- SPY + T-bills at the strategy's beta.
- CBOE BXM (buy-write) and PUT (put-write), where the data covers the period.

**Placebo:**
- **What it is:** the base rules, but stocks are picked at random from the members that pass the earnings and liquidity checks, with no oversold or IV filter. Run 20 times with different random seeds.
- **What it tests:** whether picking oversold, high-volatility stocks adds anything.

## What is reported

- CAGR, max drawdown, Sharpe ratio, beta, and alpha against SPY with its t-statistic.
- Worst month and worst year.
- Trades, assignment rate and average return per position.
- Sub-periods: 2019–2021, 2022 and 2023–2026.
- Results at 2× option costs (fill at the bid).

**Pass mark:** the base strategy beats SPY total return over the full period, and has alpha t > 2 against SPY.

---

## Round 2: improvements (written 2026-12-03, before running)

**Caveat.** These ideas came from looking at the round-1 results over the same Feb 2019 – Dec 2026 period. Their results will therefore be optimistic, and no untouched multi-stock option history exists. The only truly clean test is paper trading forward.

**Unchanged from base:** everything not listed below.

**Capital** = $100,000 × the number of positions, so each position stays about $100k and contract rounding matches the base run.

| Run | Change from base | Reason |
|---|---|---|
| I1 | 20 positions | Spread the crash risk |
| I2 | 30 positions | Spread the crash risk further |
| I3 | No oversold filter (= round-1 V6) | Buying dips hurt in round 1 |
| I4 | ~1-month calls: listed expiry nearest 28 days, within 21–35 (= round-1 V8) | Beat 2-week calls in round 1 |
| I5 | Only stocks whose at-the-money IV is in the top quarter of that day's S&P 500 members with quotes; still ranked by IV ÷ VIX | Highest-IV positions did best in round 1 |
| I6 | No new positions while the S&P 500's previous close is below its 200-day average. Existing positions keep selling calls. | Avoid buying into crashes |
| **C1** | **I1 + I3 + I4 + I5 + I6** (20 positions) | All of the above |
| C2 | I2 + I3 + I4 + I5 + I6 (30 positions) | All of the above, more spread |
| Placebo for C1 | C1's rules (20 positions, 1-month calls, the I6 market filter), but stocks picked at random from members passing the earnings and liquidity checks. 10 random seeds. | Tests whether the high-IV selection adds value |

**Pass mark for adopting C1 or C2:** all three must hold.
1. CAGR above **both** SPY and the same-beta SPY + T-bill mix over the full period.
2. Alpha t > 2 against SPY.
3. Ahead of the same-beta mix in both halves: Feb 2019–Dec 2022 and Jan 2023–Dec 2026.

Otherwise the improvements are reported as not good enough.
