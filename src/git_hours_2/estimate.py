"""Work-time estimation — the core algorithm (AGENTS.md §5.2).

Must reproduce upstream `src/index.js` (commit c589eea) bit-for-bit, including:
strict ``<`` session-gap comparison and half-up rounding via
``math.floor(x + 0.5)`` (JS ``Math.round`` parity, not Python's ``round``).
"""

from collections.abc import Iterable, Mapping
from datetime import datetime

from git_hours_2.gitrepo import Commit
from git_hours_2.report import WorkReport


def estimate_hours(
    dates: Iterable[datetime],
    *,
    max_commit_diff_minutes: int,
    first_commit_add_minutes: int,
) -> int:
    """Estimate spent hours for one author's sorted-ascending commit dates.

    Fewer than two dates -> 0. Each non-last commit adds its gap to the next
    commit when the gap is strictly under the session threshold, otherwise the
    ``first_commit_add_minutes`` blunt estimate.
    """
    raise NotImplementedError("scaffold: hour estimation algorithm is not implemented yet")


def estimate_work(
    commits: Iterable[Commit],
    *,
    max_commit_diff_minutes: int,
    first_commit_add_minutes: int,
    email_aliases: Mapping[str, str],
) -> WorkReport:
    """Group commits by (aliased) author email and estimate per-author hours.

    Empty email groups under the key ``"unknown"`` (AGENTS.md §5.2, §6).
    """
    raise NotImplementedError("scaffold: per-author work estimation is not implemented yet")
