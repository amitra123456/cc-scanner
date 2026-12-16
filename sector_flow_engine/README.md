# Sector Flow Engine

A standalone, 100% causal Python engine for tracking **institutional capital rotation across the 11 US Sector ETFs** and screening **early-stage accumulation / liquidation stocks** inside those sectors.

---

## Core Capabilities

1. **Unified 4-Pillar Cross-Sector Rotation Engine (`Model M9`)**
   - Ranks all 11 sector ETFs (`SMH, XLK, XLF, XLV, XLI, XLY, XLC, XLE, XLP, XLU, XLB`) cross-sectionally on every trading day from 2011 to present.
   - Combines **RTH vs. Overnight Flow (`30%`)**, **VCP Volume Asymmetry (`25%`)**, **Up-Day Relative Strength vs. SPY (`25%`)**, and **Causal Constituent Breadth (`20%`)**.
   - Guaranteed **`0.000` parity** between the live scorecard and historical trend series, with **zero hardcoded valuation constants**.

2. **Multi-Horizon Sector Net Flow & Quadrant Regimes**
   - Computes a 10-factor daily microstructure score (`daily_inst_flow_raw`) summed over **5D, 20D, and 60D** windows.
   - Reports both **Net Flow** (vs. `0` neutral balance) and **Relative Flow vs. SPY** (`Sector Net Flow − SPY Net Flow`), plus 4-quadrant regime classification.

3. **4-Pillar Pre-Move Stock Screener (`Stage-1A` & `Stage-1B`)**
   - Screens 224 liquid S&P 500 / NDX-100 constituents (`>= 12` stocks per sector) coiled near their base (`|5d Ret| <= 4%`, `|21d Ret| <= 8%`, `|Close − EMA20| <= 1.5x ATR14`).
   - Combines **Stock Daily Flow (`42%`)**, **Relative Valuation & Quality (`25%`)**, **M9 Sector Tailwind (`18%`)**, and **Live 20–90 DTE Options Positioning (`15%`)**.

4. **Data-Integrity Safeguards**
   - **Pre-Close Intraday Guard (`16:05 ET`):** Automatically excludes incomplete mid-day bars so daily volume and RTH-OVN metrics are never distorted.
   - **Incremental Delta-Sync & Auto-Backfill:** Downloads only missing daily bars and automatically backfills any newly added universe tickers.
   - **Zero Stale Overwrites:** Freshly computed scores are never overwritten by prior cached Top-10 JSON files.

---

## Quickstart

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the full refresh (delta-sync -> M9 -> Net Flow -> Screener -> Charts)
python scripts/run_refresh.py

# Fast offline/no-options mode (skips live options chain API calls)
python scripts/run_refresh.py --skip-options

# 3. Plot 1-year price & institutional flow for any Sector ETF
python scripts/plot_sector.py XLP
python scripts/plot_sector.py XLE

# 4. Run 15-year causal trading system backtest & live trade blotter
python scripts/run_backtest.py
python scripts/generate_trade_plan.py --capital 100000 --mode long_only

# 5. Run unit & causality tests
pytest -v
```

---

## Repository Layout

```text
sector_flow_engine/
├── README.md
├── requirements.txt
├── docs/
│   └── METHODOLOGY_AND_FEATURES.md   # Exhaustive math, features, weights, gates & trading usage
├── src/sector_flow_engine/
│   ├── universe.py                   # 11 Sector ETFs + 224 constituent SECTOR_MAP (>=12/sector)
│   ├── data_sync.py                  # Incremental Parquet sync + 16:05 ET guard + options fetcher
│   ├── flow_features.py              # 10-factor daily_inst_flow_raw + 5D/20D/60D sector trends
│   ├── sector_m9.py                  # Unified 4-pillar causal M9 engine (live == historical)
│   ├── valuation.py                  # M8 within-sector & QQQ/SPY relative valuation
│   ├── screener.py                   # 4-pillar Stage-1A & Stage-1B stock screener + ledger
│   └── charts.py                     # Dark-theme 1-year rotation & single-sector flow charts
├── scripts/
│   ├── run_refresh.py                # End-to-end CLI refresh entrypoint
│   └── plot_sector.py                # Single-sector 1-year chart CLI
├── tests/
│   └── test_sector_flow_engine.py    # Pytest suite (causality, parity, intraday guard, hygiene)
└── data/                             # Local runtime cache & outputs (gitignored)
    ├── cache/
    └── outputs/
```

---

## Detailed Documentation

See **[docs/METHODOLOGY_AND_FEATURES.md](docs/METHODOLOGY_AND_FEATURES.md)** for the complete mathematical specification of every feature, weight, baseline, gate, and output artifact.
