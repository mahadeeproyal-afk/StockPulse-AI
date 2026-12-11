# StockPulse AI

StockPulse AI is an early-development financial research application focused on
Indian equities. Its current features are a market-status dashboard and
historical daily stock charts. Predictions, portfolios, indices and real-time
quotes are not connected. It is not investment advice.

## Requirements and setup

- Python 3.10 or later
- Git
- An internet connection for Yahoo Finance or Alpha Vantage data

Create and activate a virtual environment in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, use the environment's Python executable
directly. Install the project dependencies:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Start the app using the official project launcher:

```powershell
& "E:\StockPulse-AI\launch.ps1"
```

The launcher resolves the project root from its own location, verifies the
`.venv` Python and required imports, and starts Streamlit on exactly
`http://127.0.0.1:8508`. It does not switch to another port if 8508 is busy.
Stop the app with `Ctrl+C`. To run it from PowerShell outside the project
directory, use the absolute path above.

Do not use `streamlit run app/main.py` directly. In this project, the
`python -m streamlit` form ensures the project root is available for package
imports.

### Stop stale StockPulse processes safely

The repository may contain older process trees on ports 8501 or 8502.
The launcher does not terminate any existing process. Inspect each listener
before stopping its exact PID:

```powershell
Get-NetTCPConnection -State Listen -LocalPort 8501,8502,8508 |
    Select-Object LocalAddress,LocalPort,OwningProcess
```

For a suspicious PID, verify it belongs to StockPulse before stopping it:

```powershell
Get-CimInstance Win32_Process -Filter "ProcessId = <PID>" |
    Select-Object ProcessId,ParentProcessId,ExecutablePath,CommandLine
```

Only stop it when the command line includes `StockPulse-AI` or
`app/main.py`, for example:

```powershell
Stop-Process -Id <PID> -ErrorAction Stop
```

Do not run name-based bulk kills; unrelated applications may share Python or
Streamlit and must be left running.

## Stock Analysis

1. Choose **Stock Analysis** from the sidebar.
2. Select an exchange and search the curated company list by typing a company
   name or ticker. Or expand **Use a different provider ticker** to enter a
   Yahoo-compatible Indian ticker ending in `.NS` (NSE) or `.BO` (BSE), such as
   `RELIANCE.NS` or `TCS.NS`. A mapped Alpha Vantage BSE symbol uses `.BSE`.
3. Choose **Automatic**, **Yahoo Finance**, or (when configured and supported
   for that symbol) **Alpha Vantage**.
4. Choose a preset history range or set custom dates. Select a line or
   candlestick chart and optionally enable SMA 20 or SMA 50.

The page shows the provider and data treatment used for the displayed series.
Price history and volume are separate interactive charts. The latest daily bar
is not an intraday quote. If today's bar is still forming during an NSE
weekday session, the page marks it incomplete; no exchange holiday calendar
or official market-status feed is configured.

The local searchable directory currently contains nine curated companies,
each with a Yahoo symbol in both NSE (`.NS`) and BSE (`.BO`) form (18 entries).
It is a small convenience list, not a complete or official instrument master.
Symbols were checked for Yahoo daily-history availability during development;
availability can change and a listed symbol may still return no data. Company
names come from this curated directory, not from a real-time provider search.
Use the custom ticker field for other supported provider symbols.

## Market data providers

| Provider | Coverage in this app | Freshness and free limits | Key and licensing notes |
| --- | --- | --- | --- |
| Yahoo Finance via `yfinance` | Integrated; daily history for Yahoo-compatible NSE `.NS` and BSE `.BO` tickers. Used first in Automatic mode. | Historical daily bars; no guaranteed freshness or real-time quote. Requests may be rate-limited. | No key required. Yahoo's terms apply; use only for permitted personal/research purposes and do not assume public or commercial redistribution rights. |
| Alpha Vantage | Optional fallback, currently mapped only to `RELIANCE.BSE`; daily OHLCV only. Its values are unadjusted, and the app never merges them with Yahoo data. | Free daily endpoint returns compact history (up to 100 recent sessions). App conservatively limits requests to 25 per key per IST day. | API key required. Free access does not imply redistribution rights. Intraday/real-time availability is not assumed or integrated. |
| Finnhub | Investigated, not integrated. Its documentation provides symbol and candle APIs, but NSE/BSE daily-history availability under the free tier was not verified for this app. | No Indian-market freshness or free-tier allowance is claimed here. | A key and acceptance of Finnhub's terms would be required. No account was created and no key is needed by this app. |
| NSE/BSE public resources | Not integrated. Official market-data pages and permitted programmatic access/redistribution terms were not verified. | No freshness or free access is claimed. | No scraping, authentication bypass, or redistribution is used. Obtain and review current exchange terms before any integration or public deployment. |

Documentation reviewed:

- [Alpha Vantage API documentation](https://www.alphavantage.co/documentation/)
- [Finnhub Stock Symbols API](https://finnhub.io/docs/api/stock-symbols) and
  [pricing](https://finnhub.io/pricing)
- [Yahoo Terms of Service](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html)
- [NSE real-time data subscription information](https://www.nseindia.com/market-data/real-time-data-subscription)

Provider documentation and terms can change. Recheck them before relying on
provider availability or using data beyond private research. NSE public-data
terms could not be verified during this implementation.

### Configure Alpha Vantage (optional)

The Alpha Vantage option appears only when a key is available and the selected
instrument has an implemented Alpha Vantage symbol mapping. Set an environment
variable in PowerShell before starting Streamlit:

```powershell
$env:ALPHA_VANTAGE_API_KEY = "your-key"
& "E:\StockPulse-AI\launch.ps1"
```

Alternatively, create `.streamlit/secrets.toml` locally:

```toml
alpha_vantage_api_key = "your-key"
```

Do not commit either credential. `.env` and Streamlit's local secrets file are
ignored by Git. The app stores only a SHA-256 hash of the Alpha Vantage key in
its local SQLite quota database at `data/provider_usage.sqlite`; it does not
log or persist the raw key. The database is local and is excluded from Git.

## Data integrity and limitations

- Prices are historical/daily, not labeled live or real-time.
- Yahoo returns dividend/split-adjusted OHLC as requested by this app.
  Alpha Vantage's integrated daily series is unadjusted; the selected provider
  and treatment are shown in **Data source & quality**.
- Automatic mode tries Yahoo first. It may fall back to Alpha Vantage only
  when a key and symbol mapping are available; the page identifies the actual
  source and explains the fallback. Provider datasets are never combined.
- Missing prices are not fabricated. Invalid symbols, provider errors, rate
  limits and empty histories are reported rather than replaced with examples.
- Incomplete, non-positive, or internally inconsistent OHLC bars are discarded;
  missing or negative volume is left unavailable rather than replaced.
- Daily bars can be delayed, incomplete, corrected, or unavailable. There is
  no intraday quote, official market-status endpoint, or exchange holiday
  calendar.
- The curated list may have survivorship and coverage limitations. It is not
  an official NSE/BSE universe.

Historical market data is provided for educational and research purposes. It
may be delayed, incomplete, or subject to provider corrections. This
application does not provide investment advice.

## Run tests

```powershell
python -m pytest -q
```

Tests mock provider responses and do not require market-data credentials or a
working external market-data connection.

## Current navigation

- Dashboard (NIFTY 50, SENSEX and India VIX use historical Yahoo Finance bars)
- Stock Analysis
- Predictions (placeholder with risk disclaimer)
- Model Arena (placeholder)
- Portfolio (placeholder)
- Watchlist and Settings (placeholders)
