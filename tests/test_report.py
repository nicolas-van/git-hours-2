"""Report dataclasses and JSON rendering shape (AGENTS.md §6).

The hours-ascending key ordering and richer grouping tests land with the
report implementation; these lock the JSON document structure now.
"""

import dataclasses
import json

import pytest

from git_hours_2.report import AuthorWork, WorkReport, render_json


def test_render_json_produces_upstream_shaped_document() -> None:
    work = WorkReport(
        authors=(
            AuthorWork("a@x.com", "A", 1, 2),
            AuthorWork("b@x.com", "B", 4, 9),
        ),
        total_hours=5,
        total_commits=11,
    )
    text = render_json(work)
    assert text.startswith("{\n  ")  # pretty-printed with 2-space indent (§6)
    assert json.loads(text) == {
        "a@x.com": {"name": "A", "hours": 1, "commits": 2},
        "b@x.com": {"name": "B", "hours": 4, "commits": 9},
        "total": {"hours": 5, "commits": 11},
    }


def test_render_json_empty_report_is_total_only() -> None:
    assert json.loads(render_json(WorkReport((), 0, 0))) == {"total": {"hours": 0, "commits": 0}}


def test_author_work_is_frozen() -> None:
    author = AuthorWork("a@x.com", "A", 1, 2)
    with pytest.raises(dataclasses.FrozenInstanceError):
        # setattr on purpose: direct assignment to a frozen field is a static
        # error in pyright strict, which is exactly what we want to dodge here.
        setattr(author, "hours", 99)  # noqa: B010
