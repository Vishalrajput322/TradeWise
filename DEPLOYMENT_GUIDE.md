# DEPLOYMENT_GUIDE.md

# Production Deployment Guide

Quick reference for deploying the trading bot with all production hardening features.

## Prerequisites

- Python 3.10+
- Virtual environment activated: `. venv\Scripts\activate`
- `.env` file with Alpaca credentials:
  ```
  ALPACA_API_KEY=...
  ALPACA_SECRET_KEY=...
  ```

## One-Time Setup

### 1. Run Tests (Verify Signal Logic)

```bash
pytest tests/test_signal_engine.py -v
```

Expected output: `8 passed`

If any test fails, DO NOT deploy to live trading.

### 2. Verify Paper Mode Works

```bash
python main.py
```

Watch logs for:
- ✓ `Trading bot initializing... | Mode: PAPER`
- ✓ Stream connection established
- ✓ Bars received for subscribed symbols
- ✓ Signal computations working

Press `Ctrl+C` to stop after 30 seconds. Bot should shut down gracefully.

## Paper Trading Deployment

### Start Bot (Terminal 1)

```bash
python main.py
```

### Monitor Health (Terminal 2)

```bash
python -m utils.healthcheck
```

Healthcheck runs every 60 seconds:
- ✓ Green: Log file fresh (updated < 5 min ago)
- ⚠️ Yellow: Log file stale (> 5 min without update during market hours)

### Watch State Summaries (Terminal 3)

```bash
# On Windows PowerShell
tail -f logs/2026-05-03/state_summary.jsonl | ConvertFrom-Json | Format-List

# On bash/Linux
tail -f logs/2026-05-03/state_summary.jsonl | jq .
```

Each JSON line shows:
- Current symbol and signal (BUY/SELL/HOLD)
- Fast/Slow MA values
- Last bar OHLCV
- Window depth

## Transition to Live Trading

⚠️ **CRITICAL: Paper trading for at least 1 week before going live**

### Pre-Live Checklist

- [ ] Paper trading for 1+ week with real market data
- [ ] All signals logged correctly in state_summary.jsonl
- [ ] No unexpected errors in logs during market hours
- [ ] Healthcheck runs continuously without stale alerts
- [ ] Manual position flattening tested at 3:55 PM ET
- [ ] All team members aware of live trading
- [ ] Position sizing verified (order_qty in settings)
- [ ] Risk limits defined and monitored

### Deployment Steps

**Step 1: Set Environment Variable**

```bash
# PowerShell
$env:TRADING_MODE = "live"

# Bash/Linux
export TRADING_MODE=live
```

**Step 2: Start with --live Flag**

```bash
python main.py --live
```

⚠️ You will see:
```
WARNING: Trading bot initializing... | Mode: LIVE
⚠️  LIVE TRADING MODE ENABLED. Real capital at risk.
CRITICAL: ⚠️  REAL CAPITAL AT RISK. LIVE MODE ENABLED.
WARNING: ExecutionHandler initialized | LIVE TRADING
CRITICAL: ⚠️  REAL CAPITAL AT RISK. LIVE MODE ENABLED.
```

**Step 3: Verify Live Connectivity**

- Check first AAPL bar received and processed
- Verify state_summary.jsonl includes real Alpaca quotes
- Monitor orders are being placed in Alpaca dashboard

**Step 4: Enable Monitoring Stack**

In 3 separate terminals:

```bash
# Terminal 1: Bot
python main.py --live

# Terminal 2: Healthcheck
python -m utils.healthcheck

# Terminal 3: State monitor
tail -f logs/2026-05-03/state_summary.jsonl | jq .
```

## Daily Operations

### Every Morning (Before 9:30 AM ET)

1. Start bot: `python main.py` (or `--live` for live trading)
2. Start healthcheck in separate terminal
3. Verify first bar received within 30 seconds

### During Market Hours (9:30 AM - 4:00 PM ET)

1. Monitor healthcheck for staleness alerts
2. Watch state_summary.jsonl for signal activity
3. Check Alpaca dashboard for open positions
4. **No action needed** — EOD flattening automatic at 3:55 PM ET

### After 3:55 PM ET

1. Verify all positions closed (logged in bot output)
2. Check final state_summary.jsonl entry
3. Bot stops automatically after EOD flatten
4. Safe to close terminals

### End of Day

Bot automatically:
- ✓ Flattens all positions at 3:55 PM ET
- ✓ Logs position closes
- ✓ Stops event loop
- ✓ Closes connections

No manual intervention needed.

## Scheduled Deployment (Systemd/Cron)

### Systemd Service (Linux)

Create `/etc/systemd/system/trading-bot.service`:

```ini
[Unit]
Description=Automated Trading Bot
After=network.target

[Service]
Type=simple
User=trading
WorkingDirectory=/home/trading/bot
Environment="TRADING_MODE=live"
Environment="ALPACA_API_KEY=..."
Environment="ALPACA_SECRET_KEY=..."
ExecStart=/home/trading/bot/venv/bin/python main.py --live
Restart=on-failure
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
sudo systemctl enable trading-bot
sudo systemctl start trading-bot
sudo systemctl status trading-bot
```

View logs:
```bash
sudo journalctl -u trading-bot -f
```

### Cron Scheduled (Daily, Paper Mode)

Add to crontab:

```cron
# Start bot at 9:25 AM ET, runs until EOD flatten at 3:55 PM ET
25 9 * * 1-5 cd /home/trading/bot && /home/trading/bot/venv/bin/python main.py >> logs/bot.cron.log 2>&1
```

### Windows Task Scheduler

1. Create task: "Run program"
2. Program: `d:\bot\venv\Scripts\python.exe`
3. Arguments: `d:\bot\main.py`
4. Start time: 9:25 AM daily
5. Trigger: Weekdays only (Mon-Fri)

## Monitoring & Alerts

### Healthcheck Stale Alert

Set up external monitoring (e.g., Prometheus):

```bash
# Query healthcheck JSON API
curl http://localhost:8000/health
```

Or monitor log file timestamp:

```bash
# Alert if log not updated in 5 minutes (during market hours)
if [ $(( $(date +%s) - $(stat -c %Y logs/2026-05-03/trading_bot.log) )) -gt 300 ]; then
  alert "Trading bot appears hung"
fi
```

### State Summary Anomalies

Query JSON summaries for warnings:

```bash
# Find all SELL signals (potential drawdowns)
jq 'select(.signal=="SELL")' logs/*/state_summary.jsonl

# Alert if MA spread abnormal
jq 'select((.slow_ma - .fast_ma) > 2)' logs/*/state_summary.jsonl
```

## Troubleshooting

### Bot Exits Immediately

Check:
- `.env` file exists with credentials
- Python 3.10+: `python --version`
- Virtual environment active
- Network connectivity to Alpaca API

### Healthcheck Reports Stale

Check:
- Bot process still running: `ps aux | grep main.py`
- Log file permissions
- Disk space available
- OS signal handlers working: Try `kill -TERM <pid>` (should trigger shutdown)

### No Signals Generated

Check:
- State summary shows 0 window_depth (still warming up)
- Fast MA: 5 bars, Slow MA: 20 bars needed
- Wait 20+ bars before expecting signals
- Verify `fast_ma_period` and `slow_ma_period` in settings

### Wrong Trading Mode

Verify:
```bash
echo $TRADING_MODE  # Should be "live" if live
python main.py --help  # Check --live flag documentation
```

Reset to paper:
```bash
unset TRADING_MODE
python main.py  # Should show PAPER mode
```

## Disaster Recovery

### If Bot Hung (Healthcheck Reports > 5 Min Stale)

1. Identify process: `ps aux | grep main.py`
2. Graceful shutdown: `kill -TERM <pid>` (gives 10 sec to cleanup)
3. Force kill if needed: `kill -9 <pid>`
4. **Manually flatten positions** in Alpaca dashboard
5. Check logs for error message
6. Fix issue, restart

### If Positions Left Open After Crash

1. Log in to Alpaca dashboard
2. Manually close positions
3. Verify no duplicate orders from bot restart
4. Review logs for what went wrong
5. Do NOT restart bot in live mode until root cause found

### Backup Monitoring

Even with bot running, check Alpaca dashboard daily:
- Any unexpected positions?
- Any errors in order history?
- Margin levels normal?

Manual monitoring catches issues automation misses.

## Going Back to Paper

To safely switch back to paper trading:

```bash
# Unset live mode
unset TRADING_MODE

# Start in paper (safe default)
python main.py
```

Changes take effect on next run. Existing live positions NOT affected by mode switch in already-running bot.

---

## Support

Issues?

1. Check logs: `tail -f logs/$(date +%Y-%m-%d)/trading_bot.log`
2. Review state summaries: `jq . logs/$(date +%Y-%m-%d)/state_summary.jsonl`
3. Refer to [PRODUCTION_HARDENING.md](PRODUCTION_HARDENING.md) for feature details
4. Run tests: `pytest tests/ -v`
