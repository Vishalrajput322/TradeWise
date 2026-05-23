from datetime import datetime
from zoneinfo import ZoneInfo

from core.market_hours import describe_session, format_duration


ET = ZoneInfo("America/New_York")


def test_market_open_during_regular_session():
    session = describe_session(datetime(2026, 5, 4, 10, 0, tzinfo=ET))

    assert session.is_open is True
    assert session.seconds_to_close == 6 * 3600
    assert session.progress_percent > 0


def test_countdown_to_next_open_before_session():
    session = describe_session(datetime(2026, 5, 4, 8, 30, tzinfo=ET))

    assert session.is_open is False
    assert session.seconds_to_open == 3600


def test_after_close_rolls_to_next_weekday():
    session = describe_session(datetime(2026, 5, 8, 17, 0, tzinfo=ET))

    assert session.is_open is False
    assert session.next_open.weekday() == 0
    assert session.next_open.hour == 9
    assert session.next_open.minute == 30


def test_format_duration():
    assert format_duration(3661) == "01h 01m 01s"
    assert format_duration(90061) == "1d 01h 01m"
