"""Report data structures and JSON rendering (AGENTS.md §6).

Output is a JSON object mapping author key -> {name, hours, commits}, keys
inserted sorted by hours ascending, followed by the ``total`` key, with
2-space indentation.
"""

import json
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AuthorWork:
    """Per-author estimated work; ``email`` is the grouping key (§5.2)."""

    email: str
    name: str
    hours: int
    commits: int


@dataclass(frozen=True, slots=True)
class WorkReport:
    """All authors' work plus totals (§6)."""

    authors: tuple[AuthorWork, ...]
    total_hours: int
    total_commits: int


def render_json(work: WorkReport) -> str:
    """Render the upstream-compatible JSON document for a report (§6).

    Keys appear in ``work.authors`` order (hours ascending, established by
    `estimate.estimate_work`) followed by ``total``.
    """
    return json.dumps(_to_mapping(work), indent=2)


def _to_mapping(work: WorkReport) -> dict[str, dict[str, str | int]]:
    """Convert a report to its §6 JSON-ready dict shape (insertion-ordered)."""
    mapping: dict[str, dict[str, str | int]] = {
        author.email: {
            "name": author.name,
            "hours": author.hours,
            "commits": author.commits,
        }
        for author in work.authors
    }
    mapping["total"] = {"hours": work.total_hours, "commits": work.total_commits}
    return mapping
