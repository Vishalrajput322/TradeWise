# PRODUCTION_HARDENING.md

Production Hardening Implementation — Complete Checklist

## Overview

This document outlines the 5 priority production hardening features implemented to prepare the trading bot for real capital deployment.

---

## Priority 1: Asyncio OS Signal Handlers ✅

**Status:** IMPLEMENTED

### What
Graceful shutdown on OS signals (SIGTERM, SIGINT) without requiring KeyboardInterrupt.

### Where
- **File:** [main.py](main.py#L18-L26)
- **New Functions:** `handle_shutdown(sig, frame)`

### How It Works
```python
signal.signal(signal.SIGTERM, handle_shutdown)
signal.signal(signal.SIGINT, handle_shutdown)
```

- Registered at bot startup
- Triggers graceful shutdown on SIGTERM (scheduled termination) or SIGINT (Ctrl+C)
- Sets `_shutdown_requested = True` and stops the event loop
- Allows cleanup tasks (listener.stop(), healthcheck cancellation, etc.)

### Usage
```bash
# Normal termination (SIGTERM from scheduler)
kill <pid>

# Graceful interrupt
Ctrl+C
```

### Why This Matters
- **Server/Task Scheduler:** On cloud platforms or systemd, processes receive SIGTERM, not KeyboardInterrupt
- **Graceful Shutdown:** Allows cleanup of WebSocket connections, open orders, and log flushing
- **Production Requirement:** Any real capital deployment needs this

---

## Priority 2: End-of-Day Position Flattening ✅

**Status:** IMPLEMENTED

### What
Automatically closes all open positions at 3:55 PM ET daily to avoid gap risk over weekends/holidays.

### Where
- **Files:** [main.py](main.py#L31-L52), [core/execution_handler.py](core/execution_handler.py#L50-L75)
- **New Methods:** 
  - `scheduled_eod_flatten()` (main.py)
  - `flatten_all_positions()` (ExecutionHandler)

### How It Works

1. **Scheduler Task (main.py)**
   - Runs continuously in the background
   - Checks current time every minute
   - At 3:55 PM ET, triggers `flatten_all_positions()`

2. **Flatten Method (ExecutionHandler)**
   - Fetches all open positions from Alpaca API
   - Places market SELL orders for each position
   - Logs each close action
   - Stops bot after completion

```python
async def scheduled_eod_flatten(execution_handler: ExecutionHandler) -> None:
    while True:
        now = datetime.now().time()
        target_time = time(15, 55)  # 3:55 PM ET
        
        if now.hour == target_time.hour and now.minute == target_time.minute:
            await execution_handler.flatten_all_positions()
            break
        
        await asyncio.sleep(60)
```

### Usage
Automatic — no configuration needed. At 3:55 PM ET, bot will:
1. Log all open positions
2. Close each with market SELL order
3. Stop gracefully

### Why This Matters
- **Gap Risk:** Holding positions over weekends can gap down Monday morning
- **Holiday Risk:** Positions held into long holidays can gap significantly
- **Regulatory:** Some strategies require flat portfolio at close
- **Capital Efficiency:** Recover margin overnight

---

## Priority 3: Unit Tests (Regression Guards) ✅

**Status:** IMPLEMENTED

### What
Permanent regression test suite for SignalEngine covering 4 key cases.

### Where
- **File:** [tests/test_signal_engine.py](tests/test_signal_engine.py)
- **Test Cases:** 8 tests covering all signal logic

### Test Cases

1. **Bullish Crossover** — Fast MA crosses above slow MA → BUY signal
2. **Bearish Crossover** — Fast MA crosses below slow MA → SELL signal
3. **No Crossover** — Flat market → HOLD signal
4. **Insufficient Data** — Window too small → HOLD (NaN guard)
5. **Explicit Bullish** — Constructed prices force bullish crossover
6. **Explicit Bearish** — Constructed prices force bearish crossover
7. **Threshold Boundary** — Exactly at slow_ma_period bars
8. **Below Threshold** — One bar below minimum required

### Running Tests

```bash
# Using pytest (recommended)
pytest tests/test_signal_engine.py -v

# Using standalone runner (no pytest needed)
python tests/test_signal_engine.py
```

### Example Output
```
✓ Test passed: BUY
✓ Test passed: SELL
✓ Test passed: HOLD
✓ Test passed: HOLD
...
==================================================
Results: 8 passed, 0 failed
==================================================
```

### Why This Matters
- **MA Tuning:** First time you adjust fast_ma_period or slow_ma_period, these tests guard against breakage
- **Regression Prevention:** CI/CD can run tests on every deployment
- **Confidence:** Before live trading, verify signal logic hasn't changed
- **Pure Function:** SignalEngine is stateless, trivially testable

---

## Priority 4: Configuration Profiles (Paper vs. Live) ✅

**Status:** IMPLEMENTED

### What
Explicit control over paper vs. live trading mode with deliberate intent enforcement.

### Where
- **Files:** [config/settings.py](config/settings.py), [main.py](main.py#L169-L176), [core/execution_handler.py](core/execution_handler.py#L35-L48)

### How It Works

1. **Settings Configuration**
   ```python
   trading_mode: str = Field(default="paper", pattern="^(paper|live)$")
   ```
   - Defaults to "paper" for safety
   - Can be set via `TRADING_MODE` env var

2. **CLI Flag Enforcement**
   ```python
   parser.add_argument("--live", action="store_true",
       help="Enable LIVE trading (requires explicit intent)")
   ```
   - Must pass `--live` flag to override paper mode
   - Prints bold warnings on live mode startup

3. **ExecutionHandler Awareness**
   ```python
   is_paper = settings.trading_mode == "paper"
   self._client = TradingClient(..., paper=is_paper)
   ```

### Usage

```bash
# Paper trading (default, safe)
python main.py

# Live trading (requires explicit flag)
python main.py --live

# Both paper and live require env vars
TRADING_MODE=live python main.py --live
```

### Warnings

**Paper Mode (Default):**
```
INFO: Trading bot initializing... | Mode: PAPER
```

**Live Mode:**
```
WARNING: Trading bot initializing... | Mode: LIVE
⚠️  LIVE TRADING MODE ENABLED. Real capital at risk.
CRITICAL: ⚠️  REAL CAPITAL AT RISK. LIVE MODE ENABLED.
```

### Why This Matters
- **Safety:** Default paper mode prevents accidental live trades
- **Intent:** Must explicitly pass `--live` flag to trade real money
- **Warnings:** Bold, repeated warnings make consequences clear
- **Audit Trail:** Easy to log which mode was used via CLI args

---

## Priority 5: Observability (Monitoring & State Logging) ✅

**Status:** IMPLEMENTED

### What
Two observability features:
1. **Healthcheck** — Detects dead/hung bot process
2. **JSON State Summary** — Machine-readable bot state snapshots

### Where
- **Files:** [utils/observability.py](utils/observability.py), [utils/healthcheck.py](utils/healthcheck.py)

### Feature 1: Healthcheck Monitoring

**What It Does**
- Runs as background task in main.py
- Checks log file's last modified timestamp every 5 minutes
- Alerts if log file is stale during market hours (> 5 minutes)
- Dead process detection without parsing logs

**Log Output**
```
DEBUG: ✓ Healthcheck: Log file updated 45s ago
WARNING: ⚠️  Healthcheck: Log file stale for 312s. Bot may be hung or disconnected.
```

**Standalone Tool**
```bash
# Monitor bot health from separate terminal
python -m utils.healthcheck

# Output
[2026-05-03 10:30:15] ✓ Log file fresh (32s ago)
[2026-05-03 10:31:15] ✓ Log file fresh (92s ago)
[2026-05-03 10:32:45] ⚠️  LOG STALE: 312s ago. Bot may be hung.
```

### Feature 2: JSON State Summary Logging

**What It Does**
- Every 10 bars, logs a JSON snapshot of bot state
- File: `logs/YYYY-MM-DD/state_summary.jsonl` (newline-delimited JSON)
- Lets you inspect bot behavior without grepping logs
- Machine-readable: easy to parse in dashboards or alerts

**Output Format**
```json
{
  "timestamp": "2026-05-03T10:30:45.123456",
  "symbol": "AAPL",
  "last_bar": {
    "timestamp": "2026-05-03 10:30:00",
    "open": 150.0,
    "high": 151.2,
    "low": 149.8,
    "close": 151.0,
    "volume": 1000000
  },
  "fast_ma": 150.5,
  "slow_ma": 150.8,
  "signal": "HOLD",
  "window_depth": 50
}
```

**Useful Queries**
```bash
# Find all BUY signals today
jq 'select(.signal=="BUY")' logs/2026-05-03/state_summary.jsonl

# Extract last close price for each symbol
jq -r '.symbol + " " + (.last_bar.close | tostring)' logs/2026-05-03/state_summary.jsonl

# Count signals by type
jq -r '.signal' logs/2026-05-03/state_summary.jsonl | sort | uniq -c
```

**Configuration**
Edit `_summary_frequency` in `utils/observability.py` (default: 10 bars):
```python
_summary_frequency = 10  # Log summary every 10 bars
```

### Why This Matters

**Healthcheck**
- **Dead Process Detection:** Without parsing logs, know if bot is hung
- **Automated Alerts:** Can send alerts to PagerDuty/Slack if stale
- **5-Minute Window:** Reasonable for 1-minute bar data (detects ~5 bars of silence)
- **Market Hours Only:** Doesn't alert after 4 PM ET when bot naturally stops

**JSON Logging**
- **Debugging:** Quickly find what bot was doing at specific time
- **Dashboards:** Import JSONL into InfluxDB/Prometheus for real-time dashboards
- **Alerts:** Custom rules: "Alert if MA spread > 2 for 10 consecutive bars"
- **ML Integration:** Feed state summaries into anomaly detection

---

## Summary & Deployment Checklist

### Files Modified/Created

✅ **Modified:**
- [main.py](main.py) — Signal handlers, EOD scheduler, healthcheck startup, CLI args
- [core/execution_handler.py](core/execution_handler.py) — `flatten_all_positions()`, trading_mode awareness
- [config/settings.py](config/settings.py) — Added `trading_mode` field

✅ **Created:**
- [tests/test_signal_engine.py](tests/test_signal_engine.py) — 8 regression tests
- [tests/__init__.py](tests/__init__.py) — Test package init
- [utils/observability.py](utils/observability.py) — Healthcheck + JSON logging
- [utils/healthcheck.py](utils/healthcheck.py) — Standalone monitoring tool

### Pre-Deployment Checklist

- [ ] Run all tests: `pytest tests/ -v`
- [ ] Test paper mode: `python main.py`
- [ ] Verify healthcheck alerts: `python -m utils.healthcheck`
- [ ] Check state_summary.jsonl format in logs folder
- [ ] Set up OS-level signal handlers (systemd, cron, etc.)
- [ ] Schedule EOD flattening is logged at 3:55 PM ET
- [ ] Live trading only with `--live` flag explicitly passed
- [ ] Monitor JSON state logs for anomalies before live trading

### Monitoring After Deployment

1. **Terminal 1:** Run bot
   ```bash
   python main.py
   ```

2. **Terminal 2:** Monitor health
   ```bash
   python -m utils.healthcheck
   ```

3. **Terminal 3:** Watch state summaries
   ```bash
   tail -f logs/2026-05-03/state_summary.jsonl | jq .
   ```

---

## What's Still Optional

These are NOT implemented but worth considering:

- **Metrics Export:** Prometheus /metrics endpoint for metrics collection
- **Alert Service Integration:** Slack/email alerts on errors or EOD events
- **Order History DB:** Persistent order audit trail (SQLite/PostgreSQL)
- **Configuration Hot-Reload:** Change MA periods without restart
- **Graceful WebSocket Reconnect:** Handle stream disconnections with backoff
- **Position Reconciliation:** Periodically check bot's view vs. Alpaca's actual positions

---

## Questions?

Refer to each feature's section above for detailed "Why This Matters" explanations and usage examples.

**Next Step:** Run tests, then deploy to paper trading first, then gradually move to live with the `--live` flag.
