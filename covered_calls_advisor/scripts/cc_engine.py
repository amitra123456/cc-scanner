"""Portfolio backtest engine for the Covered Calls Advisor rebuild (rules in BACKTEST_RULES.md).

Units: split-adjusted shares and prices (Yahoo 'close'); DoltHub strikes/quotes are as traded and are divided by the
symbol's split factor for that date. One contract = 100 split-adjusted shares (positions are large enough that this
matches real contract counts except around splits).
Chains are loaded one year at a time to keep memory low."""
import json
from dataclasses import dataclass, field
from math import erf, exp, log, sqrt
from pathlib import Path

import numpy as np
import pandas as pd

P = Path(__file__).resolve().parent.parent
D = P / "data"
AMZN_D = Path(r"C:\Users\amitr\Documents\Claude\amzn_wheel_audit\data")
# renamed tickers: membership/DoltHub may use either name; Yahoo history lives under the new one
ALIAS = {"FB": "META", "ANTM": "ELV", "FISV": "FI", "BLL": "BALL", "PKI": "RVTY", "WLTW": "WTW", "ABC": "COR",
         "RE": "EG", "FLT": "CPAY", "CDAY": "DAY", "PEAK": "DOC", "HFC": "DINO", "COG": "CTRA", "ADS": "BFH",
         "NLOK": "GEN", "FBHS": "FBIN", "SIVB": "SIVBQ", "DISCA": "WBD", "VIAC": "PARA", "CBS": "PARA", "KSU": "KSU",
         "TWTR": "TWTR", "Q": "Q", "WRK": "SW", "PXD": "PXD", "MRO": "MRO"}
canon = lambda s: ALIAS.get(s, s)


def ncdf(x):
    return 0.5 * (1.0 + erf(x / sqrt(2.0)))


def bs_call(S, K, T, r, v):
    if T <= 0 or v <= 0:
        return max(S - K, 0.0)
    d1 = (log(S / K) + (r + 0.5 * v * v) * T) / (v * sqrt(T)); d2 = d1 - v * sqrt(T)
    return S * ncdf(d1) - K * exp(-r * T) * ncdf(d2)


def rsi(close, n):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


# ------------------------------------------------------------------ data
class Data:
    def __init__(self, start="2019-02-01", end="2026-12-01"):
        g = pd.read_csv(P / "data" / "meter" / "_GSPC.csv", parse_dates=["Date"]).set_index("Date").close
        self.days = g.loc[start:end].index
        self.spx_ok = (g.shift(1) > g.rolling(200).mean().shift(1)).reindex(self.days).fillna(True)
        vix = pd.read_csv(AMZN_D / "_VIX_long.csv", parse_dates=["date"]).set_index("date").close
        irx = pd.read_csv(AMZN_D / "_IRX_long.csv", parse_dates=["date"]).set_index("date").close / 100
        self.vix = vix.reindex(self.days).ffill(); self.irx = irx.reindex(self.days).ffill().fillna(0)
        spy = pd.read_csv(AMZN_D / "SPY.csv", parse_dates=["date"]).set_index("date")
        self.spy_tr = spy.adj_close.reindex(self.days).ffill()
        # membership: snapshot in force on each day
        mem = pd.read_parquet(D / "universe" / "membership.parquet")
        snaps = sorted(mem.date.unique())
        self._mem_snaps = pd.DatetimeIndex(snaps)
        self._mem_sets = {d: set(canon(t) for t in g_.ticker) for d, g_ in mem.groupby("date")}
        # prices
        self.px = {}
        for f in (D / "prices").glob("*.parquet"):
            t = canon(f.stem)
            df = pd.read_parquet(f)
            df = df[~df.index.duplicated()]
            if t in self.px and len(self.px[t]) >= len(df):
                continue
            df["rsi14"] = rsi(df.close, 14); df["rsi2"] = rsi(df.close, 2)
            df["ret5"] = df.close / df.close.shift(5) - 1
            df["low20"] = df.close.rolling(20).min()
            self.px[t] = df
        self.close = pd.DataFrame({t: d.close for t, d in self.px.items()}).reindex(self.days)
        self.split = pd.DataFrame({t: d.split_factor_after for t, d in self.px.items()}).reindex(self.days).ffill()
        self.div = pd.DataFrame({t: d.dividend for t, d in self.px.items()}).reindex(self.days).fillna(0.0)
        sig = {}
        for k in ["rsi14", "rsi2", "ret5", "low20"]:
            sig[k] = pd.DataFrame({t: d[k] for t, d in self.px.items()}).reindex(self.days).shift(1)  # previous close
        self.sig = sig
        self.prev_close = self.close.shift(1)
        ej = json.load(open(D / "earnings.json"))
        self.earn = {canon(t): np.array(sorted(pd.to_datetime(v)), dtype="datetime64[ns]") for t, v in ej.items() if v}
        m = pd.read_csv(P / "results" / "meter_monthly.csv", parse_dates=[0], index_col=0)
        self.meter_band = m.band.reindex(self.days.union(m.index)).shift(1).ffill().reindex(self.days)  # update known next day
        self.meter_f3 = m.f3_trend.reindex(self.days.union(m.index)).shift(1).ffill().reindex(self.days)
        self._year = None; self._chains = {}

    def members(self, t):
        i = self._mem_snaps.searchsorted(t, side="right") - 1
        return self._mem_sets[self._mem_snaps[i]] if i >= 0 else set()

    def chain(self, t):
        """dict canon_sym -> DataFrame(expiration, strike, bid, ask, iv, delta) in split-adjusted units, or None."""
        y = t.year
        if y != self._year:
            self._chains = {}
            f = D / "chains" / f"calls_{y}.parquet"
            if f.exists():
                ch = pd.read_parquet(f)
                pos = self.days.searchsorted(ch.date, side="right") - 1      # weekend snapshots -> prior trading day
                ok = pos >= 0
                ch = ch[ok]; ch["tdate"] = self.days[pos[ok]]
                ch = ch[(ch.bid > 0) & (ch.ask >= ch.bid) & ch.iv.notna()]
                for d, g_ in ch.groupby("tdate"):
                    self._chains[d] = g_
            self._year = y
        g_ = self._chains.get(t)
        if g_ is None:
            return None
        return g_


# ------------------------------------------------------------------ engine
@dataclass
class Cfg:
    start: str = "2019-02-08"
    end: str = "2026-12-01"
    capital: float = 1_000_000.0
    max_pos: int = 10
    fill_f: float = 0.25
    commission: float = 0.65
    stock_cost_bp: float = 2.0
    oversold: str = "rsi14_or_rsi2"        # rsi14_or_rsi2 | rsi14 | none | sharp_drop
    iv_over_vix: bool = True
    strike_mode: str = "meter"             # meter | neutral | trend | author
    dte_mode: str = "nearest"              # nearest (10-35, shortest) | month (nearest 28, 21-35)
    max_spread: float = 0.10
    random_pick: bool = False
    seed: int = 0
    iv_quantile_min: float = None          # only stocks with ATM IV >= this cross-sectional quantile of members that day
    spx_200_filter: bool = False           # no new entries while the S&P 500's previous close is below its 200-day average


BAND_M = {"Very Bearish": -0.09, "Bearish": -0.055, "Slightly Bearish": -0.035, "Neutral": -0.005,
          "Slightly Bullish": 0.02, "Bullish": 0.04, "Very Bullish": 0.06}
F3_BAND = {0: "Very Bearish", 1: "Bearish", 2: "Slightly Bearish", 3: "Neutral", 4: "Slightly Bullish", 5: "Bullish",
           6: "Very Bullish"}


def author_band(t):
    if t < pd.Timestamp("2022-06-12"):
        return "Slightly Bearish"
    if t < pd.Timestamp("2023-01-02"):
        return "Bearish"
    if t < pd.Timestamp("2023-11-28"):
        return "Slightly Bearish"
    return "Neutral"


def pick_call(rows, S, t, m, cfg):
    exps = sorted(rows.expiration.unique())
    dtes = [(e, (e - t).days) for e in exps]
    if cfg.dte_mode == "nearest":
        c = [e for e, d in dtes if 10 <= d <= 35]
        if not c:
            return None
        e = c[0]
    else:
        c = [(e, d) for e, d in dtes if 21 <= d <= 35]
        if not c:
            return None
        e = min(c, key=lambda x: abs(x[1] - 28))[0]
    q = rows[rows.expiration == e]
    target = S * (1 + m)
    dist = (q.strike - target).abs()
    best = dist.min()
    cand = q[dist <= best + 1e-9].sort_values("strike")
    if cand.empty:                                     # e.g. missing price -> no comparable strike
        return None
    r = cand.iloc[0]                                   # tie -> lower strike
    mid = 0.5 * (r.bid + r.ask)
    if mid <= 0 or (r.ask - r.bid) / mid > cfg.max_spread:
        return None
    atm = q.loc[(q.delta - 0.5).abs().idxmin()]
    return dict(exp=e, K=float(r.strike), bid=float(r.bid), ask=float(r.ask), iv=float(r.iv), atm_iv=float(atm.iv),
                delta=float(r.delta))


def run(cfg: Cfg, data: Data, log_every=0):
    rng = np.random.default_rng(cfg.seed)
    days = data.days[(data.days >= cfg.start) & (data.days <= cfg.end)]
    cash = cfg.capital
    pos = {}            # sym -> dict(shares, call(dict) or None, need_call(bool), entry_t, entry_cost, credits, divs)
    closed = []; calls_log = []; rows = []
    prev_t = None
    for i, t in enumerate(days):
        r_t = float(data.irx.get(t, 0.0))
        if prev_t is not None:
            cash *= 1 + float(data.irx.get(prev_t, 0.0)) * (t - prev_t).days / 365
        closes = data.close.loc[t]
        nxt = days[i + 1] if i + 1 < len(days) else None
        # dividends (ex-date t) and early assignment the day before ex-date
        for s, p in list(pos.items()):
            dv = data.div.at[t, s] if s in data.div.columns else 0.0
            if dv > 0 and p["shares"] > 0:
                cash += p["shares"] * dv; p["divs"] += p["shares"] * dv
            c = p["call"]
            if c is not None and nxt is not None and s in data.div.columns:
                dv_next = data.div.at[nxt, s]
                S = closes.get(s, np.nan)
                if dv_next > 0 and S == S and S > c["K"]:
                    tv = bs_call(S, c["K"], max((c["exp"] - t).days, 0) / 365, r_t, c["iv"]) - (S - c["K"])
                    if tv < dv_next:
                        cash += c["n"] * 100 * c["K"]; p["shares"] -= c["n"] * 100
                        c.update(result="early", S_exp=S, t_end=t); calls_log.append(c); p["call"] = None
                        if p["shares"] <= 1e-9:
                            closed.append(dict(sym=s, **{k: v for k, v in p.items() if k != "call"}, exit_t=t,
                                               exit_value=c["n"] * 100 * c["K"], how="called_early"))
                            del pos[s]
        # expiry settlement
        for s, p in list(pos.items()):
            c = p["call"]
            if c is None or t < c["settle"]:
                continue
            S = closes.get(s, np.nan)
            if S != S:
                continue
            if S > c["K"]:
                cash += c["n"] * 100 * c["K"]; p["shares"] -= c["n"] * 100
                c.update(result="called", S_exp=S, t_end=t); calls_log.append(c); p["call"] = None
                if p["shares"] <= 1e-9:
                    closed.append(dict(sym=s, **{k: v for k, v in p.items() if k != "call"}, exit_t=t,
                                       exit_value=c["n"] * 100 * c["K"], how="called"))
                    del pos[s]
            else:
                c.update(result="expired", S_exp=S, t_end=t); calls_log.append(c); p["call"] = None; p["need_call"] = True
        # positions whose price data has ended (acquired/delisted): close at last price
        for s, p in list(pos.items()):
            if closes.get(s, np.nan) != closes.get(s, np.nan):
                last = data.close[s].loc[:t].dropna()
                if len(last) and last.index[-1] < t - pd.Timedelta(days=7):
                    val = p["shares"] * last.iloc[-1]
                    if p["call"] is not None:
                        val -= p["call"]["n"] * 100 * max(last.iloc[-1] - p["call"]["K"], 0)
                    cash += val
                    closed.append(dict(sym=s, **{k: v for k, v in p.items() if k != "call"}, exit_t=t, exit_value=val,
                                       how="data_ended"))
                    del pos[s]
        ch = data.chain(t)
        equity_prev = rows[-1][1] if rows else cfg.capital
        if ch is not None:
            members = data.members(t)
            band = (data.meter_band.get(t) if cfg.strike_mode == "meter" else
                    "Neutral" if cfg.strike_mode == "neutral" else
                    F3_BAND.get(int(data.meter_f3.get(t))) if cfg.strike_mode == "trend" and data.meter_f3.get(t) == data.meter_f3.get(t) else
                    author_band(t) if cfg.strike_mode == "author" else "Neutral")
            m = BAND_M.get(band, -0.005)
            cmap = {u: canon(str(u)) for u in ch.sym.unique()}
            csym = ch.sym.map(cmap)
            groups = {k: g_ for k, g_ in ch.groupby(csym.values, sort=False)}

            def adj_rows(s):
                g_ = groups.get(s)
                if g_ is None or s not in data.split.columns:
                    return None
                f_ = data.split.at[t, s]
                if f_ != f_:
                    return None
                return g_.assign(strike=g_.strike / f_, bid=g_.bid / f_, ask=g_.ask / f_)

            # re-sell calls on held positions whose call expired
            for s, p in list(pos.items()):
                if not p["need_call"]:
                    continue
                S = closes.get(s, np.nan)
                rows_s = adj_rows(s) if S == S else None
                pc = None
                sell_stock = rows_s is None or (s not in members)
                if not sell_stock:
                    pc = pick_call(rows_s, S, t, m, cfg)
                    if pc is None:
                        sell_stock = True
                    else:
                        E = data.earn.get(s)
                        if E is not None and np.any((E > np.datetime64(t)) & (E <= np.datetime64(pc["exp"]))):
                            sell_stock = True
                if sell_stock:
                    if S == S:
                        val = p["shares"] * S * (1 - cfg.stock_cost_bp / 1e4); cash += val
                        closed.append(dict(sym=s, **{k: v for k, v in p.items() if k != "call"}, exit_t=t, exit_value=val,
                                           how="sold"))
                        del pos[s]
                    continue
                n = int(np.floor(p["shares"] / 100 + 1e-9))
                if n < 1:
                    continue
                px_ = pc["bid"] + cfg.fill_f * (pc["ask"] - pc["bid"])
                credit = n * 100 * px_ - n * cfg.commission
                cash += credit; p["credits"] += credit
                p["call"] = dict(sym=s, t=t, K=pc["K"], exp=pc["exp"], n=n, px=px_, iv=pc["iv"], S0=S, band=band,
                                 settle=data.days[data.days.searchsorted(pc["exp"], side="right") - 1], kind="resell")
                p["need_call"] = False
            # new entries
            free = cfg.max_pos - len(pos)
            if cfg.spx_200_filter and not bool(data.spx_ok.get(t, True)):
                free = 0
            if free > 0:
                syms = [s for s in groups if s in members and s not in pos and s in data.close.columns]
                if syms:
                    S_now = closes.reindex(syms); S_prev = data.prev_close.loc[t].reindex(syms)
                    ok = S_now.notna() & S_prev.notna()
                    if not cfg.random_pick:
                        r14 = data.sig["rsi14"].loc[t].reindex(syms); r2 = data.sig["rsi2"].loc[t].reindex(syms)
                        if cfg.oversold == "rsi14_or_rsi2":
                            ok &= (r14 < 30) | (r2 < 30)
                        elif cfg.oversold == "rsi14":
                            ok &= r14 < 30
                        elif cfg.oversold == "sharp_drop":
                            r5 = data.sig["ret5"].loc[t].reindex(syms); lo = data.sig["low20"].loc[t].reindex(syms)
                            ok &= (r5 <= -0.05) & (S_prev <= lo * 1.02)
                    cands = list(ok[ok].index)
                    vix = float(data.vix.shift(1).get(t, np.nan)) / 100
                    # rank by at-the-money IV of the nearest 10-35 day expiry (or random)
                    pool = syms if cfg.iv_quantile_min is not None else cands
                    sub = ch[csym.isin(pool).values].copy()
                    if len(sub):
                        sub["csym"] = csym[csym.isin(pool)].values
                        sub["dte"] = (sub.expiration - t).dt.days
                        sub = sub[(sub.dte >= 10) & (sub.dte <= 35)]
                        if len(sub):
                            first = sub.groupby("csym").expiration.transform("min")
                            sub = sub[sub.expiration == first]
                            sub["dd"] = (sub.delta - 0.5).abs()
                            atm = sub.loc[sub.groupby("csym").dd.idxmin(), ["csym", "iv"]].set_index("csym").iv
                        else:
                            atm = pd.Series(dtype=float)
                    else:
                        atm = pd.Series(dtype=float)
                    if cfg.iv_quantile_min is not None and len(atm):
                        thr = atm.quantile(cfg.iv_quantile_min)
                        atm = atm[(atm >= thr) & atm.index.isin(cands)]
                    if cfg.random_pick:
                        order = list(atm.index); rng.shuffle(order)
                    else:
                        if cfg.iv_over_vix:
                            atm = atm[atm > vix]
                        order = list(atm.sort_values(ascending=False).index)
                    for s in order:
                        if free <= 0:
                            break
                        S = closes[s]
                        rows_s = adj_rows(s)
                        if rows_s is None:
                            continue
                        pc = pick_call(rows_s, S, t, m, cfg)
                        if pc is None:
                            continue
                        E = data.earn.get(s)
                        if E is None or np.any((E > np.datetime64(t)) & (E <= np.datetime64(pc["exp"]))):
                            continue           # unknown earnings calendar counts as failing the check
                        target = equity_prev / cfg.max_pos
                        n = int(np.floor(target / (100 * S)))
                        px_ = pc["bid"] + cfg.fill_f * (pc["ask"] - pc["bid"])
                        cost = n * 100 * S * (1 + cfg.stock_cost_bp / 1e4) - (n * 100 * px_ - n * cfg.commission)
                        while n >= 1 and cost > cash:
                            n -= 1
                            cost = n * 100 * S * (1 + cfg.stock_cost_bp / 1e4) - (n * 100 * px_ - n * cfg.commission)
                        if n < 1:
                            continue
                        cash -= cost
                        credit = n * 100 * px_ - n * cfg.commission
                        pos[s] = dict(shares=n * 100, need_call=False, entry_t=t, entry_S=S,
                                      entry_cost=n * 100 * S * (1 + cfg.stock_cost_bp / 1e4), credits=credit, divs=0.0,
                                      call=dict(sym=s, t=t, K=pc["K"], exp=pc["exp"], n=n, px=px_, iv=pc["iv"], S0=S,
                                                band=band, atm_iv=pc["atm_iv"],
                                                settle=data.days[data.days.searchsorted(pc["exp"], side="right") - 1],
                                                kind="entry"))
                        free -= 1
        # mark to market
        eq = cash
        for s, p in pos.items():
            S = closes.get(s, np.nan)
            if S != S:
                S = data.close[s].loc[:t].dropna().iloc[-1]
            eq += p["shares"] * S
            c = p["call"]
            if c is not None:
                eq -= c["n"] * 100 * bs_call(S, c["K"], max((c["exp"] - t).days, 0) / 365, r_t, c["iv"])
        rows.append((t, eq, cash, len(pos)))
        prev_t = t
        if log_every and i % log_every == 0:
            print(t.date(), round(eq), len(pos), flush=True)
    eqdf = pd.DataFrame(rows, columns=["date", "equity", "cash", "n_pos"]).set_index("date")
    return eqdf, pd.DataFrame(calls_log), pd.DataFrame(closed)
