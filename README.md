# StockPulse AI

StockPulse AI is an early-development project for Indian stock market
intelligence. The first milestone is a Streamlit dashboard shell with
placeholder navigation. **Market data, forecasts, and investment features are
not connected or available yet.**

This project is for learning and software development. It is not investment
advice.

## Requirements

- Python 3.10 or later
- Git

The starter app currently needs Streamlit and pytest. Data-science packages
will be added when the project reaches the milestones that use them.

## Set up on Windows

Open PowerShell in the project folder and create a virtual environment:

```powershell
python -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell prevents activation, use the venv's Python directly instead:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Install the requirements (when the environment is activated):

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Run the application

With the virtual environment activated:

```powershell
python -m streamlit run app/main.py
```

Streamlit prints a local URL (usually `http://localhost:8501`) to open in your
browser. The development server is configured to listen on this computer only.
Stop the app with `Ctrl+C` in the terminal.

## Run tests

With the virtual environment activated:

```powershell
python -m pytest
```

## Current navigation

- Dashboard
- Stock Analysis (placeholder)
- Predictions (placeholder, with a risk disclaimer)
- Model Arena (placeholder)
- Portfolio (placeholder)

No stock prices or predictions are fabricated or displayed.
