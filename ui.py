import subprocess
import sys
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QTextCursor
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config.settings import settings
from core.market_hours import EOD_FLATTEN, describe_session, format_duration
from ui_charts import ChartWidget


ROOT = Path(__file__).resolve().parent


class CyberCard(QFrame):
    def __init__(self, title: str, value: str = "", accent: str = "cyan") -> None:
        super().__init__()
        self.setObjectName("card")
        self.title_label = QLabel(title.upper())
        self.title_label.setObjectName("cardTitle")
        self.value_label = QLabel(value)
        self.value_label.setObjectName(f"{accent}Value")
        self.value_label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(8)
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)


class TradingBotWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.bot_process: subprocess.Popen | None = None
        self.last_log_size = 0

        self.setWindowTitle("Neon Quant Console")
        self.setMinimumSize(1400, 900)

        # Create tab widget
        tabs = QTabWidget()
        tabs.setObjectName("mainTabs")

        # Console tab
        console_widget = QWidget()
        console_layout = QVBoxLayout(console_widget)
        console_layout.setContentsMargins(28, 24, 28, 24)
        console_layout.setSpacing(18)

        console_layout.addLayout(self._build_header())
        console_layout.addLayout(self._build_cards())
        console_layout.addWidget(self._build_controls())
        console_layout.addWidget(self._build_log_panel(), stretch=1)

        tabs.addTab(console_widget, "📊 Console")

        # Charts tab
        self.chart_widget = ChartWidget(export_dir=ROOT / "logs")
        tabs.addTab(self.chart_widget, "📈 Live Charts")

        self.setCentralWidget(tabs)
        self.setStyleSheet(self._stylesheet())

        self.session_timer = QTimer(self)
        self.session_timer.timeout.connect(self.refresh_session)
        self.session_timer.start(1000)

        self.log_timer = QTimer(self)
        self.log_timer.timeout.connect(self.refresh_logs)
        self.log_timer.start(2000)

        self.refresh_session()
        self.refresh_logs()

    def _build_header(self) -> QHBoxLayout:
        header = QHBoxLayout()

        title_block = QVBoxLayout()
        eyebrow = QLabel("ALPACA AUTOMATED TRADING BOT")
        eyebrow.setObjectName("eyebrow")
        title = QLabel("Neon Quant Console")
        title.setObjectName("title")
        subtitle = QLabel("Paper-first execution dashboard with live market-session timing.")
        subtitle.setObjectName("subtitle")
        title_block.addWidget(eyebrow)
        title_block.addWidget(title)
        title_block.addWidget(subtitle)

        self.process_badge = QLabel("BOT OFFLINE")
        self.process_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.process_badge.setObjectName("offlineBadge")

        header.addLayout(title_block, stretch=1)
        header.addWidget(self.process_badge)
        return header

    def _build_cards(self) -> QGridLayout:
        cards = QGridLayout()
        cards.setSpacing(14)

        self.market_status = CyberCard("Market Status", accent="cyan")
        self.countdown = CyberCard("Countdown", accent="magenta")
        self.hours = CyberCard("Trading Hours", "Mon-Fri, 9:30 AM - 4:00 PM ET", "green")
        self.clock = CyberCard("New York Time", accent="cyan")
        self.mode = CyberCard("Mode", settings.trading_mode.upper(), "magenta")
        self.symbols = CyberCard("Symbols", ", ".join(settings.symbols), "green")

        cards.addWidget(self.market_status, 0, 0)
        cards.addWidget(self.countdown, 0, 1)
        cards.addWidget(self.hours, 0, 2)
        cards.addWidget(self.clock, 1, 0)
        cards.addWidget(self.mode, 1, 1)
        cards.addWidget(self.symbols, 1, 2)

        self.session_progress = QProgressBar()
        self.session_progress.setTextVisible(True)
        self.session_progress.setObjectName("sessionProgress")
        cards.addWidget(self.session_progress, 2, 0, 1, 3)
        return cards

    def _build_controls(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("controlPanel")
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(12)

        self.start_button = QPushButton("START BOT")
        self.start_button.setObjectName("startButton")
        self.start_button.clicked.connect(self.start_bot)

        self.stop_button = QPushButton("STOP BOT")
        self.stop_button.setObjectName("stopButton")
        self.stop_button.clicked.connect(self.stop_bot)
        self.stop_button.setEnabled(False)

        self.live_checkbox = QCheckBox("Enable live mode")
        self.live_checkbox.setObjectName("liveCheck")

        self.strategy_label = QLabel(
            f"Fast MA {settings.fast_ma_period} / Slow MA {settings.slow_ma_period} / "
            f"Qty {settings.order_qty}"
        )
        self.strategy_label.setObjectName("strategy")

        layout.addWidget(self.start_button)
        layout.addWidget(self.stop_button)
        layout.addWidget(self.live_checkbox)
        layout.addStretch(1)
        layout.addWidget(self.strategy_label)
        return panel

    def _build_log_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("logPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        top = QHBoxLayout()
        label = QLabel("LIVE LOG STREAM")
        label.setObjectName("panelTitle")
        self.log_path_label = QLabel(str(self._today_log_path()))
        self.log_path_label.setObjectName("logPath")
        top.addWidget(label)
        top.addStretch(1)
        top.addWidget(self.log_path_label)

        self.logs = QTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setObjectName("logs")
        self.logs.setFont(QFont("Consolas", 10))

        layout.addLayout(top)
        layout.addWidget(self.logs)
        return panel

    def refresh_session(self) -> None:
        session = describe_session()
        now_text = session.now_et.strftime("%a, %b %d  %I:%M:%S %p ET")
        self.clock.value_label.setText(now_text)

        if session.is_open:
            self.market_status.value_label.setText("OPEN")
            self.countdown.title_label.setText("CLOSES IN")
            self.countdown.value_label.setText(format_duration(session.seconds_to_close))
            self.session_progress.setValue(session.progress_percent)
            self.session_progress.setFormat(f"Regular session active - {session.progress_percent}% complete")
        else:
            self.market_status.value_label.setText("CLOSED")
            self.countdown.title_label.setText("OPENS IN")
            self.countdown.value_label.setText(format_duration(session.seconds_to_open))
            self.session_progress.setValue(0)
            next_open = session.next_open.strftime("%a %b %d, %I:%M %p ET")
            self.session_progress.setFormat(f"Next open: {next_open}")

        flatten_text = EOD_FLATTEN.strftime("%I:%M %p ET").lstrip("0")
        self.hours.value_label.setText(
            f"Regular session: 9:30 AM - 4:00 PM ET\nEOD flatten target: {flatten_text}"
        )
        self._refresh_process_badge()

    def refresh_logs(self) -> None:
        path = self._today_log_path()
        self.log_path_label.setText(str(path))
        if not path.exists():
            if not self.logs.toPlainText():
                self.logs.setPlainText("No log file for today yet. Start the bot to begin streaming logs.")
            return

        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            self.logs.setPlainText(f"Unable to read log file: {exc}")
            return

        if len(text) != self.last_log_size:
            self.logs.setPlainText(text[-16000:])
            self.logs.moveCursor(QTextCursor.MoveOperation.End)
            self.last_log_size = len(text)

    def start_bot(self) -> None:
        if self.bot_process and self.bot_process.poll() is None:
            return

        command = [sys.executable, str(ROOT / "main.py")]
        if self.live_checkbox.isChecked():
            confirmation = QMessageBox.question(
                self,
                "Confirm Live Trading",
                "Live mode can place real orders. Start with --live?",
            )
            if confirmation != QMessageBox.StandardButton.Yes:
                return
            command.append("--live")

        self.bot_process = subprocess.Popen(
            command,
            cwd=str(ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.live_checkbox.setEnabled(False)
        self._refresh_process_badge()

    def stop_bot(self) -> None:
        if not self.bot_process or self.bot_process.poll() is not None:
            self._set_stopped()
            return

        self.bot_process.terminate()
        try:
            self.bot_process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.bot_process.kill()
            self.bot_process.wait(timeout=5)
        self._set_stopped()

    def closeEvent(self, event) -> None:
        if self.bot_process and self.bot_process.poll() is None:
            self.stop_bot()
        event.accept()

    def _set_stopped(self) -> None:
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.live_checkbox.setEnabled(True)
        self._refresh_process_badge()

    def _refresh_process_badge(self) -> None:
        running = self.bot_process is not None and self.bot_process.poll() is None
        if running:
            self.process_badge.setText("BOT ONLINE")
            self.process_badge.setObjectName("onlineBadge")
            self.start_button.setEnabled(False)
            self.stop_button.setEnabled(True)
        else:
            self.process_badge.setText("BOT OFFLINE")
            self.process_badge.setObjectName("offlineBadge")
            self.start_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            self.live_checkbox.setEnabled(True)
        self.process_badge.style().unpolish(self.process_badge)
        self.process_badge.style().polish(self.process_badge)

    @staticmethod
    def _today_log_path() -> Path:
        today = datetime.now().strftime("%Y-%m-%d")
        return ROOT / "logs" / today / "trading_bot.log"

    @staticmethod
    def _stylesheet() -> str:
        return """
        QWidget#root {
            background: #070914;
            color: #EAF6FF;
        }
        QWidget {
            background: #070914;
            color: #EAF6FF;
        }
        QLabel {
            color: #EAF6FF;
            letter-spacing: 0px;
        }
        #eyebrow {
            color: #25F4EE;
            font-size: 12px;
            font-weight: 700;
        }
        #title {
            color: #FFFFFF;
            font-size: 40px;
            font-weight: 900;
        }
        #subtitle {
            color: #8EA7BD;
            font-size: 14px;
        }
        #onlineBadge, #offlineBadge {
            border-radius: 8px;
            font-weight: 900;
            padding: 12px 18px;
            min-width: 130px;
        }
        #onlineBadge {
            color: #04100E;
            background: #20F7B6;
            border: 1px solid #84FFE0;
        }
        #offlineBadge {
            color: #FFEEF8;
            background: #391329;
            border: 1px solid #FF2F92;
        }
        #card, #controlPanel, #logPanel {
            background: #0C1022;
            border: 1px solid #1F3350;
            border-radius: 8px;
        }
        #card:hover, #controlPanel:hover, #logPanel:hover {
            border-color: #25F4EE;
        }
        #cardTitle, #panelTitle {
            color: #7189A1;
            font-size: 12px;
            font-weight: 800;
        }
        #cyanValue {
            color: #25F4EE;
            font-size: 26px;
            font-weight: 900;
        }
        #magentaValue {
            color: #FF2F92;
            font-size: 26px;
            font-weight: 900;
        }
        #greenValue {
            color: #20F7B6;
            font-size: 20px;
            font-weight: 800;
        }
        QPushButton {
            border-radius: 8px;
            padding: 12px 18px;
            font-weight: 900;
            color: #FFFFFF;
        }
        QPushButton:disabled {
            color: #647286;
            background: #151A2C;
            border: 1px solid #27314D;
        }
        #startButton {
            background: #076E63;
            border: 1px solid #25F4EE;
        }
        #startButton:hover {
            background: #0A9384;
        }
        #stopButton {
            background: #6E123F;
            border: 1px solid #FF2F92;
        }
        #stopButton:hover {
            background: #9E1A5A;
        }
        #liveCheck {
            color: #FFBEDC;
            font-weight: 800;
            padding-left: 10px;
        }
        #strategy, #logPath {
            color: #8EA7BD;
            font-weight: 700;
        }
        #sessionProgress {
            min-height: 24px;
            border-radius: 8px;
            background: #11182A;
            border: 1px solid #1F3350;
            color: #EAF6FF;
            font-weight: 800;
            text-align: center;
        }
        #sessionProgress::chunk {
            border-radius: 6px;
            background: #25F4EE;
        }
        #logs {
            background: #050711;
            border: 1px solid #1F3350;
            border-radius: 8px;
            color: #D9F9FF;
            selection-background-color: #FF2F92;
        }
        QScrollBar:vertical {
            background: #0C1022;
            width: 12px;
        }
        QScrollBar::handle:vertical {
            background: #25F4EE;
            border-radius: 6px;
        }
        QTabWidget::pane {
            border: 1px solid #1F3350;
            background: #070914;
        }
        QTabBar::tab {
            background: #0C1022;
            color: #8EA7BD;
            padding: 8px 20px;
            border: 1px solid #1F3350;
            margin-right: 2px;
            font-weight: 700;
        }
        QTabBar::tab:selected {
            background: #1F3350;
            color: #25F4EE;
            border-bottom: 3px solid #25F4EE;
        }
        QTabBar::tab:hover {
            background: #152238;
            color: #EAF6FF;
        }
        #symbolCombo {
            background: #0C1022;
            color: #EAF6FF;
            border: 1px solid #1F3350;
            border-radius: 4px;
            padding: 6px 10px;
            font-weight: 700;
        }
        #symbolCombo::drop-down {
            border: none;
        }
        #refreshButton {
            background: #076E63;
            border: 1px solid #25F4EE;
            color: #FFFFFF;
            border-radius: 4px;
            padding: 6px 12px;
            font-weight: 700;
        }
        #refreshButton:hover {
            background: #0A9384;
        }
        #controlLabel {
            color: #8EA7BD;
            font-weight: 700;
            font-size: 12px;
        }
        """


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Neon Quant Console")
    window = TradingBotWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
