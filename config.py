"""StockPulse India - settings you can edit."""

# ---- Universe -------------------------------------------------------------
# NSE symbols (without .NS). Edit freely.
# Nifty 50 changes twice a year; symbols that no longer trade are skipped.
NIFTY50 = [
    "ADANIENT", "ADANIPORTS", "APOLLOHOSP", "ASIANPAINT", "AXISBANK", "BAJAJ-AUTO",
    "BAJFINANCE", "BAJAJFINSV", "BEL", "BHARTIARTL", "CIPLA", "COALINDIA",
    "DRREDDY", "EICHERMOT", "ETERNAL", "GRASIM", "HCLTECH", "HDFCBANK", "HDFCLIFE",
    "HEROMOTOCO", "HINDALCO", "HINDUNILVR", "ICICIBANK", "INDUSINDBK", "INFY",
    "ITC", "JIOFIN", "JSWSTEEL", "KOTAKBANK", "LT", "M&M", "MARUTI", "NESTLEIND",
    "NTPC", "ONGC", "POWERGRID", "RELIANCE", "SBILIFE", "SBIN", "SHRIRAMFIN",
    "SUNPHARMA", "TATACONSUM", "TMPV", "TATASTEEL", "TCS", "TECHM",
    "TITAN", "TRENT", "ULTRACEMCO", "WIPRO",
]

# Your own watchlist (shown first in the scanner).
WATCHLIST = ["RELIANCE", "HDFCBANK", "INFY", "TCS", "SBIN", "ITC"]

# Company names used to search news (symbol -> search phrase).
# Anything missing falls back to the symbol itself.
NEWS_NAMES = {
    "RELIANCE": "Reliance Industries", "HDFCBANK": "HDFC Bank", "INFY": "Infosys",
    "TCS": "Tata Consultancy Services", "SBIN": "State Bank of India", "ITC": "ITC Ltd",
    "ICICIBANK": "ICICI Bank", "KOTAKBANK": "Kotak Mahindra Bank", "LT": "Larsen & Toubro",
    "AXISBANK": "Axis Bank", "BHARTIARTL": "Bharti Airtel", "HINDUNILVR": "Hindustan Unilever",
    "BAJFINANCE": "Bajaj Finance", "MARUTI": "Maruti Suzuki", "TMPV": "Tata Motors Passenger Vehicles",
    "TATASTEEL": "Tata Steel", "SUNPHARMA": "Sun Pharma", "WIPRO": "Wipro", "HCLTECH": "HCLTech",
    "TECHM": "Tech Mahindra", "ADANIENT": "Adani Enterprises", "ADANIPORTS": "Adani Ports",
    "ASIANPAINT": "Asian Paints", "TITAN": "Titan Company", "ULTRACEMCO": "UltraTech Cement",
    "NTPC": "NTPC", "ONGC": "ONGC", "POWERGRID": "Power Grid", "COALINDIA": "Coal India",
    "M&M": "Mahindra & Mahindra", "ETERNAL": "Eternal Zomato", "JIOFIN": "Jio Financial",
    "TRENT": "Trent Ltd", "BEL": "Bharat Electronics", "APOLLOHOSP": "Apollo Hospitals",
    "BAJAJ-AUTO": "Bajaj Auto", "BAJAJFINSV": "Bajaj Finserv", "CIPLA": "Cipla", "DRREDDY": "Dr Reddy's",
    "EICHERMOT": "Eicher Motors", "GRASIM": "Grasim Industries", "HDFCLIFE": "HDFC Life",
    "HEROMOTOCO": "Hero MotoCorp", "HINDALCO": "Hindalco", "INDUSINDBK": "IndusInd Bank",
    "JSWSTEEL": "JSW Steel", "NESTLEIND": "Nestle India", "SBILIFE": "SBI Life",
    "SHRIRAMFIN": "Shriram Finance", "TATACONSUM": "Tata Consumer",
}


EXTRA_NAMES: dict[str, str] = {}  # filled at runtime from the full NSE list


def name_of(symbol: str) -> str:
    return NEWS_NAMES.get(symbol) or EXTRA_NAMES.get(symbol) or symbol

# Market-wide context tickers (Yahoo Finance symbols).
MARKET_TICKERS = {
    "Nifty 50": "^NSEI",
    "Bank Nifty": "^NSEBANK",
    "India VIX": "^INDIAVIX",
    "S&P 500": "^GSPC",
    "Nasdaq": "^IXIC",
    "Crude oil": "CL=F",
    "USD/INR": "INR=X",
    "Gold": "GC=F",
}

# Market-wide news feeds (RSS). Add/remove as you like.
MARKET_NEWS_FEEDS = {
    "Economic Times Markets": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "Moneycontrol Markets": "https://www.moneycontrol.com/rss/marketreports.xml",
    "Livemint Markets": "https://www.livemint.com/rss/markets",
    "Business Standard Markets": "https://www.business-standard.com/rss/markets-106.rss",
    "Google News: Sensex Nifty": "https://news.google.com/rss/search?q=Sensex+Nifty+when:2d&hl=en-IN&gl=IN&ceid=IN:en",
}

# ---- Signal model --------------------------------------------------------
WEIGHT_TECHNICAL = 0.6      # share of the final score from technicals
WEIGHT_NEWS = 0.4           # share from news sentiment
NEWS_LOOKBACK_HOURS = 72    # only headlines newer than this count
NEWS_HALF_LIFE_HOURS = 24   # older headlines count less (half weight after this)
SIGNAL_THRESHOLD = 0.15     # |score| above this = Bullish/Bearish, else Neutral
STRONG_THRESHOLD = 0.40     # |score| above this = "Strong"
ACTION_THRESHOLD = 0.25     # |score| needed for a BUY / SELL verdict (stricter than the label)

PRICE_HISTORY = "2y"        # history pulled for indicators + backtest
CACHE_MINUTES = 15          # how long downloaded data is reused

# Where signals are logged so the app can grade itself later.
DB_PATH = "stockpulse_signals.db"
