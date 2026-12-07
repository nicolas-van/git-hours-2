"""Work-time estimation — the core algorithm (AGENTS.md §5.2).

Reproduces upstream `estimateHours`/`groupBy` logic from `src/index.js`
(commit c589eea) bit-for-bit, including two details easy to get wrong:

- the session-gap comparison is strict ``<`` (upstream code, despite the
  README wording "smaller or equal"): a gap exactly equal to the threshold
  ENDS the session and charges ``first_commit_add`` instead;
- rounding is JS ``Math.round`` parity: half-up toward +infinity via
  ``math.floor(x + 0.5)``, NOT Python's banker's ``round()``.
"""

import itertools
import math
from collections.abc import Iterable, Mapping
from datetime import datetime

from git_hours_2.gitrepo import Commit
from git_hours_2.report import AuthorWork, WorkReport


def estimate_hours(
    dates: Iterable[datetime],
    *,
    max_commit_diff_minutes: int,
    first_commit_add_minutes: int,
) -> int:
    """Estimate spent hours from one author's commit dates (AGENTS.md §5.2).

    Pairs each commit with its successor in ascending time order: a gap
    strictly under the threshold counts as same-session time; a larger gap
    credits the blunt ``first_commit_add_minutes`` estimate for the earlier
    commit (the session's invisible start). The last commit never bills.
    """
    sorted_dates = sorted(dates)
    if len(sorted_dates) < 2:
        return 0
    total = 0.0
    for current, following in itertools.pairwise(sorted_dates):
        diff_minutes = (following - current).total_seconds() / 60
        if diff_minutes < max_commit_diff_minutes:
            total += diff_minutes / 60
        else:
            total += first_commit_add_minutes / 60
    return round_half_up(total)


def estimate_work(
    commits: Iterable[Commit],
    *,
    max_commit_diff_minutes: int,
    first_commit_add_minutes: int,
    email_aliases: Mapping[str, str],
) -> WorkReport:
    """Group commits by (aliased) author email and estimate per-author work.

    Mirrors upstream ordering quirks (AGENTS.md §5.2, §6): stable sort by
    hours ascending, author name taken from the group's first scanned commit,
    total hours summed AFTER per-author rounding, ``"unknown"`` for empty
    emails, alias map applied to the (defaulted) email key.
    """
    commit_list = tuple(commits)
    groups: dict[str, list[Commit]] = {}
    for commit in commit_list:
        email = commit.author_email or "unknown"
        email = email_aliases.get(email, email)
        groups.setdefault(email, []).append(commit)

    authors: list[AuthorWork] = []
    for email, group in groups.items():
        hours = estimate_hours(
            (commit.date for commit in group),
            max_commit_diff_minutes=max_commit_diff_minutes,
            first_commit_add_minutes=first_commit_add_minutes,
        )
        authors.append(
            AuthorWork(email=email, name=group[0].author_name, hours=hours, commits=len(group))
        )

    ordered = tuple(sorted(authors, key=lambda author: author.hours))  # stable, ascending
    return WorkReport(
        authors=ordered,
        total_hours=sum(author.hours for author in ordered),
        total_commits=len(commit_list),
    )


def round_half_up(value: float) -> int:
    """Round half-up toward +infinity (JS ``Math.round`` parity, §5.2)."""
    return math.floor(value + 0.5)
