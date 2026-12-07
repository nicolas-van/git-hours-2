"""Scaffold tests for the estimation core (AGENTS.md §5.2).

The algorithm golden cases from AGENTS.md §9/§10 (strict "<" threshold,
first-commit addition, half-up rounding) land with the implementation.
"""

from datetime import UTC, datetime

import pytest

from git_hours_2 import estimate
from git_hours_2.gitrepo import Commit

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def test_estimate_hours_is_a_stub() -> None:
    with pytest.raises(NotImplementedError, match="hour estimation"):
        estimate.estimate_hours(
            [NOW],
            max_commit_diff_minutes=120,
            first_commit_add_minutes=120,
        )


def test_estimate_work_is_a_stub() -> None:
    commit = Commit(sha="abc123", date=NOW, author_name="A", author_email="a@x.com", subject="s")
    with pytest.raises(NotImplementedError, match="work estimation"):
        estimate.estimate_work(
            [commit],
            max_commit_diff_minutes=120,
            first_commit_add_minutes=120,
            email_aliases={},
        )
