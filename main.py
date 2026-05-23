# main.py — full updated file with production hardening

import asyncio
import logging
import signal
import sys
import argparse
from datetime import datetime, time
from pathlib import Path

from config.settings import settings
from core.data_manager import DataManager
from core.data_export import DataExporter
from core.execution_handler import ExecutionHandler
from core.signal_engine import Signal, SignalEngine
from core.stream_listener import StreamListener
from utils.logger import setup_logger
from utils.observability import start_healthcheck, log_state_summary

logger = None
_loop = None
_shutdown_requested = False


def handle_shutdown(sig, frame):
    """OS signal handler for graceful shutdown (SIGTERM, SIGINT)."""
    global _shutdown_requested
    _shutdown_requested = True
    logger.info(f"OS signal {sig} received. Initiating graceful shutdown...")
    if _loop:
        _loop.call_soon_threadsafe(_loop.stop)


async def scheduled_eod_flatten(execution_handler: ExecutionHandler) -> None:
    """
    Runs every minute during market hours to check if it's 3:55 PM ET.
    If so, flattens all positions and stops the bot.
    """
    while True:
        try:
            now = datetime.now().time()
            # 3:55 PM ET = 15:55
            target_time = time(15, 55)
            
            if now.hour == target_time.hour and now.minute == target_time.minute:
                logger.warning("EOD window reached (3:55 PM ET). Flattening all positions...")
                await execution_handler.flatten_all_positions()
                logger.info("EOD flatten complete. Stopping bot.")
                global _shutdown_requested
                _shutdown_requested = True
                if _loop:
                    _loop.call_soon_threadsafe(_loop.stop)
                break
            
            await asyncio.sleep(60)  # Check every minute
        except Exception as e:
            logger.error(f"EOD scheduler error: {e}")
            await asyncio.sleep(60)


async def main() -> None:
    global logger, _loop
    _loop = asyncio.get_event_loop()
    
    setup_logger(
        log_level=getattr(logging, settings.log_level.upper(), logging.INFO),
        log_file=settings.log_file,
    )

    logger = logging.getLogger(__name__)
    
    # Log trading mode at startup
    logger.info(f"Trading bot initializing... | Mode: {settings.trading_mode.upper()}")
    if settings.trading_mode == "live":
        logger.warning("⚠️  LIVE TRADING MODE ENABLED. Real capital at risk.")
    
    logger.info(f"Symbols: {settings.symbols}")
    logger.info(
        f"Strategy: Fast MA={settings.fast_ma_period} "
        f"| Slow MA={settings.slow_ma_period} "
        f"| Window={settings.rolling_window_size}"
    )

    # Priority 1: Register OS signal handlers for graceful shutdown
    signal.signal(signal.SIGTERM, handle_shutdown)
    signal.signal(signal.SIGINT, handle_shutdown)
    logger.info("OS signal handlers registered (SIGTERM, SIGINT)")

    data_manager    = DataManager()
    signal_engine   = SignalEngine()
    execution_handler = ExecutionHandler()
    
    # Initialize data exporter for UI charts (uses logs directory)
    today = datetime.now().strftime("%Y-%m-%d")
    export_dir = Path("logs") / today
    data_exporter   = DataExporter(export_dir=export_dir)

    # Priority 5: Start healthcheck monitoring
    healthcheck_task = asyncio.create_task(start_healthcheck())
    logger.info("Healthcheck monitoring started")

    async def on_bar(raw_bar: dict) -> None:
        symbol = raw_bar.get("S")
        data_manager.ingest(raw_bar)

        if not data_manager.is_ready(symbol):
            depth = data_manager.window_depth(symbol)
            logger.debug(
                f"{symbol} | Warming up "
                f"({depth}/{settings.slow_ma_period} bars needed)"
            )
            return

        df     = data_manager.get_window(symbol)
        signal = signal_engine.compute(symbol, df)

        # Export signal if it's a buy/sell (not HOLD)
        if signal in (Signal.BUY, Signal.SELL):
            close_price = df.iloc[-1]['close']
            timestamp = df.iloc[-1]['timestamp']
            data_exporter.export_signal(symbol, signal, timestamp, close_price)
            await execution_handler.execute(symbol, signal)
        
        # Priority 5: Log state summary periodically
        await log_state_summary(symbol, df, signal, data_manager)
        
        # Export bars for UI visualization
        data_exporter.export_bars(data_manager)

    listener = StreamListener(on_bar=on_bar)
    
    # Priority 2: Schedule EOD position flattening (3:55 PM ET daily)
    eod_task = asyncio.create_task(scheduled_eod_flatten(execution_handler))

    try:
        await listener.run()
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received.")
    except Exception as e:
        logger.error(f"Unexpected error in main loop: {e}")
    finally:
        logger.info("Shutting down bot...")
        await listener.stop()
        
        # Cancel background tasks
        healthcheck_task.cancel()
        eod_task.cancel()
        
        try:
            await asyncio.gather(healthcheck_task, eod_task, return_exceptions=True)
        except:
            pass
        
        logger.info("Bot shutdown complete.")


if __name__ == "__main__":
    parser =  -argparse.ArgumentParser(description="Automated Trading Bot")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Enable LIVE trading (requires explicit intent). Default is PAPER trading."
    )
    args = parser.parse_args()
    
    # Priority 4: Enforce deliberate intent for live trading
    if args.live:
        import os
        os.environ["TRADING_MODE"] = "live"
        settings.trading_mode = "live"
    
    asyncio.run(main())