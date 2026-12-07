"""Parity tests against goldens generated from upstream-derived JS.

The goldens in tests/data/estimate_goldens.json were produced by
tests/js/parity_harness.js, which runs upstream git-hours `estimateHours`
and the `main()` grouping logic (commit c589eea) with EXACTLY ONE marked
deviation (credit-every-session, AGENTS.md §5.2). Everything else — strict
"<", float accumulation order, half-up rounding, grouping, ordering,
totals — is bit-for-bit upstream, pinned for 230 hour cases and 40
grouping scenarios including output key ordering.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import TypedDict, cast

import pytest

from git_hours_2.estimate import estimate_hours, estimate_work
from git_hours_2.gitrepo import Commit
from git_hours_2.report import render_json


class _HourCase(TypedDict):
    seconds: list[int]
    max_commit_diff_minutes: int
    first_commit_add_minutes: int
    expected: int


class _GroupCommit(TypedDict):
    sha: str
    seconds: int
    email: str
    name: str


class _GroupCase(TypedDict):
    commits: list[_GroupCommit]
    email_aliases: dict[str, str]
    max_commit_diff_minutes: int
    first_commit_add_minutes: int
    expected: dict[str, dict[str, int | str]]


class _Goldens(TypedDict):
    hours_cases: list[_HourCase]
    group_cases: list[_GroupCase]


GOLDENS = cast(
    "_Goldens",
    json.loads((Path(__file__).parent / "data" / "estimate_goldens.json").read_text()),
)


@pytest.mark.parametrize("case", GOLDENS["hours_cases"], ids=range(len(GOLDENS["hours_cases"])))
def test_hours_match_upstream_js(case: _HourCase) -> None:
    dates = [datetime.fromtimestamp(seconds, timezone.utc) for seconds in case["seconds"]]
    assert (
        estimate_hours(
            dates,
            max_commit_diff_minutes=case["max_commit_diff_minutes"],
            first_commit_add_minutes=case["first_commit_add_minutes"],
        )
        == case["expected"]
    )


@pytest.mark.parametrize("case", GOLDENS["group_cases"], ids=range(len(GOLDENS["group_cases"])))
def test_grouping_matches_upstream_js(case: _GroupCase) -> None:
    commits = [
        Commit(
            sha=item["sha"],
            date=datetime.fromtimestamp(item["seconds"], timezone.utc),
            author_name=item["name"],
            author_email=item["email"],
            subject="whatever",
        )
        for item in case["commits"]
    ]
    work = estimate_work(
        commits,
        max_commit_diff_minutes=case["max_commit_diff_minutes"],
        first_commit_add_minutes=case["first_commit_add_minutes"],
        email_aliases=case["email_aliases"],
    )
    document: dict[str, object] = json.loads(render_json(work))
    assert list(document) == ["authors", "total"]
    authors = cast("dict[str, dict[str, int | str]]", document["authors"])
    total = cast("dict[str, int]", document["total"])
    # Upstream's goldens are flat (emails + "total" as sibling keys); our
    # documented deviation nests them (§6). The grouping/ordering semantics
    # inside must still match the JS output exactly.
    expected_authors = {k: v for k, v in case["expected"].items() if k != "total"}
    assert list(authors) == list(expected_authors)  # hours-ascending preserved
    assert authors == expected_authors
    assert total == case["expected"]["total"]
