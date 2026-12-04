# cc-scanner

Research code for covered-call strategies, backtested on real option quotes.

## Live page

**<https://amitra123456.github.io/cc-scanner/>** shows a daily covered-call screen of 100 large U.S. stocks and a paper-trade record. It is a static GitHub Pages site served from `docs/`. Not investment advice.

- **Screener:** the market regime, the stocks that pass, and both rankings (whole list and within each S&P sector). Visitors can change the strike style, the sectors and every threshold; the page re-applies the rules in the browser.
- **Open trades and History:** two paper portfolios of $1,000,000 that follow the default rules ("Top ranked" and "One per sector"), with open positions, closed trades and value against the S&P 500. No real money is involved.
- **Updates:** a GitHub Actions job runs each weekday after the U.S. close, rescans, updates the paper trades and commits `docs/data/`.

| File | What it is |
|---|---|
| `docs/index.html`, `app.js`, `style.css` | The page. No build step and no libraries |
| `docs/data/latest.json` | The latest scan: regime, and for each stock the facts the rules need plus the call chain of the chosen expiry |
| `docs/data/portfolio.json` | The paper portfolios: open trades, closed trades, daily value and activity log |
| `site_job/daily_scan.py` | The scan. Its `evaluate()` is the reference for the rules; `docs/app.js` mirrors it and checks itself against it on every page load |
| `site_job/paper_portfolio.py` | The paper-trade tracker. `test_paper.py` tests it on made-up scans |
| `site_job/prices.py` | Repairs Yahoo's after-hours gap: late in the evening the latest daily bar arrives without prices, and this fills it with the day's official close. `test_prices.py` tests it |
| `site_job/config.json` | The default rules and the two portfolio definitions |
| `site_job/screener.py`, `market_gauge.py`, `universe.py` | The screener's indicator and quality checks, the 0 to 6 market gauge with both strike styles, and the 100-stock list by S&P sector |
| `.github/workflows/daily-scan.yml` | The daily job |

To run it yourself:

```
pip install -r site_job/requirements.txt
python site_job/run_daily.py
python -m http.server 8787 --directory docs
```

Limits: all data comes from Yahoo Finance and is not verified. The 100-stock list and the quality score have not been backtested. An earlier version of these rules returned about 6% a year on real option quotes from 2019 to 2026, against 15.4% for the S&P 500.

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
