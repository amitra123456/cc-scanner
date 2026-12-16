"""
Run 15-Year Strictly Causal Backtest of the Sector Flow Trading System.

Usage:
    python scripts/run_backtest.py
    python scripts/run_backtest.py --rebalance-days 21 --cost-bps 10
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

from sector_flow_engine.trading_system import TradingConfig, run_backtest


def plot_backtest(bt_lo: pd.DataFrame, bt_ls: pd.DataFrame, st_lo: dict, st_ls: dict, out_path: Path) -> None:
    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(14.5, 9.2), sharex=True, facecolor="#0f172a",
        gridspec_kw={"height_ratios": [1.5, 1.0], "hspace": 0.14},
    )
    for ax in (ax1, ax2):
        ax.set_facecolor("#1e293b")
        ax.grid(color="#334155", linestyle=":", alpha=0.6)
        ax.tick_params(colors="#cbd5e1", labelsize=9.5)
        for sp in ax.spines.values():
            sp.set_color("#334155")

    s_lo = st_lo["strategy"]
    s_ls = st_ls["strategy"]
    s_spy = st_lo["spy_benchmark"]

    ax1.plot(bt_lo.index, bt_lo["nav"], color="#10b981", linewidth=2.3,
             label=f"M9 Long-Only (CAGR {s_lo['cagr_pct']:.1f}% | Sharpe {s_lo['sharpe']:.2f} | MaxDD {s_lo['max_drawdown_pct']:.1f}%)")
    ax1.plot(bt_ls.index, bt_ls["nav"], color="#38bdf8", linewidth=2.1,
             label=f"M9 Long/Short (CAGR {s_ls['cagr_pct']:.1f}% | Sharpe {s_ls['sharpe']:.2f} | MaxDD {s_ls['max_drawdown_pct']:.1f}%)")
    ax1.plot(bt_lo.index, bt_lo["spy_nav"], color="#94a3b8", linestyle="--", linewidth=1.7,
             label=f"SPY Buy & Hold (CAGR {s_spy['cagr_pct']:.1f}% | Sharpe {s_spy['sharpe']:.2f} | MaxDD {s_spy['max_drawdown_pct']:.1f}%)")
    ax1.set_yscale("log")
    ax1.set_ylabel("Growth of $1 (Log Scale)", color="#e2e8f0", fontsize=10.5, fontweight="bold")
    ax1.set_title(
        f"Sector Flow Trading System — 15-Year Strictly Causal Backtest ({st_lo['start_date']} to {st_lo['end_date']}, 5 bps/side cost)",
        color="#f8fafc", fontsize=13.0, fontweight="bold", pad=12,
    )
    ax1.legend(loc="upper left", fontsize=9.0, facecolor="#0f172a", edgecolor="#334155", labelcolor="#f8fafc")

    ax2.fill_between(bt_lo.index, bt_lo["spy_drawdown"] * 100.0, 0, color="#94a3b8", alpha=0.20, label="SPY Drawdown")
    ax2.plot(bt_lo.index, bt_lo["drawdown"] * 100.0, color="#10b981", linewidth=1.8, label="M9 Long-Only DD")
    ax2.plot(bt_ls.index, bt_ls["drawdown"] * 100.0, color="#38bdf8", linewidth=1.6, label="M9 Long/Short DD")
    ax2.set_ylabel("Drawdown (%)", color="#e2e8f0", fontsize=10.5, fontweight="bold")
    ax2.set_xlabel("Date", color="#cbd5e1", fontsize=10)
    ax2.legend(loc="lower left", ncol=3, fontsize=8.8, facecolor="#0f172a", edgecolor="#334155", labelcolor="#f8fafc")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_path, dpi=160, bbox_inches="tight", facecolor="#0f172a")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Backtest the Sector Flow Trading System (2011-Present)")
    parser.add_argument("--rebalance-days", type=int, default=10, help="Rebalance interval in trading days (default: 10)")
    parser.add_argument("--cost-bps", type=float, default=5.0, help="One-way transaction cost in bps (default: 5.0)")
    parser.add_argument("--target-vol", type=float, default=0.15, help="Annualized vol cap (0 to disable, default: 0.15)")
    args = parser.parse_args()

    cache_dir = ROOT_DIR / "data" / "cache"
    out_dir = ROOT_DIR / "data" / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    raw_daily = pd.read_parquet(cache_dir / "daily_ohlcv.parquet")
    m9_panel = pd.read_parquet(cache_dir / "sector_m9_historical_trends.parquet")
    tv = args.target_vol if args.target_vol > 0 else None

    cfg_lo = TradingConfig(mode="long_only", rebalance_days=args.rebalance_days, cost_bps_per_side=args.cost_bps, target_vol=tv)
    cfg_ls = TradingConfig(mode="long_short", rebalance_days=args.rebalance_days, cost_bps_per_side=args.cost_bps, target_vol=tv)

    bt_lo, st_lo = run_backtest(m9_panel, raw_daily, cfg_lo)
    bt_ls, st_ls = run_backtest(m9_panel, raw_daily, cfg_ls)

    print("=" * 98)
    print(f"  SECTOR FLOW TRADING SYSTEM — 15-YEAR CAUSAL BACKTEST ({st_lo['start_date']} -> {st_lo['end_date']})")
    print(f"  Rebalance: {args.rebalance_days}d | Cost: {args.cost_bps} bps/side | Vol Cap: {tv or 'OFF'}")
    print("=" * 98)
    rows = [
        ("M9 Long-Only (Defensive Cash)", st_lo["strategy"], st_lo["annualized_turnover_x"], st_lo["avg_gross_exposure_pct"]),
        ("M9 Long/Short (Risk-Off Hedge)", st_ls["strategy"], st_ls["annualized_turnover_x"], st_ls["avg_gross_exposure_pct"]),
        ("SPY Buy & Hold Benchmark", st_lo["spy_benchmark"], 0.0, 100.0),
    ]
    print(f"{'Strategy':32s} | {'CAGR':>7s} | {'Vol':>6s} | {'Sharpe':>6s} | {'Sortino':>7s} | {'MaxDD':>7s} | {'Calmar':>6s} | {'Turn/yr':>7s} | {'Exp%':>5s}")
    print("-" * 98)
    for name, m, to, exp in rows:
        print(f"{name:32s} | {m['cagr_pct']:6.2f}% | {m['ann_vol_pct']:5.2f}% | {m['sharpe']:6.2f} | {m['sortino']:7.2f} | {m['max_drawdown_pct']:6.2f}% | {m['calmar']:6.2f} | {to:6.2f}x | {exp:4.1f}%")

    print("\nSub-Period Comparison (CAGR / MaxDD):")
    for sp_name, sp_data in st_lo["subperiods"].items():
        lo_s = sp_data["strategy"]
        ls_s = st_ls["subperiods"][sp_name]["strategy"]
        spy_s = sp_data["spy"]
        print(f"  {sp_name:10s} | Long-Only: {lo_s['cagr_pct']:+6.1f}% (DD {lo_s['max_drawdown_pct']:6.1f}%) | Long/Short: {ls_s['cagr_pct']:+6.1f}% (DD {ls_s['max_drawdown_pct']:6.1f}%) | SPY: {spy_s['cagr_pct']:+6.1f}% (DD {spy_s['max_drawdown_pct']:6.1f}%)")

    summary_path = out_dir / "backtest_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump({"long_only": st_lo, "long_short": st_ls}, f, indent=2)

    chart_path = out_dir / "trading_system_15y_backtest.png"
    plot_backtest(bt_lo, bt_ls, st_lo, st_ls, chart_path)
    print(f"\nSaved summary -> {summary_path}")
    print(f"Saved chart   -> {chart_path}")


if __name__ == "__main__":
    main()
