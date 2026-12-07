"""Scaffold tests for date resolution (AGENTS.md §4, §5.3).

Real cases (frozen clock, keyword boundaries, strict parsing) land together
with the implementation.
"""

from datetime import UTC, datetime

import pytest

from git_hours_2 import dates

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def test_resolve_date_bound_is_a_stub() -> None:
    with pytest.raises(NotImplementedError, match="date keyword resolution"):
        dates.resolve_date_bound("yesterday", now=NOW)
