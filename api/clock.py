"""Time helpers. Tests can freeze time by setting app.config["CLOCK"]."""
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from flask import current_app

from .models import DAYS


def tz():
    return ZoneInfo(current_app.config["TIMEZONE"])


def now_local():
    clock = current_app.config.get("CLOCK")
    now = clock() if clock else datetime.now(UTC)
    return now.astimezone(tz())


def today_name():
    return DAYS[now_local().weekday()]


def local_day_bounds_utc(day):
    """Return naive-UTC [start, end) datetimes for a local calendar date."""
    start = datetime.combine(day, time.min, tzinfo=tz())
    end = start + timedelta(days=1)
    to_utc = lambda d: d.astimezone(UTC).replace(tzinfo=None)  # noqa: E731
    return to_utc(start), to_utc(end)


def to_local_date(naive_utc):
    return naive_utc.replace(tzinfo=UTC).astimezone(tz()).date()
