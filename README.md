# cc-scanner

Daily covered-call pullback screener, market & sector regime gauge, 2-year auditable paper-trade tracker (200 large, liquid U.S. stocks), and the standalone **Sector Flow Engine** (`M9` + Volume & Divergence scores).

- **Live page**: https://csp-nirvana.vercel.app/cc-scanner (and GitHub Pages: https://amitra123456.github.io/cc-scanner/)
- **Covered Call Strategy & Audit Manual**: [STRATEGY_MANUAL.md](STRATEGY_MANUAL.md)
- **Sector Flow Engine Docs**: [sector_flow_engine/README.md](sector_flow_engine/README.md) · [Methodology & Features](sector_flow_engine/docs/METHODOLOGY_AND_FEATURES.md) · [Trading System](sector_flow_engine/docs/TRADING_SYSTEM.md)

## What's Included

### 1. Covered Call Scanner (`docs/`, `site_job/`)
| Path | Description |
|---|---|
| `STRATEGY_MANUAL.md` | Complete strategy specification, exact formulas, 5,549-trade real OPRA 2024–2026 audit stats, and rolling/repair playbook |
| `docs/index.html`, `app.js`, `style.css` | Static web UI (no build step, no external JS libraries): compact Market Regime + 11 ranked sector boxes, optimal filter bar (`Green + high vol`, `Top 1–6 sectors`), 3-scenario recommendations table, structured Gates table, 90-day OHLC candlestick + MA modal chart, and 2-year Equity curve with interactive time-window slider |
| `docs/data/latest.json` | Latest daily scan: market regime, 11-SPDR sector sentiment, fundamentals, Tech/Growth PEG, 90-day OHLC/MA history, and call chains |
| `docs/data/portfolio.json` | 13 model & sector paper portfolios (`Top ranked`, `One per sector`, and all 11 SPDR sectors) with 2-year auditable real-OPRA closed trades (including OCC contract symbols) |
| `site_job/daily_scan.py` | Daily 200-stock scanner (`evaluate()` is the reference rule implementation mirrored by `docs/app.js`) |
| `site_job/paper_portfolio.py` | Rules-based 13-portfolio paper-trade tracker (`test_paper.py` tests it) |
| `site_job/replay_2y_portfolios.py` | Archival 2-year real Alpaca SIP + OPRA portfolio replay script (requires `ALPACA_API_KEY` / `ALPACA_SECRET_KEY` in `.env`) |
| `site_job/prices.py` | Repairs Yahoo Finance after-hours close gaps (`test_prices.py` tests it) |
| `site_job/config.json` | Optimal rule thresholds and 13 portfolio definitions |
| `site_job/screener.py`, `market_gauge.py`, `universe.py` | Indicators, 6-point fundamental quality gate, 0–6 market gauge, and 200-stock S&P universe |
| `.github/workflows/daily-scan.yml` | Scheduled twice-daily weekday CC scan (`12:30 PM` & `3:30 PM ET`, DST-safe) |

### 2. Sector Flow Engine (`sector_flow_engine/`)
| Path | Description |
|---|---|
| `sector_flow_engine/src/sector_flow_engine/` | Causal 4-pillar **Model M9** cross-sector rotation engine, 10-factor daily institutional flow, `RVOL 5D` / `Up/Dn Vol 20D` / `OBV 20D`, **Flow-vs-Price Divergence Score**, 4-pillar stock screener, 15Y rotation backtester, and XLK Dual-Flow Shield |
| `sector_flow_engine/scripts/` | CLI entry points: `run_refresh.py`, `generate_trade_plan.py`, `run_backtest.py`, `run_xlk_strategy.py`, `plot_sector.py` |
| `sector_flow_engine/data/outputs/` | Latest M9 scorecard (`sector_m9_scorecard.json`), multi-horizon Net Flow & Divergence trends (`sector_net_flow_trends.csv`), stock screener, trade plans, and 1Y/15Y PNG charts |
| `sector_flow_engine/tests/test_sector_flow_engine.py` | 9 unit & causality/parity integrity tests |
| `.github/workflows/sector-flow-refresh.yml` | Scheduled weekday post-close refresh (`4:30 PM ET`, DST-safe) |

## Run Locally

```bash
# Covered Call Scanner
pip install -r site_job/requirements.txt
python site_job/run_daily.py
python -m http.server 8787 --directory docs

# Sector Flow Engine
pip install -r sector_flow_engine/requirements.txt
python sector_flow_engine/scripts/run_refresh.py
```

## Disclaimer

For informational and educational purposes only. Not investment, tax, or legal advice.
