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
    """Render the upstream-compatible JSON document for a report.

    Serializes ``work`` with `json.dumps` (indent=2); kept trivial today so the
    real ordering rules of §6 only need to be added here later.
    """
    return json.dumps(_to_mapping(work), indent=2)


def _to_mapping(work: WorkReport) -> dict[str, dict[str, str | int]]:
    """Convert a report to its §6 JSON-ready dict shape (scaffold version).

    TODO: ordering by hours ascending is part of §6 and lands with the real
    report implementation; the stub dataclasses simply serialize fields.
    """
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
