from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from django.conf import settings


def get_app_timezone() -> ZoneInfo:
    timezone_name = str(getattr(settings, "TIME_ZONE", "Asia/Tashkent") or "").strip()
    return ZoneInfo(timezone_name or "Asia/Tashkent")


def now_in_app_timezone() -> datetime:
    return datetime.now(get_app_timezone())


def naive_now_in_app_timezone() -> datetime:
    return now_in_app_timezone().replace(tzinfo=None)


def today_in_app_timezone() -> date:
    return now_in_app_timezone().date()


def timestamp_to_local_datetime(timestamp: int | float) -> datetime:
    return datetime.fromtimestamp(float(timestamp), UTC).astimezone(get_app_timezone())


def format_local_timestamp(
    timestamp: int | float | None,
    fmt: str = "%Y-%m-%d %H:%M:%S",
) -> str:
    if timestamp in (None, ""):
        return ""
    return timestamp_to_local_datetime(timestamp).strftime(fmt)


def normalize_datetime_for_app_timezone(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(get_app_timezone()).replace(tzinfo=None)
