from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


MARKET_TIMEZONE = ZoneInfo("America/New_York")
REGULAR_OPEN = time(9, 30)
REGULAR_CLOSE = time(16, 0)
EOD_FLATTEN = time(15, 55)


@dataclass(frozen=True)
class MarketSession:
    now_et: datetime
    is_open: bool
    current_open: datetime | None
    current_close: datetime | None
    next_open: datetime
    next_close: datetime

    @property
    def seconds_to_open(self) -> int:
        if self.is_open:
            return 0
        return max(0, int((self.next_open - self.now_et).total_seconds()))

    @property
    def seconds_to_close(self) -> int:
        if not self.is_open or self.current_close is None:
            return 0
        return max(0, int((self.current_close - self.now_et).total_seconds()))

    @property
    def progress_percent(self) -> int:
        if not self.is_open or self.current_open is None or self.current_close is None:
            return 0
        total = (self.current_close - self.current_open).total_seconds()
        elapsed = (self.now_et - self.current_open).total_seconds()
        if total <= 0:
            return 0
        return max(0, min(100, int((elapsed / total) * 100)))


def is_trading_day(day: date) -> bool:
    return day.weekday() < 5


def session_bounds(day: date) -> tuple[datetime, datetime]:
    return (
        datetime.combine(day, REGULAR_OPEN, tzinfo=MARKET_TIMEZONE),
        datetime.combine(day, REGULAR_CLOSE, tzinfo=MARKET_TIMEZONE),
    )


def next_regular_open(now_et: datetime) -> datetime:
    day = now_et.date()

    while True:
        open_at, close_at = session_bounds(day)
        if is_trading_day(day) and now_et < close_at:
            return open_at

        day += timedelta(days=1)
        while not is_trading_day(day):
            day += timedelta(days=1)
        return session_bounds(day)[0]


def describe_session(now: datetime | None = None) -> MarketSession:
    now_et = (now or datetime.now(MARKET_TIMEZONE)).astimezone(MARKET_TIMEZONE)
    open_at, close_at = session_bounds(now_et.date())

    is_open = is_trading_day(now_et.date()) and open_at <= now_et < close_at
    if is_open:
        next_open_day = now_et.date() + timedelta(days=1)
        while not is_trading_day(next_open_day):
            next_open_day += timedelta(days=1)
        next_open_at = session_bounds(next_open_day)[0]
        return MarketSession(
            now_et=now_et,
            is_open=True,
            current_open=open_at,
            current_close=close_at,
            next_open=next_open_at,
            next_close=close_at,
        )

    next_open_at = next_regular_open(now_et)
    next_close_at = session_bounds(next_open_at.date())[1]
    return MarketSession(
        now_et=now_et,
        is_open=False,
        current_open=None,
        current_close=None,
        next_open=next_open_at,
        next_close=next_close_at,
    )


def format_duration(seconds: int) -> str:
    days, remainder = divmod(max(0, seconds), 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, secs = divmod(remainder, 60)

    if days:
        return f"{days}d {hours:02d}h {minutes:02d}m"
    return f"{hours:02d}h {minutes:02d}m {secs:02d}s"
