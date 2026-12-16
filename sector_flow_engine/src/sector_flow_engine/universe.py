"""
Universe Definition for the Sector Flow Engine.
11 Liquid US Sector ETFs + 224 Active Liquid Constituent Stocks (>=12 per sector) + SPY/QQQ Benchmarks.
"""

SECTOR_ETFS: list[str] = [
    "SMH", "XLK", "XLF", "XLV", "XLI", "XLY", "XLC", "XLE", "XLP", "XLU", "XLB"
]

SECTOR_META: dict[str, dict[str, str]] = {
    "SMH": {"name": "Semiconductors", "sub_idx": "QQQ"},
    "XLK": {"name": "Information Technology", "sub_idx": "QQQ"},
    "XLC": {"name": "Communication Services", "sub_idx": "QQQ"},
    "XLF": {"name": "Financials & Banks", "sub_idx": "SPY"},
    "XLV": {"name": "Healthcare & Life Sci", "sub_idx": "SPY"},
    "XLI": {"name": "Industrials & Aerospace", "sub_idx": "SPY"},
    "XLY": {"name": "Consumer Discretionary", "sub_idx": "SPY"},
    "XLP": {"name": "Consumer Staples", "sub_idx": "SPY"},
    "XLE": {"name": "Energy & Midstream", "sub_idx": "SPY"},
    "XLU": {"name": "Utilities & Power", "sub_idx": "SPY"},
    "XLB": {"name": "Materials & Mining", "sub_idx": "SPY"},
}

SECTOR_MAP: dict[str, str] = {
    # Semiconductors & AI Hardware (SMH) — 25 constituents
    "NVDA": "SMH", "AMD": "SMH", "AVGO": "SMH", "TSM": "SMH", "MU": "SMH",
    "QCOM": "SMH", "TXN": "SMH", "AMAT": "SMH", "LRCX": "SMH", "KLAC": "SMH",
    "ADI": "SMH", "MRVL": "SMH", "NXPI": "SMH", "MPWR": "SMH", "ON": "SMH",
    "INTC": "SMH", "ARM": "SMH", "ASML": "SMH", "SNPS": "SMH", "CDNS": "SMH",
    "TER": "SMH", "ENTG": "SMH", "MCHP": "SMH", "SWKS": "SMH", "COHR": "SMH",

    # Information Technology / Cloud / Cyber (XLK) — 30 constituents
    "AAPL": "XLK", "MSFT": "XLK", "CRM": "XLK", "ORCL": "XLK", "ADBE": "XLK",
    "NOW": "XLK", "PANW": "XLK", "CRWD": "XLK", "FTNT": "XLK", "ZS": "XLK",
    "SNOW": "XLK", "DDOG": "XLK", "NET": "XLK", "PLTR": "XLK", "INTU": "XLK",
    "ANET": "XLK", "CSCO": "XLK", "IBM": "XLK", "ACN": "XLK", "DELL": "XLK",
    "HPE": "XLK", "HPQ": "XLK", "SMCI": "XLK", "WDAY": "XLK", "TEAM": "XLK",
    "MDB": "XLK", "HUBS": "XLK", "APP": "XLK", "IOT": "XLK", "TTD": "XLK",

    # Communication Services & Internet (XLC) — 14 constituents
    "GOOGL": "XLC", "META": "XLC", "NFLX": "XLC", "DIS": "XLC", "TMUS": "XLC",
    "VZ": "XLC", "T": "XLC", "CMCSA": "XLC", "SPOT": "XLC", "RBLX": "XLC",
    "TTWO": "XLC", "PINS": "XLC", "SNAP": "XLC", "RDDT": "XLC",

    # Consumer Discretionary (XLY) — 28 constituents
    "AMZN": "XLY", "TSLA": "XLY", "HD": "XLY", "LOW": "XLY", "MCD": "XLY",
    "SBUX": "XLY", "NKE": "XLY", "BKNG": "XLY", "ABNB": "XLY", "UBER": "XLY",
    "DASH": "XLY", "CMG": "XLY", "TJX": "XLY", "ROST": "XLY", "LULU": "XLY",
    "ORLY": "XLY", "AZO": "XLY", "DHI": "XLY", "LEN": "XLY", "GM": "XLY",
    "F": "XLY", "RCL": "XLY", "CCL": "XLY", "MAR": "XLY", "HLT": "XLY",
    "CVNA": "XLY", "CAVA": "XLY", "DECK": "XLY",

    # Financials & Banks (XLF) — 29 constituents
    "JPM": "XLF", "BAC": "XLF", "WFC": "XLF", "C": "XLF", "GS": "XLF",
    "MS": "XLF", "BLK": "XLF", "BX": "XLF", "KKR": "XLF", "APO": "XLF",
    "SCHW": "XLF", "AXP": "XLF", "V": "XLF", "MA": "XLF", "PYPL": "XLF",
    "XYZ": "XLF", "COIN": "XLF", "HOOD": "XLF", "SOFI": "XLF", "AFRM": "XLF",
    "SPGI": "XLF", "MCO": "XLF", "ICE": "XLF", "CME": "XLF", "PGR": "XLF",
    "CB": "XLF", "COF": "XLF", "USB": "XLF", "PNC": "XLF",

    # Healthcare, Biotech & MedTech (XLV) — 25 constituents
    "LLY": "XLV", "UNH": "XLV", "JNJ": "XLV", "ABBV": "XLV", "MRK": "XLV",
    "TMO": "XLV", "ABT": "XLV", "DHR": "XLV", "ISRG": "XLV", "SYK": "XLV",
    "BSX": "XLV", "MDT": "XLV", "AMGN": "XLV", "GILD": "XLV", "VRTX": "XLV",
    "REGN": "XLV", "PFE": "XLV", "BMY": "XLV", "CVS": "XLV", "CI": "XLV",
    "ELV": "XLV", "HCA": "XLV", "ZTS": "XLV", "IDXX": "XLV", "DXCM": "XLV",

    # Industrials, Aerospace & Defense (XLI) — 22 constituents
    "GE": "XLI", "CAT": "XLI", "ETN": "XLI", "HON": "XLI", "UNP": "XLI",
    "RTX": "XLI", "LMT": "XLI", "NOC": "XLI", "GD": "XLI", "BA": "XLI",
    "DE": "XLI", "UPS": "XLI", "FDX": "XLI", "WM": "XLI", "PWR": "XLI",
    "VRT": "XLI", "TT": "XLI", "CARR": "XLI", "PH": "XLI", "URI": "XLI",
    "GEV": "XLI", "AXON": "XLI",

    # Energy, Oil & Gas (XLE) — 15 constituents
    "XOM": "XLE", "CVX": "XLE", "COP": "XLE", "EOG": "XLE", "SLB": "XLE",
    "MPC": "XLE", "PSX": "XLE", "VLO": "XLE", "OXY": "XLE", "WMB": "XLE",
    "KMI": "XLE", "HAL": "XLE", "BKR": "XLE", "FANG": "XLE", "DVN": "XLE",

    # Consumer Staples (XLP) — 12 constituents
    "WMT": "XLP", "COST": "XLP", "PG": "XLP", "KO": "XLP", "PEP": "XLP",
    "PM": "XLP", "MO": "XLP", "TGT": "XLP", "CL": "XLP", "MDLZ": "XLP",
    "KR": "XLP", "SYY": "XLP",

    # Utilities & Power (XLU) — 12 constituents
    "NEE": "XLU", "CEG": "XLU", "VST": "XLU", "NRG": "XLU", "SO": "XLU",
    "DUK": "XLU", "AEP": "XLU", "SRE": "XLU", "D": "XLU", "EXC": "XLU",
    "XEL": "XLU", "PEG": "XLU",

    # Materials & Mining (XLB) — 12 constituents
    "LIN": "XLB", "FCX": "XLB", "NEM": "XLB", "SHW": "XLB", "APD": "XLB",
    "NUE": "XLB", "ECL": "XLB", "DD": "XLB", "PPG": "XLB", "VMC": "XLB",
    "MLM": "XLB", "DOW": "XLB",
}

BENCHMARKS: list[str] = ["SPY", "QQQ"] + SECTOR_ETFS
ALL_TICKERS: list[str] = sorted(set(list(SECTOR_MAP.keys()) + BENCHMARKS))
