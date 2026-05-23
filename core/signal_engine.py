# core/signal_engine.py

import logging
from enum import Enum, auto

import pandas as pd
import numpy as np

from config.settings import settings

logger = logging.getLogger(__name__)


class Signal(Enum):
    BUY  = auto()
    SELL = auto()
    HOLD = auto()


class SignalEngine:
    """
    Pure stateless MA crossover signal generator.

    Takes a DataFrame window from DataManager and returns a typed Signal.

    Crossover logic:
        BUY  → fast MA crossed ABOVE slow MA between bar[-2] and bar[-1]
        SELL → fast MA crossed BELOW slow MA between bar[-2] and bar[-1]
        HOLD → no crossover occurred on the latest bar

    Explicitly NOT responsible for:
        - Maintaining any state between calls
        - Placing or managing orders
        - Knowing anything about positions
    """

    def __init__(self) -> None:
        self._fast_period = settings.fast_ma_period
        self._slow_period = settings.slow_ma_period
        logger.info(
            f"SignalEngine initialized | "
            f"Fast MA: {self._fast_period} | Slow MA: {self._slow_period}"
        )

    def compute(self, symbol: str, df: pd.DataFrame) -> Signal:
        """
        Compute the MA crossover signal for the latest bar in the window.

        Args:
            symbol: Ticker string — used only for log context.
            df:     Rolling window DataFrame from DataManager.get_window().
                    Must have at least slow_ma_period rows (enforced by
                    DataManager.is_ready() — caller's responsibility to gate).

        Returns:
            Signal enum value.
        """
        if len(df) < self._slow_period:
            logger.warning(
                f"{symbol} | compute() called with insufficient data "
                f"({len(df)} bars, need {self._slow_period}). Returning HOLD."
            )
            return Signal.HOLD

        # --- Compute rolling MAs on close prices ---
        close = df["close"]
        fast_ma = close.rolling(window=self._fast_period).mean()
        slow_ma = close.rolling(window=self._slow_period).mean()

        # We need the last two values of each MA to detect a crossover
        # iloc[-1] = current bar, iloc[-2] = previous bar
        fast_prev, fast_curr = fast_ma.iloc[-2], fast_ma.iloc[-1]
        slow_prev, slow_curr = slow_ma.iloc[-2], slow_ma.iloc[-1]

        # --- NaN guard ---
        if not all(np.isfinite([fast_prev, fast_curr, slow_prev, slow_curr])):
            logger.debug(
                f"{symbol} | MA values contain NaN — window not fully warmed up yet. "
                f"fast=({fast_prev:.4f}, {fast_curr:.4f}) "
                f"slow=({slow_prev:.4f}, {slow_curr:.4f})"
            )
            return Signal.HOLD

        # --- Crossover detection ---
        bullish_crossover = (fast_prev <= slow_prev) and (fast_curr > slow_curr)
        bearish_crossover = (fast_prev >= slow_prev) and (fast_curr < slow_curr)

        if bullish_crossover:
            signal = Signal.BUY
        elif bearish_crossover:
            signal = Signal.SELL
        else:
            signal = Signal.HOLD

        logger.info(
            f"{symbol} | Signal: {signal.name} | "
            f"Fast MA: {fast_curr:.4f} (prev: {fast_prev:.4f}) | "
            f"Slow MA: {slow_curr:.4f} (prev: {slow_prev:.4f})"
        )

        return signal