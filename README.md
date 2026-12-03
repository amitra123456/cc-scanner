# cc-scanner

Research code for covered-call strategies, backtested on real option quotes.

## Projects

### `covered_calls_advisor/`

A rebuild of the covered-call method described on the Covered Calls Advisor blog: buy oversold quality stocks and sell calls of one month or less, with the strike set by an "Overall Market Meter".

| File | What it is |
|---|---|
| `STRATEGY_RECAP.md` | The strategy as described on the blog, and a testable version of it |
| `METER_RULES.md` | The rules for the rebuilt 7-factor market meter, written down before computing |
| `scripts/01_meter_data.py` | Downloads the meter's free data: Fed SLOOS, BLS, OECD, BEA (via DBnomics), Yahoo, Shiller |
| `scripts/02_meter.py` | Computes the meter, using only data public at each date, and checks it against the blog's published readings |
| `scripts/03_meter_chart.py` | The comparison chart |
| `BACKTEST_RULES.md` | The backtest rules, written down before running |
| `BACKTEST_REPORT.md` | Results: S&P 500 buy-writes on real quotes, Feb 2019 to Dec 2026, against SPY, a same-beta mix, BXM, PUT and random-pick placebos |
| `scripts/04_extract_chains.py` | Extracts call quotes for all symbols from the local DoltHub clone |
| `scripts/05_prices_earnings.py` | Point-in-time S&P 500 membership, Yahoo prices, dividends and earnings dates |
| `scripts/cc_engine.py` | The portfolio backtest engine (10 positions, meter-based strikes, dividends, early assignment) |
| `scripts/06_run_backtest.py`, `06b_placebo_reverse.py` | The base strategy, variants, cost stress and placebo runs |
| `scripts/07_analyze.py`, `08_chart.py` | Benchmarks, sub-periods, trade statistics and the chart |

### `amzn_wheel_audit/`

An audit of an AMZN regime-based covered-call "wheel", priced with real option quotes.

| File | What it is |
|---|---|
| `AUDIT_REPORT.md` | Parts 1–6: the spec, the tenor and delta grid, the cash-phase variants, the pre-registered AMZN-only tests, Gemini's Combo A/B, and what predicts assignment |
| `PREREGISTRATION.md` | Every rule that was written down before being run |
| `CHECKS_FOR_GEMINI.md` | Checks to run on an outside backtest |
| `scripts/engine.py` | The strategy engine: Black-Scholes model pricing, real-quote pricing and VXAZN-based pricing |
| `scripts/NN_*.py` | Each analysis step, numbered in the order it was run |

## Data (not included)

- **Option quotes:** the free DoltHub dataset [`post-no-preference/options`](https://www.dolthub.com/repositories/post-no-preference/options), with end-of-day bid, ask, implied vol and delta from 2019. The scripts read a local clone through the `dolt` command-line tool.
- **Everything else:** prices, VIX, T-bill rates and earnings dates come from Yahoo; AMZN's implied-volatility index (VXAZN) from Cboe; macro series from official sources. All are downloaded by the scripts.
- **Paths:** some scripts still contain absolute paths from the machine they were written on. Adjust them to your own folders.

## Caveats

- **Research code, not investment advice.**
- **Not the results file:** the results tables and their limitations are in the two report files.
