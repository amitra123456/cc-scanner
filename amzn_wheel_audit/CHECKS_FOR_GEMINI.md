# Checks to give Gemini (paste below)

---

Before we compare results, please answer these questions and run these checks on your backtest of Combo A and Combo B.

**1. How is each option priced?** Show the exact formula, and list 5 sample trades: date, AMZN close, strike, expiry and the premium credited.
- If the formula is Black-Scholes with IV = max(20%, 1.1 × 21-day realized vol), the results are model output, not real trade data.

**2. Check your prices against these real end-of-day quotes.** All are 2-week AMZN calls, as-traded (before the 2022 split, prices are pre-split). Price each strike with your formula and compare it with the real bid/ask.

| Date | AMZN close | Strike | Expiry | Real bid / ask | Real IV | Your formula's IV | Your price ÷ real mid |
|---|---:|---:|---|---|---:|---:|---:|
| 2019-05-03 | 1962.46 | 2002.5 | 2019-05-17 | 14.50 / 15.10 | 19.4% | 20.0% | 1.05 |
| 2020-03-20 | 1846.09 | 1975 | 2020-04-03 | 27.05 / 36.50 | 53.7% | 72.6% | 1.75 |
| 2021-07-23 | 3656.64 | 3800 | 2021-08-06 | 41.50 / 43.50 | 33.6% | 25.2% | 0.56 (spans earnings) |
| 2022-03-04 | 2912.82 | 3030 | 2022-03-18 | 35.55 / 37.60 | 35.5% | 68.5% | 2.91 |
| 2022-06-10 | 109.65 | 116 | 2022-06-24 | 1.34 / 1.40 | 42.0% | 61.6% | 2.06 |
| 2023-08-18 | 133.22 | 139 | 2023-09-01 | 1.07 / 1.15 | 29.4% | 39.9% | 1.79 |
| 2025-04-11 | 184.87 | 195 | 2025-04-25 | 2.65 / 2.76 | 43.6% | 71.3% | 2.31 |

Source: DoltHub `post-no-preference/options`, a free end-of-day options dataset from 2019 on, table `option_chain` (columns date, act_symbol, expiration, strike, call_put, bid, ask, vol, delta).

After big moves this formula overprices calls 2–3×, because realized vol jumps but implied vol doesn't follow. Before earnings it underprices them.

**3. Use real implied volatility.**
- **2019 onward:** use DoltHub quotes. Fill at the bid plus about 25% of the spread, not a 2% haircut. Real spreads on 20–30Δ 2-week calls are 3–10% of the option price.
- **Before 2019:** use Cboe's AMZN implied-volatility index VXAZN (free CSV from Jan 2011: `https://cdn.cboe.com/api/global/us_indices/daily_prices/VXAZN_History.csv`). 2-week 20–30Δ calls traded at about 0.87 × VXAZN in 2019–26.

**4. Timing.** Are the regimes computed on a day's close and the option sold at that same close? If so, rerun with decisions on the previous close.

**5. Contract size.** Before the June 2022 20:1 split, one AMZN contract covered 100 as-traded shares ($75k–$350k). With the $37k start in Dec 2016 (50 real shares), how many calls could actually be sold before June 2022?

**6. Cash yield.** Is cash credited a flat 4%, or the actual T-bill rate (near 0% for most of 2016–2021)?

**7. The right benchmark.** These combos hold about 80% of AMZN's market exposure on average. Compare them with 80% AMZN + 20% T-bills, rebalanced, and report alpha against AMZN with its t-statistic. Beating buy-and-hold on drawdown alone is expected from holding less stock.

**8. Run the original spec in the same code.** My rebuild of your model gives the original spec 25.5% median CAGR over 10 start days, against 24.2% for Combo A and 21.6% for Combo B. If yours is similar, the combos are not an improvement even under your model.

**9. Test on years the rules were not designed on.** Run Combo A and Combo B unchanged on AMZN from Oct 2011 to Nov 2016, using VXAZN for implied vol. Buy-and-hold made 27.5% a year there.

**10. Trial count.** How many variants did you try before choosing Combo A and B? Report the results of all of them, not just the best.

**11. Reproducibility.** Share the full trade log (every option: date, type, strike, expiry, premium, outcome) and the daily equity curve, so the results can be checked independently.

---

**For reference, my results with real option data:**

| | 2016–26 median of 10 start days (buy & hold 21.6%) | 2011–16 (buy & hold 27.5%) |
|---|---:|---:|
| Combo A as written | 19.5%, max DD −48% | 17.6% |
| Combo B as written | 19.2%, max DD −52% | 21.6% |

Neither beat buy-and-hold from any start day.
