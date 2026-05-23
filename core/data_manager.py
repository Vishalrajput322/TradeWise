import logging
from collections import deque
from datetime import datetime
from typing import Optional

import pandas as pd

from config.settings import settings

logger = logging.getLogger(__name__)


class DataManager:
    """
    Maintains a per-symbol rolling window of minute bars as a deque.
    Converts to DataFrame on demand for signal computation.

    Responsibilities:
    - Ingest raw bar dicts from StreamListener callback
    - Deduplicate bars by timestamp per symbol
    - Enforce rolling window size (maxlen)
    - Expose a clean DataFrame slice and a readiness gate to the signal engine

    Explicitly NOT responsible for:
    - Any signal logic
    - Any order logic
    - WebSocket connection management
    """

    # The canonical bar fields we care about - drop everything else
    BAR_FIELDS = ["symbol", "timestamp", "open", "high", "low", "close", "volume"]

    def __init__(self) -> None:
        self._windows: dict[str, deque] = {
            symbol: deque(maxlen=settings.rolling_window_size)
            for symbol in  settings.symbols
        }

        # Tracks last ingested timestamp per symbol for deduplication
        self._last_timestamp: dict[str, Optional[datetime]] = {
            symbol: None for symbol in settings.symbols
        }

        logger.info(f"DataManager initialized for symbols: {settings.symbols} with rolling window size: {settings.rolling_window_size}"
                    f"| Window size: {settings.rolling_window_size}")
        

    def ingest(self, row_bar: dict) -> None:
        """
        Entry point for raw bar dicts from StreamListener.
        Validates, deduplicates, and appends to the correct symbol window.

        Alpaca bar fields (raw):
            T  → message type ('b')
            S  → symbol
            t  → timestamp (ISO 8601 string)
            o  → open
            h  → high
            l  → low
            c  → close
            v  → volume
        """

        symbol = row_bar.get("S")  

        if symbol not in self._windows:
            logger.warning(f"Received bar for untracked symbol: {symbol}. Ignoring")
            return
        
        try:
            timestamp = pd.Timestamp(row_bar["t"])
        except (KeyError, ValueError) as e:
            logger.error(f"Failed to parse timestamp from bar: {row_bar} | Error: {e}")
            return
        

        # ----Deduplication guard-----

        last_ts = self._last_timestamp[symbol]
        if last_ts is not None and timestamp <= last_ts:
            logger.debug(
                f"Deduplicte/stale bar rejected | Symbol: {symbol} | "
                f"Bar ts: {timestamp} | Last ts: {last_ts}"
            )
            return
        
        bar = {
            "symbol":     symbol,
            "timestamp":  timestamp,
            "open":       float(row_bar.get("o", 0.0)),
            "high":       float(row_bar.get("h", 0.0)),
            "low":        float(row_bar.get("l", 0.0)), 
            "close":      float(row_bar.get("c", 0.0)),
            "volume":     int(row_bar.get("v", 0)),

        }

        self._windows[symbol].append(bar)
        self._last_timestamp[symbol] = timestamp

        logger.debug(
            f"Bar ingested | Symbol: {symbol} | Close: {bar['close']} | "
            f"Window depth: {len(self._windows[symbol])}/{settings.rolling_window_size}"
        )

    def get_window(self, symbol: str) -> pd.DataFrame:
        """
        Returns the current rolling window for a symbol as a DataFrame.
        DataFrame is indexed by timestamp, sorted ascending.

        Returns an empty DataFrame if the symbol is untracked or has no data.
        """
        if symbol not in self._windows:
            logger.warning(f"get_window() called for untracked symbol: {symbol}")
            return pd.DataFrame()

        window = self._windows[symbol]

        if not window:
            return pd.DataFrame(columns=self.BAR_FIELDS)

        df = pd.DataFrame(window)
        df.set_index("timestamp", inplace=True)
        df.sort_index(inplace=True)
        return df
    
    def is_ready(self, symbol: str) -> bool:
        """
        Returns True only when the window has enough bars for the
        slow MA to produce a valid (non-NaN) value.

        Gate this before every signal computation call.
        """
        depth = len(self._windows.get(symbol, []))
        ready = depth >= settings.slow_ma_period
        return ready

    def window_depth(self, symbol: str) -> int:
        """Convenience method for logging/debugging current window depth."""
        return len(self._windows.get(symbol, []))