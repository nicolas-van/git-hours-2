"""Scaffold tests for the git layer (AGENTS.md §5.1).

Functional tests building throwaway repos (branch dedup, merge exclusion,
-b filtering, shallow refusal) land with the implementation; they must run
against the oldest git we support, hence the ubuntu-22.04 CI pin.
"""

import dataclasses
from datetime import UTC, datetime

import pytest

from git_hours_2 import gitrepo
from git_hours_2.gitrepo import Commit

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def test_collect_commits_is_a_stub() -> None:
    with pytest.raises(NotImplementedError, match="git commit collection"):
        gitrepo.collect_commits(".")


def test_commit_is_a_frozen_value_type() -> None:
    commit = Commit(
        sha="abc123",
        date=NOW,
        author_name="Alice",
        author_email="alice@example.com",
        subject="Do the thing",
    )
    assert commit.subject == "Do the thing"
    with pytest.raises(dataclasses.FrozenInstanceError):
        # setattr on purpose: direct assignment to a frozen field is a static
        # error in pyright strict, which is exactly what we want to dodge here.
        setattr(commit, "sha", "nope")  # noqa: B010
