"""Growth of $37,017 over 10 years: strategy on real data vs the spec's model prices vs buy & hold vs same-beta mix."""
from pathlib import Path
import pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mt
import matplotlib.dates

P = Path(__file__).resolve().parent.parent
C = pd.read_parquet(P / "results" / "curves_10y.parquet")
mixcol = [c for c in C if c.startswith("AMZN ")][0]
series = [("Strategy, spec's model prices", "Strategy (spec's model prices)", "#f47230"),
          ("Buy & hold AMZN", "Buy & hold AMZN", "#00b894"),
          ("Strategy, real option data", "Strategy (real data)", "#257de0"),
          (f"{int(mixcol.split()[1][:-1])}% AMZN + {100-int(mixcol.split()[1][:-1])}% T-bills", mixcol, "#f2a600")]
fig, ax = plt.subplots(figsize=(10, 5.6), dpi=150)
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
for sp in ("left", "bottom"):
    ax.spines[sp].set_color("#c8c8c8")
ax.grid(axis="y", color="#e7e7e7", lw=0.8); ax.set_axisbelow(True)
ends = []
for lab, col, colr in series:
    y = C[col].dropna() * 37017
    ax.plot(y.index, y.values, color=colr, lw=2, solid_capstyle="round")
    ends.append((y.values[-1], lab, colr))
ax.set_yscale("log")
ax.yaxis.set_major_formatter(mt.FuncFormatter(lambda v, _: f"${v/1000:,.0f}k"))
ax.yaxis.set_minor_formatter(mt.NullFormatter())
ax.set_yticks([25000, 50000, 100000, 200000, 400000])
ax.tick_params(colors="#555555", labelsize=9)
# direct labels at line ends, nudged apart
ends.sort()
ys = [e[0] for e in ends]
for i in range(1, len(ys)):
    if ys[i] / ys[i - 1] < 1.09:
        ys[i] = ys[i - 1] * 1.09
for (v, lab, colr), yl in zip(ends, ys):
    ax.annotate(f"{lab}  ${v/1000:,.0f}k", xy=(C.index[-1], v), xytext=(C.index[-1] + pd.Timedelta(days=60), yl),
                textcoords="data", va="center", fontsize=9, color="#222222")
    ax.plot([C.index[-1]], [v], "o", ms=5, color=colr)
ax.set_xlim(C.index[0], C.index[-1] + pd.Timedelta(days=1350))
ax.set_title("AMZN regime wheel: growth of $37,017, Dec 2016 to Dec 2026 (log scale)", loc="left", fontsize=12,
             color="#111111", pad=22)
ax.text(0, 1.02, "Real option data = Cboe VXAZN implied vol before Feb 2019, DoltHub end-of-day bid/ask after",
        transform=ax.transAxes, fontsize=8.5, color="#666666")
ax.set_xticks([pd.Timestamp(f"{y}-01-01") for y in range(2018, 2027, 2)])
ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%Y"))
fig.tight_layout()
fig.savefig(P / "results" / "growth_10y.png")
print("saved")
