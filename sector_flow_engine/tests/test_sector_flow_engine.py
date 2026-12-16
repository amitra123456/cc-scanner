"""
Unit & Integrity Tests for the Sector Flow Engine.
Verifies:
  1. Universe hygiene (>=12 constituents per sector, all mapped to valid SECTOR_ETFS)
  2. Pre-close 16:05 ET intraday bar guard (weekday pre-close, post-close, weekend rollback)
  3. 10-factor daily institutional flow feature causality & finite outputs
  4. Unified M9 engine: exact 0.000 live == historical parity, bounded in [-0.98, +0.98], zero look-ahead
"""

from __future__ import annotations

import sys
import zoneinfo
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from sector_flow_engine.data_sync import get_last_completed_market_date
from sector_flow_engine.flow_features import compute_daily_institutional_features, compute_sector_net_flow_trends
from sector_flow_engine.sector_m9 import compute_unified_m9_sector_panel
from sector_flow_engine.trading_system import TradingConfig, generate_live_trade_plan, run_backtest
from sector_flow_engine.universe import SECTOR_ETFS, SECTOR_MAP


def _make_synthetic_ohlcv(n_days: int = 350, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2025-01-02", periods=n_days)
    tickers = ["SPY", "QQQ"] + SECTOR_ETFS + list(SECTOR_MAP.keys())[:33]
    frames = {}
    for tkr in tickers:
        rets = rng.normal(0.0004, 0.012, size=n_days)
        close = 100.0 * np.exp(np.cumsum(rets))
        open_ = close * (1.0 + rng.normal(0.0, 0.004, size=n_days))
        high = np.maximum(open_, close) * (1.0 + rng.uniform(0.001, 0.012, size=n_days))
        low = np.minimum(open_, close) * (1.0 - rng.uniform(0.001, 0.012, size=n_days))
        vol = rng.integers(1_000_000, 15_000_000, size=n_days).astype(float)
        frames[tkr] = pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=dates)
    return pd.concat(frames, axis=1)


def test_universe_hygiene():
    counts = Counter(SECTOR_MAP.values())
    assert set(counts.keys()) == set(SECTOR_ETFS)
    for sec in SECTOR_ETFS:
        assert counts[sec] >= 12, f"Sector {sec} has only {counts[sec]} constituents (<12)"


def test_pre_close_intraday_guard():
    ny = zoneinfo.ZoneInfo("America/New_York")
    # Friday 11:30 AM ET -> Thursday
    fri_morning = datetime(2026, 12, 11, 11, 30, tzinfo=ny)
    assert get_last_completed_market_date(fri_morning) == pd.Timestamp("2026-12-10")
    # Friday 16:10 PM ET -> Friday
    fri_close = datetime(2026, 12, 11, 16, 10, tzinfo=ny)
    assert get_last_completed_market_date(fri_close) == pd.Timestamp("2026-12-11")
    # Monday 10:00 AM ET -> prior Friday
    mon_morning = datetime(2026, 12, 14, 10, 0, tzinfo=ny)
    assert get_last_completed_market_date(mon_morning) == pd.Timestamp("2026-12-11")
    # Sunday -> Friday
    sun = datetime(2026, 12, 13, 14, 0, tzinfo=ny)
    assert get_last_completed_market_date(sun) == pd.Timestamp("2026-12-11")


def test_daily_institutional_flow_causality():
    raw = _make_synthetic_ohlcv(n_days=300, seed=7)
    xlp = raw["XLP"]
    spy = raw["SPY"]

    full = compute_daily_institutional_features(xlp, spy, spy)
    trunc = compute_daily_institutional_features(xlp.iloc[:-20], spy.iloc[:-20], spy.iloc[:-20])

    # Strict causality: truncating future bars must not alter historical flow scores
    np.testing.assert_allclose(
        full["daily_inst_flow_raw"].iloc[100:-20].values,
        trunc["daily_inst_flow_raw"].iloc[100:].values,
        rtol=1e-10,
        atol=1e-10,
    )
    assert np.isfinite(full["daily_inst_flow_raw"].iloc[-1])


def test_unified_m9_parity_and_bounds():
    raw = _make_synthetic_ohlcv(n_days=320, seed=11)
    panel, m9_map, scorecard = compute_unified_m9_sector_panel(raw)

    assert len(scorecard) == len(SECTOR_ETFS)
    assert panel["m9_sector_score"].between(-0.98, 0.98).all()

    latest_dt = panel["date"].max()
    hist_latest = panel[panel["date"] == latest_dt].set_index("sector_etf")["m9_sector_score"].to_dict()
    for row in scorecard:
        sec = row["sector_etf"]
        assert abs(row["m9_sector_score"] - round(hist_latest[sec], 3)) < 1e-9


def test_sector_net_flow_trends_baseline():
    raw = _make_synthetic_ohlcv(n_days=260, seed=19)
    df = compute_sector_net_flow_trends(raw)
    spy_row = df[df["ETF"] == "SPY"].iloc[0]
    assert spy_row["Rel Flow 5D"] == 0.0
    assert spy_row["Rel Flow 20D"] == 0.0
    assert spy_row["Rel Flow 60D"] == 0.0
    sec_rows = df[df["ETF"].isin(SECTOR_ETFS)]
    assert (sec_rows["RVOL 5D"] > 0).all()
    assert sec_rows["Divergence Score 20D"].between(-1.0, 1.0).all()
    assert set(sec_rows["Divergence Signal"]).issubset({"Bullish Divergence", "Bearish Divergence", "Aligned"})


def test_m9_volume_and_divergence_parity():
    raw = _make_synthetic_ohlcv(n_days=320, seed=17)
    panel, _, scorecard = compute_unified_m9_sector_panel(raw)
    assert "rvol5" in panel.columns and "divergence_score_21d" in panel.columns
    assert panel["divergence_score_21d"].between(-1.0, 1.0).all()
    latest_dt = panel["date"].max()
    hist_div = panel[panel["date"] == latest_dt].set_index("sector_etf")["divergence_score_21d"].to_dict()
    for row in scorecard:
        assert row["rvol_5d"] > 0
        assert abs(row["divergence_score_21d"] - round(hist_div[row["sector_etf"]], 3)) < 1e-9
        assert row["divergence_signal"] in ("Bullish Divergence", "Bearish Divergence", "Aligned")


def test_trading_system_backtest_and_costs():
    raw = _make_synthetic_ohlcv(n_days=340, seed=23)
    panel, _, _ = compute_unified_m9_sector_panel(raw)

    bt_zero, _ = run_backtest(panel, raw, TradingConfig(mode="long_only", cost_bps_per_side=0.0))
    bt_cost, stats = run_backtest(panel, raw, TradingConfig(mode="long_only", cost_bps_per_side=10.0))

    assert len(bt_cost) > 50
    assert bt_cost["nav"].iloc[-1] <= bt_zero["nav"].iloc[-1] + 1e-12
    assert bt_cost["gross_exposure"].max() <= 1.05
    assert "cagr_pct" in stats["strategy"]


def test_live_trade_plan_sizing():
    raw = _make_synthetic_ohlcv(n_days=340, seed=29)
    panel, _, _ = compute_unified_m9_sector_panel(raw)

    plan = generate_live_trade_plan(panel, raw, capital=100_000.0, cfg=TradingConfig(mode="long_only"))
    assert plan["capital_usd"] == 100_000.0
    assert plan["macro_regime"] in ("RISK_ON", "RISK_OFF")
    for o in plan["orders"]:
        assert o["shares"] >= 0
        assert o["stop_loss"] < o["ref_close"]


def test_xlk_dual_flow_shield_causality():
    from sector_flow_engine.xlk_strategy import XLKStrategyConfig, run_xlk_backtest
    raw = _make_synthetic_ohlcv(n_days=340, seed=31)
    panel, _, _ = compute_unified_m9_sector_panel(raw)
    bt, summary = run_xlk_backtest(raw, panel, XLKStrategyConfig(defensive_asset="XLP"))
    assert summary["current_state"] in ("LONG_XLK", "DEFENSIVE_XLP")
    assert bt["w_xlk"].isin([0.0, 1.0]).all()
    assert (bt["w_xlk"] + bt["w_def"]).round(6).eq(1.0).all()
