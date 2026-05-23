"""
Live trading chart visualization tab for PyQt6.
Displays candlestick charts with MA overlays and buy/sell signals.
"""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd
import numpy as np
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QComboBox,
    QPushButton,
    QLabel,
)
from PyQt6.QtCore import QTimer
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from config.settings import settings


class ChartWidget(QWidget):
    """
    Live chart display with candlestick price action, MA overlays, and signal markers.
    """

    def __init__(self, export_dir: Path) -> None:
        super().__init__()
        self.export_dir = export_dir
        self.current_symbol = settings.symbols[0] if settings.symbols else "AAPL"
        self.data_file = export_dir / "live_bars.json"
        self.signals_file = export_dir / "live_signals.json"

        self._init_ui()
        self._setup_timer()

    def _init_ui(self) -> None:
        """Initialize UI components."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Control panel
        control_layout = QHBoxLayout()

        symbol_label = QLabel("Symbol:")
        symbol_label.setObjectName("controlLabel")
        self.symbol_combo = QComboBox()
        self.symbol_combo.setObjectName("symbolCombo")
        self.symbol_combo.addItems(settings.symbols)
        self.symbol_combo.currentTextChanged.connect(self._on_symbol_changed)

        refresh_btn = QPushButton("Refresh Chart")
        refresh_btn.setObjectName("refreshButton")
        refresh_btn.clicked.connect(self._update_chart)

        control_layout.addWidget(symbol_label)
        control_layout.addWidget(self.symbol_combo)
        control_layout.addStretch()
        control_layout.addWidget(refresh_btn)

        # Chart canvas
        self.figure = Figure(figsize=(12, 6), dpi=100)
        self.figure.patch.set_facecolor("#0C1022")
        self.canvas = FigureCanvas(self.figure)

        layout.addLayout(control_layout)
        layout.addWidget(self.canvas, stretch=1)

    def _setup_timer(self) -> None:
        """Setup auto-refresh timer."""
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_chart)
        self.timer.start(2000)  # Update every 2 seconds

    def _on_symbol_changed(self, symbol: str) -> None:
        """Handle symbol selection change."""
        self.current_symbol = symbol
        self._update_chart()

    def _update_chart(self) -> None:
        """Fetch data and redraw chart."""
        bars = self._load_bars(self.current_symbol)
        signals = self._load_signals()

        if not bars:
            self._draw_empty_chart()
            return

        self._draw_candlestick_chart(bars, signals.get(self.current_symbol))

    def _load_bars(self, symbol: str) -> list[dict]:
        """Load latest bars from JSON export."""
        try:
            if self.data_file.exists():
                with open(self.data_file, "r") as f:
                    data = json.load(f)
                    return data.get(symbol, [])
        except Exception:
            pass
        return []

    def _load_signals(self) -> dict:
        """Load latest signals from JSON export."""
        try:
            if self.signals_file.exists():
                with open(self.signals_file, "r") as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _draw_candlestick_chart(
        self, bars: list[dict], latest_signal: dict | None = None
    ) -> None:
        """Draw candlestick chart with MA overlays and signals."""
        self.figure.clear()
        ax = self.figure.add_subplot(111)

        df = pd.DataFrame(bars)
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df = df.sort_values("timestamp")

        x = np.arange(len(df))
        opens = df["open"].values
        highs = df["high"].values
        lows = df["low"].values
        closes = df["close"].values

        # Draw candlesticks
        width = 0.6
        for i in range(len(df)):
            color = "#20F7B6" if closes[i] >= opens[i] else "#FF2F92"
            # High-Low line
            ax.plot([i, i], [lows[i], highs[i]], color=color, linewidth=1, alpha=0.8)
            # Open-Close rectangle
            height = closes[i] - opens[i]
            ax.bar(i, height, width, bottom=opens[i], color=color, edgecolor=color, alpha=0.8)

        # Calculate and draw moving averages
        if len(df) >= settings.fast_ma_period:
            fast_ma = df["close"].rolling(window=settings.fast_ma_period).mean()
            ax.plot(x, fast_ma, color="#25F4EE", linewidth=2, label=f"Fast MA {settings.fast_ma_period}", alpha=0.8)

        if len(df) >= settings.slow_ma_period:
            slow_ma = df["close"].rolling(window=settings.slow_ma_period).mean()
            ax.plot(x, slow_ma, color="#FF2F92", linewidth=2, label=f"Slow MA {settings.slow_ma_period}", alpha=0.8)

        # Draw signal markers
        if latest_signal:
            signal_type = latest_signal.get("signal", "HOLD")
            signal_price = latest_signal.get("price", 0)
            if signal_type == "BUY":
                ax.scatter(len(df) - 1, signal_price, color="#20F7B6", s=300, marker="^", 
                          edgecolors="white", linewidths=2, zorder=5, label="BUY Signal")
            elif signal_type == "SELL":
                ax.scatter(len(df) - 1, signal_price, color="#FF2F92", s=300, marker="v", 
                          edgecolors="white", linewidths=2, zorder=5, label="SELL Signal")

        # Formatting
        ax.set_facecolor("#050711")
        ax.set_title(
            f"{self.current_symbol} | {settings.fast_ma_period}/{settings.slow_ma_period} MA Crossover Strategy",
            color="#EAF6FF",
            fontsize=12,
            fontweight="bold",
        )
        ax.set_xlabel("Time", color="#8EA7BD")
        ax.set_ylabel("Price (USD)", color="#8EA7BD")
        ax.tick_params(colors="#8EA7BD")
        ax.grid(True, alpha=0.2, color="#25F4EE")
        ax.legend(loc="upper left", framealpha=0.9, facecolor="#0C1022", edgecolor="#25F4EE")

        # Format x-axis timestamps
        if len(df) > 0:
            step = max(1, len(df) // 10)
            xticks = x[::step]
            xticklabels = [
                df.iloc[i]["timestamp"].strftime("%H:%M")
                for i in range(0, len(df), step)
            ]
            ax.set_xticks(xticks)
            ax.set_xticklabels(xticklabels, rotation=45)

        self.figure.tight_layout()
        self.canvas.draw()

    def _draw_empty_chart(self) -> None:
        """Draw empty chart placeholder."""
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        ax.set_facecolor("#050711")
        ax.text(
            0.5,
            0.5,
            "Waiting for data...",
            ha="center",
            va="center",
            color="#8EA7BD",
            fontsize=14,
            transform=ax.transAxes,
        )
        ax.set_xticks([])
        ax.set_yticks([])
        self.canvas.draw()
