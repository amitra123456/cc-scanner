"""
Publication-Grade Dark-Theme Charts for the Sector Flow Engine.
  1. `plot_top3_vs_bottom3_1y`: 1-year M9 institutional rotation + cumulative price return
  2. `plot_single_sector_1y`: 3-panel price (with 50/200-SMA & M9 shading), 20D net/rel flow, and M9 score
  3. `plot_sector_quadrant_dashboard`: 20D relative flow bar chart + 4-quadrant rotation scatter
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sector_flow_engine.flow_features import compute_daily_institutional_features
from sector_flow_engine.universe import SECTOR_META


def plot_top3_vs_bottom3_1y(
    m9_panel: pd.DataFrame,
    raw_daily: pd.DataFrame,
    scorecard: list[dict],
    out_path: Path,
) -> Path:
    """Plots 1-year M9 institutional flow and cumulative return for Top 3 vs Bottom 3 sectors."""
    m9 = m9_panel.copy()
    m9["date"] = pd.to_datetime(m9["date"])
    end_dt = m9["date"].max()
    start_dt = end_dt - pd.Timedelta(days=365)
    m9_1y = m9[m9["date"] >= start_dt].copy()

    top3 = [r["sector_etf"] for r in scorecard[:3]]
    bot3 = [r["sector_etf"] for r in scorecard[-3:]]
    live_m9 = {r["sector_etf"]: r["m9_sector_score"] for r in scorecard}
    ranks = {r["sector_etf"]: r["rank"] for r in scorecard}

    palette = ["#10b981", "#06b6d4", "#3b82f6", "#f59e0b", "#f97316", "#ef4444"]
    colors = {etf: palette[i] for i, etf in enumerate(top3 + bot3)}

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(14.5, 9.8), sharex=True, facecolor="#0f172a",
        gridspec_kw={"height_ratios": [1.1, 1.0], "hspace": 0.14},
    )
    for ax in (ax1, ax2):
        ax.set_facecolor("#1e293b")
        ax.grid(color="#334155", linestyle=":", alpha=0.6)
        ax.tick_params(colors="#cbd5e1", labelsize=9.5)
        for sp in ax.spines.values():
            sp.set_color("#334155")

    ax1.axhspan(0.15, 1.0, color="#10b981", alpha=0.07)
    ax1.axhspan(-1.0, -0.10, color="#ef4444", alpha=0.07)
    ax1.axhline(0.15, color="#10b981", linestyle="--", linewidth=1.0, alpha=0.65, label="Tier 1 Inflow (+0.15)")
    ax1.axhline(0.0, color="#94a3b8", linestyle="-", linewidth=0.8, alpha=0.5)
    ax1.axhline(-0.10, color="#ef4444", linestyle="--", linewidth=1.0, alpha=0.65, label="Tier 3 Outflow (-0.10)")

    end_pts_1 = []
    for etf in top3 + bot3:
        sub = m9_1y[m9_1y["sector_etf"] == etf].sort_values("date")
        y_smooth = sub["m9_sector_score"].ewm(span=5, adjust=False).mean()
        ls = "-" if etf in top3 else "--"
        lw = 2.4 if etf in top3 else 2.0
        lbl = f"{etf} — {SECTOR_META[etf]['name']} (#{ranks[etf]})"
        ax1.plot(sub["date"], y_smooth, color=colors[etf], linestyle=ls, linewidth=lw, label=lbl)
        end_pts_1.append((etf, sub["date"].iloc[-1], float(y_smooth.iloc[-1])))

    end_pts_1.sort(key=lambda x: x[2])
    adj1 = []
    for i, (etf, dt_val, y_val) in enumerate(end_pts_1):
        if i > 0 and y_val - adj1[-1] < 0.065:
            y_val = adj1[-1] + 0.065
        adj1.append(y_val)
        ax1.annotate(
            f"{etf} ({live_m9[etf]:+.2f})", xy=(dt_val, y_val), xytext=(6, 0),
            textcoords="offset points", color=colors[etf], fontsize=8.5, fontweight="bold", va="center",
        )

    ax1.set_title(
        f"Top 3 vs. Bottom 3 Sectors — 1-Year Causal M9 Flow & Price Return "
        f"({start_dt.strftime('%b %d, %Y')} – {end_dt.strftime('%b %d, %Y')})",
        color="#f8fafc", fontsize=13.5, fontweight="bold", pad=12,
    )
    ax1.set_ylabel("M9 Institutional Flow Score (5D EMA)", color="#e2e8f0", fontsize=10.5, fontweight="bold")
    ax1.set_ylim(-0.78, 0.78)
    ax1.legend(loc="upper left", ncol=4, fontsize=8.3, facecolor="#0f172a", edgecolor="#334155", labelcolor="#f8fafc")

    spy_c = raw_daily["SPY"]["Close"].dropna()
    spy_c.index = pd.to_datetime(spy_c.index).tz_localize(None)
    spy_1y = spy_c[spy_c.index >= start_dt]
    spy_ret = (spy_1y / spy_1y.iloc[0] - 1.0) * 100.0
    ax2.plot(spy_ret.index, spy_ret.values, color="#94a3b8", linestyle=":", linewidth=1.8, label=f"SPY ({spy_ret.iloc[-1]:+.1f}%)")
    ax2.axhline(0.0, color="#94a3b8", linestyle="-", linewidth=0.8, alpha=0.5)

    end_pts_2 = [("SPY", spy_ret.index[-1], float(spy_ret.iloc[-1]), "#94a3b8")]
    for etf in top3 + bot3:
        c = raw_daily[etf]["Close"].dropna()
        c.index = pd.to_datetime(c.index).tz_localize(None)
        c_1y = c[c.index >= start_dt]
        ret = (c_1y / c_1y.iloc[0] - 1.0) * 100.0
        ls = "-" if etf in top3 else "--"
        lw = 2.4 if etf in top3 else 2.0
        ax2.plot(ret.index, ret.values, color=colors[etf], linestyle=ls, linewidth=lw, label=f"{etf} ({ret.iloc[-1]:+.1f}%)")
        end_pts_2.append((etf, ret.index[-1], float(ret.iloc[-1]), colors[etf]))

    end_pts_2.sort(key=lambda x: x[2])
    y_span = max(p[2] for p in end_pts_2) - min(p[2] for p in end_pts_2)
    min_gap = max(5.2, y_span * 0.065)
    adj2 = []
    for i, (etf, dt_val, y_val, col) in enumerate(end_pts_2):
        if i > 0 and y_val - adj2[-1] < min_gap:
            y_val = adj2[-1] + min_gap
        adj2.append(y_val)
        ax2.annotate(
            f"{etf} {end_pts_2[i][2]:+.1f}%", xy=(dt_val, y_val), xytext=(6, 0),
            textcoords="offset points", color=col, fontsize=8.5, fontweight="bold", va="center",
        )

    ax2.set_ylabel("1-Year Cumulative Return (%)", color="#e2e8f0", fontsize=10.5, fontweight="bold")
    ax2.set_xlabel("Date (Solid = Top 3 Leading Inflow | Dashed = Bottom 3 Outflow)", color="#cbd5e1", fontsize=9.5)
    ax2.xaxis.set_major_locator(mdates.MonthLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax2.legend(loc="upper left", ncol=4, fontsize=8.5, facecolor="#0f172a", edgecolor="#334155", labelcolor="#f8fafc")
    ax1.set_xlim(start_dt, end_dt + pd.Timedelta(days=34))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_path, dpi=160, bbox_inches="tight", facecolor="#0f172a")
    plt.close(fig)
    return out_path


def plot_single_sector_1y(
    etf: str,
    m9_panel: pd.DataFrame,
    raw_daily: pd.DataFrame,
    out_path: Path,
) -> Path:
    """Plots 3-panel 1-year price, 20D net/relative institutional flow, and M9 score for one sector ETF."""
    etf = etf.upper()
    sdf = raw_daily[etf].dropna(subset=["Close", "Volume"]).copy()
    spy = raw_daily["SPY"].dropna(subset=["Close", "Volume"]).copy()
    sdf.index = pd.to_datetime(sdf.index).tz_localize(None)
    spy.index = pd.to_datetime(spy.index).tz_localize(None)

    feat = compute_daily_institutional_features(sdf, spy, spy)
    spy_feat = compute_daily_institutional_features(spy, spy, spy)
    sdf["sma50"] = sdf["Close"].rolling(50).mean()
    sdf["sma200"] = sdf["Close"].rolling(200).mean()
    sdf["flow_20d"] = feat["daily_inst_flow_raw"].rolling(20).sum()
    sdf["rel_flow_20d"] = sdf["flow_20d"] - spy_feat["daily_inst_flow_raw"].rolling(20).sum().reindex(sdf.index)

    end_dt = sdf.index.max()
    start_dt = end_dt - pd.Timedelta(days=365)
    df = sdf[sdf.index >= start_dt].copy()

    m9 = m9_panel.copy()
    m9["date"] = pd.to_datetime(m9["date"])
    m9_sub = m9[(m9["sector_etf"] == etf) & (m9["date"] >= start_dt)].sort_values("date").copy()
    m9_sub["m9_ema5"] = m9_sub["m9_sector_score"].ewm(span=5, adjust=False).mean()

    fig, (ax1, ax2, ax3) = plt.subplots(
        3, 1, figsize=(14.5, 11.2), sharex=True, facecolor="#0f172a",
        gridspec_kw={"height_ratios": [1.35, 1.0, 0.9], "hspace": 0.14},
    )
    for ax in (ax1, ax2, ax3):
        ax.set_facecolor("#1e293b")
        ax.grid(color="#334155", linestyle=":", alpha=0.6)
        ax.tick_params(colors="#cbd5e1", labelsize=9.5)
        for sp in ax.spines.values():
            sp.set_color("#334155")

    m9_aligned = m9_sub.set_index("date")["m9_ema5"].reindex(df.index).ffill()
    y_min, y_max = df["Close"].min() * 0.97, df["Close"].max() * 1.03
    ax1.fill_between(df.index, y_min, y_max, where=(m9_aligned >= 0.15), color="#10b981", alpha=0.09, label="M9 Tier 1 Inflow Zone")
    ax1.fill_between(df.index, y_min, y_max, where=(m9_aligned <= -0.10), color="#ef4444", alpha=0.09, label="M9 Tier 3 Outflow Zone")

    ax1.plot(df.index, df["Close"], color="#f8fafc", linewidth=2.3, label=f"{etf} Close (${df['Close'].iloc[-1]:.2f})")
    ax1.plot(df.index, df["sma50"], color="#38bdf8", linewidth=1.6, linestyle="--", label=f"50-SMA (${df['sma50'].iloc[-1]:.2f})")
    ax1.plot(df.index, df["sma200"], color="#f59e0b", linewidth=1.6, linestyle="-.", label=f"200-SMA (${df['sma200'].iloc[-1]:.2f})")

    ret_1y = (df["Close"].iloc[-1] / df["Close"].iloc[0] - 1.0) * 100.0
    sec_name = SECTOR_META.get(etf, {}).get("name", etf)
    ax1.set_ylim(y_min, y_max)
    ax1.set_ylabel(f"{etf} Price ($)", color="#e2e8f0", fontsize=10.5, fontweight="bold")
    ax1.set_title(
        f"{etf} ({sec_name}) — Price & Institutional Flow "
        f"({start_dt.strftime('%b %d, %Y')} – {end_dt.strftime('%b %d, %Y')} | 1Y: {ret_1y:+.1f}%)",
        color="#f8fafc", fontsize=13.5, fontweight="bold", pad=12,
    )
    ax1.legend(loc="upper left", ncol=3, fontsize=8.8, facecolor="#0f172a", edgecolor="#334155", labelcolor="#f8fafc")

    bar_colors = ["#10b981" if v >= 0 else "#ef4444" for v in df["flow_20d"]]
    ax2.bar(df.index, df["flow_20d"], color=bar_colors, alpha=0.72, width=1.1, label=f"20D Net Flow ({df['flow_20d'].iloc[-1]:+.2f})")
    ax2.axhline(0, color="#94a3b8", linewidth=0.9, alpha=0.6)
    ax2.set_ylabel("20D Net Flow", color="#e2e8f0", fontsize=10.5, fontweight="bold")

    ax2b = ax2.twinx()
    ax2b.plot(df.index, df["rel_flow_20d"], color="#38bdf8", linewidth=2.0, label=f"20D Rel Flow vs SPY ({df['rel_flow_20d'].iloc[-1]:+.2f})")
    ax2b.tick_params(colors="#38bdf8", labelsize=9.5)
    ax2b.set_ylabel("20D Rel Flow vs SPY", color="#38bdf8", fontsize=10.0, fontweight="bold")
    for sp in ax2b.spines.values():
        sp.set_color("#334155")
    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax2b.get_legend_handles_labels()
    ax2.legend(h1 + h2, l1 + l2, loc="upper left", ncol=2, fontsize=8.8, facecolor="#0f172a", edgecolor="#334155", labelcolor="#f8fafc")

    ax3.axhspan(0.15, 0.85, color="#10b981", alpha=0.08)
    ax3.axhspan(-0.85, -0.10, color="#ef4444", alpha=0.08)
    ax3.axhline(0.15, color="#10b981", linestyle="--", linewidth=1.0, alpha=0.7, label="Tier 1 Inflow (+0.15)")
    ax3.axhline(0.0, color="#94a3b8", linestyle="-", linewidth=0.8, alpha=0.5)
    ax3.axhline(-0.10, color="#ef4444", linestyle="--", linewidth=1.0, alpha=0.7, label="Tier 3 Outflow (-0.10)")
    ax3.plot(m9_sub["date"], m9_sub["m9_sector_score"], color="#10b981", alpha=0.35, linewidth=1.1, label="Daily M9")
    ax3.plot(m9_sub["date"], m9_sub["m9_ema5"], color="#10b981", linewidth=2.4, label=f"M9 5D EMA (Latest: {m9_sub['m9_sector_score'].iloc[-1]:+.3f})")
    ax3.set_ylim(-0.70, 0.75)
    ax3.set_ylabel("M9 Rotation Score", color="#e2e8f0", fontsize=10.5, fontweight="bold")
    ax3.set_xlabel("Date", color="#cbd5e1", fontsize=10)
    ax3.xaxis.set_major_locator(mdates.MonthLocator())
    ax3.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax3.legend(loc="upper left", ncol=4, fontsize=8.5, facecolor="#0f172a", edgecolor="#334155", labelcolor="#f8fafc")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_path, dpi=160, bbox_inches="tight", facecolor="#0f172a")
    plt.close(fig)
    return out_path
