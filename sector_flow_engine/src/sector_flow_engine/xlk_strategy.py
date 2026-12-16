"""
XLK Dual-Flow Shield Strategy (XLK <-> XLP / Cash Defensive Toggle).

A low-turnover (~1 switch/year), 100% causal single-sector strategy for XLK:
  - Default State: 100% Long XLK (captures secular tech compounding without whipsaw).
  - Defensive Exit (Switch to XLP or Cash):
      XLK Close < 200-SMA  AND  20D Net Flow < 0  AND  60D Net Flow < 0
  - Fast V-Bottom Re-Entry (Back to 100% Long XLK):
      XLK Close > 200-SMA  OR  (20D Net Flow > 0  AND  XLK Close > 20-EMA)

All signals on day t execute on day t+1 with 5 bps/side transaction costs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

from sector_flow_engine.flow_features import compute_daily_institutional_features


@dataclass
class XLKStrategyConfig:
    defensive_asset: str = "XLP"   # "XLP", "XLP_50_CASH_50", or "CASH"
    cost_bps_per_side: float = 5.0


def build_xlk_signal_frame(raw_daily: pd.DataFrame, m9_panel: pd.DataFrame) -> pd.DataFrame:
    """Builds the causal daily feature & state table for XLK."""
    xlk = raw_daily["XLK"].dropna(subset=["Close", "Volume"]).copy()
    xlp = raw_daily["XLP"].dropna(subset=["Close", "Volume"]).copy()
    spy = raw_daily["SPY"].dropna(subset=["Close", "Volume"]).copy()
    for d in (xlk, xlp, spy):
        d.index = pd.to_datetime(d.index).tz_localize(None)

    feat = compute_daily_institutional_features(xlk, spy, spy)
    df = pd.DataFrame(index=xlk.index)
    df["close"] = xlk["Close"].astype(float)
    df["ret1"] = df["close"].pct_change(1).fillna(0.0)
    df["xlp_close"] = xlp["Close"].astype(float).reindex(df.index)
    df["xlp_ret1"] = xlp["Close"].astype(float).pct_change(1).reindex(df.index).fillna(0.0)
    df["ema20"] = df["close"].ewm(span=20, adjust=False).mean()
    df["sma50"] = df["close"].rolling(50).mean()
    df["sma200"] = df["close"].rolling(200).mean()
    df["flow20"] = feat["daily_inst_flow_raw"].rolling(20).sum()
    df["flow60"] = feat["daily_inst_flow_raw"].rolling(60).sum()

    m9 = m9_panel.copy()
    m9["date"] = pd.to_datetime(m9["date"])
    m9_xlk = m9[m9["sector_etf"] == "XLK"].set_index("date")["m9_sector_score"].sort_index()
    df["m9"] = m9_xlk.reindex(df.index)
    df = df.dropna(subset=["m9", "sma200", "flow60"]).copy()

    # Causal state machine
    states = []
    in_xlk = True
    for i in range(len(df)):
        r = df.iloc[i]
        if in_xlk:
            if (r["close"] < r["sma200"]) and (r["flow20"] < 0.0) and (r["flow60"] < 0.0):
                in_xlk = False
        else:
            if (r["close"] > r["sma200"]) or ((r["flow20"] > 0.0) and (r["close"] > r["ema20"])):
                in_xlk = True
        states.append(1.0 if in_xlk else 0.0)

    df["signal_xlk_weight"] = states
    return df


def run_xlk_backtest(
    raw_daily: pd.DataFrame,
    m9_panel: pd.DataFrame,
    cfg: Optional[XLKStrategyConfig] = None,
) -> tuple[pd.DataFrame, dict]:
    """Runs strictly causal next-day-executed backtest of the XLK Dual-Flow Shield."""
    cfg = cfg or XLKStrategyConfig()
    df = build_xlk_signal_frame(raw_daily, m9_panel)
    cost = cfg.cost_bps_per_side / 10000.0

    # Strict 1-day execution lag: signal at close(t) -> active on return r_{t+1}
    w_xlk = df["signal_xlk_weight"].shift(1).fillna(1.0)
    if cfg.defensive_asset == "XLP":
        w_def = 1.0 - w_xlk
    elif cfg.defensive_asset == "XLP_50_CASH_50":
        w_def = (1.0 - w_xlk) * 0.5
    else:
        w_def = pd.Series(0.0, index=df.index)

    turnover = w_xlk.diff().abs().fillna(0.0) + w_def.diff().abs().fillna(0.0)
    strat_ret = w_xlk * df["ret1"] + w_def * df["xlp_ret1"] - turnover * cost

    nav = (1.0 + strat_ret).cumprod()
    bh_nav = (1.0 + df["ret1"]).cumprod()

    def _stats(r: pd.Series) -> dict:
        yrs = max(len(r) / 252.0, 1e-6)
        n = (1.0 + r).cumprod()
        cagr = float(n.iloc[-1] ** (1.0 / yrs) - 1.0)
        vol = float(r.std() * np.sqrt(252.0))
        sh = float((cagr - 0.02) / (vol + 1e-9))
        dn = float(r[r < 0].std() * np.sqrt(252.0))
        so = float((cagr - 0.02) / (dn + 1e-9))
        dd = float((n / n.cummax() - 1.0).min())
        cal = float(cagr / (abs(dd) + 1e-9))
        return {
            "cagr_pct": round(cagr * 100.0, 2),
            "ann_vol_pct": round(vol * 100.0, 2),
            "sharpe": round(sh, 2),
            "sortino": round(so, 2),
            "max_drawdown_pct": round(dd * 100.0, 2),
            "calmar": round(cal, 2),
        }

    out = df.copy()
    out["w_xlk"] = w_xlk
    out["w_def"] = w_def
    out["strat_ret"] = strat_ret
    out["nav"] = nav
    out["bh_nav"] = bh_nav
    out["drawdown"] = nav / nav.cummax() - 1.0
    out["bh_drawdown"] = bh_nav / bh_nav.cummax() - 1.0

    last = df.iloc[-1]
    state_str = "LONG_XLK" if last["signal_xlk_weight"] == 1.0 else f"DEFENSIVE_{cfg.defensive_asset}"
    switches = int(w_xlk.diff().abs().sum() / 2)

    summary = {
        "as_of_date": str(df.index[-1])[:10],
        "defensive_asset": cfg.defensive_asset,
        "current_state": state_str,
        "xlk_close": round(float(last["close"]), 2),
        "xlk_ema20": round(float(last["ema20"]), 2),
        "xlk_sma200": round(float(last["sma200"]), 2),
        "xlk_flow20": round(float(last["flow20"]), 2),
        "xlk_flow60": round(float(last["flow60"]), 2),
        "xlk_m9": round(float(last["m9"]), 3),
        "reentry_trigger": f"Close > ${last['sma200']:.2f} (200-SMA) OR (20D Net Flow > 0 AND Close > ${last['ema20']:.2f} 20-EMA)",
        "round_trip_switches_15y": switches,
        "strategy": _stats(strat_ret),
        "xlk_buy_and_hold": _stats(df["ret1"]),
    }
    return out, summary
