# StockPulse India

A personal dashboard that reads market news and price charts and gives a
**bullish / bearish / neutral outlook for the next 1-5 sessions** on Indian stocks,
Nifty/Bank Nifty options, and a health check for mutual funds.
Signals only: it never places trades.

## Run it

1. Install **Python 3.10 or newer** from python.org. On Windows, tick
   "Add Python to PATH" during install.
2. Unzip this folder anywhere.
3. Double-click **`run_windows.bat`** (Windows), or run `bash run_mac_linux.sh` (Mac/Linux).
   The first run installs packages, which takes a few minutes. After that it starts in seconds.
4. Your browser opens at http://localhost:8501. Leave the black window open while using the app.

To try it with simulated data, without internet:
`set STOCKPULSE_DEMO=1` (Windows) or `export STOCKPULSE_DEMO=1` (Mac/Linux), then `streamlit run app.py`.

## Pages

| Page | What you get |
|---|---|
| Market overview | Overall mood for tomorrow (Nifty trend, India VIX, US markets, crude, headlines) |
| News radar | Reads market news and searches for events across all companies (results, upgrades, orders, probes, block deals, USFDA). It lists stocks likely to rise or fall because of the news, and checks each against the price chart. It also shows which sectors macro news (RBI, crude, rupee, Fed, FII flows) helps or hurts |
| Explore | Every NSE-listed stock (2,000+), scanned in the background, with screeners (breakouts, oversold, volume spikes, in the news), filters and a heatmap |
| Stock scanner | Signal, confidence and stop level for your watchlist or all Nifty 50 stocks |
| Stock deep-dive | Reasons for the signal, support/resistance, stop and target, chart, news, and a 2-year backtest |
| Options (F&O) | PCR, max pain, OI support/resistance, and a defined-risk strategy idea with strikes and max loss |
| Mutual funds | Search any fund: returns vs Nifty, volatility, Sharpe, worst fall, rolling returns, and SIP/lump-sum timing |
| Track record | Every signal is saved and graded against what actually happened the next day |

## Customise

Everything is in `config.py`: your watchlist, news sources, how much weight news gets
compared with technicals, and the signal thresholds.

## Data sources (all free)

- Prices: Yahoo Finance (via `yfinance`), daily candles, about 15 minutes delayed during market hours
- News: Google News, Economic Times, Moneycontrol, Mint and Business Standard RSS feeds
- Option chain: nseindia.com. NSE sometimes blocks automated requests. If it does,
  open nseindia.com once in your browser and press Refresh in the app.
- Mutual fund NAVs: mfapi.in (AMFI data)

## Best time to use it

After 4 pm IST, once the day's candles are final, for the next day's outlook.
Run it again around 8:30 am to pick up overnight news and US market moves.

## Important

- This is an educational tool, not investment advice, and the author is not SEBI-registered.
- Short-term prediction is hard. Check **Track record** and the per-stock backtest
  before acting. A hit rate near 50% means the signal is not adding value.
- Always use a stop-loss, and size each position so that one loss doesn't hurt.

## Ideas for later

- Better news sentiment with FinBERT (a finance-trained AI model)
- Telegram or WhatsApp alerts each morning
- Groww account integration (holdings-aware suggestions)
- Daily automatic scan at 4:30 pm
