"""
Unified 100% Causal 4-Pillar Cross-Sector Institutional Rotation Engine (Model M9).

Computes identical scores for BOTH historical trends AND the live scorecard:
  - Pillar A (30%): Sector ETF RTH-minus-Overnight flow (21d 40%, 63d 35%, 126d 25%)
  - Pillar B (25%): Sector ETF VCP Up/Down Volume Asymmetry (21d 30%, 63d 35%, 126d 35%)
  - Pillar C (25%): Sector ETF Up-Day Capture vs SPY (63d 40%, 126d 35%), 252d RS (15%), Stage-2 (10%)
  - Pillar D (20%): Causal Internal Constituent Breadth across SECTOR_MAP on every date t
                    (% constituents with 21d RTH-OVN > 0, mean 21d RTH-OVN, % > 200-SMA, -10% anti-chase)

Zero hardcoded valuation constants. Exact 0.000 parity between live scorecard and historical parquet.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from sector_flow_engine.universe import SECTOR_ETFS, SECTOR_MAP, SECTOR_META


def classify_m9_tier(score: float) -> str:
    if score >= 0.15:
        return "TIER 1: LEADING INSTITUTIONAL INFLOW SECTOR (ROTATION TAILWIND)"
    if score >= -0.10:
        return "TIER 2: NEUTRAL / SELECTIVE ACCUMULATION SECTOR"
    return "TIER 3: INSTITUTIONAL OUTFLOW / LAGGING SECTOR (HEADWIND)"


def compute_unified_m9_sector_panel(
    raw_daily: pd.DataFrame,
    save_parquet_path: Optional[Path] = None,
) -> tuple[pd.DataFrame, dict[str, dict], list[dict]]:
    """
    Computes the full historical M9 panel and extracts the exact latest completed-close
    live scorecard from the final date of that panel.
    """
    spy_c = raw_daily["SPY"]["Close"].dropna()
    spy_ret1 = spy_c.pct_change(1)
    avail_tks = set(raw_daily.columns.get_level_values(0))

    # 1. Causal Daily Internal Constituent Breadth per Sector
    sec_to_tickers: dict[str, list[str]] = {sec: [] for sec in SECTOR_ETFS}
    for tkr, sec in SECTOR_MAP.items():
        if sec in sec_to_tickers and tkr in avail_tks:
            sec_to_tickers[sec].append(tkr)

    breadth_frames = []
    for sec, tks in sec_to_tickers.items():
        if not tks:
            continue
        pos_list, rth_list, sma_list = [], [], []
        for tkr in tks:
            df_t = raw_daily[tkr][["Open", "Close"]].dropna()
            if len(df_t) < 200:
                continue
            ct, ot = df_t["Close"].astype(float), df_t["Open"].astype(float)
            intra_t = (ct - ot) / (ot + 1e-9)
            ovn_t = (ot - ct.shift(1)) / (ct.shift(1) + 1e-9)
            rth21_t = intra_t.rolling(21).sum() - ovn_t.rolling(21).sum()
            sma200_t = ct.rolling(200).mean()
            pos_list.append((rth21_t > 0.0).astype(float).rename(tkr))
            rth_list.append(rth21_t.rename(tkr))
            sma_list.append((ct > sma200_t).astype(float).rename(tkr))
        if not pos_list:
            continue
        pos_df = pd.concat(pos_list, axis=1)
        rth_df = pd.concat(rth_list, axis=1)
        sma_df = pd.concat(sma_list, axis=1)
        breadth_frames.append(pd.DataFrame({
            "date": pos_df.index,
            "sector_etf": sec,
            "br_inf": pos_df.mean(axis=1).values,
            "br_m1": rth_df.mean(axis=1).values,
            "br_sma": sma_df.mean(axis=1).values,
        }))

    breadth_panel = pd.concat(breadth_frames, ignore_index=True) if breadth_frames else pd.DataFrame(
        columns=["date", "sector_etf", "br_inf", "br_m1", "br_sma"]
    )

    # 2. Causal Daily Sector ETF Pillars A, B, C
    sec_frames = []
    for sec in SECTOR_ETFS:
        if sec not in avail_tks:
            continue
        df = raw_daily[sec].dropna(subset=["Close", "Volume"]).copy()
        if len(df) <= 260:
            continue
        c = df["Close"].astype(float)
        v = df["Volume"].astype(float)
        o = df["Open"].astype(float)

        ret1 = c.pct_change(1)
        ret21 = c.pct_change(21)
        intra = (c - o) / (o + 1e-9)
        ovn = (o - c.shift(1)) / (c.shift(1) + 1e-9)
        rth21 = intra.rolling(21).sum() - ovn.rolling(21).sum()
        rth63 = intra.rolling(63).sum() - ovn.rolling(63).sum()
        rth126 = intra.rolling(126).sum() - ovn.rolling(126).sum()

        up_v = v * (ret1 > 0).astype(float)
        dn_v = v * (ret1 < 0).astype(float)
        vcp21 = np.log(
            (up_v.rolling(21).sum() / (ret1 > 0).astype(float).rolling(21).sum().clip(lower=1.0) + 1.0)
            / (dn_v.rolling(21).sum() / (ret1 < 0).astype(float).rolling(21).sum().clip(lower=1.0) + 1.0)
        )
        vcp63 = np.log(
            (up_v.rolling(63).sum() / (ret1 > 0).astype(float).rolling(63).sum().clip(lower=1.0) + 1.0)
            / (dn_v.rolling(63).sum() / (ret1 < 0).astype(float).rolling(63).sum().clip(lower=1.0) + 1.0)
        )
        vcp126 = np.log(
            (up_v.rolling(126).sum() / (ret1 > 0).astype(float).rolling(126).sum().clip(lower=1.0) + 1.0)
            / (dn_v.rolling(126).sum() / (ret1 < 0).astype(float).rolling(126).sum().clip(lower=1.0) + 1.0)
        )

        s_ret = spy_ret1.reindex(df.index).fillna(0.0)
        rs_diff = ret1 - s_ret
        spy_up = (s_ret > 0.003).astype(float)
        up63 = (rs_diff * spy_up).rolling(63).sum() / spy_up.rolling(63).sum().clip(lower=2.0)
        up126 = (rs_diff * spy_up).rolling(126).sum() / spy_up.rolling(126).sum().clip(lower=4.0)
        rs252 = rs_diff.rolling(252).sum()

        sma50 = c.rolling(50).mean()
        sma200 = c.rolling(200).mean()
        stg2 = (sma50 - sma200) / (sma200 + 1e-9)
        rvol5 = v.rolling(5).mean() / (v.rolling(60).mean() + 1e-9)

        sec_frames.append(pd.DataFrame({
            "date": df.index,
            "sector_etf": sec,
            "sector_name": SECTOR_META.get(sec, {}).get("name", sec),
            "close": c,
            "ret21": ret21,
            "rvol5": rvol5,
            "rth21": rth21, "rth63": rth63, "rth126": rth126,
            "vcp21": vcp21, "vcp63": vcp63, "vcp126": vcp126,
            "up63": up63, "up126": up126, "rs252": rs252, "stg2": stg2,
        }).iloc[260:])

    sec_panel = pd.concat(sec_frames, ignore_index=True)
    sec_panel = sec_panel.merge(breadth_panel, on=["date", "sector_etf"], how="left")
    sec_panel["br_inf"] = sec_panel["br_inf"].fillna(0.5)
    sec_panel["br_sma"] = sec_panel["br_sma"].fillna(0.5)
    sec_panel["br_m1"] = sec_panel["br_m1"].fillna(0.0)

    def sec_rk(col: str) -> pd.Series:
        return (sec_panel.groupby("date")[col].rank(pct=True) - 0.5) * 2.0

    sec_panel["pillar_a_rth_flow"] = 0.40 * sec_rk("rth21") + 0.35 * sec_rk("rth63") + 0.25 * sec_rk("rth126")
    sec_panel["pillar_b_vcp_vol"] = 0.30 * sec_rk("vcp21") + 0.35 * sec_rk("vcp63") + 0.35 * sec_rk("vcp126")
    sec_panel["pillar_c_rs_vs_spy"] = 0.40 * sec_rk("up63") + 0.35 * sec_rk("up126") + 0.15 * sec_rk("rs252") + 0.10 * sec_rk("stg2")
    sec_panel["pillar_d_breadth"] = 0.40 * sec_rk("br_inf") + 0.30 * sec_rk("br_m1") + 0.20 * sec_rk("br_sma") - 0.10 * sec_rk("ret21")

    sec_panel["m9_sector_score"] = (
        0.30 * sec_panel["pillar_a_rth_flow"]
        + 0.25 * sec_panel["pillar_b_vcp_vol"]
        + 0.25 * sec_panel["pillar_c_rs_vs_spy"]
        + 0.20 * sec_panel["pillar_d_breadth"]
    ).clip(-0.98, 0.98)

    # Causal Flow-vs-Price Divergence Score in [-1.0, +1.0]:
    # Positive = Flow/Volume (Pillars A+B) outranks 21d Price Return (Bullish Divergence)
    # Negative = 21d Price Return outranks Flow/Volume (Bearish Divergence)
    sec_panel["_flow_ab"] = 0.55 * sec_panel["pillar_a_rth_flow"] + 0.45 * sec_panel["pillar_b_vcp_vol"]
    sec_panel["divergence_score_21d"] = (
        sec_panel.groupby("date")["_flow_ab"].rank(pct=True)
        - sec_panel.groupby("date")["ret21"].rank(pct=True)
    ).round(4)

    out_cols = [
        "date", "sector_etf", "sector_name", "close", "m9_sector_score",
        "pillar_a_rth_flow", "pillar_b_vcp_vol", "pillar_c_rs_vs_spy", "pillar_d_breadth",
        "rvol5", "divergence_score_21d",
    ]
    if save_parquet_path is not None:
        save_parquet_path.parent.mkdir(parents=True, exist_ok=True)
        sec_panel[out_cols].to_parquet(save_parquet_path, index=False)

    latest_dt = sec_panel["date"].max()
    sdf = sec_panel[sec_panel["date"] == latest_dt].sort_values("m9_sector_score", ascending=False).reset_index(drop=True)
    sdf["sector_rank"] = range(1, len(sdf) + 1)

    scorecard_list = []
    for _, r in sdf.iterrows():
        sec = r["sector_etf"]
        m = SECTOR_META.get(sec, {})
        score_val = float(r["m9_sector_score"])
        scorecard_list.append({
            "rank": int(r["sector_rank"]),
            "sector_etf": sec,
            "sector_name": m.get("name", sec),
            "subscribed_index": m.get("sub_idx", "SPY"),
            "m9_sector_score": round(score_val, 3),
            "pillar_a_rth_flow": round(float(r["pillar_a_rth_flow"]), 3),
            "pillar_b_vcp_vol": round(float(r["pillar_b_vcp_vol"]), 3),
            "pillar_c_rs_vs_spy": round(float(r["pillar_c_rs_vs_spy"]), 3),
            "pillar_d_breadth": round(float(r["pillar_d_breadth"]), 3),
            "rvol_5d": round(float(r["rvol5"]), 2),
            "divergence_score_21d": round(float(r["divergence_score_21d"]), 3),
            "divergence_signal": (
                "Bullish Divergence" if float(r["divergence_score_21d"]) >= 0.25
                else ("Bearish Divergence" if float(r["divergence_score_21d"]) <= -0.25 else "Aligned")
            ),
            "sec_ret21_pct": round(float(r["ret21"] * 100.0), 2),
            "sec_breadth_inflow_pct": round(float(r["br_inf"] * 100.0), 1),
            "sec_breadth_sma200_pct": round(float(r["br_sma"] * 100.0), 1),
            "constituent_count": len(sec_to_tickers.get(sec, [])),
            "sector_regime": classify_m9_tier(score_val),
        })

    m9_dict = {
        r["sector_etf"]: {
            "M9_sector_rotation": round(float(r["m9_sector_score"]), 4),
            "sector_rank": int(r["sector_rank"]),
            "sector_breadth_inflow_pct": round(float(r["br_inf"] * 100.0), 1),
        }
        for _, r in sdf.iterrows()
    }

    return sec_panel[out_cols], m9_dict, scorecard_list
