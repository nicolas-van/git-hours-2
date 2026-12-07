"""Date-range keyword resolution (AGENTS.md §4, §5.3).

Planned semantics (upstream moment.js parity):
- Keywords ``today``/``yesterday`` -> local midnight of that day; ``thisweek``/
  ``lastweek`` -> local midnight Sunday-start week bounds; ``always`` -> None.
- Anything else parsed strictly as ``YYYY-MM-DD`` or an ISO 8601 date-time.
- Bounds are exclusive on both sides when filtering commits (``since < d < until``).
"""

from datetime import datetime


def resolve_date_bound(value: str, *, now: datetime | None = None) -> datetime | None:
    """Resolve one ``--since``/``--until`` value to an aware datetime boundary.

    Args:
        value: Keyword (``always|today|yesterday|thisweek|lastweek``) or date string.
        now: Reference "current time"; defaults to real local now (injectable for tests).

    Returns:
        The boundary as an aware datetime, or None for ``always``.
    """
    raise NotImplementedError("scaffold: date keyword resolution is not implemented yet")
