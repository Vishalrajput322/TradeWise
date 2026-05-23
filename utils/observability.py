# utils/observability.py

import asyncio
import logging
import json
import os
from pathlib import Path
from datetime import datetime
from typing import Optional

import pandas as pd

from core.signal_engine import Signal

logger = logging.getLogger(__name__)

# Counter to track state summary frequency
_bar_counter = 0
_summary_frequency = 10  # Log JSON summary every 10 bars


async def start_healthcheck() -> None:
    """
    Priority 5: Healthcheck monitoring
    
    Reads the log file's last modified timestamp and alerts if stale during market hours.
    Dead process detection: Logs should update at least every 5 minutes during market hours.
    """
    log_dir = Path("logs")
    
    while True:
        try:
            # Find the most recent log file (today's date folder)
            if not log_dir.exists():
                await asyncio.sleep(300)  # Check every 5 minutes
                continue
            
            # Get today's folder
            today = datetime.now().strftime("%Y-%m-%d")
            today_log = log_dir / today / "trading_bot.log"
            
            if today_log.exists():
                last_modified = datetime.fromtimestamp(today_log.stat().st_mtime)
                now = datetime.now()
                time_since_update = (now - last_modified).total_seconds()
                
                # Market hours: 9:30 AM - 4:00 PM ET (adjust for your timezone)
                if 9 <= now.hour <= 16:
                    if time_since_update > 300:  # 5 minutes
                        logger.warning(
                            f"⚠️  Healthcheck: Log file stale for {int(time_since_update)}s. "
                            f"Bot may be hung or disconnected."
                        )
                    else:
                        logger.debug(f"✓ Healthcheck: Log file updated {int(time_since_update)}s ago")
            
            await asyncio.sleep(300)  # Check every 5 minutes
        except Exception as e:
            logger.error(f"Healthcheck error: {e}")
            await asyncio.sleep(300)


async def log_state_summary(
    symbol: str,
    df: pd.DataFrame,
    signal: Signal,
    data_manager,
) -> None:
    """
    Priority 5: JSON state summary logging
    
    Every N bars, writes a JSON summary of bot state to a JSON log.
    Lets you inspect bot state without grepping logs:
    
    {
        "timestamp": "2026-05-03T10:30:45.123456",
        "symbol": "AAPL",
        "last_bar": {"open": 150.0, "high": 151.2, "low": 149.8, "close": 151.0, "volume": 1000000},
        "fast_ma": 150.5,
        "slow_ma": 150.8,
        "signal": "HOLD",
        "window_depth": 50
    }
    """
    global _bar_counter
    _bar_counter += 1
    
    if _bar_counter % _summary_frequency != 0:
        return
    
    try:
        # Get today's date
        today = datetime.now().strftime("%Y-%m-%d")
        json_log_dir = Path("logs") / today
        json_log_file = json_log_dir / "state_summary.jsonl"
        
        # Ensure directory exists
        json_log_dir.mkdir(parents=True, exist_ok=True)
        
        # Extract last bar info
        last_bar_idx = -1
        last_bar_row = df.iloc[last_bar_idx]
        
        last_bar = {
            "timestamp": str(last_bar_row.get("timestamp", "")),
            "open": float(last_bar_row.get("open", 0)),
            "high": float(last_bar_row.get("high", 0)),
            "low": float(last_bar_row.get("low", 0)),
            "close": float(last_bar_row.get("close", 0)),
            "volume": int(last_bar_row.get("volume", 0)),
        }
        
        # Calculate current MAs
        from config.settings import settings
        close = df["close"]
        fast_ma = close.rolling(window=settings.fast_ma_period).mean().iloc[-1]
        slow_ma = close.rolling(window=settings.slow_ma_period).mean().iloc[-1]
        
        # Build summary
        summary = {
            "timestamp": datetime.now().isoformat(),
            "symbol": symbol,
            "last_bar": last_bar,
            "fast_ma": float(fast_ma) if pd.notna(fast_ma) else None,
            "slow_ma": float(slow_ma) if pd.notna(slow_ma) else None,
            "signal": signal.name,
            "window_depth": len(df),
        }
        
        # Append to JSONL file
        with open(json_log_file, "a") as f:
            f.write(json.dumps(summary) + "\n")
        
        logger.debug(f"State summary logged for {symbol}: {signal.name}")
    
    except Exception as e:
        logger.error(f"State summary logging failed: {e}")
