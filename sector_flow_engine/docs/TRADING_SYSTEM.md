# Sector Flow Trading System

A strictly causal, rules-based ETF rotation trading system powered by the unified **4-Pillar Causal M9** engine (`src/sector_flow_engine/trading_system.py`).

---

## 1. Trading Rules (Zero Look-Ahead)

1. **Execution Lag:** Signals are computed at the completed daily close of day $t$ (guarded by the `16:05 ET` cutoff) and executed on day $t+1$ with `5 bps` per side transaction costs modeled.
2. **Rebalance Cadence:** Every **10 trading days** (bi-weekly) by default (`--rebalance-days 10`).
3. **Macro Regime Gate (`SPY` vs. `200-SMA`):**
   - **RISK-ON (`SPY > 200-SMA`):** Up to `100%` long across the **Top 3 Tier-1 sectors** (`M9 >= +0.15` AND sector `Close > 200-SMA`), weighted by **inverse 20-day realized volatility**. Unused slots stay in Cash (`0%` modeled return in backtest).
   - **RISK-OFF (`SPY <= 200-SMA`):**
     - `long_only` *(Recommended Default)*: Caps long exposure at `50%` (only Tier-1 sectors above their `200-SMA`); remainder sits in Cash / T-Bills.
     - `long_short` *(Optional Risk-Off Hedge)*: Adds up to `40%` inverse-vol short exposure in the **Bottom 2 Tier-3 outflow sectors** (`M9 <= -0.10` AND sector `Close < 200-SMA`).
4. **Anti-Churn Hysteresis Buffer:** Existing long positions are held as long as `M9 >= 0.00`, `Close > 200-SMA`, and rank `<= 4`.
5. **Portfolio Volatility Cap:** Scales gross exposure down proportionally if trailing 20-day annualized portfolio volatility exceeds `15%`.
6. **Per-Position Stop-Loss Guidance (Live Blotter):**
   - Longs: `max(Close − 2.5 × ATR14, 0.99 × 200-SMA)`
   - Shorts: `min(Close + 2.5 × ATR14, 1.01 × 200-SMA)`

---

## 2. Verified 15-Year Strictly Causal Backtest (`2011-01-13` → `2026-12-10`)

*Parameters: 10-day rebalance, 5 bps/side cost, 15% vol cap, 0% interest credited on cash.*

| Strategy | CAGR | Ann. Vol | Sharpe | Sortino | Max Drawdown | Calmar | Avg Exposure |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **M9 Long-Only (Defensive Cash)** | **9.88%** | **12.38%** | 0.64 | **0.83** | **-17.69%** | **0.56** | 81.8% |
| **M9 Long/Short (Risk-Off Hedge)** | 8.49% | 12.51% | 0.52 | 0.69 | -24.41% | 0.35 | 86.6% |
| **SPY Buy & Hold** | 13.26% | 17.09% | 0.66 | 0.81 | -33.72% | 0.39 | 100.0% |

### Sub-Period Breakdown (CAGR / MaxDD)
- **2011–2015:** Long-Only `+6.4%` (`-17.7%` DD) vs. SPY `+12.1%` (`-18.6%` DD)
- **2016–2020:** Long-Only `+7.5%` (`-16.3%` DD) vs. SPY `+15.1%` (`-33.7%` DD)
- **2021–2026:** Long-Only **`+15.0%`** (**`-12.5%` DD**) | Long/Short **`+15.2%`** (**`-11.7%` DD**) vs. SPY `+12.7%` (`-24.5%` DD)
- **2022 Bear Market:** Long-Only **`-7.9%`** (**`-8.7%` DD**) | Long/Short **`-7.1%`** (**`-7.9%` DD**) vs. SPY `-18.2%` (`-24.5%` DD)

> **Key Takeaway:** `long_only` cuts SPY's max drawdown nearly in **half** (`-17.7%` vs. `-33.7%`) with superior Calmar (`0.56` vs. `0.39`) and Sortino (`0.83` vs. `0.81`), and outperformed SPY in both return and drawdown over the modern `2021–2026` cycle. Shorting in `long_short` helps in protracted bear markets (2022) but drags during rapid V-bottoms (2018, 2020).

---

## 3. CLI Usage

```bash
# Run the 15-year causal backtest & generate equity/drawdown chart
python scripts/run_backtest.py

# Generate live trade blotter for your account size
python scripts/generate_trade_plan.py --capital 100000 --mode long_only
python scripts/generate_trade_plan.py --capital 100000 --mode long_short
```
