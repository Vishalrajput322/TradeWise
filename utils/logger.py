import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from datetime import datetime

def setup_logger(
        log_level: int = logging.INFO,
        log_file:  str = "logs/trading_bot.log",
        max_bytes: int = 5 * 1014 * 1024,
        backup_count: int = 3,
) -> None:
    
    """
    Configures the root logger with a RotatingFileHandler and a StreamHandler.
    Call this exactly once from main.py before any other imports that log.
    
    Logs are organized by date: logs/YYYY-MM-DD/trading_bot.log
    A new date folder is created each day automatically.
    """

    # Create date-based log path
    today = datetime.now().strftime("%Y-%m-%d")
    log_path = Path("logs") / today / "trading_bot.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(
        fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt = "%Y-%m-%d %H:%M:%S"
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    #-------------File Handler----------
    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=backup_count,
        encoding="utf-8"
    )

    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    #-------------Console Handler----------
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)