# test.py — full corrected file
# location: D:\Projects\Real_Projects\Automated Trading Bot\test.py

import asyncio
import logging
from unittest.mock import patch

from utils.logger import setup_logger
from core.execution_handler import ExecutionHandler
from core.signal_engine import Signal

setup_logger(log_level=logging.DEBUG)
logger = logging.getLogger("test")


async def run_tests():
    handler = ExecutionHandler()
    placed_calls = []

    # Reusable async mock for _place_order — BUY variant
    async def mock_place_buy(symbol, side):
        placed_calls.append((symbol, side))
        handler._last_signal[symbol] = Signal.BUY

    # Reusable async mock for _place_order — SELL variant
    async def mock_place_sell(symbol, side):
        placed_calls.append((symbol, side))
        handler._last_signal[symbol] = Signal.SELL

    # --- Test 1: BUY signal, no position, no open order → order placed ---
    placed_calls.clear()
    handler._last_signal["AAPL"] = None
    handler._place_order = mock_place_buy

    with patch.object(handler, "_has_open_position", return_value=False), \
         patch.object(handler, "_has_open_order",    return_value=False):
        await handler.execute("AAPL", Signal.BUY)

    assert len(placed_calls) == 1, "Expected 1 order placement"
    logger.info("Test 1 PASSED: BUY placed when flat")

    # --- Test 2: Duplicate BUY suppressed by in-memory cooldown ---
    placed_calls.clear()
    # _last_signal["AAPL"] is now Signal.BUY from Test 1

    with patch.object(handler, "_has_open_position", return_value=False), \
         patch.object(handler, "_has_open_order",    return_value=False):
        await handler.execute("AAPL", Signal.BUY)

    assert len(placed_calls) == 0, "Duplicate BUY should be suppressed"
    logger.info("Test 2 PASSED: Duplicate BUY suppressed")

    # --- Test 3: SELL signal but no position → skipped ---
    placed_calls.clear()
    handler._last_signal["AAPL"] = None
    handler._place_order = mock_place_sell

    with patch.object(handler, "_has_open_position", return_value=False), \
         patch.object(handler, "_has_open_order",    return_value=False):
        await handler.execute("AAPL", Signal.SELL)

    assert len(placed_calls) == 0, "SELL with no position should be skipped"
    logger.info("Test 3 PASSED: SELL skipped when flat")

    # --- Test 4: Open order exists → execution blocked ---
    placed_calls.clear()
    handler._last_signal["AAPL"] = None
    handler._place_order = mock_place_buy

    with patch.object(handler, "_has_open_position", return_value=True), \
         patch.object(handler, "_has_open_order",    return_value=True):
        await handler.execute("AAPL", Signal.BUY)

    assert len(placed_calls) == 0, "Open order guard should block execution"
    logger.info("Test 4 PASSED: Execution blocked by open order guard")

    # --- Test 5: SELL signal with open position → order placed ---
    placed_calls.clear()
    handler._last_signal["AAPL"] = None
    handler._place_order = mock_place_sell

    with patch.object(handler, "_has_open_position", return_value=True), \
         patch.object(handler, "_has_open_order",    return_value=False):
        await handler.execute("AAPL", Signal.SELL)

    assert len(placed_calls) == 1, "SELL should execute when position is open"
    logger.info("Test 5 PASSED: SELL placed when position exists")

    logger.info("\nAll ExecutionHandler tests passed.")


asyncio.run(run_tests())