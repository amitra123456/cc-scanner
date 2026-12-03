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

---

# Round 2: the five improvements (2026-12-03)

The rules were written down before running (`BACKTEST_RULES.md`, round 2).
- **Code:** `scripts/09_run_round2.py`, `10_analyze_round2.py`.
- **Results:** `results/bt_round2.csv`.
- **Capital:** $100k per position, so 10 positions = $1M and 20 = $2M.

## Verdict

**None of the improvements works, alone or combined. Every version trails both SPY and the same-exposure SPY + T-bill mix.**
- **The combined versions did worst.** C1 (20 positions, all five changes) returned **3.1% a year**, and C2 (30 positions) **5.3%**, against 7.2% for the base, 15.4% for SPY and 8.8–9.7% for their same-exposure mixes. Both fail the pass mark.
- **Stock selection didn't help.** C1 beat only 2 of 10 runs that picked stocks at random under the same rules (median 4.1%).

These ideas were chosen after seeing round-1 results on the same years, so these numbers lean optimistic. They still failed.

## Results, Feb 2019 – Dec 2026

| Run | CAGR | Max DD | Beta | Alpha t | Same-beta mix | vs mix | vs mix 2019–22 | vs mix 2023–26 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Base (10 positions, blog rules) | 7.2% | −46.7% | 0.67 | −0.65 | 11.6% | −4.3 | −3.5 | −4.6 |
| I1: 20 positions | 5.5% | −40.4% | 0.60 | −1.15 | 10.7% | −5.2 | −5.2 | −5.0 |
| I2: 30 positions | 5.3% | −35.2% | 0.54 | −1.27 | 9.9% | −4.6 | −4.0 | −5.1 |
| I3: no oversold filter | 9.1% | −44.4% | 0.75 | −0.42 | 12.5% | −3.4 | −3.1 | −4.0 |
| I4: ~1-month calls | 9.8% | −37.8% | 0.68 | −0.31 | 11.7% | −1.9 | −5.0 | **+1.3** |
| I5: top-quarter implied vol only | 6.8% | −36.7% | 0.64 | −0.83 | 11.1% | −4.3 | −0.8 | −8.3 |
| I6: no entries below the S&P 200-day average | 4.2% | −31.6% | 0.40 | −0.81 | 8.1% | −3.9 | −3.0 | −5.9 |
| **C1: I1+I3+I4+I5+I6 (20 positions)** | **3.1%** | −39.4% | 0.52 | −1.32 | 9.7% | **−6.6** | −9.4 | −4.7 |
| **C2: same with 30 positions** | **5.3%** | −29.4% | 0.45 | −0.90 | 8.8% | **−3.5** | −3.7 | −5.2 |
| C1 rules with random picks (median of 10) | 4.1% | −20.9% | 0.35 | −1.19 | 7.5% | −3.4 | −2.3 | −4.1 |
| SPY total return | 15.4% | −33.7% | 1.00 | | | | | |

"vs mix" columns are percentage points per year. The same-beta mix is SPY + T-bills at each run's own beta. Random-pick runs ranged from 2.6% to 5.8%.

**Pass mark:** beat SPY and the same-beta mix, alpha t > 2, ahead of the mix in both halves.

| | vs SPY | vs mix | Alpha t | Verdict |
|---|---:|---:|---:|---|
| C1 | −12.3 | −6.6 | −1.32 | FAIL |
| C2 | −10.1 | −3.5 | −0.90 | FAIL |

## What each change did

- **More positions (20, 30):** shallower drawdowns (−40% and −35%, against −47%) but lower returns. The extra slots go to lower-ranked, lower-volatility stocks whose premium doesn't cover what they give up.
- **No oversold filter:** +1.9 points over the base, but still 3.4 points behind its same-exposure mix.
- **1-month calls:** the best single change (9.8%). It was ahead of its mix in 2023–26 (+1.3) but 5.0 points behind in 2019–22, so it isn't consistent.
- **Top-quarter implied vol only:** worse than the base (6.8%). In round 1, the highest-volatility trades looked best when compared within the strategy's own picks, but restricting entries to them didn't help. The finding didn't hold up as a rule.
- **S&P 500 200-day entry stop:** cut the drawdown to −31.6%, mostly by holding fewer stocks (beta 0.40), and returns fell to 4.2%.
- **Combining them made things worse.** Each change cuts market exposure or premium in its own way, and together they left a strategy with little upside and still sizable drawdowns.

## Overall conclusion

Across 9 round-1 versions, 8 round-2 versions and 30 random-pick runs, all on real option quotes:
- **No version of this covered-call method beat the S&P 500 or a same-exposure SPY + T-bill mix.**
- **What the method reliably does** is give up upside in rising markets and help in bear years such as 2022.
- **What it does not do** is add return beyond holding less stock.

The CBOE buy-write and put-write indexes (7.8% and 9.3%) landed in the same range with less work.
