"""
4-Pillar Stock Screener (Stage-1A Early Accumulation & Stage-1B Early Liquidation).
Combines:
  - Pillar 1 (42%): Stock Daily Institutional Stealth Flow (M1)
  - Pillar 2 (25%): Relative Valuation (80% M8) + Fundamental Quality (20% M4)
  - Pillar 3 (18%): Unified Cross-Sector Institutional Rotation Score (M9)
  - Pillar 4 (15%): Live 20-90 DTE Options Positioning (M3)
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from sector_flow_engine.data_sync import sync_options_and_fundamentals
from sector_flow_engine.universe import BENCHMARKS, SECTOR_MAP
from sector_flow_engine.valuation import compute_m8_relative_valuation_row


def _cs_rank(df: pd.DataFrame, col: str) -> pd.Series:
    return (df[col].rank(pct=True) - 0.5) * 2.0


def compute_stock_snapshot(raw_daily: pd.DataFrame) -> pd.DataFrame:
    """Computes latest-bar causal daily flow & technical features across SECTOR_MAP."""
    spy = raw_daily["SPY"].dropna(subset=["Close"]).copy()
    spy_ret1 = spy["Close"].astype(float).pct_change(1)
    avail = set(raw_daily.columns.get_level_values(0))
    bench_rets = {
        b: raw_daily[b].dropna(subset=["Close"])["Close"].astype(float).pct_change(1)
        for b in BENCHMARKS
        if b in avail
    }

    rows = []
    for ticker, sec_etf in SECTOR_MAP.items():
        if ticker not in avail:
            continue
        df = raw_daily[ticker].dropna(subset=["Close", "Volume"]).copy()
        if len(df) < 260:
            continue

        c = df["Close"].astype(float)
        h = df["High"].astype(float)
        l = df["Low"].astype(float)
        o = df["Open"].astype(float)
        v = df["Volume"].astype(float)

        ret1 = c.pct_change(1)
        ret5 = c.pct_change(5)
        ret21 = c.pct_change(21)
        ret63 = c.pct_change(63)
        ret126 = c.pct_change(126)

        ema20 = c.ewm(span=20, adjust=False).mean()
        sma50 = c.rolling(50).mean()
        sma200 = c.rolling(200).mean()

        tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
        atr14 = tr.rolling(14).mean()
        dist_ema20_atr = (c - ema20) / (atr14 + 1e-9)

        pre_move = (ret5.abs() <= 0.040) & (ret21.abs() <= 0.080) & (dist_ema20_atr.abs() <= 1.50)

        intra = (c - o) / (o + 1e-9)
        ovn = (o - c.shift(1)) / (c.shift(1) + 1e-9)
        rth21 = intra.rolling(21).sum() - ovn.rolling(21).sum()
        rth63 = intra.rolling(63).sum() - ovn.rolling(63).sum()
        rth126 = intra.rolling(126).sum() - ovn.rolling(126).sum()

        up_v = v * (ret1 > 0).astype(float)
        dn_v = v * (ret1 < 0).astype(float)
        vcp63 = np.log(
            (up_v.rolling(63).sum() / (ret1 > 0).astype(float).rolling(63).sum().clip(lower=1.0) + 1.0)
            / (dn_v.rolling(63).sum() / (ret1 < 0).astype(float).rolling(63).sum().clip(lower=1.0) + 1.0)
        )
        vcp126 = np.log(
            (up_v.rolling(126).sum() / (ret1 > 0).astype(float).rolling(126).sum().clip(lower=1.0) + 1.0)
            / (dn_v.rolling(126).sum() / (ret1 < 0).astype(float).rolling(126).sum().clip(lower=1.0) + 1.0)
        )

        f_sma50_gt_200 = (sma50 - sma200) / (sma200 + 1e-9)
        f_sma200_slope63 = sma200.pct_change(63)

        s_ret = spy_ret1.reindex(df.index).fillna(0.0)
        sec_r = bench_rets.get(sec_etf, spy_ret1).reindex(df.index).fillna(0.0)
        b_ret = 0.5 * s_ret + 0.5 * sec_r
        rs_diff = ret1 - b_ret
        f_rs_252 = rs_diff.rolling(252).sum()

        b_up = (b_ret > 0.003).astype(float)
        f_up_cap_63 = (rs_diff * b_up).rolling(63).sum() / b_up.rolling(63).sum().clip(lower=2.0)
        f_up_cap_126 = (rs_diff * b_up).rolling(126).sum() / b_up.rolling(126).sum().clip(lower=4.0)

        dist_sma200_pct = float(((c.iloc[-1] / sma200.iloc[-1]) - 1.0) * 100.0)
        f_rel_val_hist = -abs((dist_sma200_pct / 100.0) - 0.06)

        rows.append({
            "date": df.index[-1].strftime("%Y-%m-%d"),
            "ticker": ticker,
            "sector_etf": sec_etf,
            "close": float(c.iloc[-1]),
            "pre_move": bool(pre_move.iloc[-1]),
            "ret_5d_pct": float(ret5.iloc[-1] * 100.0),
            "ret_21d_pct": float(ret21.iloc[-1] * 100.0),
            "ret_63d_pct": float(ret63.iloc[-1] * 100.0),
            "ret_126d_pct": float(ret126.iloc[-1] * 100.0),
            "dist_ema20_atr": float(dist_ema20_atr.iloc[-1]),
            "dist_sma50_pct": float(((c.iloc[-1] / sma50.iloc[-1]) - 1.0) * 100.0),
            "dist_sma200_pct": dist_sma200_pct,
            "f_rth_minus_ovn_21": float(rth21.iloc[-1]),
            "f_rth_minus_ovn_63": float(rth63.iloc[-1]),
            "f_rth_minus_ovn_126": float(rth126.iloc[-1]),
            "f_vcp_vol_asym63": float(vcp63.iloc[-1]),
            "f_vcp_vol_asym126": float(vcp126.iloc[-1]),
            "f_sma50_gt_200": float(f_sma50_gt_200.iloc[-1]),
            "f_sma200_slope63": float(f_sma200_slope63.iloc[-1]),
            "f_rs_252": float(f_rs_252.iloc[-1]),
            "f_up_capture_63": float(f_up_cap_63.iloc[-1]),
            "f_up_capture_126": float(f_up_cap_126.iloc[-1]),
            "f_rel_val_hist": float(f_rel_val_hist),
        })

    return pd.DataFrame(rows).dropna()


def _score_m1(df: pd.DataFrame) -> pd.Series:
    return (
        0.1294 * _cs_rank(df, "f_up_capture_63")
        + 0.1276 * _cs_rank(df, "f_up_capture_126")
        + 0.1600 * _cs_rank(df, "f_rth_minus_ovn_21")
        + 0.1085 * _cs_rank(df, "f_rth_minus_ovn_63")
        + 0.0300 * _cs_rank(df, "f_rth_minus_ovn_126")
        + 0.0556 * _cs_rank(df, "f_vcp_vol_asym63")
        + 0.1600 * _cs_rank(df, "f_vcp_vol_asym126")
        + 0.0989 * _cs_rank(df, "f_rs_252")
        + 0.0300 * _cs_rank(df, "f_sma200_slope63")
        + 0.0300 * _cs_rank(df, "f_sma50_gt_200")
        - 0.0100 * _cs_rank(df, "ret_21d_pct")
        + 0.0600 * _cs_rank(df, "f_rel_val_hist")
    )


def run_4pillar_screener(
    raw_daily: pd.DataFrame,
    m9_map: dict[str, dict],
    cache_dir: Path,
    force_sync: bool = False,
    skip_options_api: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """
    Runs the Stage-1A (Early Accumulation) and Stage-1B (Stage-3 Liquidation) screeners.
    Returns `(early_accum_top10, stage3_liq_top10, meta)`.
    """
    snap = compute_stock_snapshot(raw_daily)
    as_of_date = snap["date"].iloc[0]

    snap["M9_sector_rotation"] = snap["sector_etf"].map(lambda s: m9_map.get(s, {}).get("M9_sector_rotation", 0.0))
    snap["sector_rank"] = snap["sector_etf"].map(lambda s: m9_map.get(s, {}).get("sector_rank", 6))

    pm = snap[snap["pre_move"]].copy()
    if pm.empty:
        return pm, pm, {"as_of_date": as_of_date, "pre_move_count": 0}

    pm["M1_daily_flow"] = _score_m1(pm)

    if skip_options_api:
        opt_meta = {"mode": "SKIPPED"}
        pm["M3_options_flow"] = 0.0
        pm["M4_fundamentals"] = 0.0
        for col in ["forward_pe", "trailing_pe", "ev_ebitda", "peg_ratio", "price_to_book",
                    "free_cashflow", "operating_cashflow", "net_income", "market_cap", "roe", "target_mean_price"]:
            pm[col] = np.nan
    else:
        opt_df, opt_meta = sync_options_and_fundamentals(cache_dir, pm[["ticker", "close"]], as_of_date, force_sync=force_sync)
        pm = pm.merge(opt_df.drop(columns=["as_of_date"], errors="ignore"), on="ticker", how="left")
        pm["M3_options_flow"] = pm["opt_flow_score"].fillna(0.0).clip(-1.0, 1.0)
        pm["M4_fundamentals"] = pm["fund_quality_score"].fillna(0.0).clip(-1.0, 1.0)

    m8_df = pd.DataFrame([compute_m8_relative_valuation_row(r) for _, r in pm.iterrows()], index=pm.index)
    for col in m8_df.columns:
        pm[col] = m8_df[col]

    pm["P1_stock_flow"] = pm["M1_daily_flow"].round(4)
    pm["P2_valuation_fcf"] = (0.80 * pm["M8_dcf_valuation"] + 0.20 * pm["M4_fundamentals"]).clip(-1.0, 1.0).round(4)
    pm["P3_sector_rotation"] = pm["M9_sector_rotation"].round(4)

    raw_p4 = pm["M3_options_flow"]
    bank_mask = (pm["sector_etf"] == "XLF") & (pm["P1_stock_flow"] > 0.15) & (pm["P2_valuation_fcf"] > 0.40)
    pm["P4_options_flow"] = np.where(bank_mask, np.maximum(raw_p4, -0.05), raw_p4).clip(-1.0, 1.0).round(4)

    pm["master_4pillar_score"] = (
        0.42 * pm["P1_stock_flow"]
        + 0.25 * pm["P2_valuation_fcf"]
        + 0.18 * pm["P3_sector_rotation"]
        + 0.15 * pm["P4_options_flow"]
    ).round(4)

    eff_p2_liq = np.minimum(pm["M8_dcf_valuation"], 0.05)
    pm["liquidation_4pillar_score"] = (
        0.42 * pm["P1_stock_flow"]
        + 0.25 * eff_p2_liq
        + 0.18 * pm["P3_sector_rotation"]
        + 0.15 * pm["P4_options_flow"]
    ).round(4)

    early_accum = pm[
        (pm["P1_stock_flow"] > 0.04)
        & (pm["f_rth_minus_ovn_21"] > 0.0)
        & (pm["f_rth_minus_ovn_63"] > -0.22)
        & (pm["dist_sma200_pct"] >= -5.0)
        & (pm["dist_sma200_pct"] <= 20.0)
        & (pm["M8_dcf_valuation"] >= -0.25)
        & ((pm["free_cashflow"].fillna(1.0) > 0) | (pm["operating_cashflow"].fillna(0.0) > 5e9) | (pm["sector_etf"] == "XLF"))
    ].sort_values("master_4pillar_score", ascending=False).head(10).copy()

    stage3_liq = pm[
        (pm["P1_stock_flow"] < -0.08)
        & (pm["f_rth_minus_ovn_21"] < 0.0)
        & (~((pm["dist_sma200_pct"] < -15.0) & (pm["M8_dcf_valuation"] > 0.45)))
    ].sort_values("liquidation_4pillar_score", ascending=True).head(10).copy()

    # Append to signal ledger
    ledger_path = cache_dir / "signal_history_ledger.parquet"
    cols_keep = [
        "date", "ticker", "sector_etf", "close", "ret_5d_pct", "ret_21d_pct",
        "dist_sma200_pct", "P1_stock_flow", "P2_valuation_fcf", "P3_sector_rotation",
        "P4_options_flow", "master_4pillar_score",
    ]
    new_slice = pd.concat([
        early_accum[cols_keep].assign(signal_side="EARLY_STAGE_ACCUMULATION"),
        stage3_liq[cols_keep].assign(signal_side="STAGE3_EARLY_LIQUIDATION"),
    ], ignore_index=True)
    if ledger_path.exists():
        old_ledger = pd.read_parquet(ledger_path)
        combined = pd.concat([old_ledger, new_slice], ignore_index=True).drop_duplicates(
            subset=["date", "ticker", "signal_side"], keep="last"
        )
    else:
        combined = new_slice
    combined.to_parquet(ledger_path, index=False)

    return early_accum, stage3_liq, {
        "as_of_date": as_of_date,
        "pre_move_count": int(len(pm)),
        "options_sync": opt_meta,
    }
