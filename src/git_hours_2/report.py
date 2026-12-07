"""Report data structures (AGENTS.md §6).

The report is a typed, JSON-convertible object returned by the estimation
pipeline. Rendering (JSON serialization, human-readable text) is handled by
the CLI layer — this module owns only the data shape.

Output document shape (a deliberate modernization of upstream's flat
mapping):

    {"authors": {"<email>": {"name", "hours", "commits"}, ...},
     "totalHours": float, "totalCommits": int}

Author entries appear sorted by hours ascending by default (established by
``estimate.estimate_work``).
"""

from dataclasses import dataclass
from typing import TypedDict


class AuthorEntry(TypedDict):
    name: str
    hours: float
    commits: int


class ReportJson(TypedDict):
    authors: dict[str, AuthorEntry]
    totalHours: float
    totalCommits: int


@dataclass(frozen=True, slots=True)
class AuthorWork:
    """Per-author estimated work; ``email`` is the grouping key (§5.2)."""

    email: str
    name: str
    hours: float
    commits: int


@dataclass(frozen=True, slots=True)
class WorkReport:
    """All authors' work plus totals (§6)."""

    authors: tuple[AuthorWork, ...]
    total_hours: float
    total_commits: int

    def to_dict(self) -> ReportJson:
        """Convert to the §6 JSON-ready document shape (pure, no I/O)."""
        authors: dict[str, AuthorEntry] = {
            author.email: {
                "name": author.name,
                "hours": author.hours,
                "commits": author.commits,
            }
            for author in self.authors
        }
        return {
            "authors": authors,
            "totalHours": self.total_hours,
            "totalCommits": self.total_commits,
        }
