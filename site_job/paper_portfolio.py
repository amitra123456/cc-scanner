"""Paper-trade tracker for the public page: open trades, closed trades and the running value of each model portfolio.

These are PAPER trades. Nothing is bought or sold. Each trading day, after the scan:
  1. cash earns the 13-week T-bill rate; dividends on held shares are credited on their ex-date
  2. positions whose call has expired are closed: called away at the strike if the stock closed above it,
     otherwise the shares are sold at that day's closing price (one trade = one option cycle)
  3. new positions are opened from the day's passing picks, best-ranked first, until the portfolio is full
     (fill: stock at the close, call at the bid plus a fraction of the spread)
  4. open positions are marked to the day's prices

State lives in docs/data/portfolio.json, which the page reads. Running the same date twice changes nothing.
"""
import datetime as dt
import json
import math
import sys
from pathlib import Path

import yfinance as yf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from daily_scan import CFG, RULES, evaluate, rank  # noqa: E402
from prices import repair_close  # noqa: E402
from universe import yahoo_symbol  # noqa: E402

DATA = ROOT / "docs" / "data"
PASSING = ("PASS_STRICT", "PASS_BROAD")


# ---- market data helpers (replaced in tests) -------------------------------------------------------------
def get_dividends(ticker: str, after: str, upto: str) -> list:
    """[(ex_date, amount)] with after < ex_date <= upto."""
    try:
        d = yf.Ticker(yahoo_symbol(ticker)).dividends
        return [(i.date().isoformat(), float(v)) for i, v in d.items() if after < i.date().isoformat() <= upto]
    except Exception:  # noqa: BLE001
        return []


def get_close(ticker: str, date: str) -> float | None:
    """Closing price on `date`, or on the last trading day before it if the market was shut that day.
    None when Yahoo has a bar for `date` but no price for it yet, so the caller retries on a later run."""
    try:
        d = dt.date.fromisoformat(date)
        tk = yf.Ticker(yahoo_symbol(ticker))
        h = tk.history(start=(d - dt.timedelta(days=7)).isoformat(), end=(d + dt.timedelta(days=1)).isoformat(),
                       auto_adjust=False)
        if not len(h):
            return None
        close = repair_close(h["Close"], tk)
        if not len(close) or close.index[-1].date() != h.index[-1].date():
            return None
        return float(close.iloc[-1])
    except Exception:  # noqa: BLE001
        return None


def get_call_mid(ticker: str, expiry: str, strike: float) -> float | None:
    try:
        c = yf.Ticker(yahoo_symbol(ticker)).option_chain(expiry).calls
        r = c[(c["strike"] - strike).abs() < 1e-6]
        if r.empty:
            return None
        bid, ask, last = float(r["bid"].iloc[0] or 0), float(r["ask"].iloc[0] or 0), float(r["lastPrice"].iloc[0] or 0)
        return (bid + ask) / 2 if bid > 0 and ask > 0 else (last or None)
    except Exception:  # noqa: BLE001
        return None


def get_spy_index(dates: list) -> dict:
    """SPY total-return index (1.0 on the first date) for each date."""
    try:
        tk = yf.Ticker("SPY")
        h = repair_close(tk.history(start=dates[0], end=(dt.date.fromisoformat(dates[-1]) + dt.timedelta(days=1)).isoformat(),
                                    auto_adjust=True)["Close"], tk)
        s = {i.date().isoformat(): float(v) for i, v in h.items()}
        out, last = {}, None
        for d in dates:
            last = s.get(d, last)
            out[d] = last
        base = next((v for v in out.values() if v), None)
        return {d: (round(v / base, 5) if v and base else None) for d, v in out.items()}
    except Exception:  # noqa: BLE001
        return {d: None for d in dates}


# ---- engine ----------------------------------------------------------------------------------------------
def _r(x, n=2):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), n)


def new_state(pc: dict, as_of: str) -> dict:
    return {"id": pc["id"], "start_date": as_of, "cash": float(pc["start_cash"]), "start_cash": float(pc["start_cash"]),
            "last_date": None, "open": [], "closed": [], "equity": [], "log": []}


def update_portfolio(st: dict, pc: dict, scan: dict) -> dict:
    as_of = scan["as_of"]
    if st["last_date"] is not None and as_of <= st["last_date"]:
        return st                                           # this date is already processed
    by_t = {s["t"]: s for s in scan["stocks"]}
    vix = scan["vix"]
    notes = []
    # 1. interest on cash, then dividends
    if st["last_date"] is not None and scan.get("tbill_rate_pct"):
        days = (dt.date.fromisoformat(as_of) - dt.date.fromisoformat(st["last_date"])).days
        st["cash"] += st["cash"] * scan["tbill_rate_pct"] / 100.0 * days / 365.0
    for p in st["open"]:
        for ex, amt in get_dividends(p["t"], p["div_checked"], min(as_of, p["expiry"])):
            cash = p["shares"] * amt
            st["cash"] += cash; p["dividends"] = round(p["dividends"] + cash, 2)
            notes.append(f"Dividend {p['t']}: ${amt:.2f} x {p['shares']} shares (ex-date {ex})")
        p["div_checked"] = min(as_of, p["expiry"])
    # 2. close positions whose call has expired
    still = []
    for p in st["open"]:
        if p["expiry"] > as_of:
            still.append(p); continue
        s_exp = by_t[p["t"]]["spot"] if (p["expiry"] == as_of and p["t"] in by_t) else get_close(p["t"], p["expiry"])
        if s_exp is None:
            still.append(p); notes.append(f"Could not get the expiry close for {p['t']}; will retry"); continue
        called = s_exp > p["strike"]
        proceeds = p["shares"] * (p["strike"] if called else s_exp)
        st["cash"] += proceeds
        pnl = proceeds + p["dividends"] - p["cost"]
        st["closed"].append({**{k: p[k] for k in ("t", "name", "sector", "entry_date", "shares", "contracts", "entry_spot",
                                                 "strike", "expiry", "premium", "cost", "dividends", "entry_status")},
                             "exit_date": p["expiry"], "exit_spot": _r(s_exp), "result": "called away" if called else "sold at expiry",
                             "proceeds": _r(proceeds), "pnl": _r(pnl), "ret_pct": _r(pnl / p["cost"] * 100),
                             "stock_ret_pct": _r((s_exp / p["entry_spot"] - 1) * 100)})
        notes.append(f"Closed {p['t']}: {'called away at ' + format(p['strike'], 'g') if called else 'sold at ' + format(s_exp, '.2f')}"
                     f", profit ${pnl:,.0f} ({pnl / p['cost'] * 100:+.1f}%)")
    st["open"] = still

    def mark(p):
        s = by_t.get(p["t"])
        spot = s["spot"] if s else p.get("spot_now", p["entry_spot"])
        mid = None
        if s and s.get("expiry") == p["expiry"]:
            for k, bid, ask, last, *_ in s["chain"]:
                if abs(k - p["strike"]) < 1e-6:
                    mid = (bid + ask) / 2 if (bid and ask) else (last or None)
        if mid is None:
            mid = get_call_mid(p["t"], p["expiry"], p["strike"])
        if mid is None:
            mid = max(spot - p["strike"], 0.0)
        value = p["shares"] * spot - p["contracts"] * 100 * mid
        p.update(spot_now=_r(spot), call_now=_r(mid), value=_r(value), pnl=_r(value + p["dividends"] - p["cost"]),
                 pnl_pct=_r((value + p["dividends"] - p["cost"]) / p["cost"] * 100),
                 days_left=(dt.date.fromisoformat(p["expiry"]) - dt.date.fromisoformat(as_of)).days)
        return value

    equity_before = st["cash"] + sum(mark(p) for p in st["open"])
    # 3. new positions from today's passing picks
    style = next(o for o in scan["strike_styles"] if o["style"] == pc["strike_style"])
    picks = [r for r in rank([r for r in (evaluate(s, style["delta"], vix, sector_sentiment=scan.get("sector_sentiment")) for s in scan["stocks"]) if r])
             if r["status"] in PASSING]
    held = {p["t"] for p in st["open"]}
    per_sector = {}
    for p in st["open"]:
        per_sector[p["sector"]] = per_sector.get(p["sector"], 0) + 1
    f = pc["fill_fraction_of_spread"]; comm = RULES["commission_per_contract"]
    for r in picks:
        if len(st["open"]) >= pc["max_positions"]:
            break
        if pc.get("only_sector") and r["sector"] != pc["only_sector"]:
            continue
        if r["t"] in held or (pc["max_per_sector"] and per_sector.get(r["sector"], 0) >= pc["max_per_sector"]):
            continue
        s = by_t[r["t"]]
        fill = r["bid"] + f * (r["ask"] - r["bid"]) if (r["bid"] and r["ask"]) else r["mid"]
        per_contract = 100 * (s["spot"] - fill) + comm
        n = int((equity_before / pc["max_positions"]) // (100 * s["spot"]))
        n = min(n, int(st["cash"] // per_contract))
        if n < 1:
            continue
        cost = n * per_contract
        st["cash"] -= cost
        pos = {"t": r["t"], "name": s["name"], "sector": r["sector"], "entry_date": as_of, "shares": n * 100, "contracts": n,
               "entry_spot": s["spot"], "strike": r["strike"], "expiry": s["expiry"], "premium": _r(fill),
               "cost": _r(cost), "breakeven": _r(s["spot"] - fill), "max_profit": _r(n * 100 * (r["strike"] - s["spot"] + fill) - n * comm),
               "entry_status": r["status"], "entry_rank": r["rank"], "entry_sec_rank": r["sec_rank"], "entry_iv": r["iv"],
               "entry_delta": r["delta"], "dividends": 0.0, "div_checked": as_of}
        st["open"].append(pos); held.add(r["t"]); per_sector[r["sector"]] = per_sector.get(r["sector"], 0) + 1
        notes.append(f"Opened {r['t']}: bought {n * 100} shares at ${s['spot']:.2f}, sold {n} {s['expiry']} ${r['strike']:g} "
                     f"call{'s' if n > 1 else ''} at ${fill:.2f}")
    # 4. mark and record
    equity = st["cash"] + sum(mark(p) for p in st["open"])
    st["equity"].append({"date": as_of, "equity": _r(equity), "cash": _r(st["cash"])})
    st["cash"] = round(st["cash"], 2)
    st["last_date"] = as_of
    st["log"].append({"date": as_of, "notes": notes or ["No trades."]})
    st["log"] = st["log"][-120:]
    return st


def summarize(st: dict, pc: dict) -> dict:
    eq = st["equity"]
    equity = eq[-1]["equity"] if eq else st["start_cash"]
    closed = st["closed"]
    wins = [c for c in closed if c["pnl"] > 0]
    spy = get_spy_index([e["date"] for e in eq]) if eq else {}
    for e in eq:
        e["spy"] = spy.get(e["date"])
    spy_last = eq[-1].get("spy") if eq else None
    peak, mdd = -1e18, 0.0
    for e in eq:
        peak = max(peak, e["equity"]); mdd = min(mdd, e["equity"] / peak - 1)
    return {"equity": _r(equity), "cash": _r(st["cash"]), "return_pct": _r((equity / st["start_cash"] - 1) * 100),
            "spy_return_pct": _r((spy_last - 1) * 100) if spy_last else None,
            "invested_pct": _r((1 - st["cash"] / equity) * 100, 1) if equity else None, "max_drawdown_pct": _r(mdd * 100),
            "n_open": len(st["open"]), "n_closed": len(closed),
            "win_rate_pct": _r(len(wins) / len(closed) * 100, 1) if closed else None,
            "avg_trade_ret_pct": _r(sum(c["ret_pct"] for c in closed) / len(closed)) if closed else None,
            "realized_pnl": _r(sum(c["pnl"] for c in closed)), "open_pnl": _r(sum(p.get("pnl") or 0 for p in st["open"])),
            "days": len(eq)}


def main() -> int:
    scan = json.loads((DATA / "latest.json").read_text())
    f = DATA / "portfolio.json"
    old = {p["id"]: p for p in json.loads(f.read_text())["portfolios"]} if f.exists() else {}
    out = []
    for pc in CFG["portfolios"]:
        st = old.get(pc["id"]) or new_state(pc, scan["as_of"])
        st = update_portfolio(st, pc, scan)
        st.update(name=pc["name"], group=pc.get("group", "Portfolios"), description=pc["description"],
                  config={k: pc.get(k) for k in ("max_positions", "max_per_sector", "only_sector", "strike_style", "fill_fraction_of_spread")})
        st["summary"] = summarize(st, pc)
        out.append(st)
        print(f"{pc['name']}: equity ${st['summary']['equity']:,.0f}, open {len(st['open'])}, closed {len(st['closed'])}; "
              + "; ".join(st["log"][-1]["notes"])[:300])
    f.write_text(json.dumps({"as_of": scan["as_of"], "paper": True, "portfolios": out}, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
