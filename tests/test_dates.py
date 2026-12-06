"""Date resolution tests: keywords with a frozen clock, strict parsing (§4, §5.3)."""

from datetime import datetime, timedelta, timezone

import pytest

from git_hours_2 import dates

# Monday 2026-12-07, 14:30 (naive = local time; the machine's zone is irrelevant
# because expectations below are built with the same helpers the module uses).
MONDAY_AFTERNOON = datetime(2026, 12, 7, 14, 30)


def local_midnight(year: int, month: int, day: int) -> datetime:
    return datetime(year, month, day).astimezone()


def test_always_is_unbounded() -> None:
    assert dates.resolve_date_bound("always", now=MONDAY_AFTERNOON) is None
    assert dates.resolve_date_bound(" ALWAYS ", now=MONDAY_AFTERNOON) is None


def test_today_and_yesterday_are_local_midnights() -> None:
    assert dates.resolve_date_bound("today", now=MONDAY_AFTERNOON) == local_midnight(2026, 12, 7)
    assert dates.resolve_date_bound("yesterday", now=MONDAY_AFTERNOON) == local_midnight(
        2026, 12, 6
    )


def test_weeks_start_on_sunday_moment_parity() -> None:
    # Monday Dec 7 -> this (Sunday-start) week began Sunday Dec 6; prior week Nov 29.
    assert dates.resolve_date_bound("thisweek", now=MONDAY_AFTERNOON) == local_midnight(
        2026, 12, 6
    )
    assert dates.resolve_date_bound("lastweek", now=MONDAY_AFTERNOON) == local_midnight(
        2026, 11, 29
    )


def test_thisweek_on_sunday_is_that_day() -> None:
    sunday_morning = datetime(2026, 11, 29, 9, 0)
    assert dates.resolve_date_bound("thisweek", now=sunday_morning) == local_midnight(2026, 11, 29)
    assert dates.resolve_date_bound("lastweek", now=sunday_morning) == local_midnight(2026, 11, 22)


def test_plain_date_is_local_midnight() -> None:
    assert dates.resolve_date_bound("2015-01-31", now=MONDAY_AFTERNOON) == local_midnight(
        2015, 1, 31
    )


def test_naive_datetime_is_local() -> None:
    bound = dates.resolve_date_bound("2015-01-31T10:30", now=MONDAY_AFTERNOON)
    assert bound == datetime(2015, 1, 31, 10, 30).astimezone()


def test_offset_datetime_is_kept_absolute() -> None:
    bound = dates.resolve_date_bound("2015-01-31T10:30:00+05:00", now=MONDAY_AFTERNOON)
    assert bound is not None
    assert bound == datetime(2015, 1, 31, 5, 30, tzinfo=timezone.utc)
    assert bound.utcoffset() == timedelta(hours=5)


def test_zulu_suffix_accepted_on_python_310() -> None:
    # Python 3.10's fromisoformat rejects "Z"; we normalize it explicitly.
    zulu = dates.resolve_date_bound("2015-01-31T10:30:00Z", now=MONDAY_AFTERNOON)
    assert zulu == datetime(2015, 1, 31, 10, 30, tzinfo=timezone.utc)
    lower = dates.resolve_date_bound("2015-01-31T10:30:00z", now=MONDAY_AFTERNOON)
    assert lower == zulu


def test_garbage_is_rejected() -> None:
    for value in ["tonight", "2015-13-01", "yester-day", "", "  "]:
        with pytest.raises(dates.InvalidDateError):
            dates.resolve_date_bound(value, now=MONDAY_AFTERNOON)


def test_default_now_is_aware_local() -> None:
    bound = dates.resolve_date_bound("today")
    assert bound is not None
    assert bound.tzinfo is not None
    assert bound.hour == 0 and bound.minute == 0


def test_invalid_date_error_is_a_value_error() -> None:
    assert issubclass(dates.InvalidDateError, ValueError)
