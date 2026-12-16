"""
Generate Actionable Live Trade Plan / Order Blotter from the Sector Flow Trading System.

Usage:
    python scripts/generate_trade_plan.py --capital 100000 --mode long_only
    python scripts/generate_trade_plan.py --capital 100000 --mode long_short
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from sector_flow_engine.trading_system import TradingConfig, generate_live_trade_plan


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate live trade blotter from Sector Flow Trading System")
    parser.add_argument("--capital", type=float, default=100_000.0, help="Account capital in USD (default: 100000)")
    parser.add_argument("--mode", choices=["long_only", "long_short"], default="long_only", help="Trading mode")
    args = parser.parse_args()

    cache_dir = ROOT_DIR / "data" / "cache"
    out_dir = ROOT_DIR / "data" / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    raw_daily = pd.read_parquet(cache_dir / "daily_ohlcv.parquet")
    m9_panel = pd.read_parquet(cache_dir / "sector_m9_historical_trends.parquet")

    cfg = TradingConfig(mode=args.mode)
    plan = generate_live_trade_plan(m9_panel, raw_daily, capital=args.capital, cfg=cfg)

    print("=" * 98)
    print(f"  SECTOR FLOW TRADING SYSTEM — LIVE TRADE BLOTTER (As of {plan['as_of_date']} | Mode: {plan['mode'].upper()})")
    print(f"  Capital: ${plan['capital_usd']:,.2f} | Macro Regime: {plan['macro_regime']} (SPY ${plan['spy_close']:.2f} vs 200-SMA ${plan['spy_sma200']:.2f})")
    print(f"  Gross Exposure: {plan['gross_exposure_pct']:.1f}% | Net Exposure: {plan['net_exposure_pct']:+.1f}% | Cash Reserve: {plan['cash_reserve_pct']:.1f}%")
    print("=" * 98)
    if not plan["orders"]:
        print("  No qualifying sector positions. Hold 100% Cash / T-Bills.")
    else:
        print(f"{'ETF':5s} | {'Sector':23s} | {'Action':11s} | {'Weight':>7s} | {'Notional':>11s} | {'Shares':>6s} | {'Ref Px':>8s} | {'Stop':>8s} | {'M9':>6s}")
        print("-" * 98)
        for o in plan["orders"]:
            print(
                f"{o['etf']:5s} | {o['sector_name']:23s} | {o['side']:11s} | {o['target_weight_pct']:+6.2f}% | "
                f"${o['notional_usd']:10,.2f} | {o['shares']:6d} | ${o['ref_close']:7.2f} | ${o['stop_loss']:7.2f} | {o['m9_score']:+6.3f}"
            )

    out_path = out_dir / f"live_trade_plan_{args.mode}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
    print(f"\nSaved trade plan -> {out_path}")


if __name__ == "__main__":
    main()
