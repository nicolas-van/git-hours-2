"""Report data shape (AGENTS.md §6).

Locks the document contract: {"authors": {...}, "totalHours": ...,
"totalCommits": ...}. The typed report is JSON-convertible via to_dict();
serialization/printing is the CLI's job (see test_cli.py).
"""

import dataclasses
import json

import pytest

from git_hours_2.report import AuthorWork, WorkReport


def test_to_dict_produces_nested_document() -> None:
    work = WorkReport(
        authors=(
            AuthorWork("a@x.com", "A", 1.5, 2),
            AuthorWork("b@x.com", "B", 4.0, 9),
        ),
        total_hours=5.5,
        total_commits=11,
    )
    assert work.to_dict() == {
        "authors": {
            "a@x.com": {"name": "A", "hours": 1.5, "commits": 2},
            "b@x.com": {"name": "B", "hours": 4.0, "commits": 9},
        },
        "totalHours": 5.5,
        "totalCommits": 11,
    }


def test_to_dict_empty_report_is_zeroed_structure() -> None:
    assert WorkReport((), 0.0, 0).to_dict() == {
        "authors": {},
        "totalHours": 0.0,
        "totalCommits": 0,
    }


def test_authors_key_always_present_even_when_empty() -> None:
    document = WorkReport((), 0.0, 0).to_dict()
    assert "authors" in document
    assert document["authors"] == {}


def test_top_level_shape_is_stable() -> None:
    document = WorkReport((AuthorWork("a@x.com", "A", 1.0, 2),), 1.0, 2).to_dict()
    assert list(document) == ["authors", "totalHours", "totalCommits"]


def test_hours_are_unrounded_floats() -> None:
    # Hours carry full precision; rounding is a display concern (CLI).
    work = WorkReport((AuthorWork("a@x.com", "A", 2.4, 2),), 4.8, 4)
    assert work.authors[0].hours == pytest.approx(2.4)
    assert work.total_hours == pytest.approx(4.8)
    # Still JSON-serializable.
    assert json.loads(json.dumps(work.to_dict()))["totalHours"] == pytest.approx(4.8)


def test_author_work_is_frozen() -> None:
    author = AuthorWork("a@x.com", "A", 1.0, 2)
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(author, "hours", 99)  # noqa: B010
