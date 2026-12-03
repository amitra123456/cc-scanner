# AMZN regime-adaptive wheel (AMZN-WHEEL-CLEAN-BASE-V1): backtest on real option data

Audit dates: 2026-12-02 and 2026-12-03. Everything below comes from code in `scripts/` run on data in `data/`. The author's `ablation_amzn_10y_alpha_upgrades.py` was not available, so the strategy was rebuilt from the spec text and flowchart.
- **Part 1:** the strategy as specified.
- **Part 2:** optimizing call tenor (2–7 weeks) and delta.
- **Part 3:** your cash phase, selling at-the-money puts until assigned and putting every dollar into shares.

**Corrections made on 2026-12-03 (all tables below are the corrected numbers):**
1. **The 1-week put prices.** The first check against real trades (13 puts) led me to raise the modelled put time value by 30%. That was wrong. It compared my fill, after the spread cost, with the real average trade price, which sits near the mid. Two of the 13 puts also spanned earnings.
   - A wider check of 248 real contracts shows the model is about right in normal weeks (real time value 0.92–0.94 of the model's). It is too low only in weeks that span earnings (1.29 at-the-money, 1.57 at 70 delta). Puts are now corrected that way (`scripts/16`).
   - The spec's headline moved from 19.4% to **18.2%** a year.
2. **A bug in the "no Rocket Guard" variant.** After an unassigned put, the engine went back to selling calls whenever the premium-bought shares reached 100, instead of selling another put. Fixed in `engine.py`; that row changed from 18.1% to 18.9%.

## 1. Verdict

**On real option prices, the strategy as specified did not beat buy-and-hold AMZN, and it earned nothing beyond simply holding less AMZN.** From 2 Dec 2016 to 1 Dec 2026 it turned $37,017 into **$197,522 (18.2% a year)**. Buy-and-hold made **$262,480 (21.6%)**, and the spec claims **$326,519 (24.3%)**.
- The strategy averaged 80% of AMZN's market exposure. A plain 80% AMZN / 20% T-bills mix returned 18.6% with a −47.1% max drawdown, against the strategy's −49.1%.
- Alpha against AMZN was **−0.1% a year, t = −0.03**.

The main weakness is the option pricing in the published backtest. It prices every option with Black-Scholes at an implied volatility of max(20%, 1.1 × the last 21 days' realized volatility). Real AMZN options were cheaper than that, by a median of 10–23% depending on the year. The gap was largest in 2022, when the model's volatility tracked recent price swings that the options market did not price in.
- In early March 2022 the model priced a 2-week call at 68% volatility. The real quote for the same option was 34%.
- Over 2019–26 the model credited about 25% more call premium than the market actually paid.
- It also placed strikes further out of the money than the real deltas did: on average 5.2% above the price, against 3.9% with real quotes.

Run through the same engine with the same rules, the model's pricing alone adds about 7% a year, which accounts for the whole claimed edge.

The published −27.6% max drawdown could not be reproduced even with the spec's own pricing model. Across 10 start days, my engine gets −36% to −39% under that model. The spec's own footnote reports a median drawdown about 16% shallower than buy-and-hold's −56%, which fits those numbers rather than the headline.

![growth chart](results/growth_10y.png)

## 2. Data used

| Input | Source | Coverage | Check |
|---|---|---|---|
| AMZN daily prices (split-adjusted; AMZN pays no dividend) | Yahoo | 2014–2026-12-01 | Matches Nasdaq.com on all 2,513 shared days, max difference 0.05% |
| VIX, 13-week T-bill rate | Yahoo `^VIX`, `^IRX` | 2014–2026 | |
| Earnings dates | Yahoo, cross-checked with EDGAR 8-K item 2.02 filings | 2015–2026 | All 48 dates agree |
| **Real option quotes** (end-of-day bid, ask, IV, delta; calls and puts) | DoltHub `post-no-preference/options`, local clone updated 2026-12-02 | 2019-02-08 to 2026-12-01; 1,333 chain days (weekly in 2019, Mon/Wed/Fri 2020–24, near-daily 2025+); listed expiries at about 2, 4 and 7–9 weeks | Strikes divided by 20 before the 2022-06-06 split; broken quotes (spread over 50% of mid) dropped |
| **Real AMZN implied vol** for the years before the quotes start | Cboe VXAZN (AMZN 30-day implied volatility index) | 2011–2026 | Used only for 2016-12 to 2019-02 |
| **Real 1-week put trades** (1-minute bars) | Alpaca option bars, with the user's keys | Feb 2024+ | 248 contracts, used to calibrate the modelled 1-week puts |

**No free full option chains for AMZN before 2019 were found.** Paid sources exist, for example [Cboe DataShop](https://datashop.cboe.com/option-quotes-end-of-day-with-calcs), [FirstRate Data](https://firstratedata.com/options-data), [iVolatility](https://www.ivolatility.com/data-download-intro/) and [ORATS](https://orats.com/blog/historical-options-quotes-and-greeks).

**How options were priced:**
- **2016-12 to 2019-02:** Black-Scholes using the real VXAZN level times a ratio calibrated on 2019–26 chains, by tenor, delta and whether the option spans earnings (`results/vx_tenor_table.csv`; for 2-week calls, 0.87). Spreads are the 2019–21 median real spreads.
  - Validation: run this way over 2019–2026, the spec strategy returns 14.3% a year. The real quotes return 14.4%.
- **2019-02 onward:** real bid/ask quotes.
  - **Calls:** the listed contract nearest the target delta, in the expiry nearest the target. The fill is the bid plus 25% of the spread.
  - **Calls at unlisted tenors** (3, 5 and most 6 weeks) are priced from the real implied volatility of the listed expiries on either side, with an earnings adjustment. Rebuilding the real 4-week option this way, from only the 2- and 7-week expiries, matched its real price within a median 1% (972 checks).
- **1-week puts:** the data has none.
  - **How they are modelled:** from the same strike's real implied volatility and real dollar spread in the nearest listed expiry.
  - **Correction:** time value scaled from 248 real Alpaca trades, Feb 2024 – Nov 2026 (`scripts/16_check_weekly_puts_wide.py`, `results/weekly_put_check_wide.csv`):

| Real ÷ modelled time value | At-the-money (−0.50 delta) | 70 delta |
|---|---:|---:|
| Weeks with no earnings report | 0.935 (118 contracts) | 0.915 (111 contracts) |
| Weeks spanning an earnings report | 1.29 (11 contracts) | 1.57 (8 contracts) |

## 3. Results: the strategy as specified

### 10 years, 2016-12-02 to 2026-12-01 ($37,017 start, as in the spec)

| Series | CAGR | Max DD | Sharpe (excess) | Beta | Alpha/yr | Alpha t | Worst month | Worst year | Longest underwater |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Strategy, real option data** | **18.2%** | **−49.1%** | 0.65 | 0.80 | −0.1% | −0.03 | −22.1% | −39.9% | 789 days |
| Strategy, spec's model prices (my rebuild) | 25.1% | −38.0% | 0.87 | 0.78 | +5.9% | 2.49 | −19.9% | −26.7% | 334 days |
| *Spec's published claim* | *24.3%* | *−27.6%* | *1.08 (raw)* | | | | | | |
| Buy & hold AMZN | 21.6% | −56.1% | 0.68 | 1.00 | | | −23.8% | −49.6% | 693 days |
| 80% AMZN + 20% T-bills (same beta) | 18.6% | −47.1% | 0.68 | 0.80 | | | −19.3% | −41.0% | 664 days |
| Plain wheel: 30-delta call every 2 weeks, real data | 19.0% | −46.5% | 0.73 | 0.70 | +2.2% | 0.92 | −20.9% | −42.7% | 547 days |
| Trend rule: AMZN above its 200-day average, else T-bills | 9.9% | −47.6% | 0.40 | 0.57 | | | −23.5% | −24.3% | 1,402 days |
| CBOE BXM (S&P 500 buy-write) | 7.7% | −30.3% | 0.45 | 0.22 | | | | | |
| T-bills | 2.5% | 0% | | | | | | | |

These Sharpe ratios are measured over T-bills. Measured the spec's way, with no risk-free rate, they are 0.74 for the strategy on real data, 0.96 under the model, and 0.76 for buy-and-hold. The buy-and-hold figure matches the spec's 0.76.

Trade counts on real data: 159 calls, 53 called away, 53 puts. Of the puts, 36 were assigned and 17 expired, triggering the Rocket Guard rebuy.

### Sub-periods

| Period | Strategy (real) | Spec model | Buy & hold | 80% AMZN mix | Plain 30Δ wheel |
|---|---:|---:|---:|---:|---:|
| Dec 2016–Feb 2019 (VXAZN-priced) | 34.2% | 41.6% | 42.9% | 34.5% | 25.4% |
| Feb 2019–2021 (real quotes) | 18.3% | 20.3% | 29.2% | 23.9% | 24.2% |
| 2022 bear market (real quotes) | −41.5% | −28.4% | −51.1% | −42.4% | −44.2% |
| 2023–Dec 2026 (real quotes) | 30.7% | 37.4% | 33.1% | 28.0% | 35.0% |
| **Real-quote years only, Feb 2019–Dec 2026** | **14.7%** | 21.7% | 16.5% | 14.6% | |

**2022, the bear market the design is built for, shows the biggest gap between model and reality.** Under the model, call premiums brought in 30% of average equity that year, and the calls made +30% after what was paid out on them. On real quotes, premiums were 17% of equity, and the calls netted +12%.

**Calendar years, real data (%):** 2017 42.8 · 2018 22.7 · 2019 15.7 · 2020 61.0 · 2021 −8.3 · 2022 −39.9 · 2023 63.3 · 2024 44.5 · 2025 11.4 · 2026 YTD 10.5.

### What each part contributes (10 years, real data)

| Change | CAGR | Max DD | Sharpe | Alpha t |
|---|---:|---:|---:|---:|
| Strategy as specified | 18.2% | −49.1% | 0.65 | −0.03 |
| No R1 "super bull" pause (those days sell 30-delta) | 19.1% | −44.8% | 0.69 | 0.48 |
| No earnings blackout | 18.9% | −45.2% | 0.70 | 0.56 |
| Regime table replaced by a fixed 25-delta (pause and blackout kept) | 19.2% | −47.7% | 0.68 | 0.28 |
| Fixed 18-delta (pause and blackout kept) | 20.3% | −48.2% | 0.70 | 0.54 |
| Plain wheel: 30-delta every 2 weeks, no pause, no blackout | 19.0% | −46.5% | 0.73 | 0.92 |
| No Rocket Guard (keep selling 70-delta puts until assigned) | 18.9% | −48.2% | 0.68 | 0.36 |
| No puts: buy shares back at the call-away close | 16.8% | −52.4% | 0.59 | −0.78 |
| Gap days sell 30-delta instead of 50-delta | 18.4% | −48.5% | 0.66 | 0.04 |
| Leftover cash after puts put into shares | 18.8% | −50.9% | 0.65 | −0.06 |
| Decide and trade on the same close | 16.4% | −44.2% | 0.62 | −0.40 |

- **Removing the R1 pause or the earnings blackout improved results, the opposite of the spec's ablation table.** A fixed delta did better than the 6-regime table.
- **Placebo test.** I shifted the regime labels by a random one year or more, 20 times. The real regimes did no better than these placebos: placebo median 19.0% a year (range 16.0–23.2%), and 13 of the 20 earned more than the real signal.

### Checks

| Check | Result |
|---|---|
| Real option pricing | **Failed in the published backtest.** Real IV for these calls was a median 0.77–1.00 × the model value by year. Replaced here with real quotes (2019+), real VXAZN (2016–19) and real put trades (calibration). |
| Reproduce the published numbers | **Partly.** Under their model my engine gets 24.7–26.2% a year across 10 start days (published: 24.3%) and similar trade counts: 163 calls, 50 puts, 50 call-aways (published: 160, 50, 56). **Max drawdown does not reproduce:** −36% to −39% here, against the published −27.6%. |
| Start-day sensitivity | Real data: 17.4–18.5% a year, drawdown −49.0% to −49.7%, alpha t −0.15 to +0.23 across 10 start days. |
| Next-day execution | Headline decides on the previous close and trades at today's closing quotes. Same-close trading was worse (16.4%). |
| Costs | Fill at mid 18.1%; base 18.2%; at the bid 17.1%; 25% of the spread below the bid 17.4%. Mid coming out below base is path noise from different contract counts. |
| Spec gaps | Rows R1–R4B leave some days unmatched: price above every average but EMA10 ≤ EMA50, 3.4% of days. The headline sends them to the last row (50-delta); 30-delta gives 18.4%. |
| Other stocks (real quotes 2019–26; dividends excluded) | AAPL 25.6% vs B&H 31.0%; MSFT 20.0 vs 21.2; GOOGL 13.5 vs 24.2; META 14.9 vs 18.9; NVDA 54.4 vs 61.5; AMZN 14.7 vs 16.5. Trails buy-and-hold on all six; alpha t from −1.88 to +0.91. |
| Concentration | The 10 best days produce 56% of total log growth. The worst day was −13.5%. |
| Implementability at $37k | **Failed before June 2022.** A real AMZN contract covered 100 as-traded shares, $74k–$350k of stock, so at $37k no covered call could be sold until the 20:1 split. The spec's "10 contracts" are lots of 100 split-adjusted shares. The percentage results apply only to accounts above about $750k before 2022. |
| Point-in-time inputs | Averages and VIX use past closes only. Earnings dates are the actual dates; AMZN usually announces them 2–3 weeks ahead. |

---

# Part 2: Optimizing call tenor (2–7 weeks) and strike delta to beat buy-and-hold

Scripts `08`–`14`, results in `results/grid_*.csv`, `results/plain_block_holdouts.csv` and `results/grid_is_vs_oos.png`.

## Verdict

**No tenor and delta setting reliably beat buy-and-hold.** In hindsight, 89 of 252 settings beat it over Feb 2019 – Dec 2026, and the best was 6-week calls at 0.20 delta: 21.5% a year against 16.5%. But the best settings could not be picked in advance.
- **Selection years versus test years.** The best setting on Feb 2019 – Dec 2022 ranked **247th of 252** on 2023 – Dec 2026. Across all settings the rank correlation between the two periods was **−0.07**.
- **Re-picking each January.** Switching every January to the setting with the best record so far returned **15.0% a year** over 2020–2026, against **15.9%** for buy-and-hold.
- **Untouched tests.** The best settings trailed buy-and-hold on six tests the grid never saw: AMZN in Dec 2016 – Feb 2019, and AAPL, MSFT, GOOGL, META and NVDA over 2019–2026.
  - The 7 top settings beat it in only **4 of 42** runs.
  - The whole 42-setting plain-calls block beat it in **8 of 252** runs.
  - Against a mix holding the same share of stock plus T-bills, they were roughly even.

Tenor and delta mostly set how much of the stock you effectively hold. Whether selling calls beats buy-and-hold depends on the stock's path: it wins in sideways years (AMZN mid-2020 to 2022, 2025–26) and loses in strong uptrends (2017–18, 2023–24).

## What was tested

**252 versions of the strategy on real AMZN quotes, 2019-02-08 to 2026-12-01:**
- **Call tenor:** 2–7 weeks.
- **Call delta:** 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, or the regime table.
- **Earnings rule:** 14-day blackout; no call may span earnings; or none.
- **R1 pause:** on or off.

**Kept as the spec:** the cash phase (1-week 70-delta puts with the Rocket Guard), DRIP, next-day decisions and fills.

**Buy-and-hold over the two halves:** +1.5% a year in Feb 2019 – Dec 2022 and +33.7% in 2023 – Dec 2026.

![in-sample vs out-of-sample](results/grid_is_vs_oos.png)

### Full-period CAGR, 2019-02 to 2026-12 (buy & hold 16.5%)

**Spec's call rules (14-day blackout, R1 pause on):**

| Delta | 2 wk | 3 wk | 4 wk | 5 wk | 6 wk | 7 wk |
|---|---:|---:|---:|---:|---:|---:|
| 0.10 | 15.3 | 15.5 | 14.8 | 15.5 | 16.0 | **18.2** |
| 0.15 | 15.8 | 13.4 | 13.4 | 12.1 | 16.1 | **17.2** |
| 0.20 | 15.1 | 12.7 | 12.7 | 12.4 | 15.9 | 16.3 |
| 0.25 | 16.0 | 13.1 | 11.2 | 12.2 | 15.7 | 14.9 |
| 0.30 | 16.1 | 12.9 | 10.1 | 12.7 | 14.4 | 15.0 |
| 0.40 | 15.4 | 16.0 | 11.4 | 14.2 | 13.0 | **17.6** |
| Regime | 14.6 | 13.2 | 10.0 | 11.5 | 12.1 | 15.0 |

**Plain calls (no earnings rule, no R1 pause):**

| Delta | 2 wk | 3 wk | 4 wk | 5 wk | 6 wk | 7 wk |
|---|---:|---:|---:|---:|---:|---:|
| 0.10 | 16.2 | 16.5 | 16.5 | **18.6** | 14.7 | **18.4** |
| 0.15 | **18.2** | **17.7** | **17.4** | **17.4** | **17.5** | 15.6 |
| 0.20 | **18.3** | 16.5 | **18.2** | 15.7 | 15.2 | 15.9 |
| 0.25 | **18.4** | **18.2** | 14.8 | 12.3 | **19.0** | 14.1 |
| 0.30 | **19.0** | 16.0 | **18.7** | 14.5 | **19.2** | 16.3 |
| 0.40 | **17.1** | 13.6 | **16.7** | 16.1 | **18.8** | 15.2 |
| Regime | **17.8** | 14.3 | 14.6 | 14.7 | **18.2** | 13.4 |

**Plain calls, max drawdown (buy & hold −56.1%):**

| Delta | 2 wk | 3 wk | 4 wk | 5 wk | 6 wk | 7 wk |
|---|---:|---:|---:|---:|---:|---:|
| 0.10 | −50.8 | −50.9 | −51.5 | −52.7 | −51.0 | −49.7 |
| 0.15 | −49.2 | −51.0 | −53.2 | −50.6 | −52.1 | −55.4 |
| 0.20 | −48.3 | −51.0 | −50.7 | −51.3 | −51.6 | −50.1 |
| 0.25 | −46.7 | −43.9 | −49.2 | −49.4 | −46.1 | −51.9 |
| 0.30 | −42.7 | −48.1 | −44.4 | −47.7 | −46.4 | −48.6 |
| 0.40 | −43.5 | −42.7 | −44.1 | −44.4 | −38.6 | −40.9 |
| Regime | −47.6 | −49.0 | −48.8 | −47.7 | −48.0 | −48.3 |

**Plain calls, CAGR in 2019–22 / 2023–26 (buy & hold 1.5% / 33.7%):**

| Delta | 2 wk | 3 wk | 4 wk | 5 wk | 6 wk | 7 wk |
|---|---:|---:|---:|---:|---:|---:|
| 0.10 | 1.5 / 32.9 | 1.3 / 33.9 | 2.3 / 32.5 | 4.5 / 34.6 | 0.4 / 30.9 | 4.7 / 33.8 |
| 0.15 | 1.9 / 37.0 | 3.6 / 33.5 | 0.4 / 37.3 | 1.9 / 35.0 | 0.5 / 37.3 | −1.8 / 35.9 |
| 0.20 | 1.7 / 37.5 | 2.7 / 32.2 | 0.5 / 38.7 | −0.2 / 34.1 | 1.7 / 30.4 | 0.5 / 33.6 |
| 0.25 | 2.0 / 37.2 | 4.9 / 32.9 | 1.2 / 30.2 | −1.0 / 27.3 | 6.3 / 33.1 | −1.5 / 32.1 |
| 0.30 | 4.1 / 35.8 | 3.0 / 30.6 | 4.1 / 35.2 | −1.0 / 32.2 | 8.2 / 31.2 | −1.1 / 36.6 |
| 0.40 | 2.1 / 34.2 | 3.1 / 25.2 | 3.5 / 31.5 | 2.0 / 31.9 | 5.4 / 33.6 | 1.2 / 31.1 |
| Regime | 2.7 / 35.0 | 2.8 / 27.0 | −0.7 / 32.1 | −0.2 / 31.6 | 5.3 / 32.7 | −3.1 / 32.5 |

**Averages across the grid:**
- **Tenor:** 2 wk 16.7%, 3 wk 14.8%, 4 wk 15.3%, 5 wk 14.4%, 6 wk 16.7%, 7 wk 16.4%. The pattern is not monotone.
- **Delta:** 0.10 gives 16.6% (beta 0.88, DD −51%) and 0.40 gives 15.2% (beta 0.71, DD −44%). The regime table gives 14.3%.
- **Earnings rule:** none 16.4%, no call over earnings 15.7%, 14-day blackout 15.0%.
- **R1 pause:** off 16.1%, on 15.3%.

### Best five in hindsight, and what they did on untouched data

| Setting | CAGR 2019–26 | Alpha t | AMZN 2016–19 | AAPL | MSFT | GOOGL | META | NVDA | Avg vs B&H | Avg vs same-beta mix |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 6 wk, 0.20, no rule, pause | 21.5% | 2.88 | −6.5 | −5.2 | −4.7 | +1.0 | −3.2 | −10.2 | −4.8 | +1.3 |
| 6 wk, 0.15, no rule, pause | 21.4% | 3.05 | −6.4 | −5.5 | −4.1 | +1.7 | −2.7 | −9.7 | −4.5 | +0.6 |
| 4 wk, 0.25, no call over earnings, no pause | 20.2% | 2.22 | −14.1 | −6.4 | −3.5 | +0.1 | −6.4 | −16.6 | −7.8 | −2.0 |
| 6 wk, 0.25, no rule, pause | 19.9% | 2.12 | −8.7 | −6.6 | −5.0 | −2.3 | −6.1 | −13.8 | −7.1 | −0.5 |
| 7 wk, 0.25, no rule, pause | 19.7% | 1.99 | −13.7 | −10.3 | −5.4 | −4.7 | −2.2 | −18.4 | −9.1 | −1.5 |
| Best in selection years (5 wk, 0.40) | 17.1% | 0.86 | −12.0 | −4.3 | +1.7 | −5.7 | −3.9 | −15.8 | −6.7 | −0.5 |
| Original spec | 14.6% | | −8.7 | −5.4 | −1.2 | −10.5 | −4.0 | −5.5 | −5.9 | −0.3 |

The test columns show CAGR minus buy-and-hold, in points per year. Buy-and-hold in those tests: AMZN 2016–19 42.9%, AAPL 31.0%, MSFT 21.2%, GOOGL 24.2%, META 18.9%, NVDA 61.5%.

**The whole plain-calls block on those six tests:**
- **8 of 252** runs beat buy-and-hold, and no setting beat it in more than 2 of the 6 tests.
- Average −8.1 points a year against buy-and-hold, from −1.5 (2 weeks, 0.10 delta) to −13.4.
- Against the same-beta mix, −0.6 points on average.
- The gap grows with delta: −3.8 points at 0.10 and −12.5 at 0.40.

The alpha t near 3 of the best settings is the best of 252 related tries, and none of them held up on the untouched tests.

---

# Part 3: Your cash phase: at-the-money puts until assigned, every dollar in shares

Scripts `15_atm_put_loop.py` and `17_user_version_grid.py`; results in `results/atm_put_loop.csv` and `results/user_version_grid.csv`.

**The rule tested:**
- **Calls:** every call premium buys shares the same day, as before.
- **After a call-away:** sell at-the-money (−0.50 delta) 1-week cash-secured puts with the cash. If one expires, sell another (no Rocket Guard).
- **Every dollar not needed as put collateral goes into shares immediately:** put premiums, any excess cash, and the leftover after assignment.

## Verdict

**Your cash phase is better than the spec's, by about 1.5% a year, but it still does not reliably beat buy-and-hold.**
- **With the spec's calls:** 19.9% a year over 10 years, against 18.2% for the spec's cash phase and 21.6% for buy-and-hold.
- **With plain calls on AMZN:** 13 of 42 tenor/delta settings beat buy-and-hold over the 10 years, best 24.3%.
- **On the five other stocks:** those settings beat buy-and-hold in only 12 of 210 runs, averaging −6.9 points a year. They also trailed a same-exposure stock and T-bills mix by 1.5 points a year on average.
- **No setting beat buy-and-hold on AMZN plus all five other stocks.**

## Cash-phase comparison (10 years, the spec's 2-week regime calls)

| After a call-away | CAGR | Max DD | Alpha t | Share of days in the put phase |
|---|---:|---:|---:|---:|
| Spec: 1-week 70-delta put + Rocket Guard | 18.2% | −49.1% | −0.03 | 10.3% |
| Buy straight back at the call-away close | 16.8% | −52.4% | −0.78 | 0% |
| 1-week 70-delta puts until assigned | 18.9% | −48.2% | 0.36 | 14.6% |
| **Yours: 1-week at-the-money puts until assigned, all cash in shares** | **19.9%** | −49.9% | 0.54 | 21.3% |
| Same with real 2-week at-the-money quotes (no modelled puts) | 19.6% | −45.3% | 0.49 | 36.1% |
| Same without the put calibration | 20.3% | −49.1% | 0.68 | 21.3% |
| 1-week at-the-money put + Rocket Guard, all cash in shares | 18.4% | −51.1% | −0.12 | 10.3% |
| Buy & hold AMZN | 21.6% | −56.1% | | |

**Why it helps:**
- At-the-money puts carry the most time value.
- Repeating them collects that time value every week you're out.
- Investing every spare dollar avoids cash drag.

**The cost:** if AMZN rallies while you're selling puts, you sit in cash and miss it. Out of 111 puts sold, 51 were assigned.

## Your cash phase with every call tenor and delta

**AMZN, 10 years (2016–19 VXAZN-priced, then real quotes), plain call rules. CAGR, buy & hold 21.6%:**

| Delta | 2 wk | 3 wk | 4 wk | 5 wk | 6 wk | 7 wk |
|---|---:|---:|---:|---:|---:|---:|
| 0.10 | **23.2** | 21.1 | 21.2 | **22.0** | **22.6** | **23.5** |
| 0.15 | **22.4** | 20.1 | 21.6 | 20.9 | **22.1** | **22.3** |
| 0.20 | 21.1 | 19.0 | 20.1 | 21.5 | **23.5** | 21.3 |
| 0.25 | 19.4 | 19.9 | 19.6 | **22.6** | **23.0** | **23.3** |
| 0.30 | 18.5 | 19.5 | 18.9 | **22.7** | 18.6 | **24.3** |
| 0.40 | 16.8 | 18.5 | 16.5 | 21.4 | 15.6 | 19.7 |
| Regime | 19.9 | 21.2 | 20.1 | 20.4 | 19.3 | 20.4 |

**AMZN, max drawdown (buy & hold −56.1%):** −44.8% to −55.1% across the table. It is shallower at higher deltas: about −45% to −52% at 0.40, and −52% to −55% at 0.10.

**Same settings on AAPL, MSFT, GOOGL, META and NVDA (real quotes 2019–26). Average CAGR minus buy-and-hold, points per year; stocks beaten of 5 in brackets:**

| Delta | 2 wk | 3 wk | 4 wk | 5 wk | 6 wk | 7 wk |
|---|---:|---:|---:|---:|---:|---:|
| 0.10 | −1.3 (1) | −1.8 (2) | −2.4 (0) | −3.2 (0) | −3.2 (1) | −4.3 (2) |
| 0.15 | −3.1 (1) | −6.1 (0) | −3.7 (1) | −6.5 (0) | −4.5 (1) | −3.5 (2) |
| 0.20 | −5.8 (0) | −6.6 (0) | −6.7 (0) | −8.2 (0) | −6.2 (1) | −6.5 (0) |
| 0.25 | −8.0 (0) | −8.0 (0) | −7.5 (0) | −8.5 (0) | −7.5 (0) | −7.0 (0) |
| 0.30 | −8.3 (0) | −9.7 (0) | −8.5 (0) | −9.0 (0) | −9.0 (0) | −8.7 (0) |
| 0.40 | −10.5 (0) | −9.0 (0) | −11.0 (0) | −8.4 (0) | −10.3 (0) | −9.9 (0) |
| Regime | −8.2 (0) | −8.6 (0) | −7.3 (0) | −7.1 (0) | −9.1 (0) | −8.8 (0) |

**Against the same-beta mix on the other stocks:** −1.5 points a year on average. Only the 0.10–0.15 delta cells are near zero or slightly positive.

**With the spec's call rules (14-day blackout, R1 pause):**
- 8 of 42 settings beat buy-and-hold on AMZN over 10 years.
- On the other stocks they beat it in 12 of 210 runs, averaging −5.4 points.
- One setting beat buy-and-hold in 4 of the 6 tests: 5 weeks at 0.10 delta, with 22.2% on AMZN against 21.6%, and −0.9 points on average across the other stocks.

## Reading it

**The settings closest to buy-and-hold are the ones that sell the least.**
- **At 0.10 delta** the calls rarely get exercised, so you mostly hold the stock and collect a thin premium. On AMZN that came out between 0.5 points behind and 1.9 points ahead of buy-and-hold. On the other stocks it was 1–4 points behind.
- **Higher deltas** collect more premium and give up more upside. On the other stocks that cost 8–11 points a year.

**On these mega-caps**, all of which rose strongly, no setting reliably beat simply holding the stock.

**What would make your version beat buy-and-hold** is a stock that spends more time going sideways than trending up. The rules have no way to know that in advance.

**These tests are no longer untouched.** AMZN 2019–26 was used to design the grid, and the five other stocks have now been looked at four times. Treat the AMZN wins in the table as in-sample.


---

# Part 4: An AMZN-only test written down before it was run (2026-12-03)

Plan and pass mark: `PREREGISTRATION.md`, written before the run. Scripts `19_amzn_prereg_test.py` (the single run) and `20_rule_c_stress.py` (checks afterwards); results in `results/amzn_prereg_test.csv` and `results/rule_c_stress.csv`.

**Why the 2011–16 period matters:** AMZN from Oct 2011 to Nov 2016 had never been used. Options there are priced from Cboe VXAZN with the same calibration as before, since no real quotes exist for those years. The pass mark was beating buy-and-hold in both that untouched period and the 2016–26 period.

**Settings shared by all three rules:**
- 2-week calls, no R1 pause and no blackout.
- Your cash phase after a call-away: at-the-money 1-week puts until assigned, every spare dollar in shares.

## Result

| Rule (fixed beforehand) | 2011–16 untouched | Buy & hold | 2016–26 | Buy & hold | Passed? |
|---|---:|---:|---:|---:|---|
| A. Sell calls only when VXAZN ≥ 1.2 × last 21 days' realized vol (0.20 delta) | 23.5% | 27.5% | 20.5% | 21.6% | No |
| B. Sell calls only into earnings (0.20 delta) | 24.1% | 27.5% | 23.0% | 21.6% | No |
| **C. Always sell 0.10-delta calls** | **29.0%** | 27.5% | **23.2%** | 21.6% | **Yes** |
| Spec as written | 15.9% | 27.5% | 18.2% | 21.6% | No |
| Spec calls + your cash phase | 15.5% | 27.5% | 19.7% | 21.6% | No |

**Rule C in more detail:**
- **Drawdown:** max −29.1% against −30.5% for buy-and-hold in 2011–16, and −52.3% against −56.1% in 2016–26.
- **Beta:** 0.88–0.89.
- **Alpha t:** 1.87 in 2011–16 and 1.62 in 2016–26.
- **Against the same-beta AMZN + T-bills mix:** +4.6 and +3.2 points a year.

**The other rules:**
- **A** missed in both periods.
- **B** beat buy-and-hold only in the seen period.
- **The spec as written** trailed buy-and-hold by 11.7 points a year in the untouched period.

## Checks on rule C (run afterwards; these cannot change the verdict)

| Variant | 2011–16 vs B&H | 2016–26 vs B&H |
|---|---:|---:|
| As registered | +1.5 | +1.6 |
| Fill at the bid (2× cost) | +1.0 | +1.2 |
| Fill 25% of the spread below the bid (3× cost) | +0.4 | +0.8 |
| Spreads doubled on VXAZN-priced days | +1.0 | +1.4 |
| Spreads doubled and fill at the bid | 0.0 | +1.1 |
| Put calibration off | +2.0 | +1.7 |
| **Cash phase: spec 70-delta put + Rocket Guard** | +1.0 | −0.1 |
| **Cash phase: buy straight back** | −0.3 | −0.4 |
| 0.05 delta | +2.8 | +2.7 |
| 0.15 delta | −2.9 | +0.7 |
| With a 14-day earnings blackout | +3.2 | +2.6 |

Same-close execution gives identical numbers, because rule C uses no signal: it trades at each day's closing quotes either way.

The 0.05-delta and blackout rows look better, but they were found after the run. Treat them as ideas to test forward, not improvements.

**Where the edge comes from: the cash phase, not the calls.**
- **The calls lost money.** In 2016–26 they collected $92,659 of premium and paid out $120,550 at expiry. In 2011–16 the figures were $6,420 and $7,124.
- **The calls act as a trigger.** A 0.10-delta strike sits roughly 7–8% above the price, so a call-away means AMZN jumped that much in two weeks. You then sell at-the-money puts and are usually back in lower, keeping the premium.
- **In effect it is a bet that AMZN gives back part of a sharp 2-week jump.** Remove that step (buy straight back) and rule C trails buy-and-hold.
- **The evidence is thin:** this happened 13 times in 2011–16 and 24 times in 2016–26, 37 episodes in all.

**Year by year (rule C minus buy-and-hold, points; 2011 from October):**

2011 +2.2 · 2012 +3.2 · 2013 +3.8 · 2014 +4.7 · 2015 −24.7 · 2016 +6.6 · 2017 +0.7 · 2018 +2.7 · 2019 +1.6 · 2020 −3.2 · 2021 +0.2 · 2022 +3.5 · 2023 −0.1 · 2024 −1.9 · 2025 +13.4 · 2026 −7.4

Rule C beat buy-and-hold in 11 of 16 years. It lost badly in years with a long run-up (2015: called away early in a +118% year, and partly in cash while it kept rising) and gained most in years with sharp spikes that faded (2025).

## How much to trust it

**For it:**
- It is the only rule so far to beat buy-and-hold on AMZN in years it was not designed on.
- It survives 2–3× costs and doubled spreads, with 0 to +1.6 points to spare.

**Against it:**
- **The untouched years use modelled option prices.**
- **The edge rests on 37 call-away episodes.** Alpha t is under 2 in each period.
- **It does not carry to other stocks.** The same rule on AAPL, MSFT, GOOGL, META and NVDA averaged 1.3 points a year *behind* buy-and-hold, beating it on one of the five.
- **It is a short-term mean-reversion bet on AMZN, not an option-premium edge.** It can lose 20+ points in a year when AMZN runs up without pausing, as in 2015.

## Do the spec's regimes help rule C? (written down beforehand, run once)

Two regime versions were fixed in the `PREREGISTRATION.md` addendum before running (`scripts/21_rule_c_regimes.py`, `results/rule_c_regimes.csv`). This is the second use of the 2011–16 years.

| Rule | 2011–16 | 2016–26 | vs rule C, 2011–16 | vs rule C, 2016–26 |
|---|---:|---:|---:|---:|
| Buy & hold AMZN | 27.5% | 21.6% | | |
| Rule C: fixed 0.10 delta, no regimes | **29.0%** | **23.2%** | | |
| C-R1: rule C + the spec's R1 pause | 26.7% | 23.1% | −2.3 | −0.1 |
| C-T: the spec's regime deltas ÷ 3 (R1 = no call) | 27.5% | 22.7% | −1.5 | −0.5 |

**Neither regime version beat rule C in either period.**
- **C-R1** fell below buy-and-hold in 2011–16.
- **C-T** tied buy-and-hold in 2011–16 and beat it by 1.1 points in 2016–26.
- **Why the regimes hurt here:** the R1 pause removes calls on about 15% of days, and those turn out to be the useful ones. A call-away during a strong run is what triggers the put loop that buys back lower after the jump fades.

This agrees with the earlier tests: the shuffled-regime placebo, the fixed delta beating the regime table in every comparison, and turning off the R1 pause helping in Part 1.

## Rule C, exactly, for paper trading from Dec 2026

1. **Calls.** Hold AMZN. Whenever no call is open, sell floor(shares/100) calls expiring about 2 weeks out, at the strike whose delta is closest to 0.10. Use a limit order near the mid.
2. **Premium.** The same day, buy AMZN (fractional shares) with 100% of the premium.
3. **Hold.** No rolling and no early buyback. If the call expires worthless, go back to step 1.
4. **Call-away: puts.** If the shares are called away, sell floor(cash/(strike × 100)) at-the-money puts expiring about 1 week out. Put all cash not needed as collateral, plus the put premium, into AMZN shares the same day.
5. **Put expires.** Sell another at-the-money 1-week put on the same terms.
6. **Put assigned.** Put any leftover cash into shares and go back to step 1.

**Judge it only after at least 10 more call-away episodes.** At the historical rate that is about 4 years. Compare it with buy-and-hold over the same dates.


---

# Part 5: Gemini's Combo A and Combo B (2026-12-03)

The rules and the user's answers to two gaps were written down before running (`PREREGISTRATION.md`, last addendum).
- **Gap days:** days that match no regime sell 30Δ, with 20Δ as a sensitivity check.
- **Combo A:** tested with three cash phases.
- **Script and results:** `scripts/22_gemini_combos.py`, `results/gemini_combos.csv`.

## Verdict

**Both combos beat buy-and-hold only under Gemini's pricing model. On real option data they trailed it from all 10 start days in 2016–26, and by 6–11 points a year in 2011–16, years Gemini did not use.**
- **The pricing model behind the claims:** Gemini's numbers come from the same Black-Scholes model as the original spec, which overprices AMZN options.
- **Under that same model, the original spec scores higher than either combo:** 25.5% median against 24.2% for Combo A and 21.6% for Combo B. So the combos are not an improvement even on Gemini's own terms.

## 2016-12 to 2026-12, 10 start days (buy & hold 21.65%, max DD −56.1%, raw Sharpe 0.76)

| Version | Gemini's claim | Gemini's model (my rebuild), median | **Real data, median (range)** | Real: max DD | Real: alpha t | Starts beating B&H (real) |
|---|---|---:|---:|---:|---:|---:|
| Combo A as written (70Δ put + Rocket Guard) | 22.28% median, −39.0%, Sharpe 0.90 | 24.2%, −36.6%, 0.93 | **19.5%** (18.6–20.1) | −48.2% | 0.67 | 0 of 10 |
| Combo A + spare sweep | | 25.1% | **20.5%** (19.8–20.9) | −52.5% | 0.59 | 0 of 10 |
| Combo A + ATM put loop + spare sweep | | 28.1% | **21.0%** (20.6–21.4) | −52.1% | 0.93 | 0 of 10 |
| Combo B as written | 25.73% base / 22.12% median, −50.1%, 0.86 | 21.6% (base 21.2%), −48.7%, 0.84 | **19.2%** (18.8–19.6) | −52.2% | 0.37 | 0 of 10 |
| Combo A, gap days 20Δ | | 24.1% | 18.8% | −51.6% | 0.27 | 0 of 10 |
| Combo B, gap days 20Δ | | 22.2% | 19.2% | −51.5% | 0.37 | 0 of 10 |
| Original spec | 24.32% | 25.5% | 18.2% | −49.2% | 0.07 | 0 of 10 |
| Rule C (0.10Δ always + ATM put loop) | | | **23.0%** (22.7–23.2) | −52.3% | 1.64 | 10 of 10 |

## 2011-10 to 2016-12, real data (VXAZN-priced; buy & hold 27.5%, max DD −30.5%)

| Version | CAGR | vs B&H | Max DD | Alpha t |
|---|---:|---:|---:|---:|
| Combo A as written | 17.6% | −9.9 | −25.9% | −1.21 |
| Combo A + spare sweep | 18.9% | −8.6 | −27.6% | −1.18 |
| Combo A + ATM put loop + spare sweep | 16.9% | −10.6 | −28.1% | −1.39 |
| Combo B as written | 21.6% | −5.9 | −26.9% | −0.44 |
| Original spec | 15.9% | −11.7 | −25.9% | −1.49 |
| Rule C | 29.0% | +1.5 | −29.1% | +1.87 |

## Reading it

**My rebuild of Gemini's model roughly matches its figures:**
- **Combo A:** 24.2% against the claimed 22.28%, drawdown −36.6% against −39.0%, Sharpe 0.93 against 0.90.
- **Combo B's median:** 21.6% against 22.12%.
- **Combo B's 25.73% "base" run did not reproduce:** I get 21.2% from the 2016-12-02 start.

**The gap to real data is the same as for the original spec.** The model's implied vol is too high, and that adds 3–7 points a year.

**Real drawdowns are shallower than buy-and-hold's but far from −39%.** On real data, Combo A's median max drawdown is −48% against buy-and-hold's −56%. The −39% only appears under the model.

**The combos keep the parts that cost money in every earlier test:**
- the R1 pause (and now an R4A pause too);
- the 14-day blackout;
- a regime-driven delta that sells more calls after declines.

**The regime changes from the original spec mostly move results by about 1 point a year.** On real data Combo A beat the original spec by 1.3 points, but none of the variations beat buy-and-hold from any start day.

**The best Combo A version on real data used your at-the-money put loop (21.0%).** That loop is the same ingredient that drives rule C.


---

# Part 6: Rule C at 20 and 30 delta, and what predicts assignment (2026-12-03)

Scripts `23_rule_c_deltas.py` and `24_assignment_predictors.py`. Results: `results/rule_c_deltas.csv`, `results/assignment_dataset.csv` and `results/assignment_predictors.csv`.

## Rule C with different call deltas

Rule C here means always selling 2-week calls, then the at-the-money put loop after a call-away, with all spare cash in shares.

| Call delta | 2011–16 CAGR (B&H 27.5%) | 2016–26 median of 10 starts (B&H 21.6%) | Starts beating B&H | Max DD 2016–26 | Call-aways 2016–26 (share of calls) | Premium ÷ amount paid out |
|---|---:|---:|---:|---:|---:|---:|
| 0.05 | 30.3% (+2.8) | 24.0% (+2.7) | 10 of 10 | −53.9% | 8 (3%) | 1.26 |
| **0.10 (rule C)** | **29.0% (+1.5)** | **23.0% (+1.7)** | 10 of 10 | −52.3% | 24 (10%) | 0.77 |
| 0.15 | 24.7% (−2.9) | 22.2% (+0.8) | 10 of 10 | −52.2% | 36 (16%) | 0.83 |
| 0.20 | 22.6% (−4.9) | 20.9% (−0.5) | 0 of 10 | −49.9% | 54 (26%) | 0.74 |
| 0.25 | 19.9% (−7.7) | 19.2% (−2.1) | 0 of 10 | −48.9% | 65 (33%) | 0.71 |
| 0.30 | 18.1% (−9.4) | 18.3% (−3.1) | 0 of 10 | −48.3% | 73 (38%) | 0.72 |

**At 20 and 30 delta the strategy trails buy-and-hold in both periods**, by 0.5–9.4 points a year. Each step up in delta costs roughly 1–2.5 points a year.
- **Drawdowns:** only a little shallower (−48% to −50% against −52% to −56%).
- **Exercise:** in 2016–26, 20- and 30-delta calls were exercised on 26% and 38% of sales, more than their deltas imply. Every exercise sells AMZN at the strike while it is above it.
- **0.05 delta looked best,** but it was spotted after the fact, and it is close to just holding the stock (beta 0.96, 8 exercises in 10 years).

## What predicts assignment beyond delta?

**Data:**
- Every AMZN chain day, 2019-02 to 2026-11: the 2-week calls nearest 0.10, 0.20 and 0.30 delta, 3,825 calls in all.
- The same for AAPL, MSFT, GOOGL, META and NVDA: 19,076 calls.

**The test:** does a feature known at the sale close predict that the call ends in the money, beyond the market's own probability (from its real implied vol)?
- **Method:** logistic regression, with standard errors clustered by expiry.
- **Features tested (21):** momentum (5, 10, 20, 60 days); distance from the 20-day and 52-week highs; price against the 50- and 200-day averages; RSI; up days; realized vol (5 and 21 days); implied vol, implied ÷ realized and call skew; VIX and its change; QQQ momentum and trend; the R1 regime; earnings in the window.
- **Pass mark, set beforehand:** significant (|t| > 2) in AMZN 2019–22, then significant with the same sign in AMZN 2023–26.

**Overall, the market's probability was accurate on AMZN.**

| Call delta | Market probability of assignment | Actually assigned |
|---|---:|---:|
| 0.10 | 9.2% | 8.7% |
| 0.20 | 18.3% | 17.9% |
| 0.30 | 27.9% | 30.1% |

On the other five stocks, calls were assigned more often than implied (23.2% against 18.6%), because those stocks rose strongly.

**No feature passed the pass mark.** The closest is a family of related measures of how stretched or beaten-down the stock is: price against the 200-day average, the same for QQQ, distance from the 52-week high, 60-day momentum, VIX and RSI. Each has the same sign in all three samples, and each is significant in AMZN 2023–26 and in the other stocks, but not in AMZN 2019–22.

| Feature (logit coefficient t-stat) | AMZN 2019–22 | AMZN 2023–26 | Other 5 stocks |
|---|---:|---:|---:|
| AMZN price ÷ 200-day average | −1.3 | −3.9 | −2.3 |
| QQQ price ÷ 200-day average | −1.6 | −3.1 | −3.7 |
| Distance below 52-week high | −0.5 | −3.1 | −2.5 |
| VIX | +1.3 | +2.0 | +2.7 |

**Realized minus market assignment rate, by where the stock sits against its 200-day average (points):**

| Zone | AMZN 2019–22 | AMZN 2023–26 | Other 5 stocks |
|---|---:|---:|---:|
| Below the 200-day average | **+4.8** | **+11.6** | **+5.7** |
| 0–10% above | −0.1 | −0.4 | +7.1 |
| 10–20% above | −13.8 | +0.6 | +3.6 |
| More than 20% above | −0.2 | −10.7 | +2.5 |

**On AMZN, by call delta (all years):**

| Zone | 0.10Δ: assigned vs market | 0.20Δ | 0.30Δ |
|---|---|---|---|
| Below the 200-day average (27% of days) | 17.1% vs 9.4% | 24.0% vs 18.2% | 37.0% vs 27.4% |
| More than 20% above (16% of days) | 1.9% vs 8.7% | 10.2% vs 18.3% | 23.8% vs 27.8% |

**What it means:**
- **Below the 200-day average, calls are underpriced.** When AMZN is under its 200-day average (after a decline), calls get exercised much more often than the market prices in, because rebounds come fast: 2020, 2022–23 and the 2025 tariff drop.
- **Well above it, calls are overpriced.** Sold when AMZN is far above its 200-day average, they get exercised less often than priced.
- **The spec does the opposite.** It sells its highest-delta calls (50Δ at the money) in the "macro bear" rows below the 200-day average, and Combo A does the same in a death cross.

**Why this is not yet a proven predictor:**
- It missed the pass mark in the discovery years.
- The below-average days cluster in a few drawdowns (66–92 expiries per AMZN period, but only a handful of separate episodes).
- 21 features were tried.

The natural rule to test is "don't sell calls when AMZN is below its 200-day average". It would have to be written down first and tested forward, since every AMZN year has now been used.

## Files

- `scripts/01_extract_options.py`: DoltHub chains.
- `scripts/02_market_data.py`: prices, VIX, T-bills, earnings and the cross-checks.
- `scripts/engine.py` and `metrics.py`: the engine and metrics.
- `scripts/03_main.py`: model against real quotes, 2019–26 (uses the old put pricing).
- `scripts/04_robustness.py`: Part 1 tables.
- `scripts/05_check_weekly_puts.py`: the first 13-trade check (superseded).
- `scripts/16_check_weekly_puts_wide.py`: the 248-contract put calibration.
- `scripts/06_chart.py` and `13_grid_chart.py`: the charts.
- `scripts/07_put_corrected.py`: superseded.
- `scripts/08_validate_synthetic.py`: check of the unlisted-tenor pricing.
- `scripts/09_tenor_grid.py`, `10_grid_analysis.py`, `11_vx_tenor_calibration.py`, `12_holdouts.py`, `14_plain_block_holdouts.py`: Part 2.
- `scripts/15_atm_put_loop.py` and `17_user_version_grid.py`: Part 3.
- `scripts/18_vol_premium.py`: implied vs realized volatility.
- `PREREGISTRATION.md`, `scripts/19_amzn_prereg_test.py`, `20_rule_c_stress.py` and `21_rule_c_regimes.py`: Part 4.
- `scripts/22_gemini_combos.py`: Part 5.
- `scripts/23_rule_c_deltas.py` and `24_assignment_predictors.py`: Part 6.
- `results/`: every table as CSV, equity curves, trade logs and calibration files.
