# core/stream_listener.py

import asyncio
import json
import logging
import random
from enum import Enum, auto
from typing import Awaitable, Callable

from websockets.client import connect, WebSocketClientProtocol
from websockets.exceptions import ConnectionClosed, WebSocketException

from config.settings import settings

logger = logging.getLogger(__name__)


class ConnectionState(Enum):
    DISCONNECTED = auto()
    CONNECTING = auto()
    CONNECTED = auto()
    RECONNECTING = auto()
    SHUTTING_DOWN = auto()


class StreamListener:
    """
    Resilient WebSocket client for Alpaca's market data stream.

    Responsibilities:
    - Authenticate and subscribe to minute bars for configured symbols
    - Maintain connection with exponential backoff reconnection
    - Parse raw messages and dispatch bar payloads to on_bar callback
    - Shut down cleanly on cancellation

    Explicitly NOT responsible for:
    - Any data processing or storage
    - Signal generation or order logic
    """

    MAX_RECONNECT_ATTEMPTS = 10
    BASE_BACKOFF_SECONDS = 1.0
    MAX_BACKOFF_SECONDS = 60.0

    def __init__(
        self,
        on_bar: Callable[[dict], Awaitable[None]],
    ) -> None:
        self._on_bar = on_bar
        self._state = ConnectionState.DISCONNECTED
        self._ws: WebSocketClientProtocol | None = None
        self._reconnect_attempt = 0

    @property
    def state(self) -> ConnectionState:
        return self._state
    
    async def _authenticate(self, ws: WebSocketClientProtocol) -> None:
        """Send auth payload and validate response."""
        auth_payload = {
            "action": "auth",
            "key": settings.alpaca_api_key,
            "secret": settings.alpaca_secret_key,
        }
        await ws.send(json.dumps(auth_payload))
        response = json.loads(await ws.recv())

        # Alpaca returns a list of message objects
        for msg in response:
            if msg.get("T") == "success" and msg.get("msg") == "connected":
                logger.info("WebSocket authenticated successfully.")
                return
            if msg.get("T") == "error":
                raise ConnectionError(
                    f"Auth failed: [{msg.get('code')}] {msg.get('msg')}"
                )

        raise ConnectionError(f"Unexpected auth response: {response}")

    async def _subscribe(self, ws: WebSocketClientProtocol) -> None:
        sub_payload = {
            "action": "subscribe",
            "bars": settings.symbols,
        }
        await ws.send(json.dumps(sub_payload))

        # Drain until we get the actual subscription confirmation
        # Alpaca may send buffered messages before the sub ACK
        async for raw in ws:
            messages = json.loads(raw)
            for msg in messages:
                if msg.get("T") == "subscription":
                    logger.info(f"Subscription confirmed for bars: {msg.get('bars', [])}")
                    return
                elif msg.get("T") == "error":
                    raise ConnectionError(
                        f"Subscription failed: [{msg.get('code')}] {msg.get('msg')}"
                )


    async def _receive_loop(self, ws: WebSocketClientProtocol) -> None:
        """
        Consume messages indefinitely until the connection drops.
        Dispatches bar payloads to the on_bar callback.
        """
        async for raw_message in ws:
            messages = json.loads(raw_message)

            for msg in messages:
                msg_type = msg.get("T")

                if msg_type == "b":  # minute bar
                    await self._on_bar(msg)

                elif msg_type == "error":
                    logger.error(
                        f"Stream error from server: [{msg.get('code')}] {msg.get('msg')}"
                    )

                elif msg_type in ("success", "subscription"):
                    # Informational — safe to ignore in the hot path
                    logger.debug(f"Stream info message: {msg}")

    def _compute_backoff(self) -> float:
        """
        Exponential backoff with full jitter.
        Jitter prevents thundering herd if multiple instances restart simultaneously.
        """
        exponential = self.BASE_BACKOFF_SECONDS * (2 ** self._reconnect_attempt)
        capped = min(exponential, self.MAX_BACKOFF_SECONDS)
        return random.uniform(0, capped)

    async def _connect_once(self) -> None:
        """Single connection attempt: connect → auth → subscribe → receive."""
        url = settings.alpaca_data_stream_url
        logger.info(f"Connecting to {url} (attempt {self._reconnect_attempt + 1})")

        async with connect(url) as ws:
            self._ws = ws
            self._state = ConnectionState.CONNECTED
            self._reconnect_attempt = 0  # reset on successful connect
            logger.info("WebSocket connection established.")

            await self._authenticate(ws)
            await self._subscribe(ws)
            await self._receive_loop(ws)  # blocks until connection drops

    async def run(self) -> None:
        """
        Main entry point. Runs the connection loop with reconnection logic.
        Call this as an asyncio task from main.py.
        """
        self._state = ConnectionState.CONNECTING

        while self._state != ConnectionState.SHUTTING_DOWN:
            try:
                await self._connect_once()

            except asyncio.CancelledError:
                logger.info("StreamListener received cancellation. Shutting down.")
                self._state = ConnectionState.SHUTTING_DOWN
                break

            except ConnectionError as e:
                # Auth failures are fatal — no point retrying with bad credentials
                logger.critical(f"Fatal connection error: {e}. Halting listener.")
                self._state = ConnectionState.SHUTTING_DOWN
                break

            except (ConnectionClosed, WebSocketException, OSError) as e:
                if self._reconnect_attempt >= self.MAX_RECONNECT_ATTEMPTS:
                    logger.critical(
                        f"Max reconnection attempts ({self.MAX_RECONNECT_ATTEMPTS}) "
                        f"reached. Giving up."
                    )
                    self._state = ConnectionState.SHUTTING_DOWN
                    break

                backoff = self._compute_backoff()
                self._state = ConnectionState.RECONNECTING
                logger.warning(
                    f"Connection lost: {e}. "
                    f"Reconnecting in {backoff:.2f}s "
                    f"(attempt {self._reconnect_attempt + 1}/{self.MAX_RECONNECT_ATTEMPTS})"
                )
                self._reconnect_attempt += 1
                await asyncio.sleep(backoff)

            except Exception as e:
                logger.exception(f"Unexpected error in stream listener: {e}")
                self._state = ConnectionState.SHUTTING_DOWN
                break

        logger.info("StreamListener has shut down.")

    async def stop(self) -> None:
        """Graceful shutdown — call this from your signal handlers in main.py."""
        self._state = ConnectionState.SHUTTING_DOWN
        if self._ws and not self._ws.closed:
            await self._ws.close()
            logger.info("WebSocket closed gracefully.")