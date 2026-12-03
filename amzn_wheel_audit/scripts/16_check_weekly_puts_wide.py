"""Wider check of modelled 1-week AMZN puts against real Alpaca trades (Feb 2024+), independent of any strategy path.
Every Friday with a DoltHub chain: take the 1-week put the engine would sell at delta -0.50 (ATM) and -0.70, priced the
engine's way (that strike's real IV from the nearest listed expiry, Black-Scholes at 7 days, mid). Fetch that exact
contract's 1-minute trades 15:30-16:00 ET and compare the volume-weighted price. Time value = price - intrinsic.
Keys come from the user's existing .env (approved for this check); never printed."""
import os, time
from pathlib import Path
import numpy as np, pandas as pd, requests
from dotenv import load_dotenv
from engine import load_market, load_chains, load_earnings, bs, bs_delta, nearest_friday

P = Path(__file__).resolve().parent.parent
load_dotenv(r"C:\Users\amitr\OneDrive\Documents\ANT_SOX\.env")
H = {"APCA-API-KEY-ID": os.getenv("APCA_API_KEY_ID", ""), "APCA-API-SECRET-KEY": os.getenv("APCA_API_SECRET_KEY", "")}
URL = "https://data.alpaca.markets/v1beta1/options/bars"
mk = load_market(); CH = load_chains(); E = np.array(load_earnings(), dtype="datetime64[ns]")
rows = []
days = [d for d in sorted(CH) if d >= pd.Timestamp("2024-02-02") and d.weekday() == 4]
for d in days:
    S = mk.S[d]; r = mk.irx[d]; g = CH[d]; p = g[g.cp == "P"]
    q = p[p.expiration == p.expiration.min()].copy()
    exp_ = nearest_friday(d, 7); T = (exp_ - d).days / 365
    q["d7"] = [bs_delta(S, k, T, r, v, "P") for k, v in zip(q.strike, q.iv)]
    spans = bool(np.any((E > np.datetime64(d)) & (E <= np.datetime64(exp_))))
    for tgt in (-0.50, -0.70):
        row = q.loc[(q.d7 - tgt).abs().idxmin()]
        K = float(row.strike); mid = bs(S, K, T, r, float(row.iv), "P")
        occ = f"AMZN{exp_:%y%m%d}P{int(round(K * 1000)):08d}"
        a = pd.Timestamp(f"{d.date()} 15:30", tz="America/New_York").tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
        b = pd.Timestamp(f"{d.date()} 16:00", tz="America/New_York").tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
        resp = requests.get(URL, headers=H, params={"symbols": occ, "timeframe": "1Min", "start": a, "end": b,
                                                    "limit": 1000}, timeout=40)
        if resp.status_code != 200:
            print("HTTP", resp.status_code, resp.text[:120]); time.sleep(2); continue
        bars = (resp.json().get("bars") or {}).get(occ, [])
        v = sum(x["v"] for x in bars)
        vw = sum(x["vw"] * x["v"] for x in bars) / v if v else np.nan
        intr = max(K - S, 0.0)
        rows.append(dict(date=d.date(), target=tgt, K=K, S=round(S, 2), spans_earnings=spans, model_mid=mid,
                         real_vwap=vw, volume=v, model_tv=mid - intr, real_tv=vw - intr))
        time.sleep(0.32)
x = pd.DataFrame(rows); x.to_csv(P / "results" / "weekly_put_check_wide.csv", index=False)
ok = x.dropna(subset=["real_vwap"])
ok = ok[ok.volume >= 5]
print(f"{len(x)} contracts checked, {len(ok)} with >=5 contracts traded in the last 30 minutes")
for (tgt, sp), g in ok.groupby(["target", "spans_earnings"]):
    print(f"delta {tgt:+.2f} spans earnings={sp!s:5s} n={len(g):3d}  real/model time value: ratio of sums "
          f"{g.real_tv.sum()/g.model_tv.sum():.3f}, median ratio {(g.real_tv/g.model_tv).median():.3f}; "
          f"median (real - model) price {(g.real_vwap-g.model_mid).median():+.3f} $/sh")
for tgt, g in ok.groupby("target"):
    print(f"delta {tgt:+.2f} all n={len(g)}: ratio of sums {g.real_tv.sum()/g.model_tv.sum():.3f}; "
          f"share of weeks earnings-spanning {g.spans_earnings.mean():.2f}")
