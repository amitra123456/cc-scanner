"""
Daily Institutional Flow Features & Multi-Horizon Sector Net Flow Trends.
Computes the 10-factor causal `daily_inst_flow_raw` composite score from daily OHLCV
bars and aggregates 5D, 20D, and 60D Net Flow & Relative Flow vs SPY across all sectors.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from sector_flow_engine.universe import SECTOR_ETFS, SECTOR_META


def compute_daily_institutional_features(
    df: pd.DataFrame,
    spy_df: pd.DataFrame,
    sec_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Computes causal daily institutional accumulation/distribution microstructure features.

    Parameters
    ----------
    df : pd.DataFrame
        OHLCV bars for target ticker/ETF (`Open`, `High`, `Low`, `Close`, `Volume`).
    spy_df : pd.DataFrame
        OHLCV bars for SPY benchmark.
    sec_df : pd.DataFrame
        OHLCV bars for the target's Sector ETF (pass `spy_df` when evaluating an ETF itself).

    Returns
    -------
    pd.DataFrame
        Copy of `df` enriched with all 10 standardized microstructure features and
        `daily_inst_flow_raw` (dimensionless daily accumulation/distribution score).
    """
    out = df.copy()
    c = out["Close"].astype(float)
    h = out["High"].astype(float)
    l = out["Low"].astype(float)
    v = out["Volume"].astype(float)

    out["ret_1d"] = c.pct_change(1)
    out["ret_5d"] = c.pct_change(5)
    out["ret_21d"] = c.pct_change(21)

    out["ema_20"] = c.ewm(span=20, adjust=False).mean()
    out["sma_50"] = c.rolling(50).mean()
    out["sma_200"] = c.rolling(200, min_periods=100).mean()

    tr = pd.concat([
        h - l,
        (h - c.shift(1)).abs(),
        (l - c.shift(1)).abs(),
    ], axis=1).max(axis=1)
    out["atr_14"] = tr.rolling(14).mean()

    # 1. Close Location Value (CLV) & Chaikin Money Flow (20d, 42d)
    rng = (h - l).replace(0.0, np.nan)
    clv = (((c - l) - (h - c)) / rng).fillna(0.0)
    out["cmf_20"] = (clv * v).rolling(20).sum() / (v.rolling(20).sum() + 1e-9)
    out["cmf_42"] = (clv * v).rolling(42).sum() / (v.rolling(42).sum() + 1e-9)

    # 2. Normalized On-Balance Volume (20d)
    obv = (np.sign(out["ret_1d"].fillna(0.0)) * v).cumsum()
    out["obv_norm_20"] = (obv - obv.shift(20)) / (v.rolling(20).sum() + 1e-9)

    # 3. Up-Volume vs Down-Volume Log Asymmetry (20d, 42d)
    up_day = (out["ret_1d"] > 0).astype(float)
    dn_day = (out["ret_1d"] < 0).astype(float)
    out["up_dn_vol_ratio_20"] = np.log(
        ((v * up_day).rolling(20).sum() + 1e-9) / ((v * dn_day).rolling(20).sum() + 1e-9)
    )
    out["up_dn_vol_ratio_42"] = np.log(
        ((v * up_day).rolling(42).sum() + 1e-9) / ((v * dn_day).rolling(42).sum() + 1e-9)
    )

    # 4. Iceberg Absorption (High Relative Volume on Tight Range, Signed by Close Bias)
    rel_vol = v / (v.rolling(20).mean() + 1e-9)
    rel_range = tr / (out["atr_14"] + 1e-9)
    bar_bias = 0.6 * clv + 0.4 * np.sign(out["ret_1d"].fillna(0.0))
    out["iceberg_absorption_20"] = ((rel_vol / rel_range.clip(lower=0.35)) * bar_bias).rolling(20).mean()

    # 5. Net Pocket Pivots (20d)
    max_dn_vol_10 = (v * dn_day).rolling(10).max().shift(1)
    max_up_vol_10 = (v * up_day).rolling(10).max().shift(1)
    pocket_up = ((out["ret_1d"] > 0) & (v > max_dn_vol_10)).astype(float)
    pocket_dn = ((out["ret_1d"] < 0) & (v > max_up_vol_10)).astype(float)
    out["net_pocket_pivots_20"] = (pocket_up - pocket_dn).rolling(20).sum()

    # 6. Down-Market Bid Support & Beta-Adjusted Residual Alpha (21d, 63d)
    spy_ret = spy_df["Close"].astype(float).pct_change(1).reindex(out.index).fillna(0.0)
    sec_ret = sec_df["Close"].astype(float).pct_change(1).reindex(out.index).fillna(0.0)
    bench_ret = 0.5 * spy_ret + 0.5 * sec_ret

    cov_63 = out["ret_1d"].rolling(63).cov(bench_ret)
    var_63 = bench_ret.rolling(63).var() + 1e-9
    beta_63 = (cov_63 / var_63).clip(0.3, 2.5).fillna(1.0)
    residual_1d = out["ret_1d"] - beta_63 * bench_ret

    bench_down = (bench_ret < -0.0025).astype(float)
    out["down_mkt_support_21"] = (residual_1d * bench_down).rolling(21).sum() / bench_down.rolling(21).sum().clip(lower=1.0)
    out["down_mkt_support_63"] = (residual_1d * bench_down).rolling(63).sum() / bench_down.rolling(63).sum().clip(lower=2.0)
    out["residual_alpha_21"] = residual_1d.rolling(21).mean()

    # 7. Composite Daily Institutional Flow Score (Causal, Dimensionless)
    out["daily_inst_flow_raw"] = (
        0.22 * (out["cmf_20"] / 0.20)
        + 0.18 * (out["cmf_42"] / 0.18)
        + 0.15 * (out["obv_norm_20"] / 0.25)
        + 0.12 * (out["up_dn_vol_ratio_20"] / 0.60)
        + 0.10 * (out["up_dn_vol_ratio_42"] / 0.50)
        + 0.12 * (out["iceberg_absorption_20"] / 0.35)
        + 0.08 * (out["net_pocket_pivots_20"] / 3.0)
        + 0.15 * (out["down_mkt_support_21"] / 0.005)
        + 0.10 * (out["down_mkt_support_63"] / 0.004)
        + 0.08 * (out["residual_alpha_21"] / 0.003)
    )
    return out


def compute_sector_net_flow_trends(raw_daily: pd.DataFrame) -> pd.DataFrame:
    """
    Computes multi-horizon (5D, 20D, 60D) Net Flow, Relative Flow vs SPY,
    4-quadrant regime classification, and 50/200-SMA status for all 11 Sector ETFs + QQQ + SPY.
    """
    spy = raw_daily["SPY"].dropna(subset=["Close", "Volume"]).copy()
    spy_feat = compute_daily_institutional_features(spy, spy, spy)
    spy_f5 = float(spy_feat["daily_inst_flow_raw"].iloc[-5:].sum())
    spy_f20 = float(spy_feat["daily_inst_flow_raw"].iloc[-20:].sum())
    spy_f60 = float(spy_feat["daily_inst_flow_raw"].iloc[-60:].sum())

    etf_names = {sec: SECTOR_META[sec]["name"] for sec in SECTOR_ETFS}
    etf_names["QQQ"] = "Nasdaq 100"
    etf_names["SPY"] = "S&P 500"

    avail = set(raw_daily.columns.get_level_values(0))
    records = []
    for etf, name in etf_names.items():
        if etf not in avail:
            continue
        sdf = raw_daily[etf].dropna(subset=["Close", "Volume"]).copy()
        feat = compute_daily_institutional_features(sdf, spy, spy)
        flow_raw = feat["daily_inst_flow_raw"]

        f5 = float(flow_raw.iloc[-5:].sum())
        f20 = float(flow_raw.iloc[-20:].sum())
        f60 = float(flow_raw.iloc[-60:].sum())

        c = float(sdf["Close"].iloc[-1])
        ret5 = float(((c - sdf["Close"].iloc[-6]) / sdf["Close"].iloc[-6]) * 100.0)
        ret20 = float(((c - sdf["Close"].iloc[-21]) / sdf["Close"].iloc[-21]) * 100.0)
        sma50 = float(sdf["Close"].iloc[-50:].mean())
        sma200 = float(sdf["Close"].iloc[-200:].mean())

        vol = sdf["Volume"].astype(float)
        vol5 = float(vol.iloc[-5:].mean())
        vol60 = float(vol.iloc[-60:].mean())
        rvol5 = vol5 / vol60 if vol60 > 0 else 1.0
        up_dn_20 = float(feat["up_dn_vol_ratio_20"].iloc[-1]) if pd.notna(feat["up_dn_vol_ratio_20"].iloc[-1]) else 0.0
        obv_20 = float(feat["obv_norm_20"].iloc[-1]) if pd.notna(feat["obv_norm_20"].iloc[-1]) else 0.0

        if ret20 >= 0 and f20 >= 0:
            regime = "Leading Accumulator"
        elif ret20 < 0 and f20 >= 0:
            regime = "Stealth Accumulation (Dip)"
        elif ret20 >= 0 and f20 < 0:
            regime = "Distribution into Strength"
        else:
            regime = "Confirmed Outflow / Lagging"

        records.append({
            "ETF": etf,
            "Sector Name": name,
            "Latest Close": round(c, 2),
            "5D Return %": round(ret5, 2),
            "20D Return %": round(ret20, 2),
            "RVOL 5D": round(rvol5, 2),
            "Up/Dn Vol 20D": round(up_dn_20, 2),
            "OBV 20D": round(obv_20, 3),
            "Net Flow 5D": round(f5, 2),
            "Net Flow 20D": round(f20, 2),
            "Net Flow 60D": round(f60, 2),
            "Rel Flow 5D": round(f5 - spy_f5, 2),
            "Rel Flow 20D": round(f20 - spy_f20, 2),
            "Rel Flow 60D": round(f60 - spy_f60, 2),
            "Regime": regime,
            "Above 200-SMA": bool(c > sma200),
            "50/200 Golden Cross": bool(sma50 > sma200),
        })

    res_df = pd.DataFrame(records)
    if not res_df.empty:
        # Cross-sectional 20D Flow-vs-Price Divergence Score across the 11 SPDR sectors in [-1.0, +1.0]
        # Positive = Institutional Flow ranks ahead of Price (Bullish Divergence / Stealth Accumulation)
        # Negative = Price ranks ahead of Institutional Flow (Bearish Divergence / Distribution into Strength)
        sec_mask = res_df["ETF"].isin(SECTOR_ETFS)
        if sec_mask.sum() >= 2:
            flow_rk = res_df.loc[sec_mask, "Net Flow 20D"].rank(pct=True)
            ret_rk = res_df.loc[sec_mask, "20D Return %"].rank(pct=True)
            div_score = (flow_rk - ret_rk).round(3)
            res_df.loc[sec_mask, "Divergence Score 20D"] = div_score
            res_df.loc[~sec_mask, "Divergence Score 20D"] = 0.0
        else:
            res_df["Divergence Score 20D"] = 0.0

        def _div_label(val: float) -> str:
            if val >= 0.25:
                return "Bullish Divergence"
            if val <= -0.25:
                return "Bearish Divergence"
            return "Aligned"

        res_df["Divergence Signal"] = res_df["Divergence Score 20D"].apply(_div_label)
    return res_df
