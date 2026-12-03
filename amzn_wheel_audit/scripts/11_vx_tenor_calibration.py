"""Calibrate call implied vol / VXAZN and real relative spreads by days-to-expiry bucket, delta and whether the option
spans an earnings date (2019-02..2026-12 real chains). Lets the pre-2019 VXAZN-priced period test longer tenors.
Writes results/vx_tenor_table.csv."""
import numpy as np, pandas as pd
from engine import load_market, load_chains, load_earnings

mk = load_market(); CH = load_chains(); E = np.array(load_earnings(), dtype="datetime64[ns]")
rows = []
for d in sorted(CH)[::2]:
    g = CH[d]; c = g[g.cp == "C"]; vx = mk.vx.get(d, np.nan)
    if not vx > 0:
        continue
    for e, q in c.groupby("expiration"):
        dte = (e - d).days
        if dte < 10 or dte > 66:
            continue
        sp = bool(np.any((E > np.datetime64(d)) & (E <= np.datetime64(e))))
        for tgt in (0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50):
            j = (q.delta - tgt).abs().idxmin()
            rows.append(dict(d=d, dte=dte, tgt=tgt, spans=sp, ratio=q.iv[j] / vx,
                             relspr=(q.ask[j] - q.bid[j]) / (0.5 * (q.ask[j] + q.bid[j]))))
r = pd.DataFrame(rows)
r["bucket"] = pd.cut(r.dte, [9, 20, 34, 47, 67], labels=[14, 28, 42, 56]).astype(int)
tab = r.groupby(["bucket", "spans", "tgt"]).agg(ratio=("ratio", "median"), n=("ratio", "size")).reset_index()
spr = r[r.d < "2022-01-01"].groupby(["bucket", "tgt"]).relspr.median().rename("relspr_2019_21").reset_index()
tab = tab.merge(spr, on=["bucket", "tgt"], how="left")
tab.to_csv("../results/vx_tenor_table.csv", index=False)
print(tab.pivot_table(index=["spans", "tgt"], columns="bucket", values="ratio").round(3).to_string())
print(tab.pivot_table(index="tgt", columns="bucket", values="relspr_2019_21").round(3).to_string())
