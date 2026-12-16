"""
CLI to plot 1-year price and institutional flow for any Sector ETF (e.g. XLP, SMH, XLE).

Usage:
    python scripts/plot_sector.py XLP
    python scripts/plot_sector.py XLE --out data/outputs/xle_custom.png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from sector_flow_engine.charts import plot_single_sector_1y


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot 1-year price and institutional flow for a Sector ETF")
    parser.add_argument("etf", help="Sector ETF ticker (e.g., XLP, XLY, XLV, SMH, XLE, XLF)")
    parser.add_argument("--out", type=Path, default=None, help="Output PNG path")
    args = parser.parse_args()

    cache_dir = ROOT_DIR / "data" / "cache"
    raw_daily = pd.read_parquet(cache_dir / "daily_ohlcv.parquet")
    m9_panel = pd.read_parquet(cache_dir / "sector_m9_historical_trends.parquet")

    etf = args.etf.upper()
    out_path = args.out or (ROOT_DIR / "data" / "outputs" / f"{etf.lower()}_price_and_flow_1y.png")
    plot_single_sector_1y(etf, m9_panel, raw_daily, out_path)
    print(f"Saved chart: {out_path}")


if __name__ == "__main__":
    main()
