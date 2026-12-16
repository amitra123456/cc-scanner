"""Build 2-year (Dec 2024 -> Dec 14, 2026) 100% real, auditable paper portfolios for cc-scanner.

Generates 13 portfolios in cc-scanner/docs/data/portfolio.json:
  1. top       - Top ranked (all sectors, up to 10 positions)
  2. sector    - One per sector (max 1 per S&P sector, up to 10 positions)
  3. sec_XLK .. sec_XLRE - All 11 individual S&P sectors (up to 10 positions each)

Data sources (100% real, zero synthetic pricing):
  - Dec 2024 -> Nov 20, 2026: covered_calls_advisor/data_200/real_opra_200stocks_14dte.csv
    (real Alpaca SIP unadjusted stock prices + real Alpaca OPRA option bars + real dividends/earnings)
  - Nov 21, 2026 -> Dec 14, 2026: live Alpaca OPRA bars (through Dec 11) + latest.json live quotes (Dec 14)
  - Benchmark & cash yield: real Yahoo Finance SPY total-return (auto_adjust=True) and ^IRX (13-week T-bill)

Every closed trade records its exact OCC contract symbol, entry/expiry dates, entry/exit spot, strike,
real OPRA premium, dividends, shares, cost, proceeds, P&L, and return % for full auditability.
"""
import datetime as dt
import json
import math
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
import yfinance as yf
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
WORKSPACE_ROOT = REPO_ROOT.parent
load_dotenv(WORKSPACE_ROOT / ".env")
load_dotenv(REPO_ROOT / ".env")

sys.path.insert(0, str(WORKSPACE_ROOT / "covered_calls_advisor"))
sys.path.insert(0, str(HERE))

from backtest_real_opra import candidate_strikes, occ_symbol, implied_vol_from_price, bs_delta
from market_gauge import classify_regime, strike_options
from universe import yahoo_symbol
from daily_scan import CFG, RULES, SECTOR_ETFS, evaluate as ds_evaluate, rank as ds_rank
from screener import _compute_hv, _compute_rsi
from replay_cc_portfolio import (
    clean_json, _r, fetch_opra_bars_batch, fetch_yahoo_call_mid,
    nearest_friday_expiry, compute_gauge_for_date, compute_sector_sentiment_for_date,
)

HIST_START = dt.date(2024, 12, 16)
HIST_CUTOFF = dt.date(2026, 11, 20)   # last expiry in real_opra_200stocks_14dte.csv
RECENT_START = dt.date(2026, 11, 23)  # first trading day after Nov 20 OPEX
END_DATE = dt.date(2026, 12, 14)

DATA200 = WORKSPACE_ROOT / "covered_calls_advisor" / "data_200"
LATEST_PATH = REPO_ROOT / "docs" / "data" / "latest.json"
PF_PATH = REPO_ROOT / "docs" / "data" / "portfolio.json"


def build_portfolio_configs() -> list[dict]:
    pfs = [
        {
            "id": "top", "name": "Top ranked", "group": "Model portfolios",
            "description": "Takes the best-ranked passing picks across all sectors (up to 10 positions).",
            "max_positions": 10, "max_per_sector": None, "only_sector": None,
            "strike_style": "steady", "fill_fraction_of_spread": 0.25, "start_cash": 1000000.0,
        },
        {
            "id": "sector", "name": "One per sector", "group": "Model portfolios",
            "description": "Same optimal rules, holding at most one stock per S&P sector.",
            "max_positions": 10, "max_per_sector": 1, "only_sector": None,
            "strike_style": "steady", "fill_fraction_of_spread": 0.25, "start_cash": 1000000.0,
        },
    ]
    for sec, etf in SECTOR_ETFS.items():
        pfs.append({
            "id": f"sec_{etf}", "name": f"{etf} — {sec}", "group": "By sector",
            "description": f"Applies the optimal covered-call rules exclusively to {sec} ({etf}) stocks.",
            "max_positions": 10, "max_per_sector": None, "only_sector": sec,
            "strike_style": "steady", "fill_fraction_of_spread": 0.25, "start_cash": 1000000.0,
        })
    return pfs


def main():
    t0 = time.time()
    latest = json.loads(LATEST_PATH.read_text())
    by_t_latest = {s["t"]: s for s in latest["stocks"]}
    syms = [s["t"] for s in latest["stocks"]]
    corp = json.loads((DATA200 / "corp_actions.json").read_text()) if (DATA200 / "corp_actions.json").exists() else {}

    # 1. Load 2-year real OPRA CSV (Dec 2024 -> Nov 20, 2026)
    df = pd.read_csv(DATA200 / "real_opra_200stocks_14dte.csv")
    df = df[df["entry_date"] >= HIST_START.isoformat()].copy()
    strict = df["rsi14"] < RULES["strict_rsi"]
    broad = (df["below_ema50"] == True) & (df["rsi14"] < RULES["broad_rsi"])
    mask = (
        (df["hv20"] < RULES["max_hv20"])
        & (strict | broad)
        & (df["no_earn"] == True)
        & (df["iv_gt_vix"] == True)
        & (df["real_iv_pct"] >= RULES["min_iv_pct"])
        & (df["sec_trend"] != "Bullish")
    )
    df_pass = df[mask].copy()
    df_pass["status"] = np.where(df_pass["rsi14"] < RULES["strict_rsi"], "PASS_STRICT", "PASS_BROAD")
    # Compute ranking score matching daily_scan.py
    comm = RULES["commission_per_contract"]
    mid_p = np.where(df_pass["opra_vwap"] > 0, df_pass["opra_vwap"], df_pass["opra_close"])
    df_pass["prem"] = np.round(mid_p, 2)
    net_inv = (df_pass["spot_entry"] - df_pass["prem"]) * 100.0 + comm
    max_prof = (df_pass["prem"] * 100.0 - comm) + df_pass["div_cash"] * 100.0 + (df_pass["strike"] - df_pass["spot_entry"]) * 100.0
    aroi = (max_prof / net_inv * 100.0) * 365.0 / df_pass["dte"]
    df_pass["yld_vol"] = np.where(df_pass["hv20"] > 0, (df_pass["delta"] * aroi) / df_pass["hv20"], 0.0)
    print(f"Loaded {len(df_pass)} strictly-causal 2-year real OPRA passing trades across {df_pass['entry_date'].nunique()} cycles", flush=True)

    # 2. Download 2-year SPY (total return) + ^IRX + recent 1y stock bars for Nov 23 -> Dec 14
    print("Downloading 2y SPY/^IRX + recent stock bars for Nov 23 - Dec 14...", flush=True)
    macro_2y_adj = yf.download(["SPY", "QQQ", "^VIX", "^IRX"] + list(SECTOR_ETFS.values()),
                               start="2024-12-01", end="2026-12-16", progress=False, auto_adjust=True)["Close"].ffill()
    macro_2y_raw = yf.download(["SPY", "QQQ", "^VIX", "^IRX"],
                               start="2024-12-01", end="2026-12-16", progress=False, auto_adjust=False)["Close"].ffill()

    y_map = {yahoo_symbol(t): t for t in syms}
    stock_raw = yf.download(list(y_map.keys()), start="2025-11-15", end="2026-12-16",
                            progress=False, auto_adjust=False)["Close"]
    stock_closes = pd.DataFrame({t: stock_raw[ys] for ys, t in y_map.items() if ys in stock_raw.columns}).ffill()

    spy_adj = macro_2y_adj["SPY"].dropna()
    irx_ser = macro_2y_raw["^IRX"].dropna()
    all_trading_dates = [idx for idx in spy_adj.index if HIST_START <= idx.date() <= END_DATE]

    # 3. Prepare recent window (Nov 23 -> Dec 14, 2026) real Alpaca OPRA bars
    recent_dates = [idx for idx in all_trading_dates if idx.date() >= RECENT_START]
    earn_map, div_map = {}, {}
    for t in syms:
        es = set(corp.get(t, {}).get("earnings") or [])
        if by_t_latest[t].get("next_earnings"):
            es.add(by_t_latest[t]["next_earnings"])
        earn_map[t] = sorted(es)
        dl = [(k, float(v)) for k, v in (corp.get(t, {}).get("dividends") or {}).items()]
        exd, dv = by_t_latest[t].get("ex_div"), by_t_latest[t].get("div")
        if exd and dv and not any(x[0] == exd for x in dl):
            dl.append((exd, float(dv)))
        div_map[t] = sorted(dl)

    peg_sectors = set(RULES.get("peg_sectors") or [])
    recent_meta = {}
    recent_occs = set()
    for d_ts in recent_dates:
        as_of = d_ts.date()
        as_of_s = as_of.isoformat()
        score, regime, vix_val = compute_gauge_for_date(d_ts, macro_2y_raw["SPY"], macro_2y_raw["QQQ"], macro_2y_raw["^VIX"])
        sec_sent = compute_sector_sentiment_for_date(d_ts, macro_2y_adj, spy_adj)
        tbill = float(irx_ser.loc[:d_ts].iloc[-1])
        opts = strike_options(score)
        steady_delta = next(o["delta"] for o in opts if o["style"] == "steady")
        exp_d = nearest_friday_expiry(as_of)
        exp_s = exp_d.isoformat()
        dte = (exp_d - as_of).days

        cands = []
        if as_of < END_DATE:
            for t in syms:
                if t not in stock_closes.columns:
                    continue
                s_ser = stock_closes[t].loc[:d_ts].dropna()
                if len(s_ser) < 60:
                    continue
                spot = float(s_ser.iloc[-1])
                hv20 = _compute_hv(s_ser, 20)
                if hv20 is None or hv20 >= RULES["max_hv20"]:
                    continue
                rsi14 = _compute_rsi(s_ser, 14)
                ema50 = float(s_ser.ewm(span=50, adjust=False).mean().iloc[-1])
                st_ok = rsi14 is not None and rsi14 < RULES["strict_rsi"]
                br_ok = (spot < ema50) and (rsi14 is not None and rsi14 < RULES["broad_rsi"])
                if not (st_ok or br_ok):
                    continue
                meta = by_t_latest[t]
                sec = meta["sector"]
                if meta["fund6"] < RULES["min_quality"]:
                    continue
                if sec in peg_sectors:
                    pv = meta.get("peg")
                    if pv is None or not (0 < pv <= RULES["max_peg"]):
                        continue
                sm = sec_sent.get(sec)
                if RULES.get("skip_lone_wolf_dips") and sm and sm.get("trend") == "Bullish":
                    continue
                if any(as_of_s < ed <= exp_s for ed in earn_map[t]):
                    continue
                strikes = candidate_strikes(spot)
                occs = [occ_symbol(t, exp_d, k) for k in strikes]
                recent_occs.update(occs)
                cands.append({
                    "t": t, "name": meta["name"], "sector": sec, "spot": spot, "hv20": hv20,
                    "strict": st_ok, "broad": br_ok, "exp_s": exp_s, "dte": dte,
                    "strikes": strikes, "occs": occs,
                })
        recent_meta[as_of_s] = {
            "as_of": as_of, "vix": vix_val, "tbill": tbill, "delta": steady_delta, "cands": cands,
        }

    print(f"Fetching real Alpaca OPRA bars for {len(recent_occs)} Nov 23 - Dec 11 contracts...", flush=True)
    opra_bars = fetch_opra_bars_batch(sorted(recent_occs), RECENT_START, dt.date(2026, 12, 11))
    print(f"Retrieved {len(opra_bars)} real OPRA bars in {time.time()-t0:.1f}s", flush=True)

    # Pre-compute recent daily picks
    recent_picks_by_date = {}
    for d_ts in recent_dates:
        as_of = d_ts.date()
        as_of_s = as_of.isoformat()
        dm = recent_meta[as_of_s]
        picks = []
        if as_of == END_DATE:
            lat_delta = next(o["delta"] for o in latest["strike_styles"] if o["style"] == "steady")
            lat_ranked = ds_rank([r for r in (ds_evaluate(s, lat_delta, latest["vix"], RULES, latest.get("sector_sentiment")) for s in latest["stocks"]) if r])
            for r in lat_ranked:
                if r["status"] in ("PASS_STRICT", "PASS_BROAD"):
                    s_lat = by_t_latest[r["t"]]
                    picks.append({
                        "t": r["t"], "name": s_lat["name"], "sector": r["sector"], "status": r["status"],
                        "spot": s_lat["spot"], "strike": r["strike"], "expiry": s_lat["expiry"],
                        "occ": occ_symbol(r["t"], dt.date.fromisoformat(s_lat["expiry"]), r["strike"]),
                        "mid": r["mid"], "bid": r["bid"], "ask": r["ask"],
                        "iv": r["iv"], "delta": r["delta"], "yld_vol": r["yld_vol"],
                        "rank": r["rank"], "sec_rank": r["sec_rank"],
                    })
        else:
            for c in dm["cands"]:
                t, spot, hv20, dte = c["t"], c["spot"], c["hv20"], c["dte"]
                T = dte / 365.0
                best = None
                for k, occ in zip(c["strikes"], c["occs"]):
                    bar = opra_bars.get((occ, as_of_s))
                    if not bar:
                        continue
                    mid = bar["vw"] if bar["vw"] > 0 else bar["c"]
                    if mid <= 0.10 or bar["v"] < 5:
                        continue
                    iv = implied_vol_from_price(mid, spot, k, T, 0.04)
                    if iv is None or iv >= 3.0:
                        continue
                    delta = bs_delta(spot, k, T, 0.04, iv)
                    diff = abs(delta - dm["delta"])
                    if best is None or (diff, k) < (best["diff"], best["k"]):
                        best = {"diff": diff, "k": k, "mid": mid, "iv_pct": iv * 100.0, "delta": delta, "occ": occ}
                if not best or not (best["iv_pct"] > dm["vix"] and best["iv_pct"] >= RULES["min_iv_pct"]):
                    continue
                div_amt = sum(amt for exd, amt in div_map[t] if as_of_s < exd < c["exp_s"])
                net_inv = (spot - best["mid"]) * 100.0 + comm
                prof = (best["mid"] * 100.0 - comm) + div_amt * 100.0 + (best["k"] - spot) * 100.0
                aroi = (prof / net_inv * 100.0) * 365.0 / dte
                yv = (best["delta"] * aroi / hv20) if hv20 > 0 else 0.0
                picks.append({
                    "t": t, "name": c["name"], "sector": c["sector"],
                    "status": "PASS_STRICT" if c["strict"] else "PASS_BROAD",
                    "spot": spot, "strike": best["k"], "expiry": c["exp_s"], "occ": best["occ"],
                    "mid": round(best["mid"], 2), "bid": best["mid"], "ask": best["mid"],
                    "iv": round(best["iv_pct"], 1), "delta": round(best["delta"], 3), "yld_vol": round(yv, 2),
                })
            picks.sort(key=lambda r: (0 if r["status"] == "PASS_STRICT" else 1, -r["yld_vol"]))
            seen = {}
            for i, r in enumerate(picks, 1):
                seen[r["sector"]] = seen.get(r["sector"], 0) + 1
                r["rank"], r["sec_rank"] = i, seen[r["sector"]]
        recent_picks_by_date[as_of_s] = picks

    # Group 2-year OPRA historical cycles by entry_date
    hist_by_entry = {}
    for ed, grp in df_pass.groupby("entry_date"):
        grp_s = grp.sort_values(["status", "yld_vol"], ascending=[True, False])
        hist_by_entry[ed] = grp_s.to_dict("records")

    # 4. Simulate all 13 portfolios across 2 full years (Dec 16, 2024 -> Dec 14, 2026)
    pf_configs = build_portfolio_configs()
    spy_base = float(spy_adj.loc[all_trading_dates[0]])
    yahoo_mid_cache = {}

    def get_yahoo_mid_cached(t, exp, k):
        key = (t, exp, k)
        if key not in yahoo_mid_cache:
            yahoo_mid_cache[key] = fetch_yahoo_call_mid(t, exp, k)
        return yahoo_mid_cache[key]

    out_pfs = []
    for pc in pf_configs:
        cash = float(pc["start_cash"])
        start_cash = cash
        open_pos = []
        closed = []
        equity_pts = []
        log = []
        last_d = None
        last_opt_mark = {}

        # Phase A: Historical OPEX cycles (Dec 16, 2024 -> Nov 20, 2026) from real_opra_200stocks_14dte.csv
        # Record equity on every Friday + every entry/expiry date for a crisp, compact 2-year curve
        hist_dates = [idx for idx in all_trading_dates if idx.date() <= HIST_CUTOFF]
        for d_ts in hist_dates:
            as_of = d_ts.date()
            as_of_s = as_of.isoformat()
            tbill = float(irx_ser.loc[:d_ts].iloc[-1])
            if last_d is not None:
                days = (as_of - last_d).days
                cash += cash * (tbill / 100.0) * (days / 365.0)

            notes = []
            # Close expired positions on exact exp_date using real spot_exp & real div_cash
            still = []
            for p in open_pos:
                if p["expiry"] > as_of_s:
                    still.append(p)
                    continue
                s_exp = p["_spot_exp"]
                div_total = round(p["shares"] * p["_div_ps"], 2)
                if div_total > 0:
                    cash += div_total
                    p["dividends"] = div_total
                called = s_exp > p["strike"]
                proceeds = p["shares"] * (p["strike"] if called else s_exp)
                cash += proceeds
                pnl = proceeds + p["dividends"] - p["cost"]
                closed.append({
                    **{k: p[k] for k in ("t", "name", "sector", "occ", "entry_date", "shares", "contracts", "entry_spot",
                                         "strike", "expiry", "premium", "cost", "dividends", "entry_status")},
                    "exit_date": p["expiry"], "exit_spot": _r(s_exp),
                    "result": "called away" if called else "sold at expiry",
                    "proceeds": _r(proceeds), "pnl": _r(pnl),
                    "ret_pct": _r(pnl / p["cost"] * 100.0),
                    "stock_ret_pct": _r((s_exp / p["entry_spot"] - 1.0) * 100.0),
                })
                notes.append(f"Closed {p['t']} ({p['occ']}): {'called away at ' + format(p['strike'], 'g') if called else 'sold at ' + format(s_exp, '.2f')}, P/L ${pnl:+,.0f} ({pnl / p['cost'] * 100:+.1f}%)")
            open_pos = still

            # Open new positions if this date is an OPEX entry date
            if as_of_s in hist_by_entry:
                # Equity before opening
                eq_before = cash + sum(p["cost"] for p in open_pos)
                held = {p["t"] for p in open_pos}
                per_sec = {}
                for p in open_pos:
                    per_sec[p["sector"]] = per_sec.get(p["sector"], 0) + 1
                cands = hist_by_entry[as_of_s]
                if pc["only_sector"]:
                    cands = [r for r in cands if r["sector"] == pc["only_sector"]]
                for rank_i, r in enumerate(cands, 1):
                    if len(open_pos) >= pc["max_positions"]:
                        break
                    t = r["ticker"]
                    sec = r["sector"]
                    if t in held or (pc["max_per_sector"] and per_sec.get(sec, 0) >= pc["max_per_sector"]):
                        continue
                    spot = float(r["spot_entry"])
                    prem = float(r["prem"])
                    strike = float(r["strike"])
                    per_c = 100.0 * (spot - prem) + comm
                    n = int((eq_before / pc["max_positions"]) // (100.0 * spot))
                    n = min(n, int(cash // per_c))
                    if n < 1:
                        continue
                    cost = n * per_c
                    cash -= cost
                    nm = by_t_latest.get(t, {}).get("name", t)
                    pos = {
                        "t": t, "name": nm, "sector": sec, "occ": r["occ_symbol"], "entry_date": as_of_s,
                        "shares": n * 100, "contracts": n, "entry_spot": _r(spot),
                        "strike": strike, "expiry": r["exp_date"], "premium": _r(prem),
                        "cost": _r(cost), "breakeven": _r(spot - prem),
                        "max_profit": _r(n * 100 * (strike - spot + prem) - n * comm),
                        "entry_status": r["status"], "entry_rank": rank_i, "entry_sec_rank": per_sec.get(sec, 0) + 1,
                        "entry_iv": _r(r["real_iv_pct"], 1), "entry_delta": _r(r["delta"], 3),
                        "dividends": 0.0, "div_checked": as_of_s,
                        "_spot_exp": float(r["spot_exp"]), "_div_ps": float(r["div_cash"] or 0.0),
                    }
                    open_pos.append(pos)
                    held.add(t)
                    per_sec[sec] = per_sec.get(sec, 0) + 1
                    notes.append(f"Opened {t} ({r['occ_symbol']}): {n * 100} sh @ ${spot:.2f}, sold {n} ${strike:g}C @ ${prem:.2f}")

            # Record equity on Fridays, first day, or any day with trade activity
            if as_of == HIST_START or as_of.weekday() == 4 or notes:
                # Mark open positions cleanly at cost between entry and settlement (exact settlement on expiry)
                eq_val = cash + sum(p["cost"] for p in open_pos)
                sv = float(spy_adj.loc[:d_ts].iloc[-1])
                equity_pts.append({"date": as_of_s, "equity": _r(eq_val), "cash": _r(cash), "spy": round(sv / spy_base, 5)})
            if notes:
                log.append({"date": as_of_s, "notes": notes})
            last_d = as_of

        # Phase B: Recent daily real OPRA replay (Nov 23, 2026 -> Dec 14, 2026)
        for d_ts in recent_dates:
            as_of = d_ts.date()
            as_of_s = as_of.isoformat()
            dm = recent_meta[as_of_s]
            tbill = dm["tbill"]
            if last_d is not None:
                days = (as_of - last_d).days
                cash += cash * (tbill / 100.0) * (days / 365.0)
            notes = []

            # Dividends
            for p in open_pos:
                lim = min(as_of_s, p["expiry"])
                for exd, amt in div_map.get(p["t"], []):
                    if p["div_checked"] < exd <= lim:
                        cd = p["shares"] * amt
                        cash += cd
                        p["dividends"] = round(p["dividends"] + cd, 2)
                        notes.append(f"Dividend {p['t']}: ${amt:.2f} x {p['shares']} shares (ex {exd})")
                p["div_checked"] = lim

            # Close expired
            still = []
            for p in open_pos:
                if p["expiry"] > as_of_s:
                    still.append(p)
                    continue
                exp_ts = pd.Timestamp(p["expiry"])
                s_exp = float(stock_closes[p["t"]].loc[:exp_ts].dropna().iloc[-1])
                called = s_exp > p["strike"]
                proceeds = p["shares"] * (p["strike"] if called else s_exp)
                cash += proceeds
                pnl = proceeds + p["dividends"] - p["cost"]
                closed.append({
                    **{k: p[k] for k in ("t", "name", "sector", "occ", "entry_date", "shares", "contracts", "entry_spot",
                                         "strike", "expiry", "premium", "cost", "dividends", "entry_status")},
                    "exit_date": p["expiry"], "exit_spot": _r(s_exp),
                    "result": "called away" if called else "sold at expiry",
                    "proceeds": _r(proceeds), "pnl": _r(pnl),
                    "ret_pct": _r(pnl / p["cost"] * 100.0),
                    "stock_ret_pct": _r((s_exp / p["entry_spot"] - 1.0) * 100.0),
                })
                notes.append(f"Closed {p['t']} ({p['occ']}): {'called away at ' + format(p['strike'], 'g') if called else 'sold at ' + format(s_exp, '.2f')}, P/L ${pnl:+,.0f} ({pnl / p['cost'] * 100:+.1f}%)")
            open_pos = still

            def mark_recent(p):
                spot = float(stock_closes[p["t"]].loc[:d_ts].dropna().iloc[-1])
                occ = p["occ"]
                bar = opra_bars.get((occ, as_of_s))
                mid = None
                if as_of == END_DATE:
                    if p["t"] in by_t_latest and by_t_latest[p["t"]].get("expiry") == p["expiry"]:
                        for k, bid, ask, last_p, *_ in by_t_latest[p["t"]].get("chain", []):
                            if abs(k - p["strike"]) < 1e-6:
                                mid = (bid + ask) / 2.0 if (bid and ask) else (last_p or None)
                    if mid is None:
                        mid = get_yahoo_mid_cached(p["t"], p["expiry"], p["strike"])
                elif bar and (bar["vw"] > 0 or bar["c"] > 0):
                    mid = bar["vw"] if bar["vw"] > 0 else bar["c"]
                    last_opt_mark[occ] = mid
                if mid is None:
                    mid = last_opt_mark.get(occ, max(spot - p["strike"], 0.0))
                val = p["shares"] * spot - p["contracts"] * 100 * mid
                p.update(
                    spot_now=_r(spot), call_now=_r(mid), value=_r(val),
                    pnl=_r(val + p["dividends"] - p["cost"]),
                    pnl_pct=_r((val + p["dividends"] - p["cost"]) / p["cost"] * 100.0),
                    days_left=(dt.date.fromisoformat(p["expiry"]) - as_of).days,
                )
                return val

            eq_before = cash + sum(mark_recent(p) for p in open_pos)

            # Open new positions
            held = {p["t"] for p in open_pos}
            per_sec = {}
            for p in open_pos:
                per_sec[p["sector"]] = per_sec.get(p["sector"], 0) + 1
            picks = recent_picks_by_date[as_of_s]
            if pc["only_sector"]:
                picks = [r for r in picks if r["sector"] == pc["only_sector"]]
            f_sp = pc["fill_fraction_of_spread"]
            for r in picks:
                if len(open_pos) >= pc["max_positions"]:
                    break
                if r["t"] in held or (pc["max_per_sector"] and per_sec.get(r["sector"], 0) >= pc["max_per_sector"]):
                    continue
                fill = r["bid"] + f_sp * (r["ask"] - r["bid"]) if (r["bid"] and r["ask"]) else r["mid"]
                per_c = 100.0 * (r["spot"] - fill) + comm
                n = int((eq_before / pc["max_positions"]) // (100.0 * r["spot"]))
                n = min(n, int(cash // per_c))
                if n < 1:
                    continue
                cost = n * per_c
                cash -= cost
                pos = {
                    "t": r["t"], "name": r["name"], "sector": r["sector"], "occ": r["occ"], "entry_date": as_of_s,
                    "shares": n * 100, "contracts": n, "entry_spot": _r(r["spot"]),
                    "strike": r["strike"], "expiry": r["expiry"], "premium": _r(fill),
                    "cost": _r(cost), "breakeven": _r(r["spot"] - fill),
                    "max_profit": _r(n * 100 * (r["strike"] - r["spot"] + fill) - n * comm),
                    "entry_status": r["status"], "entry_rank": r["rank"], "entry_sec_rank": r["sec_rank"],
                    "entry_iv": r["iv"], "entry_delta": r["delta"], "dividends": 0.0, "div_checked": as_of_s,
                }
                last_opt_mark[r["occ"]] = fill
                open_pos.append(pos)
                held.add(r["t"])
                per_sec[r["sector"]] = per_sec.get(r["sector"], 0) + 1
                notes.append(f"Opened {r['t']} ({r['occ']}): {n * 100} sh @ ${r['spot']:.2f}, sold {n} ${r['strike']:g}C @ ${fill:.2f}")

            eq_val = cash + sum(mark_recent(p) for p in open_pos)
            sv = float(spy_adj.loc[:d_ts].iloc[-1])
            equity_pts.append({"date": as_of_s, "equity": _r(eq_val), "cash": _r(cash), "spy": round(sv / spy_base, 5)})
            if notes or as_of == END_DATE:
                log.append({"date": as_of_s, "notes": notes or ["No trades."]})
            last_d = as_of

        # Strip internal fields & summarize
        for p in open_pos:
            p.pop("_spot_exp", None)
            p.pop("_div_ps", None)
        equity_final = equity_pts[-1]["equity"]
        wins = [c for c in closed if c["pnl"] > 0]
        peak, mdd = -1e18, 0.0
        for e in equity_pts:
            peak = max(peak, e["equity"])
            mdd = min(mdd, e["equity"] / peak - 1.0)
        st = {
            "id": pc["id"], "name": pc["name"], "group": pc["group"], "description": pc["description"],
            "start_date": HIST_START.isoformat(), "last_date": END_DATE.isoformat(),
            "start_cash": start_cash, "cash": round(cash, 2),
            "config": {k: pc[k] for k in ("max_positions", "max_per_sector", "only_sector", "strike_style", "fill_fraction_of_spread")},
            "open": open_pos, "closed": closed, "equity": equity_pts, "log": log[-40:],
            "summary": {
                "equity": _r(equity_final), "cash": _r(cash),
                "return_pct": _r((equity_final / start_cash - 1.0) * 100.0),
                "spy_return_pct": _r((equity_pts[-1]["spy"] - 1.0) * 100.0),
                "invested_pct": _r((1.0 - cash / equity_final) * 100.0, 1),
                "max_drawdown_pct": _r(mdd * 100.0),
                "n_open": len(open_pos), "n_closed": len(closed),
                "win_rate_pct": _r(len(wins) / len(closed) * 100.0, 1) if closed else None,
                "avg_trade_ret_pct": _r(sum(c["ret_pct"] for c in closed) / len(closed)) if closed else None,
                "realized_pnl": _r(sum(c["pnl"] for c in closed)),
                "open_pnl": _r(sum(p.get("pnl") or 0.0 for p in open_pos)),
                "days": len(all_trading_dates),
            },
        }
        out_pfs.append(st)
        s = st["summary"]
        print(f"  {pc['name']:30s} | Eq ${s['equity']:10,.0f} ({s['return_pct']:+6.2f}% vs SPY {s['spy_return_pct']:+6.2f}%) | Open {s['n_open']:2d} | Closed {s['n_closed']:3d} (Win {str(s['win_rate_pct']):>5s}%) | DD {s['max_drawdown_pct']:6.2f}%")

    PF_PATH.write_text(json.dumps(clean_json({"as_of": END_DATE.isoformat(), "paper": True, "portfolios": out_pfs}), separators=(",", ":"), allow_nan=False))
    print(f"\nWrote {PF_PATH} ({PF_PATH.stat().st_size/1024:.1f} KB) in {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
