"""Validate synthetic in-between expiries: rebuild the real ~4-week call from the ~2-week and ~7-week expiries only
and compare with the real 4-week quote at the same target delta (every 5th chain day, deltas 0.10-0.40)."""
import numpy as np, pandas as pd
from engine import Cfg, load_market, load_chains, load_earnings, synthetic_call
mk = load_market(); CH = load_chains(); E = np.array(load_earnings(), dtype="datetime64[ns]")
cfg = Cfg(mode="real", fill_f=0.5); cfg._earn = E
rows = []
for d in sorted(CH)[::5]:
    g = CH[d]; sub = g[g.cp == "C"]; exps = sorted(sub.expiration.unique())
    if len(exps) < 3:
        continue
    S = mk.S[d]; mid_e = exps[1]
    rest = sub[sub.expiration != mid_e]; others = [e for e in exps if e != mid_e]
    dte = (mid_e - d).days
    if pd.Timestamp(mid_e).weekday() != 4:
        continue
    for tgt in (0.10, 0.20, 0.30, 0.40):
        q = sub[sub.expiration == mid_e]; j = (q.delta - tgt).abs().idxmin()
        syn = synthetic_call(cfg, d, S, rest, others, dte, tgt, mk.irx[d], 1, lambda e: e, 0)
        if syn["exp"] != mid_e:
            continue
        # price the real strike K with the synthetic vol so the comparison is like-for-like
        sp = bool(np.any((E > np.datetime64(d)) & (E <= np.datetime64(mid_e))))
        rows.append(dict(d=d, tgt=tgt, spans_earn=sp, real_mid=(q.bid[j] + q.ask[j]) / 2, real_iv=q.iv[j],
                         syn_iv_at_its_K=syn["iv"], syn_K=syn["K"], real_K=q.strike[j], syn_px=syn["px"], S=S))
r = pd.DataFrame(rows)
r["iv_ratio"] = r.syn_iv_at_its_K / r.real_iv
r["px_ratio"] = r.syn_px / r.real_mid
print(r.groupby(["spans_earn", "tgt"])[["iv_ratio", "px_ratio"]].median().round(3))
print("all: median iv ratio %.3f, median price ratio %.3f, n=%d" % (r.iv_ratio.median(), r.px_ratio.median(), len(r)))
r.to_csv("../results/synthetic_validation.csv", index=False)
