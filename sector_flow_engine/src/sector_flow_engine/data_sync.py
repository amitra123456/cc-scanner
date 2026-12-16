"""
Incremental Delta-Sync Data Pipeline with Pre-Close Intraday Bar Guard.
Maintains local Parquet caches for:
  1. Daily OHLCV (`daily_ohlcv.parquet`) — 2010 to latest completed US market close
  2. Options & Fundamentals (`options_fundamentals_cache.parquet`) — keyed by (ticker, as_of_date)
"""

from __future__ import annotations

import json
import time
import zoneinfo
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import yfinance as yf

from sector_flow_engine.universe import ALL_TICKERS


def get_last_completed_market_date(now_ny: Optional[datetime] = None) -> pd.Timestamp:
    """
    Returns the latest COMPLETED US equity market session date (America/New_York).
    Before 16:05 ET on a weekday, rolls back to the prior trading day so incomplete
    intraday bars never distort daily OHLCV, RTH-OVN, or VCP volume asymmetry.
    """
    if now_ny is None:
        now_ny = datetime.now(zoneinfo.ZoneInfo("America/New_York"))
    d = pd.Timestamp(now_ny.date())
    if now_ny.weekday() == 5:  # Saturday -> Friday
        return d - pd.Timedelta(days=1)
    if now_ny.weekday() == 6:  # Sunday -> Friday
        return d - pd.Timedelta(days=2)
    if now_ny.hour < 16 or (now_ny.hour == 16 and now_ny.minute < 5):
        prev = d - pd.Timedelta(days=1)
        if prev.weekday() == 6:
            prev -= pd.Timedelta(days=2)
        elif prev.weekday() == 5:
            prev -= pd.Timedelta(days=1)
        return prev
    return d


def sync_daily_ohlcv(
    cache_dir: Path,
    tickers: Optional[list[str]] = None,
    start_date: str = "2010-01-01",
    force_sync: bool = False,
) -> tuple[pd.DataFrame, dict]:
    """
    Incrementally syncs daily OHLCV bars to `cache_dir/daily_ohlcv.parquet`.
    - Cold start: downloads full history from `start_date`.
    - Warm start: downloads only missing delta days + auto-backfills newly added tickers.
    - Always enforces the 16:05 ET completed-close guard.
    """
    t0 = time.time()
    cache_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = cache_dir / "daily_ohlcv.parquet"
    tickers = tickers or ALL_TICKERS
    target_dt = get_last_completed_market_date()

    if not parquet_path.exists():
        raw = yf.download(
            tickers, start=start_date, interval="1d", group_by="ticker",
            auto_adjust=True, threads=True, progress=False,
        )
        raw.index = pd.to_datetime(raw.index).tz_localize(None)
        raw = raw[raw.index.normalize() <= target_dt]
        raw.to_parquet(parquet_path)
        return raw, {
            "mode": "COLD_FULL_DOWNLOAD",
            "rows_added": int(len(raw)),
            "high_watermark": str(raw.index.max())[:10],
            "elapsed_sec": round(time.time() - t0, 2),
        }

    raw = pd.read_parquet(parquet_path)
    raw.index = pd.to_datetime(raw.index).tz_localize(None)

    # Strip incomplete intraday bars if present
    pre_len = len(raw)
    raw = raw[raw.index.normalize() <= target_dt]
    stripped = pre_len - len(raw)

    # Auto-backfill any tickers missing from the cache
    existing_tks = set(raw.columns.get_level_values(0)) if isinstance(raw.columns, pd.MultiIndex) else set()
    missing_tks = [t for t in tickers if t not in existing_tks]
    if missing_tks:
        add_df = yf.download(
            missing_tks, start=start_date, interval="1d", group_by="ticker",
            auto_adjust=True, threads=True, progress=False,
        )
        if add_df is not None and not add_df.empty:
            add_df.index = pd.to_datetime(add_df.index).tz_localize(None)
            add_df = add_df[add_df.index.normalize() <= target_dt]
            if not isinstance(add_df.columns, pd.MultiIndex) and len(missing_tks) == 1:
                add_df.columns = pd.MultiIndex.from_product([missing_tks, add_df.columns])
            raw = pd.concat([raw, add_df], axis=1)
            raw = raw.loc[:, ~raw.columns.duplicated(keep="last")].sort_index()
            raw.to_parquet(parquet_path)

    last_dt = pd.Timestamp(raw.index.max()).tz_localize(None)
    days_behind = (target_dt.normalize() - last_dt.normalize()).days

    if days_behind <= 0 and not force_sync and stripped == 0:
        return raw, {
            "mode": "CACHE_HIT_ZERO_NETWORK",
            "rows_added": 0,
            "high_watermark": str(last_dt)[:10],
            "elapsed_sec": round(time.time() - t0, 2),
        }

    fetch_start = (last_dt - pd.Timedelta(days=3)).strftime("%Y-%m-%d")
    delta = yf.download(
        tickers, start=fetch_start, interval="1d", group_by="ticker",
        auto_adjust=True, threads=True, progress=False,
    )
    rows_added = 0
    if delta is not None and not delta.empty:
        delta.index = pd.to_datetime(delta.index).tz_localize(None)
        delta = delta[delta.index.normalize() <= target_dt]
        combined = pd.concat([raw, delta], axis=0)
        combined = combined[~combined.index.duplicated(keep="last")].sort_index()
        rows_added = max(0, len(combined) - len(raw))
        combined.to_parquet(parquet_path)
        raw = combined
    elif stripped > 0:
        raw.to_parquet(parquet_path)

    return raw, {
        "mode": "DELTA_APPEND",
        "rows_added": int(rows_added),
        "stripped_intraday": int(stripped),
        "high_watermark": str(raw.index.max())[:10],
        "elapsed_sec": round(time.time() - t0, 2),
    }


def fetch_options_and_fundamentals_single(ticker: str, close_px: float, as_of_date: str) -> dict:
    """
    Fetches 20-90 DTE options positioning (Put/Call OI, Volume, 25-delta IV skew)
    and live fundamental/valuation metrics from Yahoo Finance for a single ticker.
    """
    res = {
        "ticker": ticker,
        "as_of_date": as_of_date,
        "opt_pc_oi_ratio": np.nan,
        "opt_pc_vol_ratio": np.nan,
        "opt_call_oi_20_90d": 0,
        "opt_put_oi_20_90d": 0,
        "opt_iv_skew_25d": 0.0,
        "opt_flow_score": 0.0,
        "rev_growth": np.nan,
        "earnings_growth": np.nan,
        "profit_margin": np.nan,
        "roe": np.nan,
        "trailing_pe": 0.0,
        "forward_pe": 0.0,
        "peg_ratio": 0.0,
        "ev_ebitda": 0.0,
        "price_to_book": 0.0,
        "free_cashflow": 0.0,
        "operating_cashflow": 0.0,
        "net_income": 0.0,
        "market_cap": 0.0,
        "target_mean_price": close_px,
        "fund_quality_score": 0.0,
    }
    try:
        tk = yf.Ticker(ticker)
        info = tk.info or {}
        res["rev_growth"] = float(info.get("revenueGrowth") or np.nan)
        res["earnings_growth"] = float(info.get("earningsGrowth") or np.nan)
        res["profit_margin"] = float(info.get("profitMargins") or np.nan)
        res["roe"] = float(info.get("returnOnEquity") or np.nan)
        res["trailing_pe"] = float(info.get("trailingPE") or 0.0)
        res["forward_pe"] = float(info.get("forwardPE") or 0.0)
        res["peg_ratio"] = float(info.get("pegRatio") or info.get("trailingPegRatio") or 0.0)
        res["ev_ebitda"] = float(info.get("enterpriseToEbitda") or 0.0)
        res["price_to_book"] = float(info.get("priceToBook") or 0.0)
        res["free_cashflow"] = float(info.get("freeCashflow") or 0.0)
        res["operating_cashflow"] = float(info.get("operatingCashflow") or 0.0)
        res["net_income"] = float(info.get("netIncomeToCommon") or 0.0)
        res["market_cap"] = float(info.get("marketCap") or 0.0)
        res["target_mean_price"] = float(info.get("targetMeanPrice") or close_px)

        # Fundamental quality score in [-1, +1]
        fq_parts = []
        if not np.isnan(res["rev_growth"]):
            fq_parts.append(np.tanh(res["rev_growth"] / 0.15))
        if not np.isnan(res["profit_margin"]):
            fq_parts.append(np.tanh((res["profit_margin"] - 0.10) / 0.12))
        if not np.isnan(res["roe"]):
            fq_parts.append(np.tanh((res["roe"] - 0.12) / 0.15))
        if fq_parts:
            res["fund_quality_score"] = float(np.clip(np.mean(fq_parts), -1.0, 1.0))

        # 20-90 DTE options positioning
        exps = tk.options or []
        today = pd.Timestamp(as_of_date)
        valid_exps = [e for e in exps if 20 <= (pd.Timestamp(e) - today).days <= 90][:3]
        call_oi, put_oi, call_vol, put_vol = 0.0, 0.0, 0.0, 0.0
        put_ivs, call_ivs = [], []
        for exp in valid_exps:
            ch = tk.option_chain(exp)
            calls, puts = ch.calls, ch.puts
            if not calls.empty:
                call_oi += float(calls["openInterest"].fillna(0).sum())
                call_vol += float(calls["volume"].fillna(0).sum())
                otm_c = calls[(calls["strike"] >= close_px * 1.04) & (calls["strike"] <= close_px * 1.10)]
                if not otm_c.empty:
                    call_ivs.append(float(otm_c["impliedVolatility"].median()))
            if not puts.empty:
                put_oi += float(puts["openInterest"].fillna(0).sum())
                put_vol += float(puts["volume"].fillna(0).sum())
                otm_p = puts[(puts["strike"] <= close_px * 0.96) & (puts["strike"] >= close_px * 0.90)]
                if not otm_p.empty:
                    put_ivs.append(float(otm_p["impliedVolatility"].median()))

        res["opt_call_oi_20_90d"] = int(call_oi)
        res["opt_put_oi_20_90d"] = int(put_oi)
        if call_oi > 0:
            res["opt_pc_oi_ratio"] = round(put_oi / call_oi, 3)
        if call_vol > 0:
            res["opt_pc_vol_ratio"] = round(put_vol / call_vol, 3)
        if put_ivs and call_ivs:
            res["opt_iv_skew_25d"] = round(float(np.median(put_ivs) - np.median(call_ivs)), 4)

        # Bullish options flow: low P/C OI ratio & moderate/low put skew
        opt_parts = []
        if not np.isnan(res["opt_pc_oi_ratio"]):
            opt_parts.append(np.tanh((0.85 - res["opt_pc_oi_ratio"]) / 0.45))
        if not np.isnan(res["opt_pc_vol_ratio"]):
            opt_parts.append(np.tanh((0.85 - res["opt_pc_vol_ratio"]) / 0.55))
        if res["opt_iv_skew_25d"] != 0.0:
            opt_parts.append(np.tanh((0.04 - res["opt_iv_skew_25d"]) / 0.05))
        if opt_parts:
            res["opt_flow_score"] = float(np.clip(np.mean(opt_parts), -1.0, 1.0))
    except Exception:
        pass
    return res


def sync_options_and_fundamentals(
    cache_dir: Path,
    candidates_df: pd.DataFrame,
    as_of_date: str,
    force_sync: bool = False,
) -> tuple[pd.DataFrame, dict]:
    """Incrementally caches options & fundamentals per (ticker, as_of_date)."""
    t0 = time.time()
    cache_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = cache_dir / "options_fundamentals_cache.parquet"

    cache_df = pd.read_parquet(parquet_path) if parquet_path.exists() else pd.DataFrame()
    cached_today = set()
    if not cache_df.empty and not force_sync and {"as_of_date", "ticker"}.issubset(cache_df.columns):
        cached_today = set(cache_df.loc[cache_df["as_of_date"] == as_of_date, "ticker"].tolist())

    needed = candidates_df[~candidates_df["ticker"].isin(cached_today)]
    if len(needed) == 0:
        today_slice = cache_df[cache_df["as_of_date"] == as_of_date].drop_duplicates(subset=["ticker"], keep="last")
        return today_slice, {"mode": "CACHE_HIT", "queried": 0, "cached": len(candidates_df), "elapsed_sec": round(time.time() - t0, 2)}

    new_records = []
    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = {
            ex.submit(fetch_options_and_fundamentals_single, row["ticker"], float(row["close"]), as_of_date): row["ticker"]
            for _, row in needed.iterrows()
        }
        for fut in as_completed(futs):
            try:
                new_records.append(fut.result())
            except Exception:
                pass

    new_df = pd.DataFrame(new_records)
    combined = pd.concat([cache_df, new_df], ignore_index=True) if not cache_df.empty else new_df
    combined = combined.drop_duplicates(subset=["ticker", "as_of_date"], keep="last")
    combined.to_parquet(parquet_path, index=False)

    today_slice = combined[combined["as_of_date"] == as_of_date].drop_duplicates(subset=["ticker"], keep="last")
    return today_slice, {
        "mode": "DELTA_FETCH",
        "queried": len(new_records),
        "cached": len(cached_today),
        "elapsed_sec": round(time.time() - t0, 2),
    }


def save_manifest(cache_dir: Path, payload: dict) -> Path:
    path = cache_dir / "watermark_manifest.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return path
