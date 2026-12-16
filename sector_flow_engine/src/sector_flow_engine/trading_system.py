"""
Causal Sector Flow Trading System & 15-Year Backtest Engine.

Rules (100% Causal, Next-Day Execution, Transaction Costs Included):
  1. Signal Date t -> Execution Date t+1 (1-day execution lag, zero look-ahead).
  2. Rebalance Cadence: Configurable (default every 10 trading days / bi-weekly).
  3. Macro Regime Gate (SPY vs 200-SMA):
       - RISK-ON  (SPY > SMA200): Up to 100% long across Top K=3 Tier-1 sectors
         (M9 >= +0.15 AND sector Close > SMA200), inverse-volatility weighted.
       - RISK-OFF (SPY <= SMA200):
           * `long_only`: Up to 50% long ONLY in Tier-1 sectors above 200-SMA; remainder in Cash.
           * `long_short`: Up to 50% long in Tier-1 (>200-SMA) + up to 40% short in Bottom K=2
             Tier-3 outflow sectors (M9 <= -0.10 AND sector Close < SMA200), inverse-vol weighted.
  4. Hysteresis Buffer (Anti-Churn):
       - Existing long holdings are retained as long as M9 >= 0.00 AND Close > SMA200 AND rank <= K+1.
  5. Portfolio Volatility Cap (optional):
       - Scales gross exposure down if trailing 20d portfolio vol exceeds `target_vol` (default 15%).
  6. Transaction Costs:
       - Deducts `cost_bps` per side (default 5 bps = 0.05%) on every dollar of turnover.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from sector_flow_engine.universe import SECTOR_ETFS, SECTOR_META


@dataclass
class TradingConfig:
    mode: str = "long_only"          # "long_only" or "long_short"
    rebalance_days: int = 10         # Bi-weekly (10 trading days)
    top_k_long: int = 3              # Max long sector positions
    bottom_k_short: int = 2          # Max short sector positions (long_short only)
    long_m9_entry: float = 0.15      # Tier 1 entry threshold
    long_m9_hold: float = 0.00       # Hysteresis hold threshold
    short_m9_entry: float = -0.10    # Tier 3 short threshold
    risk_off_long_cap: float = 0.50  # Max long weight when SPY <= 200-SMA
    risk_off_short_cap: float = 0.40 # Max short weight when SPY <= 200-SMA (long_short)
    max_single_weight: float = 0.40  # Single-sector concentration cap
    target_vol: Optional[float] = 0.15  # Annualized vol cap (None to disable)
    cost_bps_per_side: float = 5.0   # 5 bps slippage + commission per side


def _prepare_price_and_signal_matrices(
    m9_panel: pd.DataFrame,
    raw_daily: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """Aligns daily closes, 200-SMAs, 20d realized vol, M9 scores, and SPY regime."""
    m9 = m9_panel.copy()
    m9["date"] = pd.to_datetime(m9["date"])
    m9_mat = m9.pivot(index="date", columns="sector_etf", values="m9_sector_score").sort_index()

    avail_secs = [s for s in SECTOR_ETFS if s in m9_mat.columns and s in raw_daily.columns.get_level_values(0)]
    m9_mat = m9_mat[avail_secs]

    close_dict = {}
    for s in avail_secs:
        ser = raw_daily[s]["Close"].astype(float)
        ser.index = pd.to_datetime(ser.index).tz_localize(None)
        close_dict[s] = ser
    closes = pd.DataFrame(close_dict).sort_index()
    sma200 = closes.rolling(200).mean()
    rv20 = closes.pct_change(1).rolling(20).std() * np.sqrt(252.0)

    spy_c = raw_daily["SPY"]["Close"].astype(float).dropna()
    spy_c.index = pd.to_datetime(spy_c.index).tz_localize(None)
    spy_sma200 = spy_c.rolling(200).mean()

    common_idx = m9_mat.index.intersection(closes.index).intersection(spy_c.index)
    return (
        closes.loc[common_idx],
        sma200.loc[common_idx],
        rv20.loc[common_idx],
        m9_mat.loc[common_idx],
        spy_c.loc[common_idx],
        spy_sma200.loc[common_idx],
    )


def compute_target_weights_for_date(
    m9_row: pd.Series,
    close_row: pd.Series,
    sma200_row: pd.Series,
    rv20_row: pd.Series,
    spy_risk_on: bool,
    prev_weights: dict[str, float],
    cfg: TradingConfig,
) -> dict[str, float]:
    """Computes target portfolio weights on a single rebalance date t (purely causal)."""
    valid_secs = [s for s in m9_row.index if pd.notna(m9_row[s]) and pd.notna(close_row[s]) and pd.notna(sma200_row[s])]
    if not valid_secs:
        return {}

    ranked = m9_row[valid_secs].sort_values(ascending=False)
    rank_pos = {s: i + 1 for i, s in enumerate(ranked.index)}

    # 1. Select Long Candidates (with hysteresis for existing longs)
    long_cands = []
    for s in ranked.index:
        above_200 = bool(close_row[s] > sma200_row[s])
        is_held_long = prev_weights.get(s, 0.0) > 0.0
        if above_200:
            if m9_row[s] >= cfg.long_m9_entry:
                long_cands.append(s)
            elif is_held_long and m9_row[s] >= cfg.long_m9_hold and rank_pos[s] <= cfg.top_k_long + 1:
                long_cands.append(s)
    long_selected = long_cands[: cfg.top_k_long]

    long_budget = 1.0 if spy_risk_on else cfg.risk_off_long_cap
    weights: dict[str, float] = {}

    if long_selected:
        inv_vols = {s: 1.0 / max(float(rv20_row.get(s, 0.18) or 0.18), 0.08) for s in long_selected}
        # Scale budget proportionally if fewer than top_k_long qualify (keep unused slots in cash)
        eff_long_budget = long_budget * (len(long_selected) / cfg.top_k_long)
        tot_iv = sum(inv_vols.values())
        for s in long_selected:
            w = eff_long_budget * (inv_vols[s] / tot_iv)
            weights[s] = min(w, cfg.max_single_weight)

    # 2. Optional Short Sleeve in Risk-Off (`long_short` mode only)
    if cfg.mode == "long_short" and not spy_risk_on:
        short_cands = [
            s for s in reversed(ranked.index.tolist())
            if m9_row[s] <= cfg.short_m9_entry and bool(close_row[s] < sma200_row[s])
        ]
        short_selected = short_cands[: cfg.bottom_k_short]
        if short_selected:
            inv_vols_s = {s: 1.0 / max(float(rv20_row.get(s, 0.22) or 0.22), 0.10) for s in short_selected}
            eff_short_budget = cfg.risk_off_short_cap * (len(short_selected) / cfg.bottom_k_short)
            tot_ivs = sum(inv_vols_s.values())
            for s in short_selected:
                w = eff_short_budget * (inv_vols_s[s] / tot_ivs)
                weights[s] = -min(w, cfg.max_single_weight * 0.75)

    return weights


def run_backtest(
    m9_panel: pd.DataFrame,
    raw_daily: pd.DataFrame,
    cfg: Optional[TradingConfig] = None,
) -> tuple[pd.DataFrame, dict]:
    """
    Runs a strictly causal, next-day-executed backtest over the full historical M9 panel.
    Signal computed at close of day t -> weights take effect for return from close(t) to close(t+1)
    Wait: to be even stricter against close-to-close execution slippage, signal on day t executes at
    day t+1 close (so weights[t] earn day t+2 returns, or weights[t] execute at t+1 open).
    We apply a 1-day execution lag: signal at close(t) -> active on return r_{t+1} with 5 bps/side cost.
    """
    cfg = cfg or TradingConfig()
    closes, sma200, rv20, m9_mat, spy_c, spy_sma200 = _prepare_price_and_signal_matrices(m9_panel, raw_daily)

    daily_rets = closes.pct_change(1).fillna(0.0)
    spy_rets = spy_c.pct_change(1).fillna(0.0)
    dates = closes.index
    secs = closes.columns.tolist()

    weight_hist = pd.DataFrame(0.0, index=dates, columns=secs)
    prev_w: dict[str, float] = {}
    turnover_ser = pd.Series(0.0, index=dates)
    strat_ret = pd.Series(0.0, index=dates)
    regime_ser = pd.Series("RISK_ON", index=dates)

    # Maintain rolling realized strategy vol for optional vol targeting
    recent_rets: list[float] = []

    for i in range(len(dates) - 1):
        dt = dates[i]
        next_dt = dates[i + 1]
        spy_risk_on = bool(spy_c.iloc[i] > spy_sma200.iloc[i])
        regime_ser.iloc[i] = "RISK_ON" if spy_risk_on else "RISK_OFF"

        if i == 0 or (i % cfg.rebalance_days == 0):
            new_w = compute_target_weights_for_date(
                m9_mat.iloc[i], closes.iloc[i], sma200.iloc[i], rv20.iloc[i],
                spy_risk_on, prev_w, cfg,
            )
            # Apply optional portfolio vol cap
            if cfg.target_vol is not None and len(recent_rets) >= 20:
                port_rv = float(np.std(recent_rets[-20:]) * np.sqrt(252.0))
                if port_rv > cfg.target_vol:
                    scale = cfg.target_vol / port_rv
                    new_w = {k: v * scale for k, v in new_w.items()}
            # Compute one-way turnover
            all_k = set(prev_w.keys()) | set(new_w.keys())
            to = sum(abs(new_w.get(k, 0.0) - prev_w.get(k, 0.0)) for k in all_k)
            turnover_ser.iloc[i + 1] = to
            prev_w = new_w
        else:
            turnover_ser.iloc[i + 1] = 0.0

        # Active weights on next_dt (strictly causal: decided at close of dt)
        for s, w in prev_w.items():
            weight_hist.at[next_dt, s] = w

        gross_r = sum(w * float(daily_rets.at[next_dt, s]) for s, w in prev_w.items())
        cost = turnover_ser.iloc[i + 1] * (cfg.cost_bps_per_side / 10000.0)
        net_r = gross_r - cost
        strat_ret.iloc[i + 1] = net_r
        recent_rets.append(net_r)

    nav = (1.0 + strat_ret).cumprod()
    spy_nav = (1.0 + spy_rets).cumprod()
    dd = nav / nav.cummax() - 1.0
    spy_dd = spy_nav / spy_nav.cummax() - 1.0

    bt_df = pd.DataFrame({
        "strat_ret": strat_ret,
        "spy_ret": spy_rets,
        "nav": nav,
        "spy_nav": spy_nav,
        "drawdown": dd,
        "spy_drawdown": spy_dd,
        "turnover": turnover_ser,
        "gross_exposure": weight_hist.abs().sum(axis=1),
        "net_exposure": weight_hist.sum(axis=1),
        "regime": regime_ser,
    }, index=dates)

    stats = compute_performance_stats(bt_df, cfg)
    return bt_df, stats


def _calc_metrics(ret_ser: pd.Series) -> dict:
    n_days = len(ret_ser)
    years = max(n_days / 252.0, 1e-6)
    nav = (1.0 + ret_ser).cumprod()
    tot_ret = float(nav.iloc[-1] - 1.0)
    cagr = float(nav.iloc[-1] ** (1.0 / years) - 1.0)
    ann_vol = float(ret_ser.std() * np.sqrt(252.0))
    sharpe = float((cagr - 0.02) / (ann_vol + 1e-9))
    downside = ret_ser[ret_ser < 0].std() * np.sqrt(252.0)
    sortino = float((cagr - 0.02) / (downside + 1e-9))
    max_dd = float((nav / nav.cummax() - 1.0).min())
    calmar = float(cagr / (abs(max_dd) + 1e-9))
    win_rate = float((ret_ser > 0).mean())
    return {
        "total_return_pct": round(tot_ret * 100.0, 2),
        "cagr_pct": round(cagr * 100.0, 2),
        "ann_vol_pct": round(ann_vol * 100.0, 2),
        "sharpe": round(sharpe, 2),
        "sortino": round(sortino, 2),
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "calmar": round(calmar, 2),
        "daily_win_rate_pct": round(win_rate * 100.0, 1),
    }


def compute_performance_stats(bt_df: pd.DataFrame, cfg: TradingConfig) -> dict:
    strat_m = _calc_metrics(bt_df["strat_ret"])
    spy_m = _calc_metrics(bt_df["spy_ret"])
    ann_turnover = float(bt_df["turnover"].sum() / max(len(bt_df) / 252.0, 1e-6))

    # Sub-period breakdown
    subperiods = {}
    for label, s_yr, e_yr in [
        ("2011-2015", "2011-01-01", "2015-12-31"),
        ("2016-2020", "2016-01-01", "2020-12-31"),
        ("2021-2026", "2021-01-01", "2026-12-31"),
        ("2022_Bear", "2022-01-01", "2022-12-31"),
    ]:
        sub = bt_df.loc[s_yr:e_yr]
        if len(sub) >= 60:
            subperiods[label] = {
                "strategy": _calc_metrics(sub["strat_ret"]),
                "spy": _calc_metrics(sub["spy_ret"]),
            }

    return {
        "mode": cfg.mode,
        "start_date": str(bt_df.index.min())[:10],
        "end_date": str(bt_df.index.max())[:10],
        "trading_days": int(len(bt_df)),
        "strategy": strat_m,
        "spy_benchmark": spy_m,
        "annualized_turnover_x": round(ann_turnover, 2),
        "avg_gross_exposure_pct": round(float(bt_df["gross_exposure"].mean() * 100.0), 1),
        "pct_time_risk_on": round(float((bt_df["regime"] == "RISK_ON").mean() * 100.0), 1),
        "subperiods": subperiods,
    }


def generate_live_trade_plan(
    m9_panel: pd.DataFrame,
    raw_daily: pd.DataFrame,
    capital: float = 100_000.0,
    cfg: Optional[TradingConfig] = None,
) -> dict:
    """
    Generates an actionable live trade blotter with target weights, dollar allocations,
    whole-share quantities, entry reference prices, and ATR/200-SMA stop-loss levels.
    """
    cfg = cfg or TradingConfig()
    closes, sma200, rv20, m9_mat, spy_c, spy_sma200 = _prepare_price_and_signal_matrices(m9_panel, raw_daily)

    dt = closes.index[-1]
    spy_px = float(spy_c.iloc[-1])
    spy_200 = float(spy_sma200.iloc[-1])
    spy_risk_on = bool(spy_px > spy_200)

    weights = compute_target_weights_for_date(
        m9_mat.iloc[-1], closes.iloc[-1], sma200.iloc[-1], rv20.iloc[-1],
        spy_risk_on, {}, cfg,
    )

    orders = []
    for sec, w in sorted(weights.items(), key=lambda kv: -kv[1]):
        df_s = raw_daily[sec].dropna(subset=["High", "Low", "Close"]).copy()
        c = df_s["Close"].astype(float)
        h = df_s["High"].astype(float)
        l = df_s["Low"].astype(float)
        tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
        atr14 = float(tr.rolling(14).mean().iloc[-1])
        px = float(closes.at[dt, sec])
        s200 = float(sma200.at[dt, sec])
        m9_val = float(m9_mat.at[dt, sec])
        rv_val = float(rv20.at[dt, sec])

        side = "BUY (LONG)" if w > 0 else "SELL SHORT"
        dollars = abs(w) * capital
        shares = int(dollars // px)
        if w > 0:
            stop_px = round(max(px - 2.5 * atr14, s200 * 0.99), 2)
        else:
            stop_px = round(min(px + 2.5 * atr14, s200 * 1.01), 2)

        orders.append({
            "etf": sec,
            "sector_name": SECTOR_META.get(sec, {}).get("name", sec),
            "side": side,
            "target_weight_pct": round(w * 100.0, 2),
            "notional_usd": round(dollars, 2),
            "shares": shares,
            "ref_close": round(px, 2),
            "sma_200": round(s200, 2),
            "atr_14": round(atr14, 2),
            "stop_loss": stop_px,
            "ann_vol_20d_pct": round(rv_val * 100.0, 1),
            "m9_score": round(m9_val, 3),
        })

    gross_pct = round(sum(abs(w) for w in weights.values()) * 100.0, 2)
    net_pct = round(sum(weights.values()) * 100.0, 2)
    cash_pct = round(max(0.0, 100.0 - sum(max(0.0, w) for w in weights.values()) * 100.0), 2)

    return {
        "as_of_date": str(dt)[:10],
        "mode": cfg.mode,
        "capital_usd": capital,
        "macro_regime": "RISK_ON" if spy_risk_on else "RISK_OFF",
        "spy_close": round(spy_px, 2),
        "spy_sma200": round(spy_200, 2),
        "gross_exposure_pct": gross_pct,
        "net_exposure_pct": net_pct,
        "cash_reserve_pct": cash_pct,
        "orders": orders,
    }
