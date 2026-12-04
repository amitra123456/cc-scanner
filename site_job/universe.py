"""
Stage 1 universe: 100 large, liquid U.S. stocks tagged with their S&P (GICS) sector.

Built 2026-12-03 from today's S&P 500 members. A stock had to pass all of these:
- market value >= $10 billion, share price >= $10, average trading >= $100 million a day
- options listed, with >= 150 contracts of open interest on a strike within 3% of the price (~2-week expiry)
- median at-the-money call spread in real end-of-day quotes (Jul 2025 - Jan 2026):
    Tier A <= 10% of the option price; Tier B 10-15% (kept only to retain the original 38 stocks
    or to bring a sector up to 5 names)

Selection: all of the original 38, then up to 5 per sector, then by market value (max 20 per sector).
Real Estate has only 3 names: no others pass even the Tier B spread check.

MONTHLY_ONLY: Yahoo lists no weekly expiries for these (worth confirming with a broker). They can only be
traded when the monthly expiry falls inside the 10-21 day window.

This list is for trading from today on. It is chosen with today's market values, so a backtest run on it
would be flattered. Review it every few months.
"""

UNIVERSE_100 = {
    "Communication Services": ["GOOGL", "META", "NFLX", "DIS", "VZ", "TMUS", "T", "CMCSA"],
    "Consumer Discretionary": ["AMZN", "TSLA", "HD", "MCD", "LOW", "SBUX", "ABNB", "RCL", "DASH"],
    "Consumer Staples": ["WMT", "COST", "KO", "PG", "PM", "PEP", "MO", "TGT"],
    "Energy": ["XOM", "CVX", "COP", "MPC", "VLO", "SLB"],
    "Financials": ["BRK.B", "JPM", "V", "BAC", "MS", "WFC", "GS", "AXP", "C", "SCHW", "COF", "KKR"],
    "Health Care": ["LLY", "JNJ", "ABBV", "MRK", "UNH", "ABT", "PFE", "DHR", "BMY", "MDT", "CVS", "MRNA", "ELV"],
    "Industrials": ["GE", "RTX", "CAT", "DE", "LMT", "ETN", "BA", "UBER", "UPS", "MMM", "FDX"],
    "Information Technology": ["AAPL", "NVDA", "MSFT", "AVGO", "MU", "AMD", "PLTR", "CSCO", "PANW", "ORCL", "INTC",
                               "CRWD", "AMAT", "TXN", "LRCX", "IBM", "ANET", "DELL", "APH", "QCOM"],
    "Materials": ["NEM", "FCX", "NUE", "DOW", "LYB"],
    "Real Estate": ["PLD", "SPG", "O"],
    "Utilities": ["NEE", "DUK", "CEG", "VST", "NRG"],
}

DEFAULT_UNIVERSE = [t for names in UNIVERSE_100.values() for t in names]
SP_SECTOR = {t: sec for sec, names in UNIVERSE_100.items() for t in names}

# Wider option spreads (10-15% in end-of-day quotes): check the live bid/ask before trading.
TIER_B = ["CAT", "CEG", "DE", "DUK", "ETN", "O", "PLD", "SPG"]

# Yahoo lists only monthly expiries for these.
MONTHLY_ONLY = ["APH", "DUK", "ELV", "LYB", "MPC", "NUE", "O", "PLD", "SPG"]

# The 38 stocks the screener used before the expansion.
ORIGINAL_38 = [
    "NVDA", "GOOGL", "AMZN", "META", "MSFT", "AAPL", "AVGO", "LRCX", "AMAT", "MU", "AMD", "QCOM", "IBM", "ORCL", "UBER",
    "JPM", "BAC", "C", "GS", "MS", "WFC",
    "ETN", "CAT", "DE", "XOM", "CVX", "SLB", "ABBV", "BMY", "UNH", "CVS", "MRK", "JNJ", "HD", "LOW", "TGT", "MCD", "NEM",
]


def yahoo_symbol(symbol: str) -> str:
    """Yahoo writes share classes with a dash (BRK.B -> BRK-B)."""
    return symbol.replace(".", "-")
