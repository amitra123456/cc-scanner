"""Backtest engine for the AMZN regime-adaptive wheel (AMZN-WHEEL-CLEAN-BASE-V1), written from the spec text and
flowchart only (the author's ablation_amzn_10y_alpha_upgrades.py was not available).

Units: split-adjusted shares and prices throughout (as in the spec: 1,000 shares @ $37.02 on 2016-12-02).
One "contract" = 100 split-adjusted shares, as the spec does. Before the 2022-06-06 20:1 split a real contract covered
100 as-traded shares = 2,000 adjusted shares; option quotes from before the split are divided by 20.

Pricing modes
  bs   : the spec's model. IV = max(20%, 21-day realised vol x 1.10), r = 4%, fill = 98% of Black-Scholes value
         (their "2% bid-ask haircut"). Strike solved exactly for the target delta.
  real : end-of-day DoltHub quotes. Calls: listed contract nearest the target delta in the expiry closest to 14 DTE.
         Fill = bid + f x (ask - bid). 1-week puts are not in the data (nearest expiry is 10-18 DTE), so by default the
         7-DTE put is priced from the real implied vol of the same strike in the nearest expiry, with that quote's
         real dollar spread ("hybrid"). Option put_tenor='chain' sells the real nearest-expiry put instead.
         Trades can only happen on days with a chain (weekly in 2019, Mon/Wed/Fri 2020-24, near-daily 2025+).

Timing: lag=1 decides from the previous close and trades at today's close (implementable); lag=0 decides and trades
on the same close (what a close-only backtest usually does). Settlement always uses the expiry-day close.
"""
import json
from dataclasses import dataclass, field
from math import erf, exp, log, sqrt
from pathlib import Path

import numpy as np
import pandas as pd

P = Path(__file__).resolve().parent.parent
D = P / "data"
SPLIT_DATE = pd.Timestamp("2022-06-06")


_VXTAB = {}


def _vx_tab():
    if "t" not in _VXTAB:
        _VXTAB["t"] = pd.read_csv(P / "results" / "vx_tenor_table.csv")
    return _VXTAB["t"]


def ncdf(x):
    return 0.5 * (1.0 + erf(x / sqrt(2.0)))


def bs(S, K, T, r, v, cp):
    if T <= 0 or v <= 0:
        return max(S - K, 0.0) if cp == "C" else max(K - S, 0.0)
    d1 = (log(S / K) + (r + 0.5 * v * v) * T) / (v * sqrt(T)); d2 = d1 - v * sqrt(T)
    if cp == "C":
        return S * ncdf(d1) - K * exp(-r * T) * ncdf(d2)
    return K * exp(-r * T) * ncdf(-d2) - S * ncdf(-d1)


def bs_delta(S, K, T, r, v, cp):
    d1 = (log(S / K) + (r + 0.5 * v * v) * T) / (v * sqrt(T))
    return ncdf(d1) if cp == "C" else ncdf(d1) - 1.0


def strike_for_delta(S, T, r, v, target, cp):
    """Strike whose BS delta equals target (calls: target in (0,1); puts: target in (-1,0))."""
    from statistics import NormalDist
    nd = NormalDist()
    if cp == "C":
        d1 = nd.inv_cdf(target)
    else:
        d1 = nd.inv_cdf(target + 1.0)
    return S * exp(-(d1 * v * sqrt(T)) + (r + 0.5 * v * v) * T)


# ---------------------------------------------------------------- data
def load_market(sym="AMZN", long=False):
    """long=True: AMZN/VIX/T-bill history from 2010 (files *_long.csv) for the untouched 2011-16 test."""
    sfx = "_long" if long else ""
    px = pd.read_csv(D / f"{sym}{sfx}.csv", parse_dates=["date"]).set_index("date")
    vix = pd.read_csv(D / f"_VIX{sfx}.csv", parse_dates=["date"]).set_index("date")["close"]
    irx = pd.read_csv(D / f"_IRX{sfx}.csv", parse_dates=["date"]).set_index("date")["close"]
    df = pd.DataFrame({"S": px["close"], "split_mult": px["split_factor_after"]})
    df["vix"] = vix.reindex(df.index).ffill()
    df["irx"] = irx.reindex(df.index).ffill() / 100.0
    vxf = D / "cboe_VXAZN.csv"
    if sym == "AMZN" and vxf.exists():
        vx = pd.read_csv(vxf); vx.index = pd.to_datetime(vx["DATE"])
        df["vx"] = (vx["CLOSE"] / 100.0).reindex(df.index).ffill()
    c = df["S"]
    for n in (10, 50, 150):
        df[f"ema{n}"] = c.ewm(span=n, adjust=False).mean()
    for n in (180, 200):
        df[f"sma{n}"] = c.rolling(n).mean()
    lr = np.log(c).diff()
    df["rv21"] = lr.rolling(21).std() * sqrt(252)
    return df


def regime_table(df, gap_delta=0.30):
    """Regime label and target call delta from each day's own close (no lag applied here)."""
    S = df.S; e10, e50, e150 = df.ema10, df.ema50, df.ema150; s180, s200 = df.sma180, df.sma200
    lab = pd.Series("GAP", index=df.index, dtype=object)
    dl = pd.Series(gap_delta, index=df.index, dtype=float)
    conds = [
        ("R1", (S > e10) & (e10 > e50), 0.0),
        ("R2", (S > e50) & (S <= e10), 0.30),
        ("R3", (S > e150) & (S <= e50), 0.25),
        ("R4A", (S >= np.minimum(s180, s200) * 0.99) & (S <= e150), None),
        ("R4B_deep", S <= s200 * 0.90, 0.20),
        ("R4B_bear", S <= s200, 0.50),
    ]
    done = pd.Series(False, index=df.index)
    for name, cond, d in conds:
        m = cond.fillna(False) & ~done
        lab[m] = name
        if d is None:
            dl[m] = np.where(df.vix[m] >= 22, 0.15, 0.18)
        else:
            dl[m] = d
        done |= m
    dl[df.sma200.isna()] = np.nan
    return lab, dl


def load_earnings():
    e = json.load(open(D / "earnings.json"))
    return sorted(pd.Timestamp(d) for d in set(e["yahoo"]) | set(e["edgar_8k_202"]))


def load_chains(sym="AMZN"):
    """dict date -> DataFrame(cp, expiration, strike, bid, ask, iv, delta), prices in split-adjusted units.
    Chain dates that fall on weekends/holidays are moved to the prior trading day (they are that day's close)."""
    ch = pd.read_parquet(D / "options" / f"{sym}.parquet")
    px = pd.read_csv(D / f"{sym}.csv", parse_dates=["date"]).set_index("date")
    tdays = px.index
    pos = tdays.searchsorted(ch["date"], side="right") - 1
    ch["tdate"] = tdays[pos]
    mult = px["split_factor_after"].reindex(ch["tdate"]).values
    for c in ("strike", "bid", "ask"):
        ch[c] = ch[c] / mult
    ch = ch[(ch.bid > 0) & (ch.ask >= ch.bid) & ch.delta.notna() & ch.iv.notna() & (ch.iv > 0)]
    # drop broken snapshot quotes (seen from 2026-02: e.g. bid 0.01 / ask 3.25 on a $2.60 option)
    mid = 0.5 * (ch.bid + ch.ask)
    ch = ch[((ch.ask - ch.bid) <= 0.5 * mid) | ((ch.ask - ch.bid) <= 0.10)]
    ch = ch.drop_duplicates(["tdate", "cp", "expiration", "strike"], keep="last")
    return {d: g.reset_index(drop=True) for d, g in ch.groupby("tdate")}


# ---------------------------------------------------------------- engine
@dataclass
class Cfg:
    mode: str = "bs"            # bs | real
    lag: int = 1                # 0 = same-close decisions, 1 = previous close
    start: str = "2016-12-02"
    end: str = "2026-12-01"
    shares0: float = 1000.0     # split-adjusted shares at start (all capital in stock, as in the spec)
    fill_f: float = 0.25        # real mode: fill = bid + f*(ask-bid)
    bs_haircut: float = 0.02    # bs mode fill = (1-h) * BS
    bs_r: float = 0.04
    bs_iv_floor: float = 0.20
    bs_iv_mult: float = 1.10
    bs_chain_days_only: bool = False   # restrict bs-mode trades to days with a real chain (isolates pricing)
    put_tenor: str = "hybrid"   # real mode: hybrid (7-DTE priced from real IV) | chain (real nearest-expiry put)
    put_delta: float = -0.70
    call_dte: int = 14
    put_dte: int = 7
    blackout_days: int = 14
    blackout_wait: int = 5
    use_blackout: bool = True
    use_r1_pause: bool = True
    fixed_delta: float = None   # if set, ignore regimes (except R1 pause if use_r1_pause) and sell this delta
    gap_delta: float = 0.30
    cash_yield: bool = True     # idle cash earns the 13-week T-bill rate
    rocket_guard: bool = True   # if False, keep selling puts until assigned
    commission: float = 0.65    # $ per real contract
    sym: str = "AMZN"
    invest_leftover: bool = False
    all_in: bool = False            # every dollar not needed as put collateral is in shares (premiums, excess, leftover)
    call_dte_tol: int = None        # if set: use a real expiry only within this many days of call_dte, else
                                    # price a synthetic call at the target Friday from the bracketing real expiries
    put_extr_mult: float = 1.0      # flat scale on modelled put time value (superseded; kept for old runs)
    put_calib: bool = False         # earnings-aware put time-value correction from 248 real Alpaca trades (scripts/16)
    call_allow: object = None       # optional bool Series by date (caller applies the lag): sell calls only when True
    earnings_only: bool = False     # sell a call only if an earnings date falls before its expiry
    phase2: str = "put"             # put (spec) | rebuy (ablation)
    signal_override: object = None  # optional DataFrame(lab, delta) replacing the regime table (placebo tests)
    # 'vx' pricing: Black-Scholes with Cboe VXAZN (AMZN 30-day implied vol) x a ratio calibrated on 2019-2026 real
    # chains (scripts/04 notes), and the 2019-2021 median real spread. Used before vx_until (pre-chain years).
    vx_until: str = None
    vx_call_ratio: float = 0.872
    vx_atm_ratio: float = 0.90
    vx_put_ratio: float = 0.867
    vx_call_relspread: tuple = ((0.15, 0.099), (0.18, 0.089), (0.20, 0.085), (0.25, 0.084), (0.30, 0.073), (0.50, 0.047))
    vx_put_spread_frac_S: float = 0.0018
    vx_spread_mult: float = 1.0     # stress: scale the assumed spreads on VXAZN-priced days
    vx_tenor_table: bool = False    # calls on VXAZN days: ratio and spread by tenor/delta/earnings (scripts/11)   # put leftover cash (less than one contract) into shares after a put settles


def put_tv_mult(cfg, t, exp_, target):
    """Scale for the modelled time value of a 1-week put (mid). With put_calib: from 248 real Alpaca trades 2024-26
    (scripts/16): weeks without earnings real/model 0.935 at-the-money, 0.915 at 70 delta; weeks spanning earnings
    1.29 at-the-money, 1.57 at 70 delta (11 and 8 trades). Otherwise the flat put_extr_mult."""
    if not cfg.put_calib:
        return cfg.put_extr_mult
    earn = getattr(cfg, "_earn", None)
    sp = earn is not None and bool(np.any((earn > np.datetime64(t)) & (earn <= np.datetime64(exp_))))
    w = min(max((abs(target) - 0.50) / 0.20, 0.0), 1.0)    # 0 at 50 delta, 1 at 70 delta
    return (1.29 + w * (1.57 - 1.29)) if sp else (0.935 + w * (0.915 - 0.935))


def nearest_friday(t, dte):
    target = t + pd.Timedelta(days=dte)
    fr = [target + pd.Timedelta(days=k) for k in range(-3, 4)]
    fr = [d for d in fr if d.weekday() == 4 and d > t]
    return min(fr, key=lambda d: (abs((d - target).days), d))


def run(cfg: Cfg, mk=None, chains=None, earnings=None):
    mk = load_market(cfg.sym) if mk is None else mk
    if cfg.mode == "real" or cfg.bs_chain_days_only:
        chains = load_chains(cfg.sym) if chains is None else chains
    earnings = load_earnings() if earnings is None else earnings
    cfg._earn = np.array(earnings, dtype="datetime64[ns]")
    lab, dl = regime_table(mk, cfg.gap_delta)
    sig = pd.DataFrame({"lab": lab, "delta": dl, "vix": mk.vix})
    if cfg.signal_override is not None:
        sig["lab"] = cfg.signal_override["lab"].reindex(sig.index)
        sig["delta"] = cfg.signal_override["delta"].reindex(sig.index)
    if cfg.lag:
        sig = sig.shift(cfg.lag)
    days = mk.loc[cfg.start:cfg.end].index
    tdays = mk.index
    S = mk.S; mult = mk.split_mult
    earn = np.array(earnings, dtype="datetime64[ns]")

    def settle_day(exp_):
        i = tdays.searchsorted(exp_, side="right") - 1
        return tdays[i] if i < len(tdays) and tdays[i] <= exp_ else exp_

    def model_iv(t):
        return max(cfg.bs_iv_floor, mk.rv21.at[t] * cfg.bs_iv_mult)

    shares = cfg.shares0; cash = 0.0
    call = None; put = None
    phase = "shares"   # spec: a call-away always moves to Phase 2 (cash/puts); a settled put returns to Phase 1
    wait_until = -1
    rows = []; trades = []
    last_iv = {}
    for i, t in enumerate(days):
        ti = tdays.get_loc(t)
        St = S.iat[ti]
        r_t = mk.irx.iat[ti] if not np.isnan(mk.irx.iat[ti]) else 0.0
        if i > 0 and cfg.cash_yield:
            dt = (t - days[i - 1]).days
            cash *= 1.0 + mk.irx.iat[ti - 1] * dt / 365.0
        vx_day = cfg.vx_until is not None and t < pd.Timestamp(cfg.vx_until)
        has_chain = chains is not None and t in chains and not vx_day
        chain = chains.get(t) if (chains is not None and not vx_day) else None

        # ---- settlements at today's close
        if call is not None and t >= call["settle"]:
            itm = St > call["K"]
            if itm:
                shares -= call["n"] * 100; cash += call["n"] * 100 * call["K"]
                phase = "cash"
                if cfg.phase2 == "rebuy":       # ablation: skip the put, buy the shares back at this close
                    shares += cash / St; cash = 0.0; phase = "shares"
            call["result"] = "called" if itm else "expired"; call["S_exp"] = St
            trades.append(call); call = None
        if put is not None and t >= put["settle"]:
            itm = St < put["K"]
            if itm:
                shares += put["n"] * 100; cash -= put["n"] * 100 * put["K"]; put["result"] = "assigned"
            else:
                put["result"] = "expired"
                if cfg.rocket_guard:
                    nb = np.floor(cash / (St * 100)) * 100
                    shares += nb; cash -= nb * St; put["rocket_shares"] = nb
            put["S_exp"] = St
            trades.append(put); put = None
            if itm or cfg.rocket_guard:
                phase = "shares"
            # else: put expired and no Rocket Guard -> stay in the cash phase and sell another put
            # (fix 2026-12-03: before this, the engine went back to calls whenever DRIP shares reached 100)
            if (cfg.invest_leftover or cfg.all_in) and cash > 0 and phase == "shares":
                shares += cash / St; cash = 0.0

        # ---- decisions
        can_trade = (cfg.mode == "bs" and not cfg.bs_chain_days_only) or has_chain or vx_day
        s_lab, s_delta, s_vix = sig.lab.iat[sig.index.get_loc(t)], sig.delta.iat[sig.index.get_loc(t)], sig.vix.at[t]
        if call is None and put is None and isinstance(s_lab, str):
            if phase == "shares" and shares < 100:
                phase = "cash"
            if phase == "shares":
                blocked = False
                if cfg.use_blackout and i >= wait_until:
                    # decision uses today's date (calendar is public); signal data uses lag
                    dd = (earn - np.datetime64(t)) / np.timedelta64(1, "D")
                    if np.any((dd >= 0) & (dd <= cfg.blackout_days)):
                        wait_until = i + cfg.blackout_wait
                        blocked = True
                elif cfg.use_blackout and i < wait_until:
                    blocked = True
                target = s_delta
                if cfg.fixed_delta is not None:
                    target = 0.0 if (cfg.use_r1_pause and s_lab == "R1") else cfg.fixed_delta
                elif not cfg.use_r1_pause and s_lab == "R1":
                    target = 0.30
                if cfg.call_allow is not None and not bool(cfg.call_allow.get(t, False)):
                    target = 0.0
                if cfg.earnings_only:
                    dd2 = (earn - np.datetime64(t)) / np.timedelta64(1, "D")
                    if not np.any((dd2 > 0) & (dd2 <= cfg.call_dte + 4)):
                        target = 0.0
                if not blocked and target > 0 and can_trade:
                    n = int(np.floor(shares / 100 + 1e-9))
                    c = sell_option(cfg, mk, t, ti, St, "C", target, cfg.call_dte, chain, model_iv, r_t, n, settle_day,
                                    vx_day=vx_day)
                    if c is not None:
                        c.update(regime=s_lab, target=target, vix=s_vix)
                        cash += c["credit"] - c["comm"]
                        buy = c["credit"] - c["comm"]
                        shares += buy / St; cash -= buy          # 100% premium DRIP at today's close
                        call = c
            elif can_trade:
                p = sell_option(cfg, mk, t, ti, St, "P", cfg.put_delta, cfg.put_dte, chain, model_iv, r_t, None,
                                settle_day, cash=cash, vx_day=vx_day)
                if p is not None and p["n"] >= 1:
                    cash += p["credit"] - p["comm"]
                    buy = p["credit"] - p["comm"]
                    shares += buy / St; cash -= buy
                    put = p
                    if cfg.all_in:          # cash not needed as put collateral goes into shares now
                        excess = cash - p["n"] * 100 * p["K"]
                        if excess > 0:
                            shares += excess / St; cash -= excess
                elif p is not None and p["n"] == 0:
                    shares += cash / St; cash = 0.0   # too little cash for one put: just buy shares
                    phase = "shares"

        # ---- mark to market
        liab = 0.0
        for o in (call, put):
            if o is None:
                continue
            T = max((o["exp"] - t).days, 0) / 365.0
            v = None
            if chain is not None and o.get("real"):
                q = chain[(chain.cp == o["cp"]) & (chain.expiration == o["exp_listed"]) &
                          (np.isclose(chain.strike, o["K"], atol=1e-6))]
                if len(q):
                    v = 0.5 * (q.bid.iat[0] + q.ask.iat[0])
                    o["iv_mtm"] = q.iv.iat[0]
            if v is None:
                if o.get("vx"):
                    iv = mk.vx.iat[ti] * (o["iv"] / o["vx0"]); rr = r_t
                elif cfg.mode == "real":
                    iv = o["iv_mtm"]; rr = r_t
                else:
                    iv = model_iv(t); rr = cfg.bs_r
                v = bs(St, o["K"], T, rr, iv, o["cp"])
            liab += v * o["n"] * 100
        eq = shares * St + cash - liab
        rows.append((t, eq, shares, cash, liab, St, s_lab if isinstance(s_lab, str) else "",
                     1 if call is not None else 0, 1 if put is not None else 0))
    eqdf = pd.DataFrame(rows, columns=["date", "equity", "shares", "cash", "liab", "S", "regime", "call_open",
                                       "put_open"]).set_index("date")
    tr = pd.DataFrame(trades + [o for o in (call, put) if o is not None])
    return eqdf, tr


def sell_option(cfg, mk, t, ti, St, cp, target, dte, chain, model_iv, r_t, n, settle_day, cash=None, vx_day=False):
    """Returns dict for a sold option, or None if no quote. Credit is total $ for n contracts."""
    mult = mk.split_mult.iat[ti]
    comm_per_adj_contract = cfg.commission / mult   # one adj contract = 1/mult real contracts
    if vx_day:
        exp_ = nearest_friday(t, dte)
        T = (exp_ - t).days / 365.0
        vx0 = mk.vx.iat[ti]
        if cp == "C" and cfg.vx_tenor_table:
            tab = _vx_tab()
            earn = getattr(cfg, "_earn", None)
            sp = earn is not None and bool(np.any((earn > np.datetime64(t)) & (earn <= np.datetime64(exp_))))
            tg = min(tab.tgt.unique(), key=lambda x: abs(x - target))
            q = tab[(tab.spans == sp) & (tab.tgt == tg)].sort_values("bucket")
            dd = (exp_ - t).days
            v = vx0 * float(np.interp(dd, q.bucket, q.ratio))
            rs_tab = float(np.interp(dd, q.bucket, q.relspr_2019_21))
        elif cp == "C":
            v = vx0 * (cfg.vx_atm_ratio if target >= 0.45 else cfg.vx_call_ratio)
        else:
            v = vx0 * cfg.vx_put_ratio
        K = strike_for_delta(St, T, r_t, v, target, cp)
        mid = bs(St, K, T, r_t, v, cp)
        if cp == "P":
            intr0 = max(K - St, 0.0)
            mid = intr0 + (mid - intr0) * put_tv_mult(cfg, t, exp_, target)
        if cp == "C":
            rs = rs_tab if cfg.vx_tenor_table else min(cfg.vx_call_relspread, key=lambda a: abs(a[0] - target))[1]
            spread = rs * mid * cfg.vx_spread_mult
        else:
            spread = cfg.vx_put_spread_frac_S * St * cfg.vx_spread_mult
        px = max(mid - (0.5 - cfg.fill_f) * spread, 0.0)
        if n is None:
            n = int(np.floor(cash / (K * 100)))
        return dict(cp=cp, t=t, K=K, exp=exp_, settle=settle_day(exp_), n=n, px=px, credit=px * n * 100,
                    comm=comm_per_adj_contract * n, iv=v, iv_mtm=v, vx0=vx0, vx=True, S0=St, real=False)
    if cfg.mode == "bs":
        exp_ = nearest_friday(t, dte)
        T = (exp_ - t).days / 365.0
        v = model_iv(t)
        K = strike_for_delta(St, T, cfg.bs_r, v, target, cp)
        px = bs(St, K, T, cfg.bs_r, v, cp) * (1 - cfg.bs_haircut)
        if n is None:
            n = int(np.floor(cash / (K * 100)))
        return dict(cp=cp, t=t, K=K, exp=exp_, settle=settle_day(exp_), n=n, px=px, credit=px * n * 100,
                    comm=comm_per_adj_contract * n, iv=v, iv_mtm=v, S0=St, real=False)
    # ---- real chain
    if chain is None:
        return None
    sub = chain[chain.cp == cp]
    if sub.empty:
        return None
    exps = sorted(sub.expiration.unique())
    if cp == "C" and cfg.call_dte_tol is not None:
        e = min(exps, key=lambda x: (abs((x - t).days - dte), x))
        if abs((e - t).days - dte) > cfg.call_dte_tol:
            return synthetic_call(cfg, t, St, sub, exps, dte, target, r_t, n, settle_day, comm_per_adj_contract)
    if cp == "C" or cfg.put_tenor == "chain":
        e = min(exps, key=lambda x: (abs((x - t).days - dte), x))
        q = sub[sub.expiration == e]
        j = (q.delta - target).abs().idxmin()
        row = q.loc[j]
        K = float(row.strike); bid, ask = float(row.bid), float(row.ask)
        px = bid + cfg.fill_f * (ask - bid)
        T = (e - t).days / 365.0
        if n is None:
            n = int(np.floor(cash / (K * 100)))
        return dict(cp=cp, t=t, K=K, exp=e, exp_listed=e, settle=settle_day(e), n=n, px=px, credit=px * n * 100,
                    comm=comm_per_adj_contract * n, iv=float(row.iv), iv_mtm=float(row.iv), delta=float(row.delta),
                    bid=bid, ask=ask, S0=St, real=True)
    # hybrid 1-week put: real IV and dollar spread of the same strike in the nearest expiry, BS at 7 DTE
    e0 = min(exps)
    q = sub[sub.expiration == e0].copy()
    exp_ = nearest_friday(t, dte)
    T = (exp_ - t).days / 365.0
    q["d7"] = [bs_delta(St, k, T, r_t, v, "P") for k, v in zip(q.strike, q.iv)]
    j = (q.d7 - target).abs().idxmin()
    row = q.loc[j]
    K = float(row.strike)
    mid = bs(St, K, T, r_t, float(row.iv), "P")
    spread = float(row.ask - row.bid)
    intr = max(K - St, 0.0)
    mid = intr + (mid - intr) * put_tv_mult(cfg, t, exp_, target)
    px = max(mid - (0.5 - cfg.fill_f) * spread, intr * 0.999)
    if n is None:
        n = int(np.floor(cash / (K * 100)))
    return dict(cp=cp, t=t, K=K, exp=exp_, exp_listed=None, settle=settle_day(exp_), n=n, px=px,
                credit=px * n * 100, comm=comm_per_adj_contract * n, iv=float(row.iv), iv_mtm=float(row.iv),
                delta=float(row.d7), S0=St, real=False, spread=spread)


def synthetic_call(cfg, t, St, sub, exps, dte, target, r_t, n, settle_day, comm):
    """Call at the Friday nearest t+dte, priced from the real chain: implied total variance interpolated linearly in
    time between the bracketing listed expiries at each strike (flat vol beyond the last listed expiry), real
    relative spreads interpolated the same way. Strike = listed strike of the farther expiry nearest the target delta."""
    exp_ = nearest_friday(t, dte)
    T = (exp_ - t).days / 365.0
    lo = [e for e in exps if e <= exp_]; hi = [e for e in exps if e > exp_]
    e1 = lo[-1] if lo else None; e2 = hi[0] if hi else None
    def curve(e):
        q = sub[sub.expiration == e].sort_values("strike")
        return q.strike.values, q.iv.values, ((q.ask - q.bid) / (0.5 * (q.ask + q.bid))).values, (e - t).days / 365.0
    base = e2 if e2 is not None else e1
    Ks, _, _, _ = curve(base)
    earn = getattr(cfg, "_earn", None)
    spans = lambda e: earn is not None and bool(np.any((earn > np.datetime64(t)) & (earn <= np.datetime64(e))))
    if e1 is not None and e2 is not None:
        k1, v1, s1, T1 = curve(e1); k2, v2, s2, T2 = curve(e2)
        sp1, sp2, sp_ = spans(e1), spans(e2), spans(exp_)
        def w(K):
            w1 = np.interp(K, k1, v1) ** 2 * T1; w2 = np.interp(K, k2, v2) ** 2 * T2
            if sp1 == sp2:      # same earnings exposure: linear in time
                return w1 + (w2 - w1) * (T - T1) / (T2 - T1)
            # e1 has no earnings, e2 does: split e2's variance into diffuse (rate from e1) + an earnings jump
            jump = max(w2 - w1 / T1 * T2, 0.0)
            return w1 / T1 * T + (jump if sp_ else 0.0)
        ivK = np.sqrt(np.maximum([w(K) for K in Ks], 1e-8) / T)
        a = (T - T1) / (T2 - T1)
        spK = np.array([(1 - a) * np.interp(K, k1, s1) + a * np.interp(K, k2, s2) for K in Ks])
    else:
        kb, vb, sb, _ = curve(base)
        ivK = np.interp(Ks, kb, vb); spK = np.interp(Ks, kb, sb)
    dl = np.array([bs_delta(St, K, T, r_t, v, "C") for K, v in zip(Ks, ivK)])
    j = int(np.argmin(np.abs(dl - target)))
    K = float(Ks[j]); iv = float(ivK[j])
    mid = bs(St, K, T, r_t, iv, "C")
    px = max(mid - (0.5 - cfg.fill_f) * spK[j] * mid, 0.0)
    return dict(cp="C", t=t, K=K, exp=exp_, exp_listed=None, settle=settle_day(exp_), n=n, px=px, credit=px * n * 100,
                comm=comm * n, iv=iv, iv_mtm=iv, delta=float(dl[j]), S0=St, real=False, synthetic=True)
