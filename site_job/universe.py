"""
Stage 1 universe: 200 large, liquid U.S. stocks tagged with their S&P (GICS) sector.

Original 100 vetted 2026-12-03 + 100 live-vetted liquid S&P 500 / NDX-100 additions (2026-12-14).
"""

UNIVERSE_200 = {
    "Communication Services": ["GOOGL", "META", "NFLX", "DIS", "VZ", "TMUS", "T", "CMCSA", "TTWO", "MTCH", "OMC", "SPOT", "CHTR"],
    "Consumer Discretionary": ["AMZN", "TSLA", "HD", "MCD", "LOW", "SBUX", "ABNB", "RCL", "DASH", "NKE", "F", "ORLY", "BKNG", "YUM", "TJX", "CMG", "ROST", "AZO", "CCL", "NCLH", "DRI"],
    "Consumer Staples": ["WMT", "COST", "KO", "PG", "PM", "PEP", "MO", "TGT", "GIS", "KDP", "MNST", "ADM", "KMB"],
    "Energy": ["XOM", "CVX", "COP", "MPC", "VLO", "SLB", "TRGP", "WMB", "DVN", "FANG", "BKR", "PSX"],
    "Financials": ["BRK.B", "JPM", "V", "BAC", "MS", "WFC", "GS", "AXP", "C", "SCHW", "COF", "KKR", "HOOD", "ALL", "COIN", "TFC", "PRU", "MA", "CB", "PYPL", "MET", "CME"],
    "Health Care": ["LLY", "JNJ", "ABBV", "MRK", "UNH", "ABT", "PFE", "DHR", "BMY", "MDT", "CVS", "MRNA", "ELV", "ZTS", "BDX", "MCK", "BSX", "SYK", "AMGN", "HCA", "EW", "TMO", "HUM", "VRTX", "GILD", "REGN", "ISRG"],
    "Industrials": ["GE", "RTX", "CAT", "DE", "LMT", "ETN", "BA", "UBER", "UPS", "MMM", "FDX", "WM", "AAL", "UNP", "PWR", "UAL", "PH", "TT", "URI", "DAL", "NSC"],
    "Information Technology": ["AAPL", "NVDA", "MSFT", "AVGO", "MU", "AMD", "PLTR", "CSCO", "PANW", "ORCL", "INTC", "CRWD", "AMAT", "TXN", "LRCX", "IBM", "ANET", "DELL", "APH", "QCOM", "MRVL", "NXPI", "SNOW", "SMCI", "CRM", "SHOP", "NOW", "KLAC", "ADBE", "APP", "FTNT", "INTU", "ADI", "CDNS", "ARM", "ACN", "MCHP", "MSI", "SNPS", "ON"],
    "Materials": ["NEM", "FCX", "NUE", "DOW", "LYB", "LIN", "SHW", "APD", "ECL", "MLM", "DD"],
    "Real Estate": ["PLD", "SPG", "O", "WELL", "CCI", "AMT", "EQIX", "VICI"],
    "Utilities": ["NEE", "DUK", "CEG", "VST", "NRG", "ED", "AEP", "PCG", "XEL", "SRE", "EIX", "SO"],
}

# Backward-compatible alias
UNIVERSE_100 = UNIVERSE_200

DEFAULT_UNIVERSE = [t for names in UNIVERSE_200.values() for t in names]
SP_SECTOR = {t: sec for sec, names in UNIVERSE_200.items() for t in names}

# Wider option spreads (>10% in EOD snapshot): check live bid/ask before trading.
TIER_B = ["AAL", "ACN", "ADBE", "ADI", "ADM", "AEP", "ALL", "AMGN", "AMT", "APD", "APP", "ARM", "AZO", "BDX", "BKNG", "BKR", "BSX", "CAT", "CB", "CCI", "CCL", "CDNS", "CEG", "CHTR", "CME", "CMG", "COIN", "CRM", "DAL", "DD", "DE", "DRI", "DUK", "DVN", "ECL", "ED", "EIX", "EQIX", "ETN", "EW", "F", "FANG", "FTNT", "GILD", "GIS", "HCA", "HUM", "INTU", "ISRG", "KDP", "KLAC", "KMB", "LIN", "MA", "MCHP", "MCK", "MET", "MLM", "MNST", "MSI", "MTCH", "NCLH", "NOW", "NSC", "NXPI", "O", "ON", "PCG", "PH", "PLD", "PRU", "PSX", "PWR", "PYPL", "REGN", "ROST", "SHOP", "SHW", "SNOW", "SNPS", "SO", "SPG", "SPOT", "SRE", "SYK", "TFC", "TJX", "TMO", "TRGP", "TT", "TTWO", "UAL", "UNP", "URI", "VICI", "VRTX", "WELL", "WMB", "XEL", "ZTS"]

# Yahoo lists only monthly expiries for these.
MONTHLY_ONLY = ["ADM", "AEP", "ALL", "AMT", "APD", "APH", "AZO", "BDX", "BKR", "CB", "CCI", "DD", "DRI", "DUK", "ECL", "ED", "EIX", "ELV", "EQIX", "EW", "FANG", "GIS", "HCA", "KDP", "LIN", "LYB", "MCK", "MET", "MLM", "MNST", "MPC", "MSI", "MTCH", "NSC", "NUE", "NXPI", "O", "OMC", "ORLY", "PH", "PLD", "PRU", "PWR", "SHW", "SPG", "SRE", "SYK", "TFC", "TRGP", "TT", "VICI", "WELL", "WM", "XEL", "YUM", "ZTS"]

ORIGINAL_38 = ["NVDA", "GOOGL", "AMZN", "META", "MSFT", "AAPL", "AVGO", "LRCX", "AMAT", "MU", "AMD", "QCOM", "IBM", "ORCL", "UBER", "JPM", "BAC", "C", "GS", "MS", "WFC", "ETN", "CAT", "DE", "XOM", "CVX", "SLB", "ABBV", "BMY", "UNH", "CVS", "MRK", "JNJ", "HD", "LOW", "TGT", "MCD", "NEM"]


def yahoo_symbol(symbol: str) -> str:
    """Yahoo writes share classes with a dash (BRK.B -> BRK-B)."""
    return symbol.replace(".", "-")
