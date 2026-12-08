# cc-scanner

Daily covered-call pullback screener, market & sector regime gauge, and paper-trade tracker for 100 large, liquid U.S. stocks.

- **Live page**: https://csp-nirvana.vercel.app/cc-scanner (and GitHub Pages: https://amitra123456.github.io/cc-scanner/)
- **Full Strategy & Audit Manual**: [STRATEGY_MANUAL.md](STRATEGY_MANUAL.md)

## What's Included

| Path | Description |
|---|---|
| `STRATEGY_MANUAL.md` | Complete strategy specification, exact formulas, real OPRA 2024–2026 audit stats, rolling/repair playbook, and tunable knobs |
| `docs/index.html`, `app.js`, `style.css` | Static web UI (no build step, no external JS libraries) with 12 live selection-criteria checkboxes |
| `docs/data/latest.json` | Latest daily scan: market regime, 11-SPDR sector sentiment, 120d Fib retracements, fundamentals, PEG, and call chains |
| `docs/data/portfolio.json` | Model paper portfolios (`Top ranked` and `One per sector`), open/closed trades, and equity curve vs. SPY |
| `site_job/daily_scan.py` | Daily 100-stock scanner (`evaluate()` is the reference rule implementation mirrored by `docs/app.js`) |
| `site_job/paper_portfolio.py` | Rules-based paper-trade tracker (`test_paper.py` tests it) |
| `site_job/prices.py` | Repairs Yahoo Finance after-hours close gaps (`test_prices.py` tests it) |
| `site_job/config.json` | Default rule thresholds and portfolio definitions |
| `site_job/screener.py`, `market_gauge.py`, `universe.py` | Indicators, 6-point fundamental quality gate, 0–6 market gauge, and 100-stock S&P universe |
| `.github/workflows/daily-scan.yml` | Scheduled weekday post-close GitHub Actions workflow |

## Run Locally

```bash
pip install -r site_job/requirements.txt
python site_job/run_daily.py
python -m http.server 8787 --directory docs
```

## Disclaimer

For informational and educational purposes only. Not investment, tax, or legal advice.
