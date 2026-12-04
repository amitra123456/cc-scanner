"""Tests for the paper-trade tracker, on made-up scans (no network). Run: python site_job/test_paper.py"""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paper_portfolio as pp  # noqa: E402

pp.get_dividends = lambda t, after, upto: [("2026-01-07", 0.50)] if (t == "AAA" and after < "2026-01-07" <= upto) else []
pp.get_close = lambda t, d: {"AAA": 104.0, "BBB": 45.0, "CCC": 210.0}[t]
pp.get_call_mid = lambda t, e, k: None
pp.get_spy_index = lambda dates: {d: 1.0 + 0.01 * i for i, d in enumerate(dates)}


def stock(t, sector, spot, rsi, expiry="2026-01-16", dte=14, strike_step=None):
    step = strike_step or max(round(spot * 0.01, 1), 0.5)
    chain = []
    for i in range(-6, 7):
        k = round(spot + i * step, 2)
        delta = max(0.03, min(0.97, 0.5 - i * 0.07))
        mid = max(spot - k, 0) + spot * 0.025 * (1 - abs(i) / 9)
        chain.append([k, round(mid - 0.02, 2), round(mid + 0.02, 2), round(mid, 2), 0.35, 1000, round(delta, 3)])
    return {"t": t, "name": t + " Inc", "sector": sector, "spot": spot, "rsi14": rsi, "hv20": 25.0, "ema50": spot * 1.05,
            "below_ema50": True, "next_earnings": "2026-03-01", "ex_div": None, "div": 0.0, "fund6": 6, "fund_flags": "PCDGVR",
            "expiry": expiry, "dte": dte, "chain": chain, "as_of": None, "note": []}


def scan(date, stocks, rate=4.0):
    for s in stocks:
        s["as_of"] = date
    return {"as_of": date, "vix": 18.0, "tbill_rate_pct": rate, "stocks": stocks,
            "strike_styles": [{"style": "steady", "delta": 0.55}, {"style": "regime", "delta": 0.55}]}


PC = {"id": "t", "name": "T", "description": "", "start_cash": 100000, "max_positions": 4, "max_per_sector": None,
      "strike_style": "steady", "fill_fraction_of_spread": 0.25}
PC_SEC = {**PC, "id": "s", "max_per_sector": 1}

# Day 1: three passing stocks (AAA and BBB share a sector), one that fails (RSI too high and above nothing)
d1 = [stock("AAA", "Tech", 100.0, 30), stock("BBB", "Tech", 50.0, 35), stock("CCC", "Energy", 200.0, 38),
      {**stock("DDD", "Energy", 80.0, 70), "below_ema50": False}]
st = pp.update_portfolio(pp.new_state(PC, "2026-01-02"), PC, scan("2026-01-02", copy.deepcopy(d1)))
assert {p["t"] for p in st["open"]} == {"AAA", "BBB", "CCC"}, [p["t"] for p in st["open"]]
a = next(p for p in st["open"] if p["t"] == "AAA")
assert a["contracts"] == 2 and a["shares"] == 200, a          # $25,000 target / $10,000 per contract
assert abs(st["cash"] + sum(p["cost"] for p in st["open"]) - 100000) < 1, "cash + cost must equal start cash"
eq1 = st["equity"][-1]["equity"]
assert 99000 < eq1 < 100000, eq1                              # down only by the spread given up and commissions
st_s = pp.update_portfolio(pp.new_state(PC_SEC, "2026-01-02"), PC_SEC, scan("2026-01-02", copy.deepcopy(d1)))
assert sorted(p["sector"] for p in st_s["open"]) == ["Energy", "Tech"], "sector cap keeps one per sector"

# Same date again: nothing changes
before = copy.deepcopy(st)
st = pp.update_portfolio(st, PC, scan("2026-01-02", copy.deepcopy(d1)))
assert st == before, "re-running a date must change nothing"

# Day 2 (a week later): dividend on AAA, positions still open, no duplicate entries
d2 = [stock("AAA", "Tech", 103.0, 55, dte=7), stock("BBB", "Tech", 47.0, 30, dte=7), stock("CCC", "Energy", 205.0, 50, dte=7)]
cash_before = st["cash"]
st = pp.update_portfolio(st, PC, scan("2026-01-09", copy.deepcopy(d2)))
assert len(st["open"]) == 3 and len(st["closed"]) == 0
a = next(p for p in st["open"] if p["t"] == "AAA")
assert a["dividends"] == 100.0, a["dividends"]                 # 200 shares x $0.50
assert st["cash"] > cash_before + 100, "cash earned interest and the dividend"

# Day 3 = expiry: AAA closes above its strike (called away), BBB below (sold), CCC above
d3 = [stock("AAA", "Tech", 104.0, 60, expiry="2026-01-30"), stock("BBB", "Tech", 45.0, 60, expiry="2026-01-30"),
      stock("CCC", "Energy", 210.0, 60, expiry="2026-01-30")]
st = pp.update_portfolio(st, PC, scan("2026-01-16", copy.deepcopy(d3)))
res = {c["t"]: c for c in st["closed"]}
assert res["AAA"]["result"] == "called away" and res["BBB"]["result"] == "sold at expiry", res
aa = res["AAA"]
assert abs(aa["pnl"] - (200 * aa["strike"] + 100.0 - aa["cost"])) < 0.01
bb = res["BBB"]
assert abs(bb["pnl"] - (bb["shares"] * 45.0 - bb["cost"])) < 0.01 and bb["pnl"] < 0
assert len(st["open"]) == 0, "nothing passes on day 3 (RSI 60), so the book is empty"
assert abs(st["equity"][-1]["equity"] - st["cash"]) < 0.01
s = pp.summarize(st, PC)
assert s["n_closed"] == 3 and s["n_open"] == 0 and s["win_rate_pct"] is not None and s["spy_return_pct"] == 2.0, s

# A missed expiry day: the job runs later and still settles with the expiry-day close
st2 = pp.update_portfolio(pp.new_state(PC, "2026-01-02"), PC, scan("2026-01-02", copy.deepcopy(d1)))
st2 = pp.update_portfolio(st2, PC, scan("2026-01-20", copy.deepcopy(d3)))
assert {c["t"]: c["exit_spot"] for c in st2["closed"]} == {"AAA": 104.0, "BBB": 45.0, "CCC": 210.0}
print("all paper-portfolio tests passed")
print("  day-1 equity", eq1, "| closed:", [(c["t"], c["result"], c["pnl"], c["ret_pct"]) for c in st["closed"]])
