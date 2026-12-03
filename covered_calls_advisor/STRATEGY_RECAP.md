# Covered Calls Advisor blog: strategy recap

Source: https://coveredcallsadvisor.blogspot.com/. The blog runs from 2007 to Dec 2026, by Jeff Partlow. It was read on 2026-12-03, mainly these pages:
- [the "edges" post](https://coveredcallsadvisor.blogspot.com/2026/08/exploiting-our-covered-calls-investing.html) (Aug 2026);
- [the checklist post](https://coveredcallsadvisor.blogspot.com/2020/07/the-critically-important-role-of.html) (Jul 2020);
- [the dividend-capture post](https://coveredcallsadvisor.blogspot.com/2023/01/the-covered-calls-advisors-dividend.html) (Jan 2023);
- [the stock-selection example](https://coveredcallsadvisor.blogspot.com/2021/03/stock-selection-example-for-potential.html) (Mar 2021);
- [the Market Meter post](https://coveredcallsadvisor.blogspot.com/2023/11/overall-market-meter-remains-at-neutral.html) (Nov 2023);
- recent trade and expiration posts (Sep–Dec 2026).

The blog has no single rules page; this summary is assembled from those posts.

## 1. The strategy in one paragraph

Buy a quality stock that has just dipped (oversold), and sell a call against it the same moment (a "buy-write"), with one month or less to expiry. The author picks the strike from his market view:
- **Bullish:** out of the money.
- **Neutral:** near the money, from 3% in the money to 2% out of the money.
- **Bearish:** in the money.

**Trading rules:**
- Prefer stocks whose option implied volatility is well above the VIX.
- Never hold through an earnings report before expiry.
- For dividend payers, enter only in the month the stock goes ex-dividend.
- Hold to expiry. If called away, take the profit and redeploy the cash. If not, either sell another call or sell the stock the following week.
- Use an IRA, never margin, and spread money across a handful of unrelated stocks.

**Stated goal:** beat the S&P 500 by 3–5 percentage points a year over 10+ years. The author calls this an estimate.

## 2. The rules as he states them

**The 13 "edges"** (Aug 2026 post):

| # | Rule | Numbers given |
|---|---|---|
| 1 | Specialize in covered calls only | |
| 2 | Manage actively, not like the BXM/PUT indexes | He says those indexes earn about buy-and-hold returns with ~30% less risk |
| 3 | Pick individual quality stocks, not ETFs ("Job #1") | |
| 4 | Set moneyness by market view: OTM when bullish, ITM when bearish | Neutral: 3% ITM to 2% OTM |
| 5 | Sell options, don't buy them (implied vol is usually above later realized vol) | |
| 6 | Sell high volatility: buy dips in companies you like, when oversold | RSI(14) or RSI(2) below 30; implied vol above VIX |
| 7 | Short durations | 1 month or less; bi-weekly or weekly preferred |
| 8 | Size positions by expected return, using delta as the probability of assignment | No percentages |
| 9 | Limit losses; when torn between two strikes, pick the lower | |
| 10 | Diversify across unrelated sectors and geographies | No limits |
| 11 | Use IRAs (gains are short-term) | |
| 12 | Dividend capture: quarterly payers only in their ex-dividend month | Favored sectors: staples, energy, financials, industrials, materials, real estate, utilities |
| 13 | No earnings report before expiry | |

**Options checklist** (Jul 2020). All three must pass:
1. No earnings before expiry.
2. Open interest of at least 150 contracts at the strike.
3. Implied vol above the VIX.

**Company checklist** (Jul 2020). No numeric cut-offs; it's a judgement form with ROE, debt/equity, price targets, P/CF, P/B, P/S, Piotroski score, and EPS and revenue growth:
1. Understand the business.
2. Business quality: a lasting competitive advantage.
3. Management quality.
4. Value: a margin of safety to a target price.

**Dividend capture** (Jan 2023; the post says nine criteria but lists eight):
- Enter in the ex-dividend month only.
- Prefer in-the-money calls.
- Before entering, compare the annualized return if assigned early (the day before ex-dividend) with the return if held to expiry. Enter when the early case is better.

**Return arithmetic used in trade posts:**
- Time value = premium − (stock − strike).
- Return if assigned = (premium + dividend − (stock − strike)) ÷ (stock − premium).
- "Annualized" = that return × 365 ÷ days. This is simple, not compounded, so it inflates short trades: a 1.6% gain in 15 days is posted as 38.9% a year.

**Older, more mechanical screens** (2007–2012 posts, read only in summary; may be out of date):
- Option bid ≥ $0.40.
- Annualized return if unchanged > 25%.
- Historic vol 20–43%.
- Downside protection > 2%.
- Stock price > $9.90.
- Buy-rated by two rating services.
- A weighted 9-factor "Buy Alerts" score of at least 17.

## 3. What he actually does now (recent trades)

| Entered | Stock | Price | Call sold | In the money by | Days | Return if assigned (his annualized) |
|---|---|---:|---|---:|---:|---|
| Dec 1, 2026 | LRCX | $199.67 | Dec 18 $185 at $21.17 (IV 75%) | 7.3% | 17 | +3.8% (82%), includes a $0.33 dividend |
| Nov 25, 2026 | SK hynix | $103.50 | Dec 11 $95 at $13.48 (IV 97%) | 8.2% | 16 | +5.5% (126%) |
| Nov 24, 2026 | Anthropic | $78.46 | Dec 18 $65 at $15.92 (IV 99%) | 17.2% | 24 | +3.9% (60%) |
| Sep 2026 | UBER | $71.23 | $69 strike | 3.1% | 16 | +1.8% (41%) |
| Oct–Dec 2026 | GOOGL | $347.53 | rolled $340, then $300 calls as the stock fell to $265 | | 65 | projected −6.3% |

Current holdings: GOOGL, AMZN, Anthropic, ETN, LRCX, NVDA, SK hynix, at 100–200 shares each.

**In practice he is now deeper in the money (7–17%) on very volatile names (IV 75–99%) for 2–3 weeks.** That is more defensive than his own "neutral" guidance. A deep in-the-money buy-write is economically close to selling a put: the most you can make is the time value, and you keep almost all of the downside below the strike.

## 4. What is discretionary or missing

These must be replaced by explicit rules to backtest:
- **Stock selection.** Quality, value and management are judgement calls with no thresholds, and the "Large-Cap Value, Profitability, and Growth" screener's metrics are not named.
- **The "Overall Market Meter."** Seven factors drive the bullish/neutral/bearish call. The last published reading is from Nov 2023 (neutral, score 2.57).
- **Position sizing:** only "bigger when expected return is higher."
- **Rolling and repair:** no numeric rules. The GOOGL example rolls down and out after a fall. There is no stop-loss.
- **Track record:** no year-by-year portfolio returns against the S&P 500 are published in readable form. Per-trade "annualized" figures can't be compared with portfolio returns.

## 5. How this relates to what we already measured

| His edge | What our data says (2019–26, real option quotes) |
|---|---|
| #5 Implied vol is above realized vol | It usually is, 62% of weeks on 6 mega-caps. But implied ÷ realized *variance* was 0.91–0.97: big moves cancelled the premium, so there was no reliable premium to collect. |
| #6 Buy oversold dips | Earlier test of selling puts on 160 S&P stocks (deep in-the-money buy-writes behave like puts): selling into sharp drops beat no filter by +0.48% per trade (t = 2.25). This is consistent with this edge. |
| #6 (related) | Calls sold when the stock was below its 200-day average were exercised more often than priced (rebounds). For his in-the-money calls, assignment is the goal, so rebounds help him. |
| #7 Short durations | On AMZN, 2- to 7-week tenors showed no consistent difference. |
| #13 Avoid earnings | Earlier put test: trades opened within 7 days of earnings earned 0.24% against 0.58% for the rest. This supports it. |
| #2 BXM/PUT about equal to buy-and-hold | Over 2016–26, BXM made 7.7% a year against much higher S&P returns, and our covered-call variants matched a same-exposure stock + T-bill mix at best. "Less risk" mostly means less stock exposure. |
| Goal: beat the S&P by 3–5 pts a year | Not verifiable from the blog. Nothing we have tested so far reached this on real quotes. |

## 6. A testable version (proposal)

**Universe.** S&P 500 members as of each date. DoltHub's real option quotes cover each stock only while it's in the index, so the universe is point-in-time, 2019–2026.

**Entry, each day, for stocks not already held:**
- Oversold: RSI(14) < 30, or RSI(2) < 10. *(He says RSI(2) < 30; I'd test both.)*
- The option's implied vol is above the VIX.
- No earnings before expiry.
- Liquidity: bid ≥ $0.40 and spread ≤ 10% of mid, standing in for his open-interest rule, which can't be tested because DoltHub has no open interest.
- Quality filter (optional): a simple version from free filed data, such as positive earnings and ROE above the median. His judgement can't be reproduced exactly.

**Trade:**
- Buy 100 shares and sell 1 call expiring 2–4 weeks out.
- Strike: test fixed moneyness of 3% ITM (his neutral), 7% ITM (what he does now), at the money, and 2% OTM.
- Fill at the bid + 25% of the spread, with commissions.

**Exit:**
- Hold to expiry.
- Assigned: return the cash to the pool.
- Not assigned: if the stock still passes the entry checks, sell another call. If not, sell the stock the following Monday.
- Dividends are credited. Early assignment the day before ex-dividend is modelled when the remaining time value is below the dividend.

**Portfolio:**
- 7–10 equal positions, at most 2 per sector, no margin.
- Idle cash earns T-bill rates.
- Taxes ignored (IRA).

**Benchmarks:**
- SPY total return.
- A SPY + T-bill mix with the same beta.
- The CBOE BXM and PUT indexes.
- Random oversold picks with the same rules, to check that stock selection adds anything.

**Improvements to test afterwards, each written down before testing:**
- Enter only after a sharp 5-day drop near the 20-day low. This was the strongest filter in the earlier put test.
- Skip new entries when the S&P 500 is below its 200-day average, standing in for his Market Meter.
- Use the dividend-capture rules for payers.
- Use the in-the-money depth suggested by implied vol, instead of a fixed percentage.


## 7. The Overall Market Meter (detail)

**Sources:**
- [Nov 2023 reading](https://coveredcallsadvisor.blogspot.com/2023/11/overall-market-meter-remains-at-neutral.html): its factor chart was read as an image.
- [2009 methodology post](https://coveredcallsadvisor.blogspot.com/2009/12/overall-market-meter-updated-rating.html).
- The 2011–2023 rating posts.

**How it is built:**
- Each factor is rated on a 7-step scale.
- The meter is the simple average of the factors.
- The band is the nearest step, ±0.5.

| Score | Rating | Strike guidance he gives |
|---:|---|---|
| 0 | Very Bearish | not stated (deep in the money) |
| 1 (0.75–1.50) | Bearish | 4–7% in the money, next month |
| 2 (1.50–2.50) | Slightly Bearish | 2–5% in the money, 1 month or less |
| 3 (2.50–3.50) | Neutral | 3% in the money to 2% out of the money, 1 month or less (at the money "on average") |
| 4 (3.50–4.50) | Slightly Bullish | 2% out of the money, nearest expiry |
| 5 | Bullish | out of the money, amount not stated |
| 6 | Very Bullish | not stated |

**The seven factors in the Nov 2023 chart, with that month's scores (average 18/7 = 2.57, Neutral):**

| Factor | Group | Nov 2023 score | Data and bands, where the blog states them |
|---|---|---:|---|
| Bank Lending | macro | 3 Neutral | Fed Senior Loan Officer Survey: net % of banks tightening C&I loan standards, against the average of the prior 3 readings. The bands are in an image. |
| Interest & Unemployment Rates | macro | 2 Slightly Bearish | 2022 names: "High Yield Credit Spread-to-Unemployment Rate" and "Interest Rates" (5-year Treasury level, and its change against 6 months earlier, ±10% = Neutral). Exact bands not stated. |
| Stock Market Price Trend | momentum | 4 Slightly Bullish | S&P 500 against its 150-day average, with a 5% tolerance before the rating flips. |
| Leading Economic Indicators | momentum | 1 Bearish | Conference Board LEI, which he cites for its long run of monthly declines in 2022–23. Bands not stated. |
| Total Market Index / GDP | value | 2 Slightly Bearish | Wilshire 5000 ÷ GDP. The 2009 bands run from Very Bullish below 0.55 to Very Bearish above 1.09; under them 2023's value (~1.7) would be Very Bearish, so he must have revised them since. |
| P/E Ratios & Inflation | value | 3 Neutral | Current S&P P/E against the P/E "expected" from trailing PCE inflation. 2009 bands: expected above current by >30% Very Bullish, 15–30% Bullish, 6–15% Slightly Bullish, −2 to +6% Neutral, −9 to −2% Slightly Bearish, −20 to −9% Bearish, worse Very Bearish. |
| Next 12 Months Est. Earnings Growth | growth | 3 Neutral | S&P 500 forward 12-month operating EPS against trailing 12 months, with the same 2009 bands. |

**Published readings found:**

| Date | Score | Rating |
|---|---:|---|
| Dec 2009 | | Slightly Bullish |
| 2010–2012 | 3.5–4.2 | Slightly Bullish, with a few Neutral readings |
| Dec 2017 | 3.14 | Neutral |
| May 2018 | 3.00 | Slightly Bearish (older bands) |
| 2019 | 2.71 | Slightly Bearish |
| Apr 2021 | 2.43 | Slightly Bearish |
| Mar 2022 | 2.57 | Slightly Bearish |
| Jun and Sep 2022 | 1.43 | Bearish |
| Jan 2023 | 1.57 | Slightly Bearish |
| Mar 2023 | 1.86 | Slightly Bearish |
| Nov 2023 | 2.57 | Neutral |

No reading after Nov 2023 was found, and the sidebar still shows Neutral.

**Observations:**
- The meter sat at Slightly Bearish or Bearish for most of 2018–2023, while the S&P 500 rose strongly. So the strategy was selling in-the-money calls, giving up upside, through most of a bull market.
- The band edges changed over time. In 2019 Slightly Bearish was 2.35–3.09; by 2023 Neutral was 2.50–3.50.
- Some bands were evidently revised. Market-cap-to-GDP has sat above the 2009 "Very Bearish" level since about 2014.

**Rebuilding the meter from free data for a backtest, factor by factor:**

| Factor | Free data | Gap |
|---|---|---|
| Bank Lending | FRED `DRTSCILM` (quarterly SLOOS), lagged to its release date | Bands must be set by us |
| Interest & Unemployment | FRED `DGS5`, `UNRATE`, `BAMLH0A0HYM2` (high-yield spread) | Bands must be set by us |
| Price Trend | SPY against its 150-day average; reproducible exactly | |
| Leading Indicators | The Conference Board LEI is not free; use the OECD US leading indicator (FRED `USALOLITONOSTSAM`) as a proxy | Proxy, not his series |
| Market cap / GDP | Yahoo `^W5000` (or SPY as a proxy) ÷ FRED `GDP`, lagged for release | His current bands are unknown |
| P/E & inflation | Shiller monthly S&P earnings (trailing, not operating), and FRED `PCEPILFE` | Trailing, not forward, P/E |
| Earnings growth | No free point-in-time forward estimates; trailing growth from Shiller data | Proxy |

**Fair ways to set the bands for a backtest**, decided before looking at the backtest years:
- Use the 2009 bands where they're given.
- Otherwise use percentile bands from each series' own history before 2019 (for example 1/7ths).


## 8. Rebuilt meter (2026-12-03)

**Files:**
- **Rules,** fixed before computing: `METER_RULES.md`.
- **Code:** `scripts/01_meter_data.py`, `02_meter.py`, `03_meter_chart.py`.
- **Output:** `results/meter_monthly.csv` and `meter_daily.csv`, with each factor shown separately. Chart: `results/meter_vs_author.png`.

**Data:**
- Fed loan officer survey.
- BLS unemployment and core CPI.
- OECD leading indicator.
- BEA GDP, via DBnomics.
- Yahoo Wilshire 5000, S&P 500 and 5-year Treasury yield.
- Shiller earnings.

FRED's website times out from this machine, so official sources were used directly. Every input is lagged to when it was public. Thresholds use only 1990–2018 data, or a trailing 20-year window for market value ÷ GDP.

**Agreement with the author's published readings:**

| Era | Average gap | Correlation | Same band |
|---|---:|---:|---:|
| 2017–2023, 10 readings | 0.26 points | 0.85 | 4 of 10 |
| 2010–2012, 7 readings | 0.23 points | | 5 of 7 |

Three readings match exactly: Dec 2017 3.14, Jan 2019 2.71 and Oct 2019 2.71. The band mismatches are mostly the author's changing band edges (in 2019 he called 2.71 "Slightly Bearish") or readings within 0.5 of an edge.

**Nov 2023 factor scores:**

| Factor | Author | Rebuilt |
|---|---:|---:|
| Bank Lending | 3 | 3 |
| Interest & Unemployment | 2 | 1 |
| Price Trend | 4 | 4 |
| Leading Indicators | 1 | 4 |
| Market cap / GDP | 2 | 0 |
| P/E & Inflation | 3 | 1 |
| Earnings Growth | 3 | 2 |

**Where they differ most:**
- **Leading indicators:** the OECD indicator rose in 2023 while the Conference Board LEI fell.
- **P/E:** reported earnings give higher P/Es than the operating earnings he uses.
- **Market cap / GDP:** his current bands are unknown.

**Rebuilt meter, Jan 2019 – Dec 2026** (share of months):

| Band | Share | What it means for strikes |
|---|---:|---|
| Slightly Bearish | 46% | sell 2–5% in the money |
| Neutral | 39% | 3% in the money to 2% out |
| Bearish | 12% | 4–7% in the money |
| Slightly Bullish | 3% | 2% out of the money |

So the strategy would have sold in-the-money calls in about 58% of months of a strong bull market.
