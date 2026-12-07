"""Options defaults mirror the CLI contract (AGENTS.md §4)."""

import dataclasses

import pytest

from git_hours_2.options import DEFAULTS, Options


def test_defaults_match_cli_contract() -> None:
    assert Options() == DEFAULTS
    assert DEFAULTS.max_commit_diff_minutes == 120
    assert DEFAULTS.first_commit_add_minutes == 120
    assert DEFAULTS.since == "always"
    assert DEFAULTS.until == "always"
    assert DEFAULTS.merge_request is True
    assert DEFAULTS.path == "."
    assert DEFAULTS.branch is None
    assert dict(DEFAULTS.email_aliases) == {}


def test_options_are_frozen() -> None:
    options = Options()
    with pytest.raises(dataclasses.FrozenInstanceError):
        # setattr on purpose: direct assignment to a frozen field is a static
        # error in pyright strict, which is exactly what we want to dodge here.
        setattr(options, "path", "/somewhere")  # noqa: B010
