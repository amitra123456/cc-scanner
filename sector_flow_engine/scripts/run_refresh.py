"""
Main CLI Entrypoint: Refresh the Sector Flow Engine end-to-end.

Usage:
    python scripts/run_refresh.py
    python scripts/run_refresh.py --force-sync
    python scripts/run_refresh.py --skip-options --no-charts
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import zoneinfo
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from sector_flow_engine.charts import plot_single_sector_1y, plot_top3_vs_bottom3_1y
from sector_flow_engine.data_sync import save_manifest, sync_daily_ohlcv
from sector_flow_engine.flow_features import compute_sector_net_flow_trends
from sector_flow_engine.screener import run_4pillar_screener
from sector_flow_engine.sector_m9 import compute_unified_m9_sector_panel


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh Sector Flow Engine (M9 + Net Flow Trends + 4-Pillar Screener)")
    parser.add_argument("--force-sync", action="store_true", help="Force network delta sync even if cache is up to date")
    parser.add_argument("--skip-options", action="store_true", help="Skip live options/fundamentals API calls (fast offline run)")
    parser.add_argument("--no-charts", action="store_true", help="Skip generating PNG charts")
    args = parser.parse_args()

    t0 = time.time()
    cache_dir = ROOT_DIR / "data" / "cache"
    out_dir = ROOT_DIR / "data" / "outputs"
    cache_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    now_et = datetime.now(zoneinfo.ZoneInfo("America/New_York")).strftime("%Y-%m-%d %H:%M:%S ET")
    print("=" * 84)
    print(f"  SECTOR FLOW ENGINE — CAUSAL M9 & STEALTH FLOW REFRESH ({now_et})")
    print("=" * 84)

    # 1. Incremental Daily OHLCV Sync (with 16:05 ET completed-close guard)
    raw_daily, daily_meta = sync_daily_ohlcv(cache_dir, force_sync=args.force_sync)
    print(f"[1/4] Daily OHLCV Sync: {daily_meta['mode']} | Watermark: {daily_meta['high_watermark']} ({daily_meta['elapsed_sec']}s)")

    # 2. Unified 100% Causal 4-Pillar M9 Cross-Sector Rotation Engine
    m9_hist_path = cache_dir / "sector_m9_historical_trends.parquet"
    m9_panel, m9_map, scorecard = compute_unified_m9_sector_panel(raw_daily, save_parquet_path=m9_hist_path)
    scorecard_path = out_dir / "sector_m9_scorecard.json"
    with open(scorecard_path, "w", encoding="utf-8") as f:
        json.dump({
            "as_of_date": daily_meta["high_watermark"],
            "model": "Unified 4-Pillar Causal M9 (30% RTH Flow, 25% VCP Vol, 25% RS vs SPY, 20% Breadth)",
            "sector_scorecard": scorecard,
        }, f, indent=2)

    print("\n[2/4] Cross-Sector Institutional Rotation Rankings (M9):")
    for s in scorecard:
        print(f"  #{s['rank']:2d} | {s['sector_etf']:4s} ({s['sector_name']:24s}) | M9: {s['m9_sector_score']:+.3f} | Breadth: {s['sec_breadth_inflow_pct']:5.1f}% (n={s['constituent_count']:2d}) | {s['sector_regime']}")

    # 3. Multi-Horizon Sector Net Flow Trends (5D, 20D, 60D vs 0 and vs SPY)
    trends_df = compute_sector_net_flow_trends(raw_daily)
    trends_df.to_csv(out_dir / "sector_net_flow_trends.csv", index=False)
    trends_df.to_csv(out_dir / "sector_net_flow_trends.tsv", sep="\t", index=False)
    print(f"\n[3/4] Saved Multi-Horizon Sector Net Flow Trends -> {out_dir / 'sector_net_flow_trends.csv'}")

    # 4. 4-Pillar Stock Screener (Stage-1A Accumulation & Stage-1B Liquidation)
    early_accum, stage3_liq, scr_meta = run_4pillar_screener(
        raw_daily, m9_map, cache_dir, force_sync=args.force_sync, skip_options_api=args.skip_options
    )
    with open(out_dir / "stock_screener_latest.json", "w", encoding="utf-8") as f:
        json.dump({
            "as_of_date": scr_meta["as_of_date"],
            "pre_move_count": scr_meta["pre_move_count"],
            "early_stage_accumulation": early_accum.to_dict(orient="records"),
            "stage3_early_liquidation": stage3_liq.to_dict(orient="records"),
        }, f, indent=2, default=str)
    print(f"[4/4] Screened {scr_meta['pre_move_count']} pre-move stocks -> {len(early_accum)} Accumulation, {len(stage3_liq)} Liquidation")

    if not args.no_charts:
        p1 = plot_top3_vs_bottom3_1y(m9_panel, raw_daily, scorecard, out_dir / "top3_vs_bottom3_sectors_1y.png")
        top_etf = scorecard[0]["sector_etf"]
        p2 = plot_single_sector_1y(top_etf, m9_panel, raw_daily, out_dir / f"{top_etf.lower()}_price_and_flow_1y.png")
        print(f"      Charts saved: {p1.name}, {p2.name}")

    elapsed = round(time.time() - t0, 2)
    save_manifest(cache_dir, {
        "last_run_et": now_et,
        "daily_sync": daily_meta,
        "screener": scr_meta,
        "total_elapsed_sec": elapsed,
    })
    print(f"\nCOMPLETED IN {elapsed}s")


if __name__ == "__main__":
    main()
