# Rebuilt Overall Market Meter: rules fixed before computing (2026-12-03)

**Scale:** each factor gets a whole-number score from 0 (Very Bearish) to 6 (Very Bullish), as in the author's Nov 2023 chart.

**Meter:** the simple average of the 7 factors.

**Bands**, as the author published them in 2021–2023:

| Meter | Band |
|---|---|
| < 0.75 | Very Bearish |
| 0.75–1.50 | Bearish |
| 1.50–2.50 | Slightly Bearish |
| 2.50–3.50 | Neutral |
| 3.50–4.50 | Slightly Bullish |
| 4.50–5.50 | Bullish |
| ≥ 5.50 | Very Bullish |

**Updates:** monthly, on the third Friday (options expiration week, as the author did in 2011). Each update uses only data public by that day.

**How thresholds are set** (none uses 2019–2026 data):
1. The author's 2009 bands, where they exist and still fit the data.
2. Otherwise, cut-points at the 1/7 … 6/7 quantiles of that measure's own history from 1990-01 to 2018-12.
3. For series that trend over decades (market value ÷ GDP), the same septile cut-points, but computed over the trailing 20 years at each date.

**Direction:** higher always means more bullish.

**When data counts as public:**

| Data | Public from |
|---|---|
| SLOOS (Fed loan officer survey) | the 10th of Feb/May/Aug/Nov |
| Unemployment, core CPI | month start + 40 days |
| OECD leading indicator | month start + 45 days |
| GDP | quarter start + 4 months |
| Shiller earnings | month + 4 months |
| Market prices | the previous close |

## The seven factors

| # | Factor (author's name) | Measure | Score |
|---|---|---|---|
| 1 | Bank Lending | Fed SLOOS: net % of banks tightening C&I loan standards for large and medium firms. (a) Latest level; (b) latest minus the average of the prior 3 readings. | Each part scored by septiles (more tightening = lower score); the factor is the rounded average of the two. |
| 2 | Interest & Unemployment Rates | (a) 5-year Treasury yield change over 6 months, in percentage points. (b) Unemployment: 3-month average minus its lowest 3-month average of the prior 12 months. | Each part by septiles (rising = lower score); the factor is the rounded average. |
| 3 | Stock Market Price Trend | S&P 500 ÷ its 150-day average − 1. | Septiles (higher = higher score). |
| 4 | Leading Economic Indicators | OECD composite leading indicator for the US: 6-month % change. This stands in for the Conference Board LEI, which is not free. | Septiles (higher = higher score). |
| 5 | Total Market Index / GDP | Wilshire 5000 ÷ nominal GDP. | Trailing 20-year septiles (higher = lower score). |
| 6 | P/E Ratios & Inflation | Expected P/E ÷ current P/E − 1. Expected P/E = 20 − core CPI inflation (%), the "Rule of 20" that matches the author's 2009 example (20 − 1.4 = 18.6). Current P/E = S&P 500 ÷ trailing 12-month reported earnings (Shiller). | Septiles of 1990–2018. The 2009 bands are not used, because reported earnings give higher P/Es than the operating earnings he used, which would bias the factor bearish. |
| 7 | Next 12 Months Est. Earnings Growth | No free history of forward estimates exists, so the proxy is trailing 12-month reported earnings growth year on year (Shiller). | The author's 2009 bands: >30% → 6; 15–30% → 5; 6–15% → 4; −2 to 6% → 3; −9 to −2% → 2; −20 to −9% → 1; below −20% → 0. |

## Validation, decided before computing

Compare the rebuilt meter with the author's published readings:

| Reading | Score | Band |
|---|---:|---|
| Dec 2017 | 3.14 | Neutral |
| Jan 2019 | 2.71 | |
| Oct 2019 | 2.71 | |
| Apr 2021 | 2.43 | Slightly Bearish |
| Mar 2022 | 2.57 | |
| Jun 2022 | 1.43 | Bearish |
| Sep 2022 | 1.43 | Bearish |
| Jan 2023 | 1.57 | |
| Mar 2023 | 1.86 | |
| Nov 2023 | 2.57 | Neutral |

Also compare with the Nov 2023 factor scores: 3, 2, 4, 1, 2, 3, 3.

**Reported:** the average absolute difference, and the share of readings where the band matches.

**No retuning to these readings.** If agreement is poor, the readings will be reported as they are, and the author's published readings can be used directly as an alternative meter (2017–2023 only).
