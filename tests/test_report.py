"""JSON report rendering shape (AGENTS.md §6).

Locks the nested document contract: {"authors": {...}, "total": {...}} —
a deliberate deviation from upstream's flat email-keyed mapping.
"""

import dataclasses
import json

import pytest

from git_hours_2.report import AuthorWork, WorkReport, render_json


def test_render_json_produces_nested_document() -> None:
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
        "authors": {
            "a@x.com": {"name": "A", "hours": 1, "commits": 2},
            "b@x.com": {"name": "B", "hours": 4, "commits": 9},
        },
        "total": {"hours": 5, "commits": 11},
    }


def test_render_json_empty_report_is_zeroed_structure() -> None:
    assert json.loads(render_json(WorkReport((), 0, 0))) == {
        "authors": {},
        "total": {"hours": 0, "commits": 0},
    }


def test_authors_key_always_present_even_when_empty() -> None:
    # Explicit contract for integrators: `jq .authors` never hits a missing
    # key, whatever the repo state (empty repo, empty window, all filtered).
    document: dict[str, object] = json.loads(render_json(WorkReport((), 0, 0)))
    assert "authors" in document
    assert document["authors"] == {}


def test_render_json_top_level_shape_is_stable() -> None:
    # Integrators rely on exactly these two top-level keys (§6 contract).
    document: dict[str, object] = json.loads(
        render_json(WorkReport((AuthorWork("a@x.com", "A", 1, 2),), 1, 2))
    )
    assert list(document) == ["authors", "total"]


def test_author_work_is_frozen() -> None:
    author = AuthorWork("a@x.com", "A", 1, 2)
    with pytest.raises(dataclasses.FrozenInstanceError):
        # setattr on purpose: direct assignment to a frozen field is a static
        # error in pyright strict, which is exactly what we want to dodge here.
        setattr(author, "hours", 99)  # noqa: B010
