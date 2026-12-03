"""Compute the rebuilt Overall Market Meter exactly as fixed in METER_RULES.md, and compare it with the author's
published readings. Writes results/meter_daily.csv (daily factor values), results/meter_monthly.csv (third-Friday
updates) and prints the validation."""
from pathlib import Path
import numpy as np, pandas as pd

P = Path(__file__).resolve().parent.parent; D = P / "data" / "meter"; R = P / "results"; R.mkdir(exist_ok=True)
CAL0, CAL1 = "1990-01-01", "2018-12-31"
spx = pd.read_csv(D / "_GSPC.csv", parse_dates=["Date"]).set_index("Date").close
days = spx.loc["1990-01-01":].index


def asof(series_by_avail, idx):
    """Value of a series (indexed by the date it became public) as of each day in idx."""
    s = series_by_avail.sort_index()
    s = s[~s.index.duplicated(keep="last")]
    return s.reindex(s.index.union(idx)).ffill().reindex(idx)


def septile_score(x, cal, higher_bullish=True):
    """0..6 by the 1/7..6/7 quantiles of the calibration sample."""
    q = np.nanquantile(cal.dropna(), [i / 7 for i in range(1, 7)])
    s = pd.Series(np.searchsorted(q, x.values, side="right"), index=x.index).astype(float)
    s[x.isna()] = np.nan
    return s if higher_bullish else 6 - s


def rolling_septile(x, years=20, higher_bullish=True):
    out = pd.Series(np.nan, index=x.index)
    vals = x.dropna()
    for d in vals.index:
        w = vals.loc[d - pd.DateOffset(years=years):d]
        if len(w) < 250 * 10:     # need at least ~10 years of history
            continue
        q = np.quantile(w.values, [i / 7 for i in range(1, 7)])
        out[d] = np.searchsorted(q, vals[d], side="right")
    return out if higher_bullish else 6 - out


F = pd.DataFrame(index=days)
cal = lambda s: s.loc[CAL0:CAL1]

# 1. Bank lending (SLOOS)
sl = pd.read_csv(D / "sloos.csv", parse_dates=["available"]).dropna(subset=["ci_tighten_large"]).set_index("available")
lvl = sl.ci_tighten_large; chg = lvl - lvl.shift(1).rolling(3).mean()
F["bank_level"] = asof(lvl, days); F["bank_change"] = asof(chg, days)
s1 = (septile_score(F.bank_level, cal(F.bank_level), False) + septile_score(F.bank_change, cal(F.bank_change), False)) / 2
F["f1_bank"] = np.floor(s1 + 0.5)

# 2. Interest & unemployment
fvx = pd.read_csv(D / "_FVX.csv", parse_dates=["Date"]).set_index("Date").close
fvx = fvx.reindex(days).ffill().shift(1)
F["rate_chg6m"] = fvx - fvx.shift(126)
u = pd.read_csv(D / "bls_LNS14000000.csv", parse_dates=["month"]).set_index("month").iloc[:, 0]
u3 = u.rolling(3).mean(); usahm = u3 - u3.shift(1).rolling(12).min()
usahm.index = usahm.index + pd.Timedelta(days=40)
F["unemp_rise"] = asof(usahm, days)
s2 = (septile_score(F.rate_chg6m, cal(F.rate_chg6m), False) + septile_score(F.unemp_rise, cal(F.unemp_rise), False)) / 2
F["f2_rates_unemp"] = np.floor(s2 + 0.5)

# 3. Price trend
sp = spx.reindex(days).ffill().shift(1)
F["trend"] = sp / spx.rolling(150).mean().reindex(days).ffill().shift(1) - 1
F["f3_trend"] = septile_score(F.trend, cal(F.trend), True)

# 4. Leading indicators (OECD CLI, 6-month % change)
cli = pd.read_csv(D / "oecd_cli_usa.csv", parse_dates=["month"]).set_index("month").cli
c6 = cli / cli.shift(6) - 1; c6.index = c6.index + pd.Timedelta(days=45)
F["cli_6m"] = asof(c6, days)
F["f4_lei"] = septile_score(F.cli_6m, cal(F.cli_6m), True)

# 5. Total market / GDP
w5 = pd.read_csv(D / "_W5000.csv", parse_dates=["Date"]).set_index("Date").close.reindex(days).ffill().shift(1)
gdp = pd.read_csv(D / "gdp.csv", parse_dates=["quarter"]).set_index("quarter").gdp
gdp.index = gdp.index + pd.DateOffset(months=4)
F["mcap_gdp"] = w5 / asof(gdp, days)
F["f5_mcap_gdp"] = rolling_septile(F.mcap_gdp, 20, higher_bullish=False)

# 6. P/E & inflation (Rule of 20)
sh = pd.read_csv(D / "shiller.csv", parse_dates=["month"]).set_index("month")
E = sh.E.dropna(); E.index = E.index + pd.DateOffset(months=4)
cpi = pd.read_csv(D / "bls_CUUR0000SA0L1E.csv", parse_dates=["month"]).set_index("month").iloc[:, 0]
infl = (cpi / cpi.shift(12) - 1) * 100; infl.index = infl.index + pd.Timedelta(days=40)
F["pe"] = sp / asof(E, days); F["infl"] = asof(infl, days)
F["pe_gap"] = (20 - F.infl) / F.pe - 1
F["f6_pe_infl"] = septile_score(F.pe_gap, cal(F.pe_gap), True)

# 7. Earnings growth (trailing 12-month reported EPS, year on year), author's 2009 bands
Eg = sh.E.dropna(); g = Eg / Eg.shift(12) - 1; g.index = g.index + pd.DateOffset(months=4)
F["eps_growth"] = asof(g, days)
F["f7_eps_growth"] = pd.Series(np.searchsorted([-0.20, -0.09, -0.02, 0.06, 0.15, 0.30], F.eps_growth.values, side="right"),
                               index=days).astype(float).where(F.eps_growth.notna())

FACT = ["f1_bank", "f2_rates_unemp", "f3_trend", "f4_lei", "f5_mcap_gdp", "f6_pe_infl", "f7_eps_growth"]
F["meter_daily"] = F[FACT].mean(axis=1, skipna=False)
F.to_csv(R / "meter_daily.csv")

# monthly update on the third Friday, held until the next
fr = days[(days.weekday == 4)]
third = pd.Series(fr).groupby([fr.year, fr.month]).nth(2).values
upd = pd.DatetimeIndex(third)
M = F.loc[F.index.isin(upd), FACT + ["meter_daily"]].rename(columns={"meter_daily": "meter"})
bands = [(0.75, "Very Bearish"), (1.50, "Bearish"), (2.50, "Slightly Bearish"), (3.50, "Neutral"), (4.50, "Slightly Bullish"),
         (5.50, "Bullish"), (99, "Very Bullish")]
M["band"] = [next(b for e, b in bands if v < e) if v == v else None for v in M.meter]
M.to_csv(R / "meter_monthly.csv")

# validation against the author's published readings
pub = [("2017-12-13", 3.14, "Neutral"), ("2019-01-16", 2.71, "Slightly Bearish"), ("2019-10-09", 2.71, "Slightly Bearish"),
       ("2021-04-03", 2.43, "Slightly Bearish"), ("2022-03-27", 2.57, "Slightly Bearish"), ("2022-06-12", 1.43, "Bearish"),
       ("2022-09-27", 1.43, "Bearish"), ("2023-01-02", 1.57, "Slightly Bearish"), ("2023-03-06", 1.86, "Slightly Bearish"),
       ("2023-11-28", 2.57, "Neutral"), ("2010-09-15", 4.22, "Slightly Bullish"), ("2011-05-19", 4.11, "Slightly Bullish"),
       ("2011-06-16", 4.11, "Slightly Bullish"), ("2011-08-16", 3.50, "Neutral"), ("2012-01-18", 3.75, "Slightly Bullish"),
       ("2012-06-13", 3.88, "Slightly Bullish"), ("2012-09-17", 3.50, "Neutral")]
rows = []
for d, v, b in pub:
    t = pd.Timestamp(d); m = M.loc[:t].iloc[-1]; dd = F.loc[:t].iloc[-1]
    rows.append(dict(date=d, author=v, author_band=b, rebuilt_monthly=round(m.meter, 2), rebuilt_band=m.band,
                     rebuilt_same_day=round(dd.meter_daily, 2), **{k: dd[k] for k in FACT}))
V = pd.DataFrame(rows).sort_values("date"); V.to_csv(R / "meter_validation.csv", index=False)
pd.set_option("display.width", 250)
print(V.to_string(index=False))
for lab, sub in [("2017-2023 (7-factor era)", V[V.date >= "2017"]), ("2010-2012 (9/8-factor era)", V[V.date < "2017"])]:
    print(f"{lab}: mean abs diff {np.mean(np.abs(sub.author - sub.rebuilt_monthly)):.2f}, "
          f"band match {np.mean(sub.author_band == sub.rebuilt_band):.0%}, correlation {np.corrcoef(sub.author, sub.rebuilt_monthly)[0,1]:.2f}")
nov = F.loc[:"2023-11-28"].iloc[-1][FACT]
print("Nov 2023 factor scores  author: [3, 2, 4, 1, 2, 3, 3]  rebuilt:", nov.astype(int).tolist())
print("\nrebuilt meter, share of months by band, 2019-2026:")
print(M.loc["2019":].band.value_counts(normalize=True).round(2).to_string())
print(M.loc["2019":, ["meter", "band"]].resample("QE").last().round(2).to_string())
