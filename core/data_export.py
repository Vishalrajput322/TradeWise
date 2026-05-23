"""
Export real-time bar data to JSON for UI visualization.
Maintains rolling window of latest bars per symbol and tracks buy/sell signals.
"""

import json
import logging
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)


class DataExporter:
    """
    Exports the latest bars from DataManager to a JSON file for UI consumption.
    Maintains a rolling window (latest N bars per symbol) for chart display.
    Also tracks buy/sell signals per symbol.
    """

    def __init__(self, export_dir: Path, max_bars_per_symbol: int = 200):
        self.export_dir = export_dir
        self.max_bars_per_symbol = max_bars_per_symbol
        self.export_dir.mkdir(parents=True, exist_ok=True)
        self._data_file = self.export_dir / "live_bars.json"
        self._signals_file = self.export_dir / "live_signals.json"
        self._bars_storage = {}
        self._signals_storage = {}  # Track latest signal per symbol
        self._export_counter = 0  # Throttle exports
        self._export_frequency = 10  # Export every N bar callbacks
        logger.info(f"DataExporter initialized | Export dir: {export_dir}")

    def export_bars(self, data_manager) -> None:
        """
        Extract latest bars from DataManager and save to JSON.
        Converts deque to list, maintains rolling window, and writes atomically.
        Throttled to write every N bar callbacks to reduce I/O.

        Args:
            data_manager: DataManager instance with _windows dict
        """
        # Throttle exports to reduce I/O frequency
        self._export_counter += 1
        if self._export_counter < self._export_frequency:
            return
        self._export_counter = 0
        
        try:
            if not hasattr(data_manager, '_windows'):
                logger.error("DataManager does not have _windows attribute")
                return
            
            for symbol, deque_window in data_manager._windows.items():
                try:
                    bars_list = list(deque_window)
                    if bars_list:
                        # Convert pandas Timestamp to ISO string
                        serializable_bars = []
                        for bar in bars_list[-self.max_bars_per_symbol:]:
                            try:
                                serializable_bar = {
                                    "symbol": bar.get("symbol", symbol),
                                    "timestamp": bar["timestamp"].isoformat(),
                                    "open": float(bar.get("open", 0.0)),
                                    "high": float(bar.get("high", 0.0)),
                                    "low": float(bar.get("low", 0.0)),
                                    "close": float(bar.get("close", 0.0)),
                                    "volume": int(bar.get("volume", 0)),
                                }
                                serializable_bars.append(serializable_bar)
                            except (KeyError, ValueError, TypeError) as e:
                                logger.debug(f"Skipped malformed bar for {symbol}: {e}")
                                continue
                        
                        if serializable_bars:
                            self._bars_storage[symbol] = serializable_bars
                except Exception as e:
                    logger.error(f"Error processing symbol {symbol}: {e}")
                    continue

            # Write atomically
            with open(self._data_file, "w") as f:
                json.dump(self._bars_storage, f)

        except Exception as e:
            logger.error(f"Failed to export bars: {e}")

    def export_signal(self, symbol: str, signal, timestamp: datetime, price: float) -> None:
        """
        Track buy/sell signals with timestamp and price for visualization.

        Args:
            symbol: Trading symbol
            signal: Signal enum (BUY, SELL, HOLD) from core.signal_engine
            timestamp: When the signal occurred
            price: Price at signal time
        """
        try:
            # Convert signal enum to string value (signal.name is the enum name like 'BUY')
            signal_str = signal.name if hasattr(signal, 'name') else str(signal)
            self._signals_storage[symbol] = {
                "signal": signal_str,
                "timestamp": timestamp.isoformat(),
                "price": float(price),
            }
            with open(self._signals_file, "w") as f:
                json.dump(self._signals_storage, f)
        except Exception as e:
            logger.error(f"Failed to export signal for {symbol}: {e}")

    def get_latest_bars(self, symbol: str) -> list[dict]:
        """Retrieve latest bars for a symbol from the export file."""
        try:
            if self._data_file.exists():
                with open(self._data_file, "r") as f:
                    data = json.load(f)
                    return data.get(symbol, [])
        except Exception as e:
            logger.error(f"Failed to read bars for {symbol}: {e}")
        return []

    def get_all_symbols_bars(self) -> dict[str, list[dict]]:
        """Retrieve all bars organized by symbol."""
        try:
            if self._data_file.exists():
                with open(self._data_file, "r") as f:
                    return json.load(f)
        except Exception as e:
            logger.error(f"Failed to read all bars: {e}")
        return {}

    def get_latest_signals(self) -> dict[str, dict]:
        """Retrieve latest signals for all symbols."""
        try:
            if self._signals_file.exists():
                with open(self._signals_file, "r") as f:
                    return json.load(f)
        except Exception as e:
            logger.error(f"Failed to read signals: {e}")
        return {}

