"""Growth chart: base strategy and selected variants vs SPY total return, the same-beta SPY + T-bill mix and the
random-pick placebo range."""
from pathlib import Path
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
P = Path(__file__).resolve().parent.parent; R = P / "results"
AMZN_D = Path(r"C:\Users\amitr\Documents\Claude\amzn_wheel_audit\data")
ld = lambda n: pd.read_csv(R / f"bt_{n}_equity.csv", parse_dates=["date"]).set_index("date").equity
base = ld("base"); idx = base.index
spy = pd.read_csv(AMZN_D / "SPY.csv", parse_dates=["date"]).set_index("date").adj_close.reindex(idx).ffill()
summ = pd.read_csv(R / "bt_summary.csv")
beta = float(summ[(summ.name == "base") & (summ.period == "full")].beta.iloc[0])
irx = pd.read_csv(AMZN_D / "_IRX_long.csv", parse_dates=["date"]).set_index("date").close / 100
rf = (irx.reindex(idx).ffill().shift(1) * idx.to_series().diff().dt.days / 365).fillna(0)
mix = (1 + (beta * spy.pct_change() + (1 - beta) * rf).fillna(0)).cumprod()
pl = pd.concat([ld(f"placebo_{k:02d}") for k in range(20) if (R / f"bt_placebo_{k:02d}_equity.csv").exists()], axis=1)
fig, ax = plt.subplots(figsize=(11, 5.6), dpi=150)
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
for sp in ("left", "bottom"):
    ax.spines[sp].set_color("#c8c8c8")
ax.grid(axis="y", color="#e7e7e7", lw=0.8); ax.set_axisbelow(True)
if len(pl.columns):
    ax.fill_between(idx, pl.min(axis=1) / 1e6, pl.max(axis=1) / 1e6, color="#9c9c9c", alpha=0.25, lw=0,
                    label=f"Random-pick placebo, range of {len(pl.columns)} runs")
series = [("SPY total return", spy / spy.iloc[0], "#00b894"), (f"SPY {beta*100:.0f}% + T-bills", mix, "#f2a600"),
          ("Base strategy (rebuilt meter)", base / 1e6, "#257de0")]
if (R / "bt_V4_author_readings_equity.csv").exists():
    series.append(("Strikes from the author's own readings", ld("V4_author_readings") / 1e6, "#f47230"))
ends = []
for lab, s, col in series:
    ax.plot(s.index, s.values, color=col, lw=2, label=lab); ends.append((s.iloc[-1], lab, col))
ends.sort(); ys = [e[0] for e in ends]
for i in range(1, len(ys)):
    if ys[i] - ys[i - 1] < 0.12:
        ys[i] = ys[i - 1] + 0.12
for (v, lab, col), yl in zip(ends, ys):
    ax.annotate(f"{v:.2f}x", xy=(idx[-1], v), xytext=(idx[-1] + pd.Timedelta(days=40), yl), textcoords="data",
                va="center", fontsize=9, color="#222222")
ax.set_xlim(idx[0], idx[-1] + pd.Timedelta(days=260))
ax.set_ylabel("Growth of $1", color="#333333"); ax.tick_params(colors="#555555", labelsize=9)
ax.set_title("Covered Calls Advisor rebuild: S&P 500 buy-writes on real option quotes, Feb 2019 to Dec 2026",
             loc="left", fontsize=12, color="#111111", pad=22)
ax.text(0, 1.02, "10 positions, oversold + IV above VIX entries, 2-week calls, strike set by the market meter",
        transform=ax.transAxes, fontsize=8.5, color="#666666")
ax.legend(frameon=False, fontsize=9, loc="upper left")
fig.tight_layout(); fig.savefig(R / "bt_growth.png"); print("saved")
