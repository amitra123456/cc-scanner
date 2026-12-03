# Covered Calls Advisor rebuild: backtest on real option quotes (2026-12-03)

The rules were fixed before running (`BACKTEST_RULES.md`), and each version was run once.
- **Code:** `scripts/04_extract_chains.py`–`08_chart.py`, and `cc_engine.py`.
- **Results:** `results/bt_*`.

## Verdict

**The strategy as described on the blog did not beat the S&P 500, and it trailed a simple mix holding the same share of the market in stocks and the rest in T-bills.**
- **Base result:** Feb 2019 to Dec 2026, $1M became $1.72M, or **7.2% a year**.
- **Max drawdown:** −46.7%, deeper than the S&P 500's.
- **Same-exposure SPY + T-bill mix** (67% SPY, matching the strategy's beta of 0.67): 11.6% a year, max drawdown −23.6%.
- **Alpha against SPY:** −3.2% a year (t = −0.65).
- **Pass mark:** the bar set beforehand was beating SPY with alpha t > 2. It failed.

**Its biggest weakness is concentration in a crash.** The strategy holds 10 oversold, high-volatility stocks with only a few percent of call premium as cushion. In Feb–Mar 2020 it bought into the falling market and lost 32% in one month (NCLH −69%, DXC −57%, TXT −52%).

**Its strength was the 2022 bear market:** +7.0% against −18.8% for SPY (alpha t 1.7).

**No variant beat SPY or the same-exposure mix.** The best were 1-month calls (9.8%) and strikes from the author's own published meter readings (9.6%). Picking stocks at random from the same index, with the same option rules, gave a median of 6.5% (range 4.2–10.1%). The base strategy ranked 8th of 21 against those random picks, so its stock selection added little or nothing.

![growth](results/bt_growth.png)

## Results, Feb 2019 – Dec 2026 ($1M, 10 positions, real end-of-day quotes)

| Version | CAGR | Max DD | Sharpe | Beta | Alpha/yr | Alpha t | Worst month | Worst year |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Base: blog rules + rebuilt meter** | **7.2%** | **−46.7%** | 0.33 | 0.67 | −3.2% | −0.65 | −32.4% | −15.6% |
| V2: fixed near-the-money strike (no meter) | 8.5% | −47.0% | 0.37 | 0.78 | −3.1% | −0.65 | −32.5% | −15.7% |
| V3: strike from the price-trend factor only | 8.5% | −41.4% | 0.39 | 0.70 | −2.2% | −0.48 | −29.2% | −1.7% |
| V4: strike from the author's published readings | 9.6% | −36.7% | 0.47 | 0.63 | −0.7% | −0.16 | −25.7% | −1.2% |
| V5: oversold = RSI(14) < 30 only | −1.0% | −43.0% | −0.21 | 0.47 | −9.1% | −2.00 | −29.2% | −31.2% |
| V6: no oversold filter | 9.1% | −44.4% | 0.40 | 0.75 | −2.2% | −0.42 | −26.9% | −11.1% |
| V7: enter only after a sharp 5-day drop | 3.3% | −44.7% | 0.11 | 0.55 | −5.8% | −1.38 | −29.3% | −23.3% |
| V8: ~1-month calls instead of ~2-week | 9.8% | −37.8% | 0.48 | 0.68 | −1.2% | −0.31 | −21.8% | −11.8% |
| Base, filled at the bid (2× option costs) | 5.4% | −46.7% | 0.23 | 0.67 | −4.9% | −1.00 | −32.6% | −17.5% |
| Random-pick placebo, median of 20 | 6.5% | −30.7% | 0.36 | 0.47 | −2.2% | −0.73 | −15.2% | −5.5% |
| **SPY total return** | **15.4%** | −33.7% | 0.70 | 1.00 | | | −12.5% | −18.2% |
| SPY 67% + T-bills (same beta as base) | 11.6% | −23.6% | 0.70 | 0.67 | | | −7.9% | −11.5% |
| CBOE BXM (S&P 500 buy-write) | 7.8% | −30.3% | 0.41 | 0.65 | | | −14.9% | −11.4% |
| CBOE PUT (S&P 500 put-write) | 9.3% | −28.9% | 0.52 | 0.63 | | | −13.4% | −7.7% |

Sharpe is measured over T-bills. Placebo CAGRs ranged from 4.2% to 10.1%.

### Sub-periods

| Period | Base | V4 (author readings) | V8 (1-month) | Placebo median | SPY | SPY 67% + T-bills |
|---|---:|---:|---:|---:|---:|---:|
| Feb 2019–2021 | 4.3% | 10.1% | 6.0% | 5.8% | 23.6% | 16.2% |
| 2022 | **+7.0%** | +5.8% | −5.7% | −0.2% | −18.8% | −11.9% |
| 2023–Dec 2026 | 9.5% | 10.2% | 17.1% | 8.5% | 19.9% | 14.9% |

**Base by calendar year, against SPY:**

| Year | Base | SPY |
|---|---:|---:|
| 2019 | 14.6% | 21.3% |
| 2020 | −15.6% | 18.3% |
| 2021 | 16.6% | 28.7% |
| 2022 | 7.8% | −18.2% |
| 2023 | 11.3% | 26.2% |
| 2024 | −1.4% | 24.9% |
| 2025 | 18.9% | 17.7% |
| 2026 | 8.6% | 9.2% |

## Trades (base)

**Overall:**
- 1,752 calls sold: 1,426 with a new position and 326 re-sold.
- **Positions:** mean holding 20 days, win rate 76.9%, mean return +0.50%, median +1.86%.
- **Calls:** on average 2.5% in the money, with time value worth about 3.0% of the stock price per 2-week cycle. The highest-volatility stocks are chosen on purpose.

**How positions ended:**

| How | Count | Average return |
|---|---:|---:|
| Called away at expiry | 1,099 | +2.0% |
| Called early before an ex-dividend date | 46 | +1.2% |
| Sold after the stock fell below the strike | 281 | −5.6% (worst −69%) |

This is the usual covered-call shape: many small wins and a few large losses.

**By the meter band at entry** (mean return per position):

| Band | Positions | Mean return |
|---|---:|---:|
| Bearish | 174 | +1.25% |
| Slightly Bearish | 688 | +0.84% |
| Neutral | 525 | −0.30% |
| Slightly Bullish | 39 | +2.04% |

**By implied-vol quartile at entry**, found after the run: lowest IV −0.19%, then +0.14% and +0.36%, highest IV **+1.70%**. The same pattern holds in V6 and V8. This supports the blog's "sell high volatility" idea, but it was not tested in advance.

## What the variants say about each part of the blog's method

| Part of the method | Result | Evidence |
|---|---|---|
| **Buy oversold dips** (edge #6) | Hurt | Dropping the oversold filter improved results (9.1% against 7.2%). Requiring deeper oversold (RSI(14) < 30) was the worst version (−1.0%). Entering after sharp drops was also worse (3.3%). Buying falling stocks with only a 2–3% premium cushion lost most in 2020. |
| **Market Meter strikes** | Mixed | The rebuilt meter did worse than a fixed near-the-money strike (7.2% against 8.5%). The author's actual published readings did better (9.6%), mainly by being defensive in 2019–21. That is one path of readings, not a tested rule. |
| **Short durations** (edge #7) | Not supported | 1-month calls beat 2-week calls (9.8% against 7.2%) with a smaller drawdown. |
| **Sell high volatility** (edge #6) | Supported within the strategy | Positions in the highest-IV quartile did best (see above). |
| **Avoid earnings** (edge #13) | Always on | Not tested separately here. |

## Checks

| Check | Result |
|---|---|
| Real option prices | Real DoltHub bid/ask for every call; fill at the bid + 25% of the spread, plus $0.65 per contract. At the bid: 5.4%. |
| Point-in-time universe | S&P 500 members on each date, including later-removed names. **Gap:** Yahoo has no prices for 106 former members (acquired or delisted, e.g. HES, JNPR, WBA, K, ANSS, SIVB, FRC), so the universe covers 93% of member-days (86% in 2019, 98.5% in 2026). |
| Timing | Signals use the previous close; trades fill at the day's close and closing quotes. |
| Meter | Uses only data public at each date (`METER_RULES.md`). |
| Placebo | 20 random-pick runs: median 6.5%. The base ranks 8th of 21, so stock selection added little. |
| Trial count | Base + 7 variants + a cost run + 20 placebos, all fixed in advance. The implied-vol quartile finding was found after the run. |
| Benchmarks | SPY total return, a same-beta SPY + T-bill mix, CBOE BXM and PUT. |

**Not modelled:**
- **Taxes:** none (IRA).
- **Open interest:** not available in DoltHub; replaced by a spread limit.
- **Stock selection:** the blog's quality and management checks have no free point-in-time data, so S&P 500 membership stands in for "quality".
- **Early assignment:** modelled only around ex-dividend dates.

## Improvements worth testing next

Each must be written down before it is run.
- **Diversify more:** 20–30 positions instead of 10, to cut the crash drawdown.
- **Drop the oversold filter**, or replace it with a trend-up filter.
- **Use 1-month calls.**
- **Concentrate in the highest implied-vol quartile.** This was suggested by the results, so it needs a fresh test.
- **Stop new entries** when the S&P 500 is below its 200-day average.

To be worth adopting, a version has to beat the same-exposure SPY + T-bill mix, not just the base strategy.
