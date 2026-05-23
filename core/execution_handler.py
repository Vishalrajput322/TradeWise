# core/execution_handler.py

import asyncio
import logging
from typing import Optional

from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce, QueryOrderStatus

from config.settings import settings
from core.signal_engine import Signal

logger = logging.getLogger(__name__)


class ExecutionHandler:
    """
    Wraps Alpaca's REST TradingClient with defensive execution logic.

    Responsibilities:
    - Validate signal against current positions and open orders
    - Place market orders for BUY and SELL (flatten) signals
    - Enforce in-memory cooldown to suppress duplicate signals
    - Log every decision — executed or skipped — with full context

    Explicitly NOT responsible for:
    - Generating signals
    - Managing WebSocket connection
    - Any data processing
    """

    def __init__(self) -> None:
        # Priority 4: Use trading_mode from settings (default paper)
        is_paper = settings.trading_mode == "paper"
        self._client = TradingClient(
            api_key=settings.alpaca_api_key,
            secret_key=settings.alpaca_secret_key,
            paper=is_paper,
        )
        # Tracks last EXECUTED signal per symbol — suppresses consecutive duplicates
        self._last_signal: dict[str, Optional[Signal]] = {
            symbol: None for symbol in settings.symbols
        }
        mode_str = "Paper trading" if is_paper else "LIVE TRADING"
        logger.warning(f"ExecutionHandler initialized | {mode_str}")
        if not is_paper:
            logger.critical("⚠️  REAL CAPITAL AT RISK. LIVE MODE ENABLED.")

    # -------------------------------------------------------------------------
    # Public API
    # -------------------------------------------------------------------------

    async def execute(self, symbol: str, signal: Signal) -> None:
        """
        Main entry point called from main.py on every BUY or SELL signal.

        Runs the full guard chain before touching the order API.
        All REST calls are offloaded to a thread to keep the event loop free.
        """
        logger.info(f"{symbol} | Received signal: {signal.name}")

        # --- Layer 1: In-memory duplicate guard ---
        if self._is_duplicate_signal(symbol, signal):
            logger.info(
                f"{symbol} | Duplicate signal suppressed "
                f"(last executed: {self._last_signal[symbol].name})"
            )
            return

        # --- Layer 2: Live position + open order checks ---
        try:
            has_position = await asyncio.to_thread(self._has_open_position, symbol)
            has_open_order = await asyncio.to_thread(self._has_open_order, symbol)
        except Exception as e:
            logger.error(
                f"{symbol} | Failed to fetch position/order state. "
                f"Skipping execution to be safe. Error: {e}"
            )
            return

        if has_open_order:
            logger.warning(
                f"{symbol} | Open order already exists. "
                f"Skipping to avoid duplicate fill."
            )
            return

        # --- Route to correct execution path ---
        if signal == Signal.BUY:
            await self._handle_buy(symbol, has_position)
        elif signal == Signal.SELL:
            await self._handle_sell(symbol, has_position)

    # -------------------------------------------------------------------------
    # Execution Paths
    # -------------------------------------------------------------------------

    async def _handle_buy(self, symbol: str, has_position: bool) -> None:
        """Execute a BUY only if we are currently flat."""
        if has_position:
            logger.info(
                f"{symbol} | BUY signal received but position already open. "
                f"Holding."
            )
            return

        logger.info(f"{symbol} | No position found. Placing BUY order.")
        await self._place_order(symbol, OrderSide.BUY)

    async def _handle_sell(self, symbol: str, has_position: bool) -> None:
        """Execute a SELL (flatten) only if we currently hold a position."""
        if not has_position:
            logger.info(
                f"{symbol} | SELL signal received but no position to close. "
                f"Skipping."
            )
            return

        logger.info(f"{symbol} | Position found. Placing SELL order to flatten.")
        await self._place_order(symbol, OrderSide.SELL)

    # -------------------------------------------------------------------------
    # Order Placement
    # -------------------------------------------------------------------------

    async def _place_order(self, symbol: str, side: OrderSide) -> None:
        """
        Constructs and submits a market order.
        Updates in-memory signal state only on confirmed submission.
        """
        order_request = MarketOrderRequest(
            symbol=symbol,
            qty=settings.order_qty,
            side=side,
            time_in_force=TimeInForce.DAY,
        )

        try:
            order = await asyncio.to_thread(
                self._client.submit_order, order_request
            )
            # Update cooldown state only after confirmed submission
            signal_placed = Signal.BUY if side == OrderSide.BUY else Signal.SELL
            self._last_signal[symbol] = signal_placed

            logger.info(
                f"{symbol} | Order submitted successfully | "
                f"ID: {order.id} | "
                f"Side: {side.value} | "
                f"Qty: {settings.order_qty} | "
                f"Status: {order.status}"
            )

        except Exception as e:
            logger.error(
                f"{symbol} | Order submission failed | "
                f"Side: {side.value} | Error: {e}"
            )

    # -------------------------------------------------------------------------
    # State Query Helpers — run via asyncio.to_thread()
    # -------------------------------------------------------------------------

    def _has_open_position(self, symbol: str) -> bool:
        """
        Synchronous. Queries Alpaca for a current position in this symbol.
        Returns True if a non-zero position exists.
        """
        try:
            position = self._client.get_open_position(symbol)
            qty = float(position.qty)
            logger.debug(f"{symbol} | Open position found: {qty} shares")
            return qty != 0
        except Exception:
            # Alpaca raises an exception (not returns None) when no position exists
            logger.debug(f"{symbol} | No open position found.")
            return False

    def _has_open_order(self, symbol: str) -> bool:
        """
        Synchronous. Checks for any pending/open orders for this symbol.
        Returns True if at least one open order exists.
        """
        try:
            from alpaca.trading.requests import GetOrdersRequest
            request = GetOrdersRequest(
                status=QueryOrderStatus.OPEN,
                symbol=symbol,
            )
            open_orders = self._client.get_orders(request)
            has_orders = len(open_orders) > 0
            if has_orders:
                logger.debug(
                    f"{symbol} | {len(open_orders)} open order(s) found."
                )
            return has_orders
        except Exception as e:
            logger.error(f"{symbol} | Failed to fetch open orders: {e}")
            # Fail safe — assume there IS an open order to prevent duplicates
            return True

    # -------------------------------------------------------------------------
    # Guard Helpers
    # -------------------------------------------------------------------------
    # Public API
    # -------------------------------------------------------------------------

    async def flatten_all_positions(self) -> None:
        """
        Priority 2: End-of-Day Position Flattening
        
        Market-sells every open position.
        Call this at 3:55 PM ET daily to avoid gap risk over weekends/holidays.
        """
        try:
            positions = await asyncio.to_thread(self._client.get_all_positions)
            if not positions:
                logger.info("EOD flatten: No open positions to close.")
                return
            
            logger.warning(f"EOD flatten: Closing {len(positions)} position(s)...")
            for position in positions:
                symbol = position.symbol
                qty = float(position.qty)
                if qty != 0:
                    logger.info(f"EOD flatten: closing {symbol} qty={qty}")
                    await self._place_order(symbol, OrderSide.SELL)
            
            logger.info("EOD flatten: All positions closed.")
        except Exception as e:
            logger.error(f"EOD flatten failed: {e}")

    # -------------------------------------------------------------------------

    def _is_duplicate_signal(self, symbol: str, signal: Signal) -> bool:
        """
        Returns True if this signal matches the last successfully
        executed signal for this symbol.
        """
        return self._last_signal.get(symbol) == signal