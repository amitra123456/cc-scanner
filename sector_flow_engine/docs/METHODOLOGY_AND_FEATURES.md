# Methodology & Feature Specification — Sector Flow Engine

This document specifies **every step, data source, mathematical formula, weight, baseline, gate, and safeguard** implemented in `sector_flow_engine`.

---

## 1. Universe & Data Pipeline (`universe.py`, `data_sync.py`)

### 1.1 Tracked Universe
- **11 Sector ETFs:** `SMH` (Semiconductors), `XLK` (Information Technology), `XLC` (Communication Services), `XLY` (Consumer Discretionary), `XLF` (Financials), `XLV` (Healthcare), `XLI` (Industrials), `XLE` (Energy), `XLP` (Consumer Staples), `XLU` (Utilities), `XLB` (Materials).
- **2 Market Benchmarks:** `SPY` (S&P 500) and `QQQ` (Nasdaq-100).
- **224 Liquid Constituent Stocks (`SECTOR_MAP`):** Mapped to their primary sector ETF, with **at least 12 constituents per sector** (`XLP=12`, `XLU=12`, `XLB=12`, `XLC=14`, `XLE=15`, `XLI=22`, `SMH=25`, `XLV=25`, `XLY=28`, `XLF=29`, `XLK=30`) so no single constituent dominates sector breadth.

### 1.2 Incremental Delta-Sync & Pre-Close Intraday Guard
- **Daily OHLCV Store (`data/cache/daily_ohlcv.parquet`):** Auto-adjusted daily OHLCV bars from `2010-01-01` to the latest completed US market close via `yfinance`.
- **16:05 ET Completed-Close Guard (`get_last_completed_market_date`):**
  - On weekdays before **16:05 America/New_York**, today's session is incomplete and its partial volume would distort daily volume ratios and intraday return spreads. The sync engine automatically sets the watermark to the **prior completed trading day** and strips any incomplete intraday bar.
  - On weekends, the watermark rolls back to Friday.
- **Auto-Backfill:** If new tickers are added to `SECTOR_MAP`, the sync engine detects them and downloads their full history from `2010-01-01` before merging.
- **Options & Fundamentals Cache (`data/cache/options_fundamentals_cache.parquet`):** Keyed by `(ticker, as_of_date)`. Only queries Yahoo Finance for pre-move candidates not yet cached for `as_of_date`.

---

## 2. Unified Cross-Sector Institutional Rotation Engine — Model M9 (`sector_m9.py`)

Model **M9** answers: *Which sectors are institutions rotating capital INTO vs. OUT OF relative to the other 10 sectors?*

### 2.1 Cross-Sectional Ranking Operator
On every trading date $t$, each raw feature $x_{s,t}$ across the 11 sector ETFs $s \in \{1,\dots,11\}$ is converted into a symmetric cross-sectional rank in $[-1, +1]$:

$$\operatorname{rk}_t(x_s) = \left(\operatorname{rank\_pct}_t(x_s) - 0.5\right) \times 2.0$$

### 2.2 The 4 Causal Pillars of M9

| Pillar | Weight | Component Features & Sub-Weights | What It Captures |
| :--- | :---: | :--- | :--- |
| **Pillar A: RTH vs. Overnight Flow** | **30%** | `0.40 * rk(rth21) + 0.35 * rk(rth63) + 0.25 * rk(rth126)` | Based on Lou, Yan & Walkling return decomposition: intraday RTH return $(C_t - O_t)/O_t$ reflects institutional VWAP/TWAP execution, while overnight gap $(O_t - C_{t-1})/C_{t-1}$ reflects retail/news drift. Rolling sum of $(\text{RTH} - \text{OVN})$ over 21, 63, and 126 trading days isolates persistent institutional accumulation. |
| **Pillar B: VCP Volume Asymmetry** | **25%** | `0.30 * rk(vcp21) + 0.35 * rk(vcp63) + 0.35 * rk(vcp126)` | Log ratio of mean up-day volume to mean down-day volume over 21, 63, and 126 days: $\ln\left(\frac{\overline{V}_{\text{up}} + 1}{\overline{V}_{\text{down}} + 1}\right)$. Positive values indicate heavier volume on up-days and volume dry-up on pullbacks. |
| **Pillar C: Relative Strength & Up-Day Capture vs. SPY** | **25%** | `0.40 * rk(up63) + 0.35 * rk(up126) + 0.15 * rk(rs252) + 0.10 * rk(stg2)` | `up63`/`up126`: mean excess daily return $(r_s - r_{\text{SPY}})$ specifically on days when `SPY` rises $> +0.3\%$. `rs252`: 1-year cumulative excess return vs. SPY. `stg2`: Stage-2 trend spread $(\text{SMA}_{50} - \text{SMA}_{200}) / \text{SMA}_{200}$. |
| **Pillar D: Causal Internal Constituent Breadth** | **20%** | `0.40 * rk(br_inf) + 0.30 * rk(br_m1) + 0.20 * rk(br_sma) - 0.10 * rk(ret21)` | Computed causally on every date $t$ across the sector's constituent stocks in `SECTOR_MAP`: fraction of constituents with positive 21d RTH-OVN flow (`br_inf`), mean constituent 21d RTH-OVN (`br_m1`), fraction of constituents above their 200-SMA (`br_sma`), minus a `10%` anti-chase penalty on 21d sector return (`ret21`). |

### 2.3 Composite M9 Score & Tier Regimes
$$M9_{s,t} = \operatorname{clip}\left(0.30\,A_{s,t} + 0.25\,B_{s,t} + 0.25\,C_{s,t} + 0.20\,D_{s,t},\ -0.98,\ +0.98\right)$$

- **Tier 1 (Leading Institutional Inflow / Rotation Tailwind):** $M9 \ge +0.15$
- **Tier 2 (Neutral / Selective Accumulation):** $-0.10 \le M9 < +0.15$
- **Tier 3 (Institutional Outflow / Headwind):** $M9 < -0.10$

> **Strict Parity Guarantee:** The live scorecard is extracted directly from `date == max(date)` of the exact same DataFrame persisted to `sector_m9_historical_trends.parquet`. Live M9 and historical M9 are guaranteed identical to `0.000` on every date.

---

## 3. Daily Institutional Net Flow & Multi-Horizon Trends (`flow_features.py`)

Unlike M9 (which ranks sectors *against each other*), **Net Flow** measures **absolute buying vs. selling pressure** inferred from OHLCV microstructure. It is a **dimensionless composite score** (not dollar ETF creation/redemption flows).

### 3.1 The 10 Standardized Daily Microstructure Features (`daily_inst_flow_raw`)

For each bar $t$ with Open $O$, High $H$, Low $L$, Close $C$, Volume $V$, True Range $\text{TR}$, and 14-day ATR $\text{ATR}_{14}$:

| # | Feature | Formula | Scale Divisor | Weight | Interpretation |
| :-: | :--- | :--- | :---: | :---: | :--- |
| 1 | `cmf_20` | $\frac{\sum_{20} \text{CLV} \cdot V}{\sum_{20} V}$, where $\text{CLV} = \frac{(C-L)-(H-C)}{H-L}$ | `0.20` | `0.22` | 20d Chaikin Money Flow (close location in range × volume) |
| 2 | `cmf_42` | Same over 42 trading days | `0.18` | `0.18` | Medium-term 2-month Chaikin Money Flow |
| 3 | `obv_norm_20` | $\frac{\text{OBV}_t - \text{OBV}_{t-20}}{\sum_{20} V}$ | `0.25` | `0.15` | Net fraction of 20d volume occurring on up vs. down days |
| 4 | `up_dn_vol_ratio_20` | $\ln\left(\frac{\sum_{20} V_{\text{up}}}{\sum_{20} V_{\text{down}}}\right)$ | `0.60` | `0.12` | 20d log up-volume to down-volume asymmetry |
| 5 | `up_dn_vol_ratio_42` | Same over 42 trading days | `0.50` | `0.10` | 42d log up-volume to down-volume asymmetry |
| 6 | `iceberg_absorption_20` | $\overline{\left(\frac{V / \overline{V}_{20}}{\max(\text{TR}/\text{ATR}_{14},\ 0.35)} \cdot (0.6\,\text{CLV} + 0.4\,\operatorname{sign}(r_1))\right)}_{20}$ | `0.35` | `0.12` | High relative volume on a tight daily range (quiet institutional absorption) |
| 7 | `net_pocket_pivots_20` | $\sum_{20}\left(\mathbb{I}[r_1>0 \land V>\max_{10}V_{\text{dn}}] - \mathbb{I}[r_1<0 \land V>\max_{10}V_{\text{up}}]\right)$ | `3.0` | `0.08` | Institutional block buying days minus distribution days |
| 8 | `down_mkt_support_21` | Mean beta-adjusted residual $r_1 - \beta_{63} r_{\text{bench}}$ on days when $r_{\text{bench}} < -0.25\%$ (21d) | `0.005` | `0.15` | Down-market institutional bid support (1 month) |
| 9 | `down_mkt_support_63` | Same over 63 trading days | `0.004` | `0.10` | Down-market institutional bid support (3 months) |
| 10 | `residual_alpha_21` | Mean 21d beta-adjusted residual return $r_1 - \beta_{63} r_{\text{bench}}$ | `0.003` | `0.08` | Persistent idiosyncratic alpha vs. benchmark |

### 3.2 Net Flow vs. Relative Flow Baselines
For horizon $N \in \{5, 20, 60\}$ trading days:
- **Net Flow (`Net Flow ND`):** $\sum_{i=t-N+1}^{t} \text{daily\_inst\_flow\_raw}_i$ — **compared to `0`** (positive = net institutional buying; negative = net selling).
- **Relative Flow (`Rel Flow ND`):** $\text{Sector Net Flow}_{N} - \text{SPY Net Flow}_{N}$ — **compared directly to `SPY`** over the same window (`SPY` is always `0.0`).

### 3.3 4-Quadrant Sector Flow Regime
Using 20-day price return (`ret20`) and 20-day Net Flow (`f20`):
- **Leading Accumulator:** `ret20 >= 0` and `f20 >= 0`
- **Stealth Accumulation (Dip):** `ret20 < 0` and `f20 >= 0` (price dipping while institutions buy)
- **Distribution into Strength:** `ret20 >= 0` and `f20 < 0` (price rising while institutions sell)
- **Confirmed Outflow / Lagging:** `ret20 < 0` and `f20 < 0`

---

## 4. 4-Pillar Pre-Move Stock Screener (`screener.py`, `valuation.py`)

### 4.1 Pre-Move Compression Gate (Anti-Chasing Filter)
Only stocks coiled near their base enter the live screener:
- $|5\text{d Return}| \le 4.0\%$
- $|21\text{d Return}| \le 8.0\%$
- $|\text{Close} - \text{EMA}_{20}| \le 1.50 \times \text{ATR}_{14}$

### 4.2 The 4 Stock-Level Pillars

| Pillar | Weight | Underlying Model & Features |
| :--- | :---: | :--- |
| **Pillar 1: Stock Daily Stealth Flow (`P1`)** | **42%** | **Model M1:** Cross-sectional rank across pre-move stocks combining 63d/126d Up-Day Capture (`12.94%`, `12.76%`), 21d/63d/126d RTH-OVN (`16.00%`, `10.85%`, `3.00%`), 63d/126d VCP Volume Asymmetry (`5.56%`, `16.00%`), 252d RS vs. 50/50 SPY+Sector blend (`9.89%`), 200-SMA 63d slope (`3.00%`), Stage-2 SMA50/200 spread (`3.00%`), `-1.00%` 21d anti-chase, and `6.00%` value-in-uptrend anchor (`-|Dist_SMA200 - 6%|`). |
| **Pillar 2: Relative Valuation & Quality (`P2`)** | **25%** | `0.80 * M8 + 0.20 * M4`. **M8** blends Sector-Relative Z-scores (`55%`: Fwd P/E, EV/EBITDA, PEG, Effective FCF Yield; P/B+ROE for `XLF`), Subscribed-Index QQQ/SPY Z-scores (`25%`), and Fair-Value Margin of Safety (`20%`). **M4** averages `tanh`-normalized revenue growth, profit margin, and ROE. High-capex megacaps with negative FCF and `OCF > $5B` uniformly use `0.48 * OCF / MarketCap`. |
| **Pillar 3: Cross-Sector Rotation (`P3`)** | **18%** | **Model M9** score of the stock's parent Sector ETF (from Section 2). |
| **Pillar 4: Live Options Positioning (`P4`)** | **15%** | **Model M3:** Live 20–90 DTE options chain composite averaging `tanh`-normalized Put/Call OI ratio, Put/Call Volume ratio, and 25-delta OTM IV skew (`Put IV − Call IV`). For well-capitalized `XLF` banks with strong `P1 > 0.15` and `P2 > 0.40`, structural index put-hedging drag is floored at `-0.05`. |

### 4.3 Stage-1A (Early Accumulation) & Stage-1B (Early Liquidation) Gates
- **Stage-1A (Top 10 Long Candidates):** `P1 > +0.04`, `21d RTH-OVN > 0`, `63d RTH-OVN > -22%`, `Dist_SMA200 in [-5%, +20%]`, `M8 >= -0.25`, and positive solvency (`FCF > 0` or `OCF > $5B` or `XLF`). Ranked descending by `master_4pillar_score`.
- **Stage-1B (Top 10 Liquidation Warnings):** `P1 < -0.08`, `21d RTH-OVN < 0`, excluding deep Stage-1 oversold value bottoms (`Dist_SMA200 < -15%` and `M8 > +0.45`). Caps positive `M8` at `+0.05` so optically cheap peak-cycle value traps still surface. Ranked ascending by `liquidation_4pillar_score`.

---

## 5. Output Artifacts (`data/outputs/`)

| File | Description |
| :--- | :--- |
| `sector_m9_scorecard.json` | Latest ranked M9 scorecard across all 11 sectors with pillar breakdowns & breadth counts |
| `sector_net_flow_trends.csv` / `.tsv` | 5D/20D/60D Net Flow, Relative Flow vs. SPY, Quadrant Regime, and 50/200-SMA status |
| `stock_screener_latest.json` | Stage-1A Top 10 Accumulation & Stage-1B Top 10 Liquidation candidates |
| `top3_vs_bottom3_sectors_1y.png` | 1-year M9 institutional flow & cumulative return comparison of Top 3 vs. Bottom 3 sectors |
| `<etf>_price_and_flow_1y.png` | 3-panel 1-year price, 20D net/relative flow, and M9 rotation chart for any sector ETF |

## Sector Volume & Divergence Scores
Both `sector_net_flow_trends.csv` and `sector_m9_scorecard.json` expose explicit causal volume and flow-vs-price divergence metrics:
- **`RVOL 5D` (`rvol_5d`)**: 5-day average volume divided by 60-day average volume (`> 1.0x` = elevated sector participation).
- **`Up/Dn Vol 20D`**: Log ratio of 20-day up-day volume to down-day volume (positive = accumulation volume; negative = distribution volume).
- **`OBV 20D`**: 20-day normalized On-Balance Volume delta (`[-1, +1]`).
- **`Divergence Score 20D`** (in `sector_net_flow_trends.csv`): Cross-sectional percentile rank of `Net Flow 20D` minus percentile rank of `20D Return %` across the 11 SPDR sectors (`[-1.0, +1.0]`):
  - **`>= +0.25` (`Bullish Divergence`)**: Institutional flow outranks price return (stealth accumulation / dip-buying).
  - **`<= -0.25` (`Bearish Divergence`)**: Price return outranks institutional flow (distribution into strength).
  - **`(-0.25, +0.25)` (`Aligned`)**: Price and institutional flow agree.
- **`divergence_score_21d`** (in `sector_m9_historical_trends.parquet` & `sector_m9_scorecard.json`): Causal cross-sectional percentile rank of M9 Flow+Volume (`0.55 * Pillar A + 0.45 * Pillar B`) minus percentile rank of 21-day sector return (`[-1.0, +1.0]`), with exact historical/live parity.
