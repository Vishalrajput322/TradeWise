# utils/healthcheck.py

"""
Priority 5: Standalone healthcheck tool.

Monitors the trading bot's log file and alerts if stale.
Usage: python -m utils.healthcheck

Run this in a separate terminal or scheduled task to monitor bot health.
"""

import sys
import time
from pathlib import Path
from datetime import datetime

def check_bot_health(stale_threshold_seconds: int = 300) -> dict:
    """
    Check if the trading bot is still running and logging.
    
    Args:
        stale_threshold_seconds: Alert if log file older than this (default 5 min)
    
    Returns:
        {
            "healthy": bool,
            "status": str,
            "log_file": str,
            "last_modified": str,
            "age_seconds": int,
        }
    """
    today = datetime.now().strftime("%Y-%m-%d")
    log_file = Path("logs") / today / "trading_bot.log"
    
    if not log_file.exists():
        return {
            "healthy": False,
            "status": f"❌ Log file not found: {log_file}",
            "log_file": str(log_file),
            "last_modified": None,
            "age_seconds": None,
        }
    
    try:
        last_modified = datetime.fromtimestamp(log_file.stat().st_mtime)
        now = datetime.now()
        age_seconds = int((now - last_modified).total_seconds())
        
        # Check market hours: 9:30 AM - 4:00 PM ET
        is_market_hours = 9 <= now.hour <= 16 and now.weekday() < 5  # Mon-Fri
        
        if is_market_hours and age_seconds > stale_threshold_seconds:
            status = (
                f"⚠️  LOG STALE: {age_seconds}s ago "
                f"(threshold: {stale_threshold_seconds}s). "
                f"Bot may be hung or disconnected."
            )
            healthy = False
        else:
            status = f"✓ Log file fresh ({age_seconds}s ago)"
            healthy = True
        
        return {
            "healthy": healthy,
            "status": status,
            "log_file": str(log_file),
            "last_modified": last_modified.isoformat(),
            "age_seconds": age_seconds,
        }
    
    except Exception as e:
        return {
            "healthy": False,
            "status": f"❌ Error checking log: {e}",
            "log_file": str(log_file),
            "last_modified": None,
            "age_seconds": None,
        }


def main():
    """Continuous healthcheck monitor."""
    print("Starting trading bot healthcheck monitor...")
    print("(Press Ctrl+C to stop)\n")
    
    try:
        while True:
            result = check_bot_health()
            
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            status = result["status"]
            
            print(f"[{timestamp}] {status}")
            
            # Sleep 60 seconds before next check
            time.sleep(60)
    
    except KeyboardInterrupt:
        print("\nHealthcheck stopped.")
        sys.exit(0)


if __name__ == "__main__":
    main()
