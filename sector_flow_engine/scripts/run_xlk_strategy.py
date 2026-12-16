"""
CLI to run the XLK Dual-Flow Shield Strategy (15-Year Backtest + Live Signal + Chart).

Usage:
    python scripts/run_xlk_strategy.py
    python scripts/run_xlk_strategy.py --defensive XLP --capital 100000
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from sector_flow_engine.xlk_strategy import XLKStrategyConfig, run_xlk_backtest


def plot_xlk_strategy(bt: pd.DataFrame, summary: dict, out_path: Path) -> None:
    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(14.5, 8.8), sharex=True, facecolor="#0f172a",
        gridspec_kw={"height_ratios": [1.5, 1.0], "hspace": 0.14},
    )
    for ax in (ax1, ax2):
        ax.set_facecolor("#1e293b")
        ax.grid(color="#334155", linestyle=":", alpha=0.6)
        ax.tick_params(colors="#cbd5e1", labelsize=9.5)
        for sp in ax.spines.values():
            sp.set_color("#334155")

    s = summary["strategy"]
    b = summary["xlk_buy_and_hold"]
    ax1.fill_between(bt.index, bt["nav"].min() * 0.9, bt["nav"].max() * 1.1,
                     where=(bt["w_xlk"] < 0.5), color="#f59e0b", alpha=0.10, label=f"Defensive ({summary['defensive_asset']}) Window")
    ax1.plot(bt.index, bt["nav"], color="#10b981", linewidth=2.2,
             label=f"XLK Dual-Flow Shield -> {summary['defensive_asset']} (CAGR {s['cagr_pct']:.2f}% | Sharpe {s['sharpe']:.2f} | MaxDD {s['max_drawdown_pct']:.1f}%)")
    ax1.plot(bt.index, bt["bh_nav"], color="#94a3b8", linestyle="--", linewidth=1.6,
             label=f"XLK Buy & Hold (CAGR {b['cagr_pct']:.2f}% | Sharpe {b['sharpe']:.2f} | MaxDD {b['max_drawdown_pct']:.1f}%)")
    ax1.set_yscale("log")
    ax1.set_ylabel("Growth of $1 (Log Scale)", color="#e2e8f0", fontsize=10.5, fontweight="bold")
    ax1.set_title(
        f"XLK Dual-Flow Shield Strategy — 15-Year Strictly Causal Backtest ({summary['round_trip_switches_15y']} switches | Current: {summary['current_state']})",
        color="#f8fafc", fontsize=12.8, fontweight="bold", pad=12,
    )
    ax1.legend(loc="upper left", fontsize=8.8, facecolor="#0f172a", edgecolor="#334155", labelcolor="#f8fafc")

    ax2.fill_between(bt.index, bt["bh_drawdown"] * 100.0, 0, color="#94a3b8", alpha=0.22, label="XLK B&H Drawdown")
    ax2.plot(bt.index, bt["drawdown"] * 100.0, color="#10b981", linewidth=1.8, label="XLK Dual-Flow Shield Drawdown")
    ax2.set_ylabel("Drawdown (%)", color="#e2e8f0", fontsize=10.5, fontweight="bold")
    ax2.set_xlabel("Date", color="#cbd5e1", fontsize=10)
    ax2.legend(loc="lower left", ncol=2, fontsize=8.8, facecolor="#0f172a", edgecolor="#334155", labelcolor="#f8fafc")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_path, dpi=160, bbox_inches="tight", facecolor="#0f172a")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run XLK Dual-Flow Shield Strategy")
    parser.add_argument("--defensive", choices=["XLP", "XLP_50_CASH_50", "CASH"], default="XLP")
    parser.add_argument("--capital", type=float, default=100_000.0)
    args = parser.parse_args()

    cache_dir = ROOT_DIR / "data" / "cache"
    out_dir = ROOT_DIR / "data" / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    raw_daily = pd.read_parquet(cache_dir / "daily_ohlcv.parquet")
    m9_panel = pd.read_parquet(cache_dir / "sector_m9_historical_trends.parquet")

    bt, summary = run_xlk_backtest(raw_daily, m9_panel, XLKStrategyConfig(defensive_asset=args.defensive))

    print("=" * 92)
    print(f"  XLK DUAL-FLOW SHIELD STRATEGY (As of {summary['as_of_date']} | Defensive: {args.defensive})")
    print("=" * 92)
    print(f"  Current Signal  : {summary['current_state']}")
    print(f"  XLK Snapshot    : Close ${summary['xlk_close']:.2f} | 20-EMA ${summary['xlk_ema20']:.2f} | 200-SMA ${summary['xlk_sma200']:.2f}")
    print(f"  XLK Flow        : 20D Net Flow {summary['xlk_flow20']:+.2f} | 60D Net Flow {summary['xlk_flow60']:+.2f} | M9 {summary['xlk_m9']:+.3f}")
    print(f"  Re-Entry Rule   : {summary['reentry_trigger']}")
    print(f"  15Y Performance : CAGR {summary['strategy']['cagr_pct']:.2f}% | Vol {summary['strategy']['ann_vol_pct']:.2f}% | Sharpe {summary['strategy']['sharpe']:.2f} | MaxDD {summary['strategy']['max_drawdown_pct']:.2f}% ({summary['round_trip_switches_15y']} switches)")
    print(f"  XLK Buy & Hold  : CAGR {summary['xlk_buy_and_hold']['cagr_pct']:.2f}% | Vol {summary['xlk_buy_and_hold']['ann_vol_pct']:.2f}% | Sharpe {summary['xlk_buy_and_hold']['sharpe']:.2f} | MaxDD {summary['xlk_buy_and_hold']['max_drawdown_pct']:.2f}%")

    with open(out_dir / "xlk_strategy_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    chart_path = out_dir / "xlk_dual_flow_shield_15y.png"
    plot_xlk_strategy(bt, summary, chart_path)
    print(f"\nSaved chart -> {chart_path}")


if __name__ == "__main__":
    main()
