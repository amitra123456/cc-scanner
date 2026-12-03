"""Check the modelled 1-week put prices against real Alpaca option trades (Alpaca option bars start Feb 2024).
For each 1-week put the headline run sold since 2024-02, fetch 1-minute bars for that exact contract on the trade
date and compare the volume-weighted price of the last 30 minutes (15:30-16:00 ET) with the modelled mid and fill.
Keys are read from the user's existing .env (with their permission); they are never printed."""
import os, pickle, time
from pathlib import Path
import pandas as pd, requests
from dotenv import load_dotenv

P = Path(__file__).resolve().parent.parent
load_dotenv(r"C:\Users\amitr\OneDrive\Documents\ANT_SOX\.env")
H = {"APCA-API-KEY-ID": os.getenv("APCA_API_KEY_ID", ""), "APCA-API-SECRET-KEY": os.getenv("APCA_API_SECRET_KEY", "")}
URL = "https://data.alpaca.markets/v1beta1/options/bars"
eq, tr = pickle.load(open(P / "results" / "headline_10y.pkl", "rb"))
pu = tr[(tr.cp == "P") & (pd.to_datetime(tr.t) >= "2024-02-01")].copy()
mk = pd.read_csv(P / "data" / "AMZN.csv", parse_dates=["date"]).set_index("date")

rows = []
for _, r in pu.iterrows():
    t = pd.Timestamp(r.t); e = pd.Timestamp(r.exp)
    occ = f"AMZN{e:%y%m%d}P{int(round(r.K * 1000)):08d}"
    a = pd.Timestamp(f"{t.date()} 15:30", tz="America/New_York").tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    b = pd.Timestamp(f"{t.date()} 16:00", tz="America/New_York").tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    resp = requests.get(URL, headers=H, params={"symbols": occ, "timeframe": "1Min", "start": a, "end": b,
                                                "limit": 1000}, timeout=40)
    if resp.status_code != 200:
        print("HTTP", resp.status_code, resp.text[:150]); break
    bars = (resp.json().get("bars") or {}).get(occ, [])
    v = sum(x["v"] for x in bars)
    vw = sum(x["vw"] * x["v"] for x in bars) / v if v else float("nan")
    last = bars[-1]["c"] if bars else float("nan")
    mid_model = r.px + (0.5 - 0.25) * r.spread   # undo the fill haircut to get the modelled mid
    rows.append(dict(t=t.date(), exp=e.date(), occ=occ, S_close=round(r.S0, 2), K=r.K,
                     intrinsic=round(max(r.K - r.S0, 0), 2), model_mid=round(mid_model, 2),
                     model_fill=round(r.px, 2), real_vwap_last30=round(vw, 2), real_last=last, volume=v, trades=len(bars)))
    time.sleep(0.35)
d = pd.DataFrame(rows)
if len(d):
    d["fill_minus_real"] = (d.model_fill - d.real_vwap_last30).round(2)
    d["extr_model"] = (d.model_fill - d.intrinsic).round(2)
    d["extr_real"] = (d.real_vwap_last30 - d.intrinsic).round(2)
    d.to_csv(P / "results" / "weekly_put_check.csv", index=False)
    print(d.to_string(index=False))
    ok = d.dropna(subset=["real_vwap_last30"])
    print(f"\n{len(ok)} of {len(d)} puts traded in the last 30 min.")
    if len(ok):
        print(f"model fill - real VWAP: median {ok.fill_minus_real.median():.3f}, mean {ok.fill_minus_real.mean():.3f} $/sh;"
              f" median as % of spot {(ok.fill_minus_real / ok.S_close).median()*100:.3f}%")
        print(f"extrinsic value (price above intrinsic): model fill median {ok.extr_model.median():.2f}, "
              f"real VWAP median {ok.extr_real.median():.2f} $/sh; ratio of sums "
              f"{ok.extr_model.sum() / ok.extr_real.sum():.2f}")
