"""
Covered Calls Advisor Stock & Options Screener (Binary Gate + Stage 3 Fundamentals).

Strictly follows the empirically verified 4-Stage Binary Funnel (NO arbitrary 0-100 score):
- Stage 1: 100 large, liquid S&P 500 stocks across all 11 S&P (GICS) sectors (see universe.py)
- Stage 2 (Options Gate - 3/3): No earnings before expiry, OI >= 150 & spread <= 10%, Call IV > VIX (& >= 20%)
- Stage 3 (Fundamental Quality Gate - >= 5/6):
    1. Profitability: ROE >= 12% or Operating Margin >= 12%
    2. Cash Generation: Free Cash Flow > 0 (or positive Net Income for Financials)
    3. Balance Sheet: Debt/Equity < 150% (relaxed for Financial Services / Utilities)
    4. Growth: Revenue Growth > 0% or Forward EPS > Trailing EPS
    5. Margin of Safety: Analyst Target Price >= +10% above spot
    6. Wall Street Rating: Consensus recommendationMean <= 2.5 (Buy / Outperform)
- Stage 4 (Pullback + Vol Gate): HV20 < 45%, 10-21 DTE (targets 14 DTE), RSI(14) < 40 (Strict) or Spot < EMA(50) & RSI(14) < 45 (Broad)

Ranking among eligible finalists:
- Ranked strictly by Risk-Adjusted Expected Value Yield: Yld/Vol = (Delta * AROI%) / HV20%
- Two ranks are shown so the user can choose how to diversify (nothing is removed by sector):
    Rank    = position in the full list (PASS_STRICT first, then PASS_BROAD, each by Yld/Vol)
    SecRank = position within the stock's S&P sector; SecRank 1 is the "one pick per sector" choice
- Includes `fetch_recent_headlines()` for the 2-minute human sanity check on finalists.
"""
from datetime import datetime, date, timezone
from typing import List, Optional, Dict, Any, Tuple
import math
import numpy as np
import pandas as pd
import yfinance as yf
from scipy.stats import norm

from universe import DEFAULT_UNIVERSE, SP_SECTOR, TIER_B, MONTHLY_ONLY, yahoo_symbol


def _bs_delta(S: float, K: float, T: float, r: float, sigma: float) -> float:
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return 1.0 if S > K else 0.0
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * math.sqrt(T))
    return float(norm.cdf(d1))


def _compute_rsi(close: pd.Series, period: int) -> float:
    if len(close) < period + 2:
        return 50.0
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    val = rsi.iloc[-1]
    return round(float(val), 1) if pd.notna(val) else 50.0


def _compute_hv(close: pd.Series, window: int) -> float:
    if len(close) < window + 2:
        return 25.0
    log_ret = np.log(close / close.shift(1)).dropna()
    val = log_ret.rolling(window).std().iloc[-1] * math.sqrt(252) * 100.0
    return round(float(val), 1) if pd.notna(val) and val > 0 else 25.0


def _get_next_earnings_date(tk: yf.Ticker) -> Optional[date]:
    try:
        cal = tk.calendar
        if isinstance(cal, dict) and "Earnings Date" in cal:
            ed = cal["Earnings Date"]
            if isinstance(ed, list) and len(ed) > 0:
                d = ed[0]
                return d.date() if hasattr(d, "date") else d
            elif hasattr(ed, "date"):
                return ed.date()
    except Exception:
        pass
    try:
        ed_df = tk.get_earnings_dates(limit=4)
        if ed_df is not None and not ed_df.empty:
            today = pd.Timestamp.today().tz_localize(None)
            future = [d.tz_localize(None).date() for d in ed_df.index if d.tz_localize(None) >= today]
            if future:
                return min(future)
    except Exception:
        pass
    return None


def _get_upcoming_ex_div(info: dict) -> Tuple[Optional[date], float]:
    ex_ts = info.get("exDividendDate")
    div_rate = info.get("dividendRate") or 0.0
    last_div = info.get("lastDividendValue") or (div_rate / 4.0 if div_rate else 0.0)
    if ex_ts:
        try:
            ex_dt = datetime.fromtimestamp(ex_ts, timezone.utc).date()
            return ex_dt, float(last_div)
        except Exception:
            pass
    return None, float(last_div)


def _evaluate_fundamentals(info: dict, spot: float) -> Tuple[int, Dict[str, Any]]:
    """Stage 3: Automated 6-point Buffett/Munger Fundamental Quality Gate."""
    sector = info.get("sector", "Unknown")
    roe = info.get("returnOnEquity")
    op_margin = info.get("operatingMargins")
    fcf = info.get("freeCashflow")
    net_inc = info.get("netIncomeToCommon")
    d_to_e = info.get("debtToEquity")
    rev_growth = info.get("revenueGrowth")
    fwd_eps = info.get("forwardEps")
    trl_eps = info.get("trailingEps")
    target_px = info.get("targetMeanPrice")
    rec_mean = info.get("recommendationMean")
    fwd_pe = info.get("forwardPE")

    target_upside = ((target_px / spot) - 1.0) * 100.0 if (target_px and spot > 0) else None

    # 1. Profitability / Moat
    f1_prof = ((roe is not None and roe >= 0.12) or (op_margin is not None and op_margin >= 0.12))

    # 2. Cash Generation (Financials often omit FCF in Yahoo Finance -> fall back to positive net income)
    if sector in ("Financial Services", "Real Estate") and fcf is None:
        f2_cash = (net_inc is not None and net_inc > 0)
    else:
        f2_cash = (fcf is not None and fcf > 0)

    # 3. Balance Sheet (debtToEquity in yfinance is in %, e.g. 85.0 = 85%)
    if sector in ("Financial Services", "Utilities"):
        f3_debt = True
    else:
        f3_debt = (d_to_e is None) or (d_to_e < 150.0)

    # 4. Growth (avoid shrinking value traps)
    eps_growing = (fwd_eps is not None and trl_eps is not None and fwd_eps > trl_eps)
    rev_growing = (rev_growth is not None and rev_growth > 0.0)
    f4_growth = rev_growing or eps_growing

    # 5. Margin of Safety (Wall Street consensus target upside >= +10%)
    f5_val = (target_upside is not None and target_upside >= 10.0)

    # 6. Wall Street Consensus Rating (<= 2.5 = Buy / Outperform)
    f6_rating = (rec_mean is not None and rec_mean <= 2.5)

    passed = sum([f1_prof, f2_cash, f3_debt, f4_growth, f5_val, f6_rating])
    details = {
        "Sector": sector,
        "ROE%": round(roe * 100.0, 1) if roe is not None else None,
        "RevGr%": round(rev_growth * 100.0, 1) if rev_growth is not None else None,
        "D/E%": round(d_to_e, 1) if d_to_e is not None else None,
        "Upside%": round(target_upside, 1) if target_upside is not None else None,
        "Rating": round(rec_mean, 2) if rec_mean is not None else None,
        "FwdPE": round(fwd_pe, 1) if fwd_pe is not None else None,
        "FundFlags": "".join([
            "P" if f1_prof else "-",
            "C" if f2_cash else "-",
            "D" if f3_debt else "-",
            "G" if f4_growth else "-",
            "V" if f5_val else "-",
            "R" if f6_rating else "-",
        ]),
    }
    return passed, details


def fetch_recent_headlines(symbol: str, n: int = 5) -> List[str]:
    """Fetch latest n Yahoo Finance news headlines (via yfinance or public RSS fallback)."""
    headlines = []
    try:
        news = yf.Ticker(yahoo_symbol(symbol)).news or []
        for item in news[:n]:
            content = item.get("content", item) if isinstance(item, dict) else {}
            title = content.get("title") or (item.get("title") if isinstance(item, dict) else None)
            pub = content.get("pubDate", "")[:10] if isinstance(content.get("pubDate"), str) else ""
            if title:
                headlines.append(f"[{pub}] {title}" if pub else title)
    except Exception:
        pass
    if not headlines:
        try:
            import urllib.request
            import xml.etree.ElementTree as ET
            url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={yahoo_symbol(symbol)}&region=US&lang=en-US"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                root = ET.fromstring(resp.read())
            for item in root.findall(".//item")[:n]:
                title = (item.findtext("title") or "").strip()
                pub = (item.findtext("pubDate") or "")[:16].strip()
                if title:
                    headlines.append(f"[{pub}] {title}" if pub else title)
        except Exception:
            pass
    return headlines


def screen_ticker(
    symbol: str,
    vix_level: float,
    target_delta: float = 0.55,
    target_moneyness_pct: Optional[float] = None,
    use_delta_targeting: bool = True,
    min_dte: int = 10,
    max_dte: int = 21,
    min_oi: int = 150,
    commission_per_contract: float = 0.67,
) -> Optional[Dict[str, Any]]:
    """Evaluate a single ticker through all 4 Binary Gates (Options, Fundamentals, Pullback, Vol)."""
    try:
        tk = yf.Ticker(yahoo_symbol(symbol))
        hist = tk.history(period="6mo")
        if hist.empty or len(hist) < 25:
            return None
        close = hist["Close"]
        spot = float(close.iloc[-1])
        rsi14 = _compute_rsi(close, 14)
        rsi2 = _compute_rsi(close, 2)
        hv20 = _compute_hv(close, 20)
        hv60 = _compute_hv(close, 60)
        ema50 = float(close.ewm(span=50, adjust=False).mean().iloc[-1])
        below_ema50 = spot < ema50

        info = tk.info or {}
        fund_passed, fund_meta = _evaluate_fundamentals(info, spot)
        ann_div_yield = (info.get("dividendYield") or 0.0)
        if ann_div_yield > 0.25:
            ann_div_yield = ann_div_yield / 100.0

        next_earnings = _get_next_earnings_date(tk)
        ex_div_date, qtr_div = _get_upcoming_ex_div(info)
        today = date.today()

        expirations = tk.options
        if not expirations:
            return None

        valid_exps = []
        for exp_str in expirations:
            exp_dt = datetime.strptime(exp_str, "%Y-%m-%d").date()
            dte = (exp_dt - today).days
            if min_dte <= dte <= max_dte:
                no_earnings = (next_earnings is None) or (next_earnings > exp_dt)
                has_ex_div = (ex_div_date is not None) and (today < ex_div_date < exp_dt) and (qtr_div > 0)
                valid_exps.append((exp_str, exp_dt, dte, no_earnings, has_ex_div))

        if not valid_exps:
            return None

        no_earn_exps = [x for x in valid_exps if x[3]]
        candidates = no_earn_exps if no_earn_exps else valid_exps
        div_exps = [x for x in candidates if x[4]]
        chosen = div_exps[0] if div_exps else min(candidates, key=lambda x: abs(x[2] - 14))

        exp_str, exp_dt, dte, no_earnings, has_ex_div = chosen
        chain = tk.option_chain(exp_str).calls
        if chain.empty:
            return None

        chain = chain.copy()
        chain["mid"] = (chain["bid"] + chain["ask"]) / 2.0
        chain["mid"] = np.where(chain["mid"] > 0, chain["mid"], chain["lastPrice"])
        chain = chain[
            (chain["mid"] > 0.10)
            & (chain["strike"] >= spot * 0.75)
            & (chain["strike"] <= spot * 1.25)
            & (chain["impliedVolatility"].fillna(0.25) < 3.0)
        ]
        if chain.empty:
            return None

        T = dte / 365.0
        chain["iv_clean"] = chain["impliedVolatility"].fillna(hv20 / 100.0).clip(lower=0.05)
        chain["calc_delta"] = [
            _bs_delta(spot, float(k), T, 0.04, float(sig))
            for k, sig in zip(chain["strike"], chain["iv_clean"])
        ]

        if use_delta_targeting:
            eff_delta = 0.68 if has_ex_div else target_delta
            chain["dist"] = (chain["calc_delta"] - eff_delta).abs()
        else:
            eff_mny = -2.5 if has_ex_div else (target_moneyness_pct or 0.0)
            target_strike = spot * (1.0 + eff_mny / 100.0)
            chain["dist"] = (chain["strike"] - target_strike).abs()

        row = chain.sort_values("dist").iloc[0]

        strike = float(row["strike"])
        bid = float(row["bid"]) if pd.notna(row["bid"]) else 0.0
        ask = float(row["ask"]) if pd.notna(row["ask"]) else 0.0
        mid = float(row["mid"])
        oi = int(row["openInterest"]) if pd.notna(row["openInterest"]) else 0
        iv_pct = float(row["impliedVolatility"]) * 100.0 if pd.notna(row["impliedVolatility"]) else hv20
        delta = float(row["calc_delta"])
        spread_pct = ((ask - bid) / mid * 100.0) if (mid > 0 and ask >= bid and bid > 0) else 99.0

        stock_vrp = iv_pct - hv20
        iv_hv_ratio = (iv_pct / hv20) if hv20 > 0 else 1.0

        strikes_sorted = sorted(chain["strike"].unique())
        idx_k = strikes_sorted.index(strike)
        adj_diffs = []
        if idx_k > 0:
            adj_diffs.append(abs(strike - strikes_sorted[idx_k - 1]) / strike * 100.0)
        if idx_k < len(strikes_sorted) - 1:
            adj_diffs.append(abs(strikes_sorted[idx_k + 1] - strike) / strike * 100.0)
        adj_strike_pct = min(adj_diffs) if adj_diffs else 99.0

        net_debit = spot - mid
        net_inv = net_debit * 100.0 + commission_per_contract
        intrinsic = max(spot - strike, 0.0)
        time_value = mid - intrinsic
        cap_app = (strike - spot) * 100.0
        opt_inc = mid * 100.0 - commission_per_contract
        div_inc = (qtr_div * 100.0) if has_ex_div else 0.0

        net_profit_exp = opt_inc + div_inc + cap_app
        abs_roi_exp = (net_profit_exp / net_inv) * 100.0
        aroi_exp = abs_roi_exp * (365.0 / dte)
        ev_aroi = delta * aroi_exp
        yield_per_vol = (ev_aroi / hv20) if hv20 > 0 else 0.0

        breakeven = spot - mid - (qtr_div if has_ex_div else 0.0)
        downside_prot_pct = (1.0 - breakeven / spot) * 100.0
        moneyness_pct = (strike / spot - 1.0) * 100.0

        # --- Stage 2: Options Gate (3/3) ---
        chk_no_earn = no_earnings
        chk_liq = (oi >= min_oi) and (spread_pct <= 10.0)
        chk_iv = (iv_pct > vix_level) and (iv_pct >= 20.0)
        opt_passed = int(chk_no_earn) + int(chk_liq) + int(chk_iv)

        # --- Optional: Jeff's 9-Criteria Dividend Capture Checklist ---
        div_score = None
        aroi_early = None
        if has_ex_div:
            days_to_early = max(1, (ex_div_date - today).days)
            days_ex_to_exp = (exp_dt - ex_div_date).days
            net_profit_early = opt_inc + cap_app
            aroi_early = (net_profit_early / net_inv) * 100.0 * (365.0 / days_to_early)

            eq_ann_div_yield = (qtr_div / spot) * (365.0 / dte) * 100.0
            upside_val = fund_meta["Upside%"]
            c1 = (upside_val is None) or (upside_val > 0)
            c2 = no_earnings
            c3 = eq_ann_div_yield > 5.0
            if ann_div_yield > 0.02:
                c4 = days_ex_to_exp >= 7
            elif ann_div_yield >= 0.013:
                c4 = days_ex_to_exp >= 4
            else:
                c4 = days_ex_to_exp >= 2
            c5 = ((spot - qtr_div - strike) / strike * 100.0) >= 1.0
            c6 = spread_pct <= 10.0
            c7 = adj_strike_pct <= 10.0
            early_thresh = 20.0 if dte > 30 else (25.0 if dte >= 20 else (30.0 if dte >= 10 else 35.0))
            exp_thresh = 15.0 if dte > 30 else (20.0 if dte >= 20 else (25.0 if dte >= 10 else 30.0))
            c8 = aroi_early > early_thresh
            c9 = aroi_exp > exp_thresh
            div_score = sum([c1, c2, c3, c4, c5, c6, c7, c8, c9])

        # --- Final Binary Status (NO 0-100 Score!) ---
        pass_opt = (opt_passed == 3)
        pass_vol = (hv20 < 45.0)
        pass_fund = (fund_passed >= 5)
        pass_strict_pb = (rsi14 < 40.0)
        pass_broad_pb = (below_ema50 and rsi14 < 45.0)

        if pass_opt and pass_vol and pass_fund and pass_strict_pb:
            status = "PASS_STRICT"
            tier = 1
        elif pass_opt and pass_vol and pass_fund and pass_broad_pb:
            status = "PASS_BROAD"
            tier = 2
        elif pass_vol and (pass_strict_pb or pass_broad_pb):
            status = "NEAR_MISS"
            tier = 3
        else:
            status = "SKIP"
            tier = 4

        return {
            "Status": status,
            "_tier": tier,
            "Ticker": symbol,
            "Sector": SP_SECTOR.get(symbol, fund_meta["Sector"]),   # S&P (GICS) sector; Yahoo's for other tickers
            "Note": " ".join(n for n, on in (("wide-spread", symbol in TIER_B), ("monthly-only", symbol in MONTHLY_ONLY)) if on),
            "Spot": round(spot, 2),
            "Expiry": exp_str,
            "DTE": dte,
            "Strike": strike,
            "Mny%": round(moneyness_pct, 1),
            "CallMid": round(mid, 2),
            "NetDebit": round(net_debit, 2),
            "IV%": round(iv_pct, 1),
            "HV20%": hv20,
            "VRP%": round(stock_vrp, 1),
            "IV/HV": round(iv_hv_ratio, 2),
            "Delta": round(delta, 2),
            "OI": oi,
            "Spread%": round(spread_pct, 1),
            "AROI%": round(aroi_exp, 1),
            "EV_AROI%": round(ev_aroi, 1),
            "Yld/Vol": round(yield_per_vol, 2),
            "DownProt%": round(downside_prot_pct, 1),
            "RSI14": rsi14,
            "BelowEMA50": "YES" if below_ema50 else "",
            "OptChk": f"{opt_passed}/3",
            "Fund6": f"{fund_passed}/6",
            "FundFlags": fund_meta["FundFlags"],
            "ROE%": fund_meta["ROE%"],
            "Upside%": fund_meta["Upside%"],
            "FwdPE": fund_meta["FwdPE"],
            "NextEarn": next_earnings.strftime("%Y-%m-%d") if next_earnings else "N/A",
            "Div9": f"{div_score}/9" if div_score is not None else "",
        }
    except Exception:
        return None


def run_screener(
    tickers: Optional[List[str]] = None,
    vix_level: float = 18.5,
    target_delta: float = 0.55,
    target_moneyness_pct: Optional[float] = None,
    use_delta_targeting: bool = True,
    min_dte: int = 10,
    max_dte: int = 21,
    min_oi: int = 150,
) -> pd.DataFrame:
    tickers = tickers or DEFAULT_UNIVERSE
    rows = []
    for sym in tickers:
        res = screen_ticker(
            sym.strip().upper(),
            vix_level=vix_level,
            target_delta=target_delta,
            target_moneyness_pct=target_moneyness_pct,
            use_delta_targeting=use_delta_targeting,
            min_dte=min_dte,
            max_dte=max_dte,
            min_oi=min_oi,
        )
        if res is not None:
            rows.append(res)
    if not rows:
        return pd.DataFrame()
    # Order strictly by Binary Status tier, then Risk-Adjusted EV Yield (EV_AROI / HV20)
    df = pd.DataFrame(rows).sort_values(["_tier", "Yld/Vol"], ascending=[True, False]).drop(columns=["_tier"]).reset_index(drop=True)
    return add_ranks(df)


def add_ranks(df: pd.DataFrame) -> pd.DataFrame:
    """Add both rankings to a list already ordered best-first. Nothing is removed by sector:
    Rank    = position in the whole list
    SecRank = position within the stock's sector (1 = the top pick of that sector)."""
    if df.empty:
        return df
    df = df.reset_index(drop=True).copy()
    df["Rank"] = np.arange(1, len(df) + 1)
    df["SecRank"] = df.groupby("Sector").cumcount() + 1
    front = ["Status", "Rank", "SecRank", "Ticker", "Sector"]
    return df[front + [c for c in df.columns if c not in front]]


def one_per_sector(df: pd.DataFrame) -> pd.DataFrame:
    """The best-ranked row of each sector among the rows given, in overall rank order (ranks are kept as they
    were in the full list, so SecRank can be above 1 if the view was filtered)."""
    if df.empty or "Sector" not in df.columns:
        return df
    d = df.sort_values("Rank") if "Rank" in df.columns else df
    return d.groupby("Sector", sort=False).head(1).reset_index(drop=True)
