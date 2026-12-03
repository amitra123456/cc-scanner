"""Free data for the rebuilt Overall Market Meter (FRED's website times out from this machine, so official sources
are used directly):
  Fed SLOOS chart data (net % tightening C&I standards, large/medium firms), BLS unemployment rate and core CPI,
  OECD composite leading indicator (USA), BEA nominal GDP via DBnomics, Yahoo ^FVX (5-year Treasury yield),
  ^W5000 (Wilshire 5000) and ^GSPC, Robert Shiller's monthly S&P 500 price/earnings file.
Saves tidy CSVs in data/meter/."""
import io, json, time
from pathlib import Path
import pandas as pd, requests, yfinance as yf

D = Path(__file__).resolve().parent.parent / "data" / "meter"; D.mkdir(parents=True, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0"}

# SLOOS (already fetched as HTML)
t = pd.read_html(D / "sloos_chart_data.htm")[0]
s = pd.DataFrame({"period": t.iloc[:, 0].astype(str), "ci_tighten_large": pd.to_numeric(t.iloc[:, 1], errors="coerce")})
s = s[s.period.str.match(r"^\d{4}:\d$")]
s["year"] = s.period.str[:4].astype(int); s["q"] = s.period.str[-1].astype(int)
# survey months Jan/Apr/Jul/Oct, published about a month later; treat as public on the 10th of Feb/May/Aug/Nov
s["available"] = pd.to_datetime(dict(year=s.year, month=3 * s.q - 1, day=10))
s.to_csv(D / "sloos.csv", index=False); print("sloos", len(s), s.available.min().date(), s.available.max().date())

# BLS: unemployment rate (seasonally adjusted) and core CPI (not seasonally adjusted, all urban)
def bls(series):
    out = []
    for a in range(1988, 2027, 10):
        r = requests.post("https://api.bls.gov/publicAPI/v2/timeseries/data/",
                          json={"seriesid": [series], "startyear": str(a), "endyear": str(min(a + 9, 2026))}, timeout=60).json()
        for x in r["Results"]["series"][0]["data"]:
            if x["period"].startswith("M") and x["period"] != "M13" and x["value"].replace(".", "", 1).lstrip("-").isdigit():
                out.append((pd.Timestamp(int(x["year"]), int(x["period"][1:]), 1), float(x["value"])))
        time.sleep(1)
    return pd.DataFrame(out, columns=["month", series]).drop_duplicates("month").sort_values("month")
for sid in ["LNS14000000", "CUUR0000SA0L1E"]:
    b = bls(sid); b.to_csv(D / f"bls_{sid}.csv", index=False); print(sid, len(b), b.month.min().date(), b.month.max().date())

# OECD composite leading indicator, USA, monthly, amplitude adjusted
u = ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CLI,/USA.M.LI...AA...H"
     "?startPeriod=1985-01&format=csvfilewithlabels")
c = pd.read_csv(io.StringIO(requests.get(u, headers=H, timeout=90).text))
c = c[["TIME_PERIOD", "OBS_VALUE"]].rename(columns={"TIME_PERIOD": "month", "OBS_VALUE": "cli"})
c["month"] = pd.to_datetime(c.month); c = c.sort_values("month")
c.to_csv(D / "oecd_cli_usa.csv", index=False); print("cli", len(c), c.month.min().date(), c.month.max().date())

# BEA nominal GDP (quarterly, SAAR, $bn) via DBnomics
j = requests.get("https://api.db.nomics.world/v22/series/BEA/NIPA-T10105/A191RC-Q?observations=1", timeout=60).json()
doc = j["series"]["docs"][0]
g = pd.DataFrame({"quarter": pd.PeriodIndex(doc["period"], freq="Q").to_timestamp(), "gdp": doc["value"]})
g.to_csv(D / "gdp.csv", index=False); print("gdp", len(g), g.quarter.min().date(), g.quarter.max().date(), g.gdp.iloc[-1])

# Yahoo daily series
for sym in ["^FVX", "^W5000", "^GSPC"]:
    h = yf.Ticker(sym).history(start="1985-01-01", end="2026-12-03", auto_adjust=False)
    h.index = h.index.tz_localize(None).normalize()
    h[["Close"]].rename(columns={"Close": "close"}).to_csv(D / f"{sym.replace('^', '_')}.csv")
    print(sym, len(h), h.index[0].date(), h.index[-1].date())

# Shiller monthly data: price, dividends, earnings (trailing 12 months, reported)
x = pd.read_excel(D / "shiller_ie_data.xls", sheet_name="Data", skiprows=7)
x = x.rename(columns={x.columns[0]: "date", "P": "P", "E": "E", "CPI": "CPI"})
x = x[pd.to_numeric(x["date"], errors="coerce").notna()].copy()
x["year"] = x.date.astype(float).astype(int); x["mon"] = ((x.date.astype(float) - x.year) * 100).round().astype(int)
x["month"] = pd.to_datetime(dict(year=x.year, month=x.mon.clip(1, 12), day=1))
x = x[["month", "P", "E", "CPI"]].apply(pd.to_numeric, errors="coerce").assign(month=x.month)
x.to_csv(D / "shiller.csv", index=False)
print("shiller", len(x), x.month.min().date(), x.month.max().date(), "last E", x.dropna(subset=["E"]).month.max().date())
