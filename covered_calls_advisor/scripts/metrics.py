import numpy as np
import pandas as pd


def stats(eq, rf=None, bench=None):
    """eq: equity series (daily). rf: daily T-bill return series aligned. bench: benchmark daily returns for beta/alpha."""
    eq = eq.dropna()
    r = eq.pct_change().dropna()
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1
    dd = eq / eq.cummax() - 1
    out = dict(final=eq.iloc[-1], cagr=cagr, maxdd=dd.min(),
               sharpe0=r.mean() / r.std() * np.sqrt(252))
    # longest time underwater (days)
    uw = (dd < 0).astype(int)
    grp = (uw.diff() != 0).cumsum()
    out["max_uw_days"] = int(uw.groupby(grp).sum().max()) if len(uw) else 0
    if rf is not None:
        x = r - rf.reindex(r.index).fillna(0)
        out["sharpe"] = x.mean() / x.std() * np.sqrt(252)
        if bench is not None:
            b = bench.reindex(r.index).fillna(0) - rf.reindex(r.index).fillna(0)
            X = np.column_stack([np.ones(len(b)), b.values])
            beta = np.linalg.lstsq(X, x.values, rcond=None)[0]
            res = x.values - X @ beta
            # Newey-West (5 lags) standard error for alpha
            n = len(res); L = 5
            Xr = X * res[:, None]
            S = Xr.T @ Xr
            for l in range(1, L + 1):
                w = 1 - l / (L + 1)
                G = Xr[l:].T @ Xr[:-l]
                S += w * (G + G.T)
            XtXi = np.linalg.inv(X.T @ X)
            V = XtXi @ S @ XtXi
            out["beta"] = beta[1]
            out["alpha_ann"] = beta[0] * 252
            out["alpha_t"] = beta[0] / np.sqrt(V[0, 0])
    m = eq.resample("ME").last().pct_change().dropna()
    y = eq.resample("YE").last().pct_change().dropna()
    out["worst_day"] = r.min(); out["worst_month"] = m.min() if len(m) else np.nan
    out["worst_year"] = y.min() if len(y) else np.nan
    return out


def fmt_row(name, s):
    f = lambda v, p=1: "" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v*100:.{p}f}%"
    return (f"| {name} | {f(s['cagr'])} | {f(s['maxdd'])} | {s.get('sharpe', np.nan):.2f} | "
            f"{s.get('beta', np.nan):.2f} | {f(s.get('alpha_ann', np.nan))} | {s.get('alpha_t', np.nan):.1f} |")
