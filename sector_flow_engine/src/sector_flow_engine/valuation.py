"""
Model M8: Within-Sector & Subscribed-Index Relative Valuation Engine.
Normalizes each stock's valuation multiples against its own sector peer medians (55%),
its subscribed market index QQQ/SPY (25%), and a calibrated multiple + analyst target
margin-of-safety blend (20%).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


SECTOR_BENCHMARKS: dict[str, dict] = {
    "SMH": {"primary_index": "QQQ", "fwd_pe_med": 25.5, "fwd_pe_sd": 6.5, "ev_ebitda_med": 19.5, "ev_ebitda_sd": 5.5, "peg_med": 1.45, "peg_sd": 0.55, "fcf_yield_med": 3.2, "fcf_yield_sd": 1.6},
    "XLK": {"primary_index": "QQQ", "fwd_pe_med": 26.5, "fwd_pe_sd": 6.0, "ev_ebitda_med": 19.0, "ev_ebitda_sd": 5.0, "peg_med": 1.65, "peg_sd": 0.55, "fcf_yield_med": 3.6, "fcf_yield_sd": 1.5},
    "XLC": {"primary_index": "QQQ", "fwd_pe_med": 23.0, "fwd_pe_sd": 6.0, "ev_ebitda_med": 16.0, "ev_ebitda_sd": 5.0, "peg_med": 1.50, "peg_sd": 0.50, "fcf_yield_med": 4.0, "fcf_yield_sd": 1.8},
    "XLY": {"primary_index": "SPY", "fwd_pe_med": 22.5, "fwd_pe_sd": 5.5, "ev_ebitda_med": 15.0, "ev_ebitda_sd": 4.5, "peg_med": 1.55, "peg_sd": 0.50, "fcf_yield_med": 4.0, "fcf_yield_sd": 1.8},
    "XLV": {"primary_index": "SPY", "fwd_pe_med": 22.0, "fwd_pe_sd": 4.5, "ev_ebitda_med": 16.5, "ev_ebitda_sd": 4.0, "peg_med": 1.60, "peg_sd": 0.45, "fcf_yield_med": 3.8, "fcf_yield_sd": 1.4},
    "XLF": {"primary_index": "SPY", "fwd_pe_med": 14.5, "fwd_pe_sd": 3.2, "ev_ebitda_med": 11.0, "ev_ebitda_sd": 2.8, "peg_med": 1.35, "peg_sd": 0.40, "fcf_yield_med": 6.5, "fcf_yield_sd": 2.2},
    "XLI": {"primary_index": "SPY", "fwd_pe_med": 20.0, "fwd_pe_sd": 4.2, "ev_ebitda_med": 13.0, "ev_ebitda_sd": 3.2, "peg_med": 1.55, "peg_sd": 0.45, "fcf_yield_med": 4.8, "fcf_yield_sd": 1.8},
    "XLB": {"primary_index": "SPY", "fwd_pe_med": 18.5, "fwd_pe_sd": 4.5, "ev_ebitda_med": 11.0, "ev_ebitda_sd": 3.0, "peg_med": 1.65, "peg_sd": 0.55, "fcf_yield_med": 4.8, "fcf_yield_sd": 1.8},
    "XLE": {"primary_index": "SPY", "fwd_pe_med": 13.5, "fwd_pe_sd": 3.5, "ev_ebitda_med": 8.0, "ev_ebitda_sd": 2.2, "peg_med": 1.45, "peg_sd": 0.45, "fcf_yield_med": 6.8, "fcf_yield_sd": 2.5},
    "XLP": {"primary_index": "SPY", "fwd_pe_med": 20.5, "fwd_pe_sd": 4.0, "ev_ebitda_med": 14.5, "ev_ebitda_sd": 3.2, "peg_med": 2.10, "peg_sd": 0.50, "fcf_yield_med": 4.4, "fcf_yield_sd": 1.6},
    "XLU": {"primary_index": "SPY", "fwd_pe_med": 17.5, "fwd_pe_sd": 3.0, "ev_ebitda_med": 11.8, "ev_ebitda_sd": 2.2, "peg_med": 1.85, "peg_sd": 0.45, "fcf_yield_med": 3.5, "fcf_yield_sd": 2.0},
}

INDEX_BENCHMARKS: dict[str, dict] = {
    "QQQ": {"fwd_pe_med": 27.5, "fwd_pe_sd": 6.5, "ev_ebitda_med": 20.5, "ev_ebitda_sd": 5.5, "peg_med": 1.60, "fcf_yield_med": 3.4},
    "SPY": {"fwd_pe_med": 21.0, "fwd_pe_sd": 4.8, "ev_ebitda_med": 14.8, "ev_ebitda_sd": 4.0, "peg_med": 1.55, "fcf_yield_med": 4.3},
}


def compute_m8_relative_valuation_row(row: pd.Series) -> dict:
    """Computes M8 relative valuation score in [-1, +1] and fair-value margin of safety."""
    sec = str(row.get("sector_etf", "XLK"))
    sb = SECTOR_BENCHMARKS.get(sec, SECTOR_BENCHMARKS["XLK"])

    sub_idx = sb["primary_index"]
    ib = INDEX_BENCHMARKS[sub_idx]

    px = float(row.get("close") or 1.0)
    fpe = float(row.get("forward_pe") or 0.0)
    tpe = float(row.get("trailing_pe") or 0.0)
    ev = float(row.get("ev_ebitda") or 0.0)
    peg = float(row.get("peg_ratio") or 0.0)
    pb = float(row.get("price_to_book") or 0.0)
    fcf = float(row.get("free_cashflow") or 0.0)
    ocf = float(row.get("operating_cashflow") or 0.0)
    net_inc = float(row.get("net_income") or 0.0)
    mcap = float(row.get("market_cap") or 0.0)
    roe = float(row.get("roe") or 0.15)
    if np.isnan(roe):
        roe = 0.15

    fpe_val = fpe if 3.0 < fpe < 120.0 else (tpe if 3.0 < tpe < 120.0 else sb["fwd_pe_med"])
    ev_val = ev if 2.0 < ev < 80.0 else sb["ev_ebitda_med"]
    peg_val = peg if 0.2 < peg < 6.0 else sb["peg_med"]

    raw_fcf_yield = (fcf / mcap * 100.0) if mcap > 0 else sb["fcf_yield_med"]
    if sec == "XLF" and mcap > 0 and net_inc > 0:
        eff_fcf_yield = max(raw_fcf_yield, (net_inc * 0.70 / mcap * 100.0))
    elif raw_fcf_yield < 0 and ocf > 5e9 and mcap > 0:
        eff_fcf_yield = max(raw_fcf_yield, (ocf * 0.48 / mcap * 100.0))
    else:
        eff_fcf_yield = raw_fcf_yield

    z_sec_pe = (sb["fwd_pe_med"] - fpe_val) / sb["fwd_pe_sd"]
    z_sec_fcf = (eff_fcf_yield - sb["fcf_yield_med"]) / sb["fcf_yield_sd"]

    if sec == "XLF" and 0 < pb < 3.5:
        fair_pb = np.clip((roe / 0.095) * 1.15, 1.10, 2.35)
        z_sec_pb = (fair_pb - pb) / 0.45
        sec_rel = float(np.clip(
            0.45 * np.tanh(z_sec_pe * 0.75) + 0.35 * np.tanh(z_sec_pb * 0.75) + 0.20 * np.tanh(z_sec_fcf * 0.75),
            -1.0, 1.0,
        ))
    elif sec in ("XLU", "XLE"):
        z_sec_ev = (sb["ev_ebitda_med"] - ev_val) / sb["ev_ebitda_sd"]
        sec_rel = float(np.clip(
            0.35 * np.tanh(z_sec_ev * 0.75) + 0.40 * np.tanh(z_sec_fcf * 0.65) + 0.25 * np.tanh(z_sec_pe * 0.75),
            -1.0, 1.0,
        ))
    else:
        z_sec_ev = (sb["ev_ebitda_med"] - ev_val) / sb["ev_ebitda_sd"]
        z_sec_peg = (sb["peg_med"] - peg_val) / sb["peg_sd"]
        if 0 < pb < 1.15:
            z_sec_peg = max(z_sec_peg, (1.50 - pb) / 0.40)
        sec_rel = float(np.clip(
            0.35 * np.tanh(z_sec_pe * 0.75)
            + 0.25 * np.tanh(z_sec_ev * 0.75)
            + 0.20 * np.tanh(z_sec_peg * 0.75)
            + 0.20 * np.tanh(z_sec_fcf * 0.75),
            -1.0, 1.0,
        ))

    z_idx_pe = (ib["fwd_pe_med"] - fpe_val) / ib["fwd_pe_sd"]
    z_idx_ev = (ib["ev_ebitda_med"] - ev_val) / ib["ev_ebitda_sd"]
    z_idx_peg = (ib["peg_med"] - peg_val) / 0.55
    z_idx_fcf = (eff_fcf_yield - ib["fcf_yield_med"]) / 1.8
    idx_rel = float(np.clip(
        0.40 * np.tanh(z_idx_pe * 0.75)
        + 0.25 * np.tanh(z_idx_ev * 0.75)
        + 0.20 * np.tanh(z_idx_peg * 0.75)
        + 0.15 * np.tanh(z_idx_fcf * 0.75),
        -1.0, 1.0,
    ))

    mult_ratio = np.clip(sb["fwd_pe_med"] / max(fpe_val, 5.0), 0.55, 1.65)
    pt_mean = float(row.get("target_mean_price") or px)
    pt_ratio = np.clip(pt_mean / max(px, 1e-6), 0.70, 1.60)
    fair_px = px * (0.65 * mult_ratio + 0.35 * pt_ratio)
    mos_pct = (fair_px / max(px, 1e-6) - 1.0) * 100.0
    dcf_score = float(np.tanh(mos_pct / 22.0))

    m8_score = float(np.clip(0.55 * sec_rel + 0.25 * idx_rel + 0.20 * dcf_score, -1.0, 1.0))
    return {
        "subscribed_index": sub_idx,
        "eff_fcf_yield_pct": round(float(eff_fcf_yield), 2),
        "sector_rel_val_score": round(sec_rel, 4),
        "index_rel_val_score": round(idx_rel, 4),
        "composite_fair_value": round(float(fair_px), 2),
        "margin_of_safety_pct": round(float(mos_pct), 2),
        "M8_dcf_valuation": round(m8_score, 4),
    }
