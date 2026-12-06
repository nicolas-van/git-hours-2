"""Report data structures and JSON rendering (AGENTS.md §6).

Output document shape (a deliberate modernization of upstream's flat
mapping):

    {"authors": {"<email>": {"name", "hours", "commits"}, ...},
     "total": {"hours", "commits"}}

Author entries appear sorted by hours ascending (established by
`estimate.estimate_work`), pretty-printed with 2-space indentation.
"""

import json
from dataclasses import dataclass
from typing import TypedDict


class AuthorEntry(TypedDict):
    name: str
    hours: int
    commits: int


class TotalsEntry(TypedDict):
    hours: int
    commits: int


class ReportJson(TypedDict):
    authors: dict[str, AuthorEntry]
    total: TotalsEntry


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
    """Render the JSON report document (§6)."""
    return json.dumps(_to_mapping(work), indent=2)


def _to_mapping(work: WorkReport) -> ReportJson:
    """Convert a report to its §6 JSON-ready document shape."""
    authors: dict[str, AuthorEntry] = {
        author.email: {
            "name": author.name,
            "hours": author.hours,
            "commits": author.commits,
        }
        for author in work.authors
    }
    total: TotalsEntry = {"hours": work.total_hours, "commits": work.total_commits}
    return {"authors": authors, "total": total}
