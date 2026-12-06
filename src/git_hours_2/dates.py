"""Date-range keyword resolution (AGENTS.md §4, §5.3).

Semantics mirror upstream `parseInputDate` (moment.js, commit c589eea):
- ``today``/``yesterday`` -> local midnight of that day.
- ``thisweek``/``lastweek`` -> local midnight of the Sunday-start week
  (moment.js default locale week start).
- ``always`` -> None (unbounded).
- Anything else parsed as ISO 8601 (``YYYY-MM-DD`` at minimum); naive values
  mean local time. Unlike moment ("parses anything"), garbage is rejected with
  `InvalidDateError`, which the CLI maps to exit 2.

The returned datetimes are timezone-aware; comparison with commit dates is
exclusive on both sides and happens in `gitrepo` (AGENTS.md §5.3).
"""

import re
from datetime import date, datetime, time, timedelta

_WEEK_START_MONDAY_OFFSET = 1  # weekday(): Monday=0; we need Sunday=0.


class InvalidDateError(ValueError):
    """Raised for an unusable --since/--until value (CLI: usage error, exit 2)."""


def resolve_date_bound(value: str, *, now: datetime | None = None) -> datetime | None:
    """Resolve one ``--since``/``--until`` value to an aware datetime boundary.

    Args:
        value: Keyword (``always|today|yesterday|thisweek|lastweek``) or date string.
        now: Reference "current time"; defaults to real local now (injectable for tests).

    Returns:
        The boundary as an aware datetime, or None for ``always``.

    Raises:
        InvalidDateError: If ``value`` is neither a keyword nor a parseable date.
    """
    reference = (datetime.now() if now is None else now).astimezone()
    keyword = value.strip().lower()
    if keyword == "always":
        return None
    if keyword == "today":
        return _local_midnight_on(reference.date())
    if keyword == "yesterday":
        return _local_midnight_on(reference.date() - timedelta(days=1))
    if keyword in ("thisweek", "lastweek"):
        days_since_sunday = (reference.weekday() + _WEEK_START_MONDAY_OFFSET) % 7
        week_start = reference.date() - timedelta(days=days_since_sunday)
        if keyword == "lastweek":
            week_start -= timedelta(days=7)
        return _local_midnight_on(week_start)
    return _parse_iso_local(value)


def _local_midnight_on(day: date) -> datetime:
    """Start of ``day`` in local time (wall-clock midnight, DST-aware)."""
    return datetime.combine(day, time.min).astimezone()


def _parse_iso_local(value: str) -> datetime:
    """Parse an ISO date/datetime; naive input is interpreted as local time.

    A trailing ``Z``/``z`` is normalized to ``+00:00`` first, because Python
    3.10's ``fromisoformat`` (our floor, pyproject requires-python) rejects it.
    """
    text = value.strip()
    text = re.sub(r"[Zz]$", "+00:00", text)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise InvalidDateError(
            f"invalid date {value!r} (expected yyyy-mm-dd or an ISO 8601 date-time)"
        ) from None
    return parsed.astimezone() if parsed.tzinfo is None else parsed
