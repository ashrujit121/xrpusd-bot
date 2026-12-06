# Delta Exchange India — XRPUSD Futures Trading Bot

An automated cryptocurrency perpetual futures trading bot built specifically for **Delta Exchange India** (`api.india.delta.exchange` & India Testnet `cdn-ind.testnet.deltaex.org`).

## Enforced Safety & Trading Rules
1. **Contract Lock (`XRPUSD` only):** Hard-validated in both `BotConfig` and `DeltaIndiaClient` — any attempt to query orders or place trades on another symbol raises `GuardrailViolation`.
2. **Long & Short Capability:** Trades both `buy` (Long) and `sell` (Short) directions based on trend, range structure, and sentiment.
3. **Strict Single-Trade Rule:** Never holds more than **1 active trade at a time** (checks all account open positions and open/pending entry orders before opening any new position).
4. **Leverage Hard-Capped at `<= 10x`:** Validates `1 <= leverage <= 10` in config, client, paper broker, and sets exchange leverage via `POST /v2/products/{product_id}/orders/leverage`.
5. **Global Market & Sentiment Engine:** Combines:
   - Crypto Fear & Greed Index (`api.alternative.me`)
   - Global Crypto Market Cap / Dominance / Volume (`CoinGecko` + `CoinPaprika` fallback)
   - Live Global Crypto, Fed/Macro & XRP News RSS Feeds (`CoinDesk`, `Cointelegraph XRP`, `Cointelegraph`, `Google News`, plus optional `CryptoPanic` & `Gemini`/`OpenAI` LLM scoring)
   - Live Delta India Derivatives Microstructure (`XRPUSD` & `BTCUSD` 24h momentum, `funding_rate`, `mark_basis`, and top-of-book imbalance)
6. **Win-Rate Optimization Architecture (`5m + 10m` Candles):**
   - **Multi-Timeframe Hierarchy (`5m` + `10m` + `1h` + `4h`):** Native `5m` entry candles paired with synthesized `10m` OHLCV confirmation candles (built cleanly from `5m` bars since Delta India API does not expose a native `10m` endpoint), gated by `1h` trend strength (`ADX >= 18`, Supertrend) and `4h` macro bias.
   - **Dual-Direction Pullback Sniper:** Enters both **Long** and **Short** only on `5m` pullbacks to EMA20 with RSI momentum turn & MACD alignment when `10m` + `1h` trends agree and global sentiment aligns.
   - **Fixed 2% Stop-Loss & 5% Take-Profit (`SL_TP_MODE=price`):** Sets Stop-Loss at `2.0%` from entry (`market_order` stop triggered on mark price) and places Take-Profit at `5.0%` from entry as a resting `reduce_only` **limit order** (`0.02%` maker commission, `2.5:1` reward-to-risk). Supports switching to leveraged margin ROE (`SL_TP_MODE=roe`) or ATR/RR (`STOP_LOSS_PCT=0`, `TAKE_PROFIT_PCT=0`).
   - **Risk Circuit Breakers:** Daily loss cap, post-loss cooldown, wide-spread guard, and stale-trade time exits.

---

## Setup

### 1. Create / Activate Virtual Environment
```powershell
cd C:\Users\ashrujit\.gemini\antigravity\scratch\delta-xrpusd-bot
.\.venv\Scripts\Activate.ps1
```
*(Dependencies are already installed inside `.venv`, or run `pip install -r requirements.txt`.)*

### 2. Configure Environment
Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```
Edit `.env`:
- Start with `TRADING_MODE=paper` (uses real Delta India prices & global sentiment, simulates fills locally).
- When ready for Delta Exchange India Testnet or Live:
  - Set `TRADING_MODE=testnet` or `TRADING_MODE=live`
  - Add your `DELTA_API_KEY` and `DELTA_API_SECRET`
  - Set `LEVERAGE=5` (must stay `<= 10`)

> Note on Delta Exchange India balances: Delta India accounts are funded in INR and mapped at `1 USD = ₹85`. The bot automatically reads `USD` margin or converts `INR / 85.0`.

---

## Commands

### Check Live Market, Global Sentiment & Positions
```powershell
python main.py status --mode paper
```

### Run Historical Backtest (Real Delta India Candles)
```powershell
python main.py backtest --days 30 --leverage 5 --balance 500
```

### Run One Cycle (Safe Verification)
```powershell
python main.py run --mode paper --once
```

### Run Continuously
```powershell
python main.py run --mode paper
# Or on Delta India Testnet:
python main.py run --mode testnet
# Or Live:
python main.py run --mode live
```

### Emergency Close Position
```powershell
python main.py close --mode paper
```

### Run Automated Test Suite
```powershell
pytest -v
```
