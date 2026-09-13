# Quick Start Guide

A quick, step-by-step operational guide to starting and running the trading bot.

---

## 1. Prerequisites & Environment Setup

Make sure you are in the project root directory and activate the virtual environment:

### Windows (PowerShell)
```powershell
# Activate the existing virtual environment
.venv\Scripts\Activate.ps1

# (Optional) Verify dependencies are installed
pip install -r requirements.txt
```

---

## 2. Terminal 1: Start the Web Dashboard

In your first terminal, launch the FastAPI web server:

```powershell
.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

- Open your browser at: **[http://127.0.0.1:8000](http://127.0.0.1:8000)**
- Click **Register** to create an account (e.g. `user@example.com` / `Password@123`).
- Log in with your credentials.

---

## 3. Configure Zerodha Broker Connection

1. Go to your **[Zerodha Developer Console](https://developers.kite.trade)**.
2. In your app settings, configure the **Redirect URL**:
   ```
   http://127.0.0.1:8000/broker/callback
   ```
3. In the trading bot web dashboard, navigate to **Broker** (`/broker`):
   - Enter your **Zerodha Client ID** (e.g., `AB1234`).
   - Enter your **API Key** and **API Secret**.
   - Click **Save & Encrypt Credentials**.
4. Click **Authorize with Zerodha**:
   - Log in to your Zerodha account in the browser.
   - Once authorized, you will be redirected back with a green **VALID / READY TO TRADE** badge.

*(Note: Zerodha session tokens expire daily at 6:00 AM. You only need to click "Authorize" once per trading day).*

---

## 4. Terminal 2: Start the Market Runner Worker

In a **second terminal**, start the background market runner process:

```powershell
.venv\Scripts\python -m app.engine.worker
```

- The worker connects to Zerodha's live WebSocket ticker (`KiteTicker`).
- It streams real-time market ticks, evaluates strategy rules, and handles rebalances and exits.
- Keep this process running during market hours.

---

## 5. Create and Start a Strategy Run

1. In the web dashboard, click **Strategies** (`/strategies`).
2. Select the default template or click **New Template** to adjust parameters:
   - **Mode**: Choose `PAPER` (recommended for testing with live feeds) or `LIVE`.
   - **Quantity**: Lots $\times$ 50 (e.g. `50`).
   - **Target / SL**: e.g., Target `50` pts decay, Stop-Loss `25` pts.
3. Click **Create Run from Template**.
4. On the Run Detail page, click **Start Run**:
   - The bot fetches the live NIFTY 50 spot price and option chain quotes.
   - It submits initial protective hedges and short legs.
   - In **Paper Mode**, all simulated fills are written directly to your SQLite database at the latest real Zerodha market LTP.
5. Monitor live P&L, points decay, and trailing stops directly from the dashboard!

---

## 6. Stopping the System

- **To exit positions**: Click **Exit Position** on the Run Detail page.
- **To stop the web server**: Press `Ctrl + C` in Terminal 1.
- **To stop the worker**: Press `Ctrl + C` in Terminal 2.

