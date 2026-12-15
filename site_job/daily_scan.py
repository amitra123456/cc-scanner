"""Daily scan for the public page.

Fetches, for each of the 100 stocks, the facts the screener's gates need plus the whole call chain of the expiry
nearest 14 days (10-21 days out). The page re-applies the gates in the browser, so visitors can change the strike
target, sectors and thresholds without a new scan. Output: docs/data/latest.json.

Data: Yahoo Finance via yfinance (prices, fundamentals, earnings dates, option chains).
`evaluate()` is the reference implementation of the gates; docs/app.js mirrors it.
"""
import datetime as dt
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from market_gauge import compute_market_gauge, strike_options, classify_regime, STRIKE_STYLES, DEFAULT_STRIKE_STYLE  # noqa: E402
from prices import repair_close  # noqa: E402
from screener import (_bs_delta, _compute_hv, _compute_rsi, _evaluate_fundamentals, _get_next_earnings_date,  # noqa: E402
                      _get_upcoming_ex_div)
from universe import DEFAULT_UNIVERSE, MONTHLY_ONLY, SP_SECTOR, TIER_B, UNIVERSE_100, yahoo_symbol  # noqa: E402

CFG = json.loads((HERE / "config.json").read_text())
RULES = CFG["rules"]
OUT = ROOT / "docs" / "data"

SECTOR_ETFS = {
    "Information Technology": "XLK",
    "Financials": "XLF",
    "Energy": "XLE",
    "Health Care": "XLV",
    "Industrials": "XLI",
    "Consumer Discretionary": "XLY",
    "Communication Services": "XLC",
    "Consumer Staples": "XLP",
    "Materials": "XLB",
    "Utilities": "XLU",
    "Real Estate": "XLRE",
}


def fetch_sector_sentiment() -> dict:
    """Compute 3M relative strength vs SPY (rank 1-11) and EMA50/200 trend for all 11 SPDR sector ETFs."""
    tickers = list(SECTOR_ETFS.values()) + ["SPY"]
    try:
        raw = yf.download(tickers, period="1y", progress=False, auto_adjust=True)["Close"].ffill()
        spy_3m = (raw["SPY"].iloc[-1] / raw["SPY"].iloc[-64] - 1.0) * 100.0 if len(raw) >= 64 else 0.0
        tmp = {}
        for sec, etf in SECTOR_ETFS.items():
            if etf not in raw.columns or len(raw[etf].dropna()) < 64:
                continue
            s = raw[etf].dropna()
            px = float(s.iloc[-1])
            e50 = float(s.ewm(span=50, adjust=False).mean().iloc[-1])
            e200 = float(s.ewm(span=200, adjust=False).mean().iloc[-1])
            ret_3m = (px / float(s.iloc[-64]) - 1.0) * 100.0
            rs_3m = ret_3m - spy_3m
            trend = "Bullish" if (px > e50 and px > e200) else ("Pullback" if (px < e50 and px < e200) else "Neutral")
            tmp[sec] = {"etf": etf, "rs_3m": round(rs_3m, 1), "trend": trend}
        ranked = sorted(tmp.items(), key=lambda kv: kv[1]["rs_3m"], reverse=True)
        for rank_i, (sec, meta) in enumerate(ranked, 1):
            meta["rs_rank"] = rank_i
            meta["tier"] = "Leading" if rank_i <= 4 else ("Neutral" if rank_i <= 7 else "Lagging")
        return tmp
    except Exception:
        return {}


def _num(x, nd=4):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(x) or math.isinf(x)) else round(x, nd)


def fetch_stock(symbol: str, as_of: dt.date) -> dict:
    """Everything the gates need for one stock, plus the call chain of the chosen expiry."""
    tk = yf.Ticker(yahoo_symbol(symbol))
    hist = tk.history(period="1y")
    if hist.empty:
        raise ValueError("no price history")
    close = repair_close(hist["Close"], tk)
    if len(close) < 60:
        raise ValueError("no price history")
    if close.index[-1].date() != as_of:
        raise ValueError(f"no close for {as_of} (latest is {close.index[-1].date()})")
    spot = float(close.iloc[-1])
    hv20 = _compute_hv(close, 20)
    e20_s = close.ewm(span=20, adjust=False).mean()
    e50_s = close.ewm(span=50, adjust=False).mean()
    e200_s = close.ewm(span=200, adjust=False).mean()
    ema20 = float(e20_s.iloc[-1])
    ema50 = float(e50_s.iloc[-1])
    ema200 = float(e200_s.iloc[-1])
    chg_1d = _num((spot / float(close.iloc[-2]) - 1) * 100, 2)
    vol_ratio_3d = None
    if "Volume" in hist.columns and len(hist) >= 4:
        vol_today = float(hist["Volume"].iloc[-1])
        vol_3d_avg = float(hist["Volume"].iloc[-4:-1].mean())
        if vol_3d_avg > 0:
            vol_ratio_3d = _num(vol_today / vol_3d_avg, 2)
    green_high_vol = bool(chg_1d is not None and chg_1d > 0 and vol_ratio_3d is not None and vol_ratio_3d > 1.0)
    tail_n = min(90, len(close))
    o_s = hist["Open"].reindex(close.index).ffill()
    h_s = hist["High"].reindex(close.index).ffill()
    l_s = hist["Low"].reindex(close.index).ffill()
    chart = {
        "d": [idx.strftime("%Y-%m-%d") for idx in close.index[-tail_n:]],
        "o": [_num(v, 2) for v in o_s.iloc[-tail_n:]],
        "h": [_num(v, 2) for v in h_s.iloc[-tail_n:]],
        "l": [_num(v, 2) for v in l_s.iloc[-tail_n:]],
        "c": [_num(v, 2) for v in close.iloc[-tail_n:]],
        "e20": [_num(v, 2) for v in e20_s.iloc[-tail_n:]],
        "e50": [_num(v, 2) for v in e50_s.iloc[-tail_n:]],
        "e200": [_num(v, 2) for v in e200_s.iloc[-tail_n:]],
    }
    info = tk.info or {}
    fund_passed, fmeta = _evaluate_fundamentals(info, spot)
    next_earn = _get_next_earnings_date(tk)
    ex_div, qtr_div = _get_upcoming_ex_div(info)
    out = {
        "t": symbol, "name": info.get("shortName") or symbol, "sector": SP_SECTOR.get(symbol, fmeta["Sector"]),
        "spot": _num(spot, 2), "rsi14": _compute_rsi(close, 14), "hv20": hv20,
        "ema20": _num(ema20, 2), "ema50": _num(ema50, 2), "ema200": _num(ema200, 2),
        "below_ema50": bool(spot < ema50),
        "chg_1d": chg_1d,
        "chg_1m": _num((spot / float(close.iloc[-22]) - 1) * 100, 1),
        "vol_ratio_3d": vol_ratio_3d,
        "green_high_vol": green_high_vol,
        "chart": chart,
        "next_earnings": next_earn.isoformat() if next_earn else None,
        "ex_div": ex_div.isoformat() if ex_div else None, "div": _num(qtr_div, 3),
        "fund6": int(fund_passed), "fund_flags": fmeta["FundFlags"], "upside": fmeta["Upside%"],
        "rating": fmeta["Rating"], "fwd_pe": fmeta["FwdPE"],
        "peg": _num(info.get("pegRatio") if info.get("pegRatio") is not None else info.get("trailingPegRatio"), 2),
        "note": [n for n, on in (("wide spread", symbol in TIER_B), ("monthly options only", symbol in MONTHLY_ONLY)) if on],
        "expiry": None, "dte": None, "chain": [],
    }
    exps = []
    for e in tk.options or []:
        d = dt.date.fromisoformat(e)
        if RULES["min_dte"] <= (d - as_of).days <= RULES["max_dte"]:
            exps.append(d)
    if not exps:
        return out
    exp = min(exps, key=lambda d: abs((d - as_of).days - RULES["target_dte"]))
    dte = (exp - as_of).days
    ch = tk.option_chain(exp.isoformat()).calls
    ch = ch[(ch["strike"] >= spot * 0.80) & (ch["strike"] <= spot * 1.20)]
    T = dte / 365.0
    rows = []
    for r in ch.itertuples():
        bid = float(r.bid) if pd.notna(r.bid) else 0.0
        ask = float(r.ask) if pd.notna(r.ask) else 0.0
        last = float(r.lastPrice) if pd.notna(r.lastPrice) else 0.0
        iv = float(r.impliedVolatility) if pd.notna(r.impliedVolatility) else None
        iv_clean = max(iv if iv is not None else hv20 / 100.0, 0.05)
        oi = int(r.openInterest) if pd.notna(r.openInterest) else 0
        delta = _bs_delta(spot, float(r.strike), T, 0.04, iv_clean)
        rows.append([_num(r.strike, 2), _num(bid, 2), _num(ask, 2), _num(last, 2), _num(iv, 4), oi, _num(delta, 3)])
    out.update(expiry=exp.isoformat(), dte=dte, chain=rows)
    return out


def evaluate(s: dict, target_delta: float, vix: float, rules: dict = RULES, sector_sentiment: dict | None = None) -> dict | None:
    """Apply the gates to one stock at one target delta. Mirrors docs/app.js `evaluate`."""
    if not s.get("chain") or not s.get("expiry"):
        return None
    spot, hv20, dte = s["spot"], s["hv20"], s["dte"]
    cands = []
    for k, bid, ask, last, iv, oi, delta in s["chain"]:
        mid = (bid + ask) / 2.0 if (bid and ask) else 0.0
        if mid <= 0:
            mid = last or 0.0
        if mid > 0.10 and (iv is None or iv < 3.0) and delta is not None:
            cands.append((abs(delta - target_delta), k, bid, ask, mid, iv, oi, delta))
    if not cands:
        return None
    _, k, bid, ask, mid, iv, oi, delta = min(cands, key=lambda c: (c[0], c[1]))
    iv_pct = iv * 100.0 if iv is not None else hv20
    spread = (ask - bid) / mid * 100.0 if (mid > 0 and ask >= bid and bid > 0) else 99.0
    comm = rules["commission_per_contract"]
    ex_div = s.get("ex_div")
    has_div = bool(ex_div and s["as_of"] < ex_div < s["expiry"] and (s.get("div") or 0) > 0)
    div = s["div"] if has_div else 0.0
    net_inv = (spot - mid) * 100.0 + comm
    profit = (mid * 100.0 - comm) + div * 100.0 + (k - spot) * 100.0
    ret = profit / net_inv * 100.0
    aroi = ret * 365.0 / dte
    ev = delta * aroi
    yld_vol = ev / hv20 if hv20 > 0 else 0.0
    no_earn = bool(s.get("next_earnings")) and s["next_earnings"] > s["expiry"]     # unknown date does not pass
    peg_sectors = set(rules.get("peg_sectors") or [])
    peg_applies = s["sector"] in peg_sectors
    peg_val = s.get("peg")
    peg_ok = (peg_val is not None and 0 < peg_val <= rules["max_peg"]) if peg_applies else True
    sm = (sector_sentiment or {}).get(s["sector"])
    lead_ok = (sm is not None and sm.get("rs_rank", 99) <= rules.get("max_sector_rs_rank", 4)) if (rules.get("lead_sectors_only") and sector_sentiment) else True
    no_lw_ok = (sm is None or sm.get("trend") != "Bullish") if (rules.get("skip_lone_wolf_dips") and sector_sentiment) else True
    g = {
        "earnings": no_earn,
        "liquidity": oi >= rules["min_open_interest"] and spread <= rules["max_spread_pct"],
        "iv": iv_pct > vix and iv_pct >= rules["min_iv_pct"],
        "quality": s["fund6"] >= rules["min_quality"],
        "peg": peg_ok,
        "vol": hv20 < rules["max_hv20"],
        "sector": lead_ok and no_lw_ok,
    }
    strict = s["rsi14"] < rules["strict_rsi"]
    broad = s["below_ema50"] and s["rsi14"] < rules["broad_rsi"]
    opt_ok = g["earnings"] and g["liquidity"] and g["iv"]
    if opt_ok and g["vol"] and g["quality"] and g["peg"] and g["sector"] and strict:
        status = "PASS_STRICT"
    elif opt_ok and g["vol"] and g["quality"] and g["peg"] and g["sector"] and broad:
        status = "PASS_BROAD"
    elif g["vol"] and (strict or broad):
        status = "NEAR_MISS"
    else:
        status = "SKIP"
    return {"t": s["t"], "sector": s["sector"], "status": status, "strike": k, "bid": bid, "ask": ask, "mid": round(mid, 2),
            "iv": round(iv_pct, 1), "oi": oi, "delta": delta, "spread": round(spread, 1), "ret": round(ret, 2),
            "aroi": round(aroi, 1), "ev_aroi": round(ev, 1), "yld_vol": round(yld_vol, 2),
            "downside": round(mid / spot * 100.0, 1), "mny": round((k / spot - 1) * 100.0, 1), "has_div": has_div,
            "gates": g, "strict": strict, "broad": broad}


def rank(rows: list) -> list:
    """Order best-first (strict, then broad, then the rest; each by Yld/Vol) and add both ranks."""
    order = {"PASS_STRICT": 0, "PASS_BROAD": 1, "NEAR_MISS": 2, "SKIP": 3}
    rows = sorted(rows, key=lambda r: (order[r["status"]], -r["yld_vol"]))
    seen = {}
    for i, r in enumerate(rows, 1):
        seen[r["sector"]] = seen.get(r["sector"], 0) + 1
        r["rank"], r["sec_rank"] = i, seen[r["sector"]]
    return rows


REGIME_BANDS = [{"below": 0.75, "name": "Very Bearish"}, {"below": 1.5, "name": "Bearish"},
                {"below": 2.5, "name": "Slightly Bearish"}, {"below": 3.5, "name": "Neutral"},
                {"below": 4.5, "name": "Slightly Bullish"}, {"below": 5.25, "name": "Bullish"},
                {"below": 6.01, "name": "Very Bullish"}]


def strike_table() -> list:
    """Target delta of every strike style in every regime, for the page's reference table."""
    out, lo = [], 0.0
    for b in REGIME_BANDS:
        hi = min(b["below"], 6.0)
        assert classify_regime((lo + hi) / 2)[0] == b["name"], "REGIME_BANDS is out of step with market_gauge"
        row = {"name": b["name"], "from": lo, "below": hi}
        for o in strike_options((lo + hi) / 2):
            row[o["style"]] = o["delta"]
        out.append(row)
        lo = hi
    return out


def main() -> int:
    t0 = time.time()
    g = compute_market_gauge()
    as_of = dt.date.fromisoformat(g.as_of)
    vix = float(g.telemetry["VIX"])
    stocks, failed = [], []
    for sym in DEFAULT_UNIVERSE:
        for attempt in range(3):
            try:
                s = fetch_stock(sym, as_of)
                s["as_of"] = as_of.isoformat()
                stocks.append(s)
                break
            except Exception as e:  # noqa: BLE001
                if attempt == 2:
                    failed.append(sym)
                    print(f"  failed {sym}: {str(e)[:80]}", flush=True)
                else:
                    time.sleep(2 + 3 * attempt)
        time.sleep(0.15)
    with_chain = sum(1 for s in stocks if s["chain"])
    quoted = sum(1 for s in stocks if any((r[1] or 0) > 0 and (r[2] or 0) > 0 for r in s["chain"]))
    print(f"scan {as_of}: {len(stocks)} stocks, {with_chain} with a chain, {quoted} with live bid/ask, "
          f"{len(failed)} failed, {time.time()-t0:.0f}s", flush=True)
    if len(stocks) < int(0.80 * len(DEFAULT_UNIVERSE)) or with_chain < int(0.70 * len(DEFAULT_UNIVERSE)):
        print("too few stocks returned data; keeping the previous file")
        return 1

    def last_close(symbol):
        try:
            tk = yf.Ticker(symbol)
            return float(repair_close(tk.history(period="5d", auto_adjust=True)["Close"], tk).iloc[-1])
        except Exception:  # noqa: BLE001
            return None

    irx, spy_adj = last_close("^IRX"), last_close("SPY")
    sec_sent = fetch_sector_sentiment()
    options = strike_options(g.simple_score)
    default_delta = next(o["delta"] for o in options if o["style"] == DEFAULT_STRIKE_STYLE)
    picks = rank([r for r in (evaluate(s, default_delta, vix, RULES, sec_sent) for s in stocks) if r])
    doc = {
        "as_of": as_of.isoformat(),
        "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "vix": round(vix, 2), "tbill_rate_pct": _num(irx, 2), "spy_total_return_close": _num(spy_adj, 4),
        "gauge": {"score": g.simple_score, "regime": g.simple_regime, "blog_guidance": g.simple_guidance,
                  "smart_score": g.smart_vol_score, "smart_regime": g.smart_vol_regime,
                  "telemetry": g.telemetry},
        "sector_sentiment": sec_sent,
        "strike_styles": options, "default_strike_style": DEFAULT_STRIKE_STYLE,
        "regime_bands": REGIME_BANDS, "strike_table": strike_table(),
        "rules": RULES, "sectors": list(UNIVERSE_100), "universe_size": len(DEFAULT_UNIVERSE),
        "failed": failed, "quoted": quoted,
        "default_picks": [{k: r[k] for k in ("t", "status", "rank", "sec_rank", "strike", "mid", "yld_vol")}
                          for r in picks if r["status"] in ("PASS_STRICT", "PASS_BROAD")],
        "stocks": stocks,
    }
    def _clean_json(obj):
        if isinstance(obj, float):
            return None if (math.isnan(obj) or math.isinf(obj)) else obj
        if isinstance(obj, dict):
            return {k: _clean_json(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [_clean_json(v) for v in obj]
        return obj

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "latest.json").write_text(json.dumps(_clean_json(doc), separators=(",", ":"), allow_nan=False))
    n_pass = len(doc["default_picks"])
    print(f"wrote latest.json ({(OUT / 'latest.json').stat().st_size/1024:.0f} KB); regime {g.simple_regime} "
          f"({g.simple_score:.2f}), default delta {default_delta}, passing picks {n_pass}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
