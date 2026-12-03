"""Scatter: each of the 252 settings, return vs buy & hold in the selection years (2019-02..2022-12) against the
same in the test years (2023..2026-12). Highlights the 10 best in the selection years."""
from pathlib import Path
import pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
P = Path(__file__).resolve().parent.parent
T = pd.read_csv(P / "results" / "grid_summary.csv")
top = T.sort_values("cagr_is", ascending=False).head(10)
fig, ax = plt.subplots(figsize=(8.5, 6), dpi=150)
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
for sp in ("left", "bottom"):
    ax.spines[sp].set_color("#c8c8c8")
ax.axhline(0, color="#9c9c9c", lw=1); ax.axvline(0, color="#9c9c9c", lw=1)
ax.scatter(T.x_cagr_is * 100, T.x_cagr_oos * 100, s=36, color="#257de0", alpha=0.55, edgecolor="white", lw=0.8,
           label="All 252 settings")
ax.scatter(top.x_cagr_is * 100, top.x_cagr_oos * 100, s=64, color="#f47230", edgecolor="white", lw=1.2,
           label="10 best in the selection years")
ax.set_xlabel("Selection years, Feb 2019 to Dec 2022: CAGR minus buy & hold (points)", fontsize=9.5, color="#333333")
ax.set_ylabel("Test years, 2023 to Dec 2026: CAGR minus buy & hold (points)", fontsize=9.5, color="#333333")
ax.tick_params(colors="#555555", labelsize=9)
ax.text(0.99, 0.98, "beat buy & hold in both", transform=ax.transAxes, ha="right", va="top", fontsize=8.5, color="#666666")
ax.text(0.99, 0.02, "beat it only in the selection years", transform=ax.transAxes, ha="right", va="bottom", fontsize=8.5,
        color="#666666")
ax.set_title("Picking the best tenor and delta did not carry forward", loc="left", fontsize=12, color="#111111", pad=22)
ax.text(0, 1.02, "AMZN, real option quotes; rank correlation between the two periods: -0.06",
        transform=ax.transAxes, fontsize=8.5, color="#666666")
ax.legend(frameon=False, fontsize=9, loc="upper left")
fig.tight_layout(); fig.savefig(P / "results" / "grid_is_vs_oos.png"); print("saved")
