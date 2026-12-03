"""Chart: rebuilt Overall Market Meter (monthly) against the author's published readings."""
from pathlib import Path
import pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
P = Path(__file__).resolve().parent.parent
M = pd.read_csv(P / "results" / "meter_monthly.csv", parse_dates=[0], index_col=0).loc["2009-01-01":]
V = pd.read_csv(P / "results" / "meter_validation.csv", parse_dates=["date"])
fig, ax = plt.subplots(figsize=(11, 5), dpi=150)
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
for sp in ("left", "bottom"):
    ax.spines[sp].set_color("#c8c8c8")
for y0, y1, lab in [(0.75, 1.5, "Bearish"), (1.5, 2.5, "Slightly Bearish"), (2.5, 3.5, "Neutral"), (3.5, 4.5, "Slightly Bullish"),
                    (4.5, 5.5, "Bullish")]:
    ax.axhline(y0, color="#e7e7e7", lw=0.8)
    ax.text(M.index[-1] + pd.Timedelta(days=40), (y0 + y1) / 2, lab, va="center", fontsize=8.5, color="#666666")
ax.step(M.index, M.meter, where="post", color="#257de0", lw=2, label="Rebuilt meter (monthly, data public at the time)")
ax.scatter(V.date, V.author, s=70, color="#f47230", edgecolor="white", lw=1.5, zorder=3, label="Author's published reading")
ax.set_ylim(0.5, 5.3); ax.set_xlim(M.index[0], M.index[-1] + pd.Timedelta(days=500))
ax.tick_params(colors="#555555", labelsize=9)
ax.set_title("Overall Market Meter: rebuilt from free data vs the author's published readings", loc="left", fontsize=12,
             color="#111111", pad=22)
ax.text(0, 1.02, "7 factors, each 0-6, averaged; rules fixed in METER_RULES.md before computing",
        transform=ax.transAxes, fontsize=8.5, color="#666666")
ax.legend(frameon=False, fontsize=9, loc="lower left")
fig.tight_layout(); fig.savefig(P / "results" / "meter_vs_author.png"); print("saved")
