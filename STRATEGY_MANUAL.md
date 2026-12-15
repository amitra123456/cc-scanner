# Covered Calls Pullback Strategy — Complete Specification, Empirical Audit & Tuning Manual

**Live Scanner:** https://csp-nirvana.vercel.app/cc-scanner  
**Repository:** `https://github.com/amitra123456/cc-scanner`  
**Inspiration:** Covered Calls Advisor (Jeff Partlow), audited and simplified against **100% real Alpaca SIP + OPRA historical data (March 2024 – November 2026)**.

---

## 1. Strategy Thesis (In One Paragraph)

Selling covered calls indiscriminately on extended stocks caps upside while leaving full downside exposure (`+8.8%` annualized, `+0.1%` out-of-sample in 2025–2026 real OPRA data). This strategy restricts covered call writing to **high-quality, growing large-cap U.S. stocks experiencing a controlled short-term pullback** (`RSI(14) < 40` or `< EMA(50)`), **strictly excluding extreme realized volatility (`HV20 >= 45%`)**, using **~2-week (14 DTE) expirations**, and adjusting **Call Delta defensively** when the broad market weakens.

**Honest Benchmark Reality:** On verified pullback entries, the raw return engine is buying oversold quality stocks (`+3.19%`/21d cycle buy-and-hold vs. `+1.44%`/cycle ATM covered call). Selling the call trades ~half of raw upside for **~65% lower volatility** (`3.34%` vs. `9.51%` std) and a **higher Sharpe ratio** (`1.79` vs. `1.40`, rising to `3.14–4.11` at 14 DTE).

---

## 2. End-to-End Execution Pipeline (Step by Step)

### Step 1 — Market State Gauge (`0.00` to `6.00`) → Sets Target Call Delta

A daily, zero-lag `0–6` score built from **SPY, QQQ, and VIX** (replacing Jeff Partlow's slow quarterly 7-factor macro meter, which lagged through 2015–2023):

$$\text{Gauge Score} = \text{TrendPts}\;(0\text{–}3) + \text{VixPts}\;(0\text{–}3)$$

- **Trend Points (`+0.75` each, max `3.00`)**:
  1. `SPY > SPY EMA(100)`
  2. `SPY > SPY EMA(200)`
  3. `QQQ > QQQ EMA(100)`
  4. `QQQ > QQQ EMA(200)`
- **VIX Points (max `3.00`)**:
  - `VIX < 15`: `+3.00` | `15 <= VIX < 20`: `+2.25` | `20 <= VIX < 25`: `+1.50` | `25 <= VIX < 32`: `+0.75` | `VIX >= 32`: `+0.00`

#### Regime-to-Delta Mapping
| Regime | Gauge Score | **Steady Style (Default)** | Regime Style (Optional) | Strike Posture |
|---|---:|---:|---:|---|
| Very Bearish | `< 0.75` | **`0.75Δ`** | `0.80Δ` | Deep ITM (6–9% ITM) or cash |
| Bearish | `0.75 – 1.49` | **`0.75Δ`** | `0.73Δ` | Moderately ITM (4–7% ITM) |
| Slightly Bearish | `1.50 – 2.49` | **`0.68Δ`** | `0.66Δ` | Slightly ITM (2–5% ITM) |
| Neutral | `2.50 – 3.49` | **`0.55Δ`** | `0.55Δ` | Near-ATM |
| Slightly Bullish | `3.50 – 4.49` | **`0.55Δ`** | `0.42Δ` | Near-ATM (Steady) / OTM (Regime) |
| Bullish | `4.50 – 5.24` | **`0.55Δ`** | `0.32Δ` | Near-ATM (Steady) / OTM (Regime) |
| Very Bullish | `>= 5.25` | **`0.55Δ`** | `0.28Δ` | Near-ATM (Steady) / OTM (Regime) |

*Why **Steady** is the default:* In 2024–2026 real OPRA data, pushing strikes OTM during bull months underperformed staying near-ATM (`Std 4.44%` vs. `3.43%`, `MaxDD -6.3%` vs. `-4.6%`, `Win 61.4%` vs. `69.0%`). Steady stays at `0.55Δ` in Normal/Bull markets and snaps defensively to `0.68Δ–0.75Δ` ITM when the market weakens.

---

### Step 2 — Sector Sentiment & Diversification (Live 11-SPDR ETF Engine)

- **Sector Diversification**: Every candidate gets both an overall `Rank` and a within-sector `SecRank` (`#1 in sector`). The **One per sector** view/portfolio holds at most 1 stock per S&P GICS sector.
- **Live Sector Sentiment (`site_job/daily_scan.py` → 11 SPDR Sector ETFs)**:
  - Tracks `XLK`, `XLF`, `XLE`, `XLV`, `XLI`, `XLY`, `XLC`, `XLP`, `XLB`, `XLU`, `XLRE` vs. `SPY`:
    - **3M Relative Strength Rank (`#1` to `#11`)**: `Leading` (Top 4), `Neutral` (Mid 3), `Lagging` (Bottom 4).
    - **Sector Trend**: `Bullish` (`> EMA50 & > EMA200`), `Neutral` (mixed), `Pullback` (`< EMA50 & < EMA200`).
  - Displayed directly on each sector chip (`#1 Bullish`, `#11 Pullback`, etc.) and in expanded row details.
  - **Empirical Finding (Real OPRA 2024–2026)**:
    - **Best setups**: Pullbacks in **Top-Tercile 3M Relative Strength (Leading) Sectors** (`+37.2%` ann, Sharpe `2.50`, `78.0%` win rate) where the sector itself has cooled off (`Neutral` or `Pullback`).
    - **Avoid**: Middle/neutral 3M RS sectors (`-2.3%` ann, Sharpe `-0.12`) and **"lone-wolf dips"** where a single stock falls while its sector ETF is extended above both EMA50 & EMA200 (`+0.7%` ann, Sharpe `0.04`).

---

### Step 3 — Universe & Expiry / Strike Selection

1. **Universe (Stage 1)**: **100 large, liquid U.S. equities** across all 11 S&P GICS sectors (`site_job/universe.py`) with active option chains.
2. **Expiry Selection**: Listed expiration closest to **14 calendar days (2-week sweet spot)**, strictly within **10 to 21 DTE**.
3. **Strike Selection**: Call option (within `±20%` of spot, midpoint `> $0.10`, `IV < 300%`) whose Black-Scholes `Delta` is closest to today's target Delta.
   - **Midpoint pricing**: `mid = (bid + ask) / 2` (falls back to `lastPrice` only if bid/ask is missing).

---

### Step 4 — Mandatory Binary Pass/Fail Gates (ALL Must Pass)

No heuristic `0–100` score is used for qualification (our real OPRA audit proved a weighted `0–100` score had no statistically significant monotonic edge: `Spearman rho = +0.057, p = 0.139`). Instead, every stock must pass **all 6 binary gates**:

| # | Gate | Exact Default Condition | Purpose |
|---|---|---|---|
| **1** | **No Earnings** | Next earnings date is known **and** `next_earnings > expiry` | Avoids binary overnight earnings gaps (unknown date fails) |
| **2** | **Option Liquidity** | `Open Interest >= 150` **and** `(Ask − Bid) / Mid <= 10.0%` | Minimizes bid/ask slippage on buy/write fills |
| **3** | **Option Volatility** | `Call IV >= 20.0%` **and** `Call IV > current VIX` | Ensures single-stock premium beats index vol (`IV <= VIX` was negative in real OPRA) |
| **4** | **Stock Volatility Ceiling** | `20-day Realized Vol (HV20) < 45.0%` | **#1 risk filter** — top-quintile `HV20` lost `-6.5%` ann ex-earnings |
| **5** | **Fundamental Quality (`>= 5/6`)** | Passes at least **5 of 6**:<br>• `P` Profitability: `ROE >= 12%` or `OpMargin >= 12%`<br>• `C` Cash Flow: `FCF > 0` *(or Net Income `> 0` for Financials/REITs)*<br>• `D` Balance Sheet: `D/E < 150%` *(relaxed for Financials/Utilities)*<br>• `G` Growth: `RevGrowth > 0%` or `FwdEPS > TrlEPS`<br>• `V` Margin of Safety: Analyst Target `>= +10%` above spot<br>• `R` Consensus Rating: `recommendationMean <= 2.5` (Buy/Outperform) | Keeps entries restricted to quality, growing businesses |
| **6** | **PEG (Tech & Growth Only)** | **`0 < PEG <= 2.5`** for `Information Technology`, `Communication Services`, and `Consumer Discretionary` **ONLY** | Prevents overpaying for bubble-priced tech/growth stocks; **`n/a` (not used)** for Financials, Energy, Healthcare, Industrials, Staples, Materials, Utilities, Real Estate |
| **7** | **Pullback Trigger** | • **`PASS_STRICT`**: `RSI(14) < 40`<br>• **`PASS_BROAD`**: `Spot < EMA(50)` **and** `RSI(14) < 45` | Core mean-reversion entry timing (`p = 0.014` in real OPRA) |

---

### Step 5 — Ranking, Human Sanity Check & Execution

1. **Ranking Order**: `PASS_STRICT` first, then `PASS_BROAD`. Within each tier, ranked strictly by **Risk-Adjusted Expected Value Yield**:
   $$\text{Yld/Vol} = \frac{\text{Delta} \times \text{Annualized ROI if Called}}{\text{HV20\%}}$$
   *(Note: Used strictly to order passing candidates — not a probability of profit.)*
2. **2-Minute Human Check (Finalists Only)**: Review the latest 5 news headlines for each finalist to verify the pullback is a temporary market/sector dip and **not** a broken thesis, guidance cut, or accounting/regulatory shock.
3. **Order Entry**: Simultaneous **Buy/Write net-debit limit order** at midpoint or better (`Net Debit = Stock Price − Call Midpoint`). No market orders; no margin.
4. **Position Sizing**: **Equal dollar risk per slot** (e.g., 1/10th of portfolio per position in whole 100-share lots). Never size by equal 1-contract lots (one `$500` stock equals ten `$50` stocks in risk).
5. **Exit / Expiration**: Hold to expiry (~14 days):
   - Closes **above strike** → called away at strike for max profit (`Call Premium + (Strike − Spot) + Dividends − $0.67/ctr`).
   - Closes **below strike** → shares remain uncalled (sell at close in paper portfolio, or repair by writing the next 14-day call).

---

## 3. Complete Empirical Backtest Summary (100% Real Alpaca SIP + OPRA Data)

**Dataset & Disclosures:**
- **Period**: March 2024 – November 2026 (33 monthly OPEX cycles, 22 liquid split-free stocks).
- **Pricing**: Real Alpaca SIP raw (unadjusted) 4:00 PM stock closes + real Alpaca OPRA executed option bars (`/v1beta1/options/bars`, `volume >= 10`), real historical ex-dividends, real earnings dates. Zero Black-Scholes synthetic option prices.
- **Slippage check**: Subtracting `-$0.05/sh` extra friction on every call credit reduced 21-DTE ATM mean return by only `0.033%` (`0.482%` → `0.449%`).
- **Audit limitation**: Fundamental Quality (`Fund6`) and `PEG` use current Yahoo Finance snapshots (point-in-time historical fundamentals are unavailable via Yahoo) and were not part of the historical OPRA backtest.

### A. DTE Sweet-Spot Sweep (`2,702` Real OPRA Trades — Strictly No-Earnings Pullbacks)
*Filter: `IV > VIX`, `HV20 < 45%`, `RSI(14) < 40`, `No Earnings`*

| DTE Bucket | N | Mean Ret% | Ann Ret% | Win% | Sharpe | Worst Trade |
|---|---:|---:|---:|---:|---:|---:|
| **2 weeks (14d)** | **70** | **+1.436%** | **+46.0%** | **78.6%** | **3.14** | **-5.8%** |
| **3 weeks (21d)** | **49** | **+1.520%** | **+30.0%** | **71.4%** | **2.16** | **-5.1%** |
| 4 weeks (28d) | 47 | +1.079% | +15.2% | 70.2% | 0.94 | -11.8% |
| 5 weeks (35d) | 42 | +1.787% | +20.3% | 73.8% | 1.54 | -7.7% |

### B. Full System Head-to-Head: Jeff Original vs. Audited Rules (14 DTE Real OPRA, No Earnings, `IV > VIX`)

| Strategy | N | Win% | Ann% | Std% | Sharpe | MaxDD% | Worst% | CVaR 5% | AvgWin% | AvgLoss% | PF | \$ / \$10k |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Jeff Original** (Fixed `%` Gauge, No Pullback/`HV20` Gate) | 490 | 61.4% | +10.4% | 4.44% | 0.43 | -6.3% | -27.7% | -11.2% | +3.24% | -4.19% | 1.23 | +\$37.2 |
| **Jeff Dip** (`RSI14<30 \| RSI2<30`, no `HV20` cap) | 168 | 70.2% | +15.0% | 3.14% | 0.87 | -8.1% | -13.8% | -8.4% | +2.22% | -3.45% | 1.52 | +\$53.0 |
| **Ours Broader** (`0.55/0.68Δ` + `Spot<EMA50` + `HV20<45%`) | 161 | 76.4% | +26.0% | 2.60% | 1.73 | -6.8% | -11.9% | -7.0% | +2.08% | -3.02% | 2.23 | +\$87.5 |
| **Ours Strict** (`0.55/0.68Δ` + `RSI14<40` + `HV20<45%`) | **71** | **83.1%** | **+47.6%** | **1.89%** | **4.03** | **-5.8%** | **-5.8%** | **-4.3%** | **+2.21%** | **-2.13%** | **5.11** | **+\$147.6** |
| **Ours Defensive** (`0.65Δ` ITM + `RSI14<40` + `HV20<45%`) | **72** | **86.1%** | **+38.7%** | **1.55%** | **4.11** | **-4.4%** | **-4.4%** | **-3.4%** | +1.78% | -2.10% | **5.26** | +\$124.0 |

### C. In-Sample vs. Out-of-Sample Stability (21 DTE Real OPRA ATM)
- **Unfiltered All ATM (`N=681`)**: IS (`2024-03..2025-07`) `+16.5%` ann → OOS (`2025-08..2026-11`) **`+0.1%` ann** (Sharpe `0.01`).
- **Strict Pullback (`IV>VIX`, `HV20<45%`, `RSI14<40`, `N=69`)**: IS **`+25.6%` ann** (Sharpe `2.62`) → OOS **`+29.3%` ann** (Sharpe `1.63`), Welch `t = +2.42` (`p = 0.0172`), Mann-Whitney `p = 0.0139`.
- **Broader Pullback (`Spot<EMA50`, `HV20<45%`, `N=163`)**: IS **`+13.3%` ann** (Sharpe `0.76`) → OOS **`+13.7%` ann** (Sharpe `0.76`).

### D. 120-Day Daily Swing Fibonacci Retracement Test (Real OPRA, `N = 681`)
- **All ATM (`N = 681`)**: `Shallow (<30%)` `+6.3%` ann | **`Fib 38.2% (30–45%)` `-0.2%` ann (trap!)** | `Fib 50% (45–57%)` `+7.8%` ann | **`Fib 61.8% OTE (57–72%)` `+30.1%` ann, Win `78.3%`, Sharpe `1.82`, Worst `-9.9%`** | `Deep 78.6%+ (>=72%)` `+15.8%` ann.
- **Stacked on Verified Pullbacks (`IV > VIX`, `HV20 < 45%`, `RSI(14) < 40`)**:
  - `RSI(14) < 40` alone (`N=69`): Win `69.6%`, `+28.1%` ann, Sharpe `1.79`, Worst `-7.6%`.
  - **`RSI(14) < 40` + `120d Fib >= 57%` (`N=47`)**: **Win `74.5%`, `+40.1%` ann, Sharpe `2.61`, Worst `-5.1%`**.

### E. Factor Confound Findings (What Works vs. What Does NOT)
- **Works**: `RSI(14) < 40` pullback, `120d Fib >= 57%` (61.8% OTE/deep), `HV20 < 45%` ceiling (top quintile lost `-6.5%` ann ex-earnings), `Call IV > VIX` (`IV <= VIX` was `-0.018%`/cycle), 14 DTE duration, Leading 3M RS sectors (`+37.2%` ann), equal-dollar sizing.
- **Does NOT Work**: Heuristic `0–100` composite score (`p = 0.139`), shallow `38.2%` Fib pullbacks (`-0.2%` to `-7.0%` ann), naive ATM dividend capture (`+3.5%` vs. `+10.5%` ann), `IV/HV` alone outside earnings windows (`+3.4%` vs. `+3.5%` ann), pushing strikes OTM in bull markets, lone-wolf dips in extended sectors (`+0.7%` ann).

---

## 4. Tunable Knobs & Checkboxes (Live on https://csp-nirvana.vercel.app/cc-scanner)

Every control below re-evaluates all 100 stocks live in the browser without needing a new scan (paper portfolios always stay locked to the default rules).

### A. Strike Posture Knobs (Top Regime Card)
| Control | Options / Range | Default | What It Tunes |
|---|---|---|---|
| **Strike Style** | `Steady` / `Regime` / `Custom` | **`Steady`** | `Steady` keeps `0.55Δ` in neutral/bull and shifts to `0.68–0.75Δ` in bear. `Regime` moves OTM (`0.28–0.42Δ`) in bull markets. `Custom` unlocks a manual Delta slider (`0.20` – `0.85`). |

### B. Dropdown & Numeric Knobs (*Filters and parameters*)
| Control | Options / Range | Default | Effect of Tuning |
|---|---|---|---|
| **Sectors (11 chips)** | Toggle any of 11 S&P sectors (`all` / `none`) | All 11 ON | Restrict to Leading sectors or exclude sectors you don't want exposure to. |
| **Show** | `Passing picks only` / `Passing and near misses` / `All 100 stocks` | `Passing picks only` | Inspect stocks missing just 1 gate (`NEAR_MISS`) or browse all 100. |
| **Sector view** | `All candidates, ranked` / `One per sector` / `Grouped by sector` | `All candidates, ranked` | Enforces 1-per-sector diversification or compares within each sector. |
| **Pullback needed** | `Strict or broad` / `Strict only` / `Not required` | `Strict or broad` | Switch to `Strict only` for highest Sharpe (`RSI < 40` only). |
| **Strict pullback: RSI(14) below** | `10` – `70` | **`40`** | Lower (`30–35`) = deeper oversold bounces, fewer trades. |
| **Max 20-day volatility %** | `10` – `150` | **`45`** | Hard ceiling on realized volatility. Lower (`35`) = calmer names; raising above `50` re-introduces tail losses. |
| **Min quality score (of 6)** | `0` – `6` | **`5`** | Raise to `6` for spotless fundamentals; lower to `4` if you want more candidates. |
| **Max PEG (Tech & Growth only)** | `0.5` – `10.0` | **`2.5`** | Applies **only** to Info Tech, Comm Services, Consumer Discretionary. Lower (`1.5–2.0`) for stricter growth-at-a-reasonable-price. |
| **Max option spread %** | `1` – `100` | **`10`** | Maximum `(Ask − Bid) / Midpoint` %. Lower (`5%`) for ultra-tight fills. |
| **Min open interest** | `0` – `5000` | **`150`** | Minimum contracts at chosen strike. Raise (`500+`) for large orders. |
| **Min implied volatility %** | `0` – `100` | **`20`** | Absolute IV floor regardless of VIX. |

### C. Checkboxes (All 12 Selection Criteria Available as Live Binary Toggles)
| Checkbox | Default | What It Does | When to Toggle |
|---|:---:|---|---|
| **No earnings before expiry** | **ON** | Blocks stocks with earnings on/before expiry (or unknown earnings date). | Keep **ON** for smooth income; turn OFF only if intentionally harvesting pre-earnings IV crush. |
| **Option liquidity (min OI & max spread)** | **ON** | Enforces `OI >= 150` and `spread <= 10%` of midpoint. | Keep **ON** for live trading; turn OFF only to inspect illiquid names. |
| **Option volatility above VIX** | **ON** | Requires `Call IV > current VIX`. | Keep **ON** (stocks below VIX had negative expectancy). |
| **Max 20-day stock volatility (< 45%)** | **ON** | Hard ceiling on realized volatility (`HV20 < 45%`). | Keep **ON** (#1 risk filter; `HV20 >= 45%` lost `-6.5%` ann ex-earnings). |
| **Fundamental quality score (min of 6)** | **ON** | Requires `Fund6 >= 5/6` (Profitability, FCF, Debt, Growth, Upside, Buy rating). | Keep **ON** to avoid value traps. |
| **PEG cap (Tech & Growth only)** | **ON** | Enforces `0 < PEG <= 2.5` for Info Tech, Comm Services, Consumer Discretionary only. | Keep **ON** to avoid overpriced growth bubbles. |
| **120d Fib retracement >= 57% (61.8% OTE / deep)** | OFF | Requires a 6-month swing retracement of at least `57%` (`61.8% OTE` or deeper). | Turn **ON** for highest-conviction setups (`+40.1%` ann, Sh `2.61`, Worst `-5.1%` in real OPRA). |
| **Leading sectors only (top 4 3M RS vs SPY)** | OFF | Restricts to the top 4 SPDR sectors by 3-month relative strength vs. SPY. | Turn **ON** to focus strictly on institutional leadership sectors (`+37.2%` ann, Sh `2.50`). |
| **Skip lone-wolf dips (sector > EMA50 & EMA200)** | OFF | Excludes pullbacks in sectors whose ETF is extended above both EMA50 & EMA200. | Turn **ON** to avoid company-specific laggards (`+0.7%` ann in real OPRA). |
| **Green days only (up today)** | OFF | Requires `1-day change > 0%` (stock is green today). | Turn **ON** to wait for the first bounce day instead of catching a falling knife. |
| **Green day + Vol > 3d avg** | OFF | Requires `1-day change > 0%` **and** today's volume `> avg(prior 3 days' volume)`. | Optional high-conviction bounce confirmation on pullbacks (real OPRA: `14d` `82.4%` win / `+40.9%` ann / `N=17`; `21d` `88.6%` win / `+28.7%` ann / `N=35`; small sample, not for unfiltered stocks). |
| **Hide stocks with wide option spreads** | OFF | Excludes Tier-B tickers historically prone to wider spreads. | Turn **ON** if trading larger size or wanting instant midpoint fills. |
| **Hide stocks with monthly options only** | OFF | Excludes stocks without weekly expirations. | Turn **ON** if you only want weekly-optionable names. |
| **Reset to the default rules** | Button | Restores all thresholds & checkboxes to the audited defaults. | Quick reset after experimenting. |

---

## 5. Exact Formulas & Calculations (Auditable Reference)

Every number displayed on https://csp-nirvana.vercel.app/cc-scanner is computed causally using these exact formulas (per 1 contract = 100 shares, `$0.67` commission):

- **Call Midpoint**: $\text{Mid} = \frac{\text{Bid} + \text{Ask}}{2}$ (falls back to `lastPrice` only if Bid/Ask is 0).
- **Bid/Ask Spread %**: $\text{Spread\%} = \frac{\text{Ask} - \text{Bid}}{\text{Mid}} \times 100$
- **Net Investment (Capital at Risk / Max Loss)**:
  $$\text{NetInv} = (\text{Spot} - \text{Mid}) \times 100 + 0.67$$
- **Max Profit if Called at Expiry**:
  $$\text{MaxProfit} = (\text{Mid} \times 100 - 0.67) + (\text{Div} \times 100) + (\text{Strike} - \text{Spot}) \times 100$$
  *(where `Div` is included only if an announced ex-dividend date falls strictly between `as_of` and `expiry`)*
- **Return if Called & Annualized ROI**:
  $$\text{Ret\%} = \frac{\text{MaxProfit}}{\text{NetInv}} \times 100, \qquad \text{AROI\%} = \text{Ret\%} \times \frac{365}{\text{DTE}}$$
- **Ranking Score (`Yld/Vol`)**:
  $$\text{Yld/Vol} = \frac{\text{Delta} \times \text{AROI\%}}{\text{HV20\%}}$$
- **Breakeven & Downside Cushion**:
  $$\text{Breakeven} = \text{Spot} - \text{Mid} - \text{Div}, \qquad \text{Cushion\%} = \frac{\text{Mid}}{\text{Spot}} \times 100$$
- **20-Day Realized Volatility (`HV20%`)**: $\text{std}\!\left(\ln\frac{C_t}{C_{t-1}},\; 20\right) \times \sqrt{252} \times 100$
- **120-Day Daily Swing Fib Retracement (`fib120%`)**:
  $$\text{Fib120\%} = \frac{\text{High}_{120} - \text{Spot}}{\text{High}_{120} - \text{Low}_{120}} \times 100$$
- **3-Month Sector Relative Strength (`RS 3M`)**:
  $$\text{RS}_{3\text{M}} = \left(\frac{\text{ETF}_t}{\text{ETF}_{t-63}} - 1\right) - \left(\frac{\text{SPY}_t}{\text{SPY}_{t-63}} - 1\right)$$

---

## 6. Live Position Management, Rolling & Repair Playbook

*(Note: The website's automated paper portfolios mechanically hold every trade to expiry with no rolls so the baseline record is 100% rules-based. For live discretionary execution, follow these 4 scenarios:)*

1. **Scenario A — Closes ITM at Expiry (Assigned)**:
   - Shares are called away at the strike for max profit. Cash settles and returns to T-bills/money market until the next qualifying pullback.
2. **Scenario B — Closes OTM at Expiry (Shares Kept / Underwater)**:
   - **Check thesis first**: If the company had a fundamental break (guidance cut, fraud, M&A collapse), exit the shares rather than "hoping" back to breakeven.
   - **Repair roll (if thesis intact)**: Wait for a green bounce day, then sell the next **14-DTE call** (`~0.50Δ` or near your net cost basis) so cumulative call credits reduce your breakeven. Avoid selling calls far below your net cost basis unless you intentionally want to exit.
3. **Scenario C — Early Assignment Before Ex-Dividend**:
   - On the trading day prior to an ex-dividend date, check the **remaining extrinsic (time) value** in your short call:
     - If `Remaining Time Value < Dividend Amount`, expect early assignment (the call buyer exercises to capture the dividend). You keep the full option premium + intrinsic gain immediately at a higher annualized ROI.
4. **Scenario D — Early Profit Take (Optional)**:
   - If the call decays to `<= $0.10` (or `>= 85%` of max profit) with `<= 3 DTE` remaining, you can buy-to-close the call and sell the shares (or let it expire) to eliminate weekend gap risk and recycle capital early.

---

## 7. Portfolio Risk Management & Account Setup

- **Equal Dollar Sizing**: Allocate **10% of portfolio per slot** (up to 10 concurrent positions), rounded down to whole 100-share lots. Never size by fixed 1-contract lots across wildly different share prices.
- **Sector Diversification**: Maximum **1 position per S&P GICS sector** (use *One per sector* view) to prevent correlated sector drawdowns.
- **No Margin**: 100% cash-secured Buy/Write orders only. Idle cash stays in 13-week T-bills or a money-market sweep fund.
- **Tax Efficiency (IRA Preferred)**: Because 14-DTE covered calls frequently generate short-term capital gains and non-qualified call-aways, a **Traditional or Roth IRA** avoids short-term tax drag (Jeff Partlow's Edge #11).

---

## 8. Daily 10-Minute Live Trading Routine

1. **Check Market Gauge** (after 4:10 PM ET close or next morning after 10:00 AM ET once live spreads tighten): Note the regime and target Delta (`0.55Δ` normal, `0.68–0.75Δ` bearish).
2. **Review Passing Picks**: Start with default rules on https://csp-nirvana.vercel.app/cc-scanner (`PASS_STRICT` first). Optionally toggle **`120d Fib >= 57%`**, **`Leading sectors only`**, **`Skip lone-wolf dips`**, or **`Green days only`** to focus on the highest-conviction setups.
3. **2-Minute Human Check**: Click each finalist row to inspect `FundFlags`, `PEG`, `120d Fib`, `Sector sentiment`, and check the latest 5 news headlines (confirm temporary dip, not broken thesis).
4. **Verify Live Quotes & Enter Limit Order**: Check live Bid/Ask in your brokerage (Yahoo Finance is 15-min delayed). Enter a **simultaneous Buy/Write net-debit limit order** at or slightly better than midpoint. If it does not fill, walk away — never chase with market orders.
5. **Log the Trade**: Record entry date, shares, stock price, strike, expiry, call credit, IV, VIX, and regime in your trade log (`trade_logger.py`) so realized AROI and win rate stay auditable.

---

## 9. Known Risks, Failure Modes & Audit Limitations

- **Uncapped Downside Risk**: A covered call only cushions a fall by the call premium (`~2%–5%`). A sudden `-20%` gap-down hits the stock holder directly. Strict `HV20 < 45%`, `No Earnings`, and `14 DTE` shrink this tail (`-5.1%` to `-5.8%` worst in 2024–2026 OPRA), but cannot eliminate black-swan gaps.
- **Prolonged Bear Market Risk**: Our real OPRA dataset (Mar 2024 – Nov 2026) included sharp pullbacks (Apr 2025, late 2026) but **no multi-quarter 2008/2022 bear market**. In a sustained bear market, the Market Gauge (`< 1.50`) forces `0.75Δ` ITM strikes or cash.
- **Unbacktested Fundamental Filters**: `Fund6` (ROE, FCF, D/E, growth, analyst target/rating) and `PEG` rely on current Yahoo Finance snapshots (point-in-time historical fundamentals are unavailable via Yahoo) and are **not** historically backtested — treat them as common-sense quality guardrails, not proven statistical alpha.
- **Data Source Limits**: Yahoo Finance option quotes are 15-minute delayed and can be empty right after the 9:30 AM open; the automated daily scan runs after the 4:10 PM ET close (`daily-scan.yml`). Always verify live quotes, earnings dates, and ex-dividend dates in your broker before trading.
