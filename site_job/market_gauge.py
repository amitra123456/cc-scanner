"""
Market Gauge module for Covered Calls Advisor Strategy.

Provides:
1. Simple EMA(100/200) + VIX Gauge (Recommended: daily, zero-lag, outperformed 7-factor in 2010-2026 backtest)
2. Smart Vol + Trend Gauge (SPY/QQQ EMA 50/100/200 + VIX + VIX/VIX3M term structure)
3. Recreated 7-Factor Overall Market Meter (Jeff Partlow's 7 factors using live market proxies)

All gauges output a standardized 0.00 - 6.00 score mapped to the 7 Covered Calls Advisor regimes
and exact target strike moneyness / Delta guidelines.
"""
from dataclasses import dataclass
from typing import Dict, Any, Tuple
import numpy as np
import pandas as pd
import yfinance as yf


# Regime names with the blog's fixed-% strike guidance. These label the market regime only.
# The strike the screener actually targets comes from STRIKE_RULE / strike_target() below.
REGIME_TABLE = [
    # (max_score, name, strike_guidance, target_moneyness_pct, target_delta_range)
    (0.75, "Very Bearish",     "6% to 9% ITM (or high cash)",   -7.0, (0.75, 0.85)),
    (1.50, "Bearish",          "4% to 7% ITM, <=30 DTE",        -5.5, (0.68, 0.78)),
    (2.50, "Slightly Bearish", "2% to 5% ITM, <=30 DTE",        -3.0, (0.60, 0.72)),
    (3.50, "Neutral",          "3% ITM to 2% OTM, <=30 DTE",     0.0, (0.48, 0.62)),
    (4.50, "Slightly Bullish", "0% to 3% OTM, <=30 DTE",        +2.0, (0.35, 0.50)),
    (5.25, "Bullish",          "2% to 5% OTM, <=30 DTE",        +3.5, (0.25, 0.40)),
    (6.01, "Very Bullish",     "3% to 6% OTM, <=30 DTE",        +4.5, (0.20, 0.35)),
]


# Two strike styles. The gauge gives the regime; the user chooses how the strike responds to it.
#   "steady": 0.55 delta in neutral and bullish regimes, 0.68 / 0.75 when bearish. This is the delta-targeted
#             rule used in test_jeff_vs_ours.py.
#   "regime": follows the regime all the way, selling further out of the money as it turns bullish
#             (the blog's idea, as target deltas). Not backtested in this delta form.
STRIKE_STYLES = {
    "steady": "Steady: 0.55 delta unless bearish",
    "regime": "Follow the regime: 0.28 to 0.80 delta",
}
DEFAULT_STRIKE_STYLE = "steady"

STRIKE_RULE = [
    # "steady" style: (max_score, target_delta, target_moneyness_pct, guidance)
    (1.50, 0.75, -5.5, "~0.75 delta (4% to 7% ITM) or cash"),
    (2.50, 0.68, -3.0, "~0.68 delta (2% to 5% ITM)"),
    (6.01, 0.55, 0.0, "~0.55 delta (ATM / slightly ITM)"),
]

# "regime" style: one target delta per regime (the midpoint of each regime's delta range in REGIME_TABLE)
REGIME_DELTA = {
    "Very Bearish": 0.80, "Bearish": 0.73, "Slightly Bearish": 0.66, "Neutral": 0.55,
    "Slightly Bullish": 0.42, "Bullish": 0.33, "Very Bullish": 0.28,
}


def strike_target(score: float, style: str = DEFAULT_STRIKE_STYLE) -> Tuple[float, float, str]:
    """Target call delta, matching moneyness % and guidance text for a 0-6 gauge score.
    style "steady": gauge >= 2.50 -> 0.55 delta; 1.50-2.49 -> 0.68; below 1.50 -> 0.75 (or cash).
    style "regime": the regime's own delta, from 0.80 (Very Bearish) to 0.28 (Very Bullish)."""
    if style == "regime":
        name, guidance, mny, _ = classify_regime(score)
        return REGIME_DELTA[name], mny, guidance
    if style != "steady":
        raise ValueError(f"unknown strike style {style!r}; use one of {list(STRIKE_STYLES)}")
    for max_s, delta, mny, guidance in STRIKE_RULE:
        if score < max_s:
            return delta, mny, guidance
    return STRIKE_RULE[-1][1], STRIKE_RULE[-1][2], STRIKE_RULE[-1][3]


def strike_options(score: float) -> list:
    """Both strike styles for this gauge score, so the user can compare and choose."""
    out = []
    for key, name in STRIKE_STYLES.items():
        delta, mny, guidance = strike_target(score, key)
        out.append({"style": key, "name": name, "delta": delta, "mny": mny, "guidance": guidance})
    return out


def classify_regime(score: float) -> Tuple[str, str, float, Tuple[float, float]]:
    for max_s, name, guidance, mny, delta_rng in REGIME_TABLE:
        if score < max_s:
            return name, guidance, mny, delta_rng
    return "Very Bullish", "3% to 6% OTM, <=30 DTE", +4.5, (0.20, 0.35)


@dataclass
class GaugeReading:
    as_of: str
    simple_score: float
    simple_regime: str
    simple_guidance: str
    target_moneyness_pct: float
    target_delta_range: Tuple[float, float]
    smart_vol_score: float
    smart_vol_regime: str
    seven_factor_score: float
    seven_factor_regime: str
    seven_factor_breakdown: Dict[str, float]
    telemetry: Dict[str, float]
    target_delta: float = 0.55          # traded target delta for the simple gauge (from strike_target)
    strike_guidance: str = ""


def _rank_0_6(series: pd.Series, window: int = 756, reverse: bool = False) -> float:
    s = series.dropna()
    if len(s) < 30:
        return 3.0
    sub = s.iloc[-window:]
    pct = float((sub <= sub.iloc[-1]).mean())
    if reverse:
        pct = 1.0 - pct
    return float(np.clip(pct * 6.0, 0.0, 6.0))


def compute_market_gauge(period: str = "4y") -> GaugeReading:
    tickers = ["SPY", "QQQ", "^VIX", "^VIX3M", "^TNX", "^IRX", "HYG", "LQD", "XLF", "XLI", "XLU", "TIP", "IEF"]
    raw = yf.download(tickers, period=period, progress=False, auto_adjust=False)
    # Site job only: Yahoo serves the latest bar without prices late in the evening. Fill it with the day's
    # official close instead of silently carrying the previous day's close forward (see prices.py).
    from prices import repair_frame
    close, missing = repair_frame(raw["Close"])
    if {"SPY", "QQQ"} & set(missing):
        raise RuntimeError("Yahoo has no closing price yet for " + ", ".join(sorted({"SPY", "QQQ"} & set(missing)))
                           + f" on {close.index[-1].date()}")
    close = close.ffill()

    as_of = close.index[-1].strftime("%Y-%m-%d")

    spy = close["SPY"]
    qqq = close["QQQ"]
    vix = close["^VIX"]
    vix3m = close["^VIX3M"]

    spy_ema50 = spy.ewm(span=50, adjust=False).mean().iloc[-1]
    spy_ema100 = spy.ewm(span=100, adjust=False).mean().iloc[-1]
    spy_ema200 = spy.ewm(span=200, adjust=False).mean().iloc[-1]

    qqq_ema50 = qqq.ewm(span=50, adjust=False).mean().iloc[-1]
    qqq_ema100 = qqq.ewm(span=100, adjust=False).mean().iloc[-1]
    qqq_ema200 = qqq.ewm(span=200, adjust=False).mean().iloc[-1]

    spy_px = float(spy.iloc[-1])
    qqq_px = float(qqq.iloc[-1])
    vix_px = float(vix.iloc[-1])
    vix3m_px = float(vix3m.iloc[-1])
    vix_ratio = vix_px / vix3m_px if vix3m_px > 0 else 1.0

    spy_rv20 = float(np.log(spy / spy.shift(1)).rolling(20).std().iloc[-1] * np.sqrt(252) * 100)
    qqq_rv20 = float(np.log(qqq / qqq.shift(1)).rolling(20).std().iloc[-1] * np.sqrt(252) * 100)
    vrp = vix_px - spy_rv20

    # --- 1. Simple EMA(100/200) + VIX Gauge (0 - 6) ---
    trend_pts = (
        float(spy_px > spy_ema100) +
        float(spy_px > spy_ema200) +
        float(qqq_px > qqq_ema100) +
        float(qqq_px > qqq_ema200)
    ) * 0.75  # 0.0 to 3.0

    if vix_px < 15:
        vix_pts = 3.0
    elif vix_px < 20:
        vix_pts = 2.25
    elif vix_px < 25:
        vix_pts = 1.50
    elif vix_px < 32:
        vix_pts = 0.75
    else:
        vix_pts = 0.0

    simple_score = round(trend_pts + vix_pts, 2)
    simple_regime, simple_guidance, _, _ = classify_regime(simple_score)
    t_delta, target_mny, strike_guidance = strike_target(simple_score)

    # --- 2. Smart Vol + Trend Gauge (0 - 6) ---
    t_c = (
        float(spy_px > spy_ema50) * 0.5 +
        float(spy_px > spy_ema100) * 0.5 +
        float(spy_px > spy_ema200) * 0.5 +
        float(qqq_px > qqq_ema100) * 0.5 +
        float(qqq_px > qqq_ema200) * 0.5
    )
    ts_c = 2.0 if vix_ratio < 0.88 else (1.5 if vix_ratio < 0.95 else (1.0 if vix_ratio < 1.00 else (0.5 if vix_ratio < 1.06 else 0.0)))
    vol_c = 1.5 if vix_px < 16 else (1.0 if vix_px < 22 else (0.5 if vix_px < 28 else 0.0))
    smart_score = round(t_c + ts_c + vol_c, 2)
    smart_regime, _, _, _ = classify_regime(smart_score)

    # --- 3. Recreated 7-Factor Overall Market Meter (Market-Proxy Live) ---
    f1 = _rank_0_6((close["XLF"] / close["SPY"]).pct_change(126))
    yc = close["^TNX"] - close["^IRX"]
    hyg_lqd = (close["HYG"] / close["LQD"]).pct_change(63)
    f2 = 0.5 * _rank_0_6(yc) + 0.5 * _rank_0_6(hyg_lqd)
    spy_dist200 = (spy_px / spy_ema200 - 1.0) * 100.0
    f3 = float(np.clip((spy_dist200 + 10.0) / 22.0 * 6.0, 0.0, 6.0))
    f4 = _rank_0_6((close["XLI"] / close["XLU"]).pct_change(126))
    spy_3y = spy / spy.rolling(756, min_periods=200).mean() - 1.0
    f5 = _rank_0_6(spy_3y, reverse=True)
    f6 = _rank_0_6((close["TIP"] / close["IEF"]).pct_change(126), reverse=True)
    f7 = _rank_0_6(qqq.pct_change(126))

    breakdown = {
        "1. Bank Lending (XLF/SPY)": round(f1, 2),
        "2. Rates & Credit (10Y-3M & HYG/LQD)": round(f2, 2),
        "3. Market Price Trend (SPY vs EMA200)": round(f3, 2),
        "4. Leading Indicators (XLI/XLU)": round(f4, 2),
        "5. Valuation Mean-Rev (SPY vs 3Y)": round(f5, 2),
        "6. Inflation/Rates (TIP/IEF)": round(f6, 2),
        "7. Growth Momentum (QQQ 6M)": round(f7, 2),
    }
    seven_score = round(float(np.mean(list(breakdown.values()))), 2)
    seven_regime, _, _, _ = classify_regime(seven_score)

    telemetry = {
        "SPY": round(spy_px, 2),
        "SPY_EMA50": round(float(spy_ema50), 2),
        "SPY_EMA100": round(float(spy_ema100), 2),
        "SPY_EMA200": round(float(spy_ema200), 2),
        "QQQ": round(qqq_px, 2),
        "QQQ_EMA50": round(float(qqq_ema50), 2),
        "QQQ_EMA100": round(float(qqq_ema100), 2),
        "QQQ_EMA200": round(float(qqq_ema200), 2),
        "VIX": round(vix_px, 2),
        "VIX3M": round(vix3m_px, 2),
        "VIX_RATIO": round(vix_ratio, 3),
        "SPY_RV20": round(spy_rv20, 1),
        "QQQ_RV20": round(qqq_rv20, 1),
        "VRP": round(vrp, 1),
    }

    return GaugeReading(
        as_of=as_of,
        simple_score=simple_score,
        simple_regime=simple_regime,
        simple_guidance=simple_guidance,
        target_moneyness_pct=target_mny,
        target_delta_range=(t_delta, t_delta),   # kept for older callers; its midpoint is the traded delta
        target_delta=t_delta,
        strike_guidance=strike_guidance,
        smart_vol_score=smart_score,
        smart_vol_regime=smart_regime,
        seven_factor_score=seven_score,
        seven_factor_regime=seven_regime,
        seven_factor_breakdown=breakdown,
        telemetry=telemetry,
    )


if __name__ == "__main__":
    g = compute_market_gauge()
    print(f"=== MARKET GAUGE ({g.as_of}) ===")
    print(f"Recommended Simple EMA(100/200)+VIX: {g.simple_score:.2f}/6.00 -> {g.simple_regime} | "
          f"target {g.target_delta:.2f} delta: {g.strike_guidance}")
    print(f"Smart Vol+Trend Gauge:               {g.smart_vol_score:.2f}/6.00 -> {g.smart_vol_regime}")
    print(f"Recreated 7-Factor Meter:            {g.seven_factor_score:.2f}/6.00 -> {g.seven_factor_regime}")
    print("Telemetry:", g.telemetry)
