"""Analysis options and their CLI-mirrored defaults (AGENTS.md §4).

`DEFAULTS` is the single source of truth for every default value; the argparse
parser in `cli.py` reads from it, so CLI and future programmatic use agree.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Options:
    """Immutable snapshot of what the user asked for."""

    # -d/--max-commit-diff: max gap in minutes between commits kept in one
    # coding session (AGENTS.md §5.2).
    max_commit_diff_minutes: int = 2 * 60
    # -a/--first-commit-add: minutes credited for the first commit of a session.
    first_commit_add_minutes: int = 2 * 60
    # -s/--since, -u/--until: raw keyword/date strings; resolution lives in
    # `dates.py` (AGENTS.md §4, §5.3).
    since: str = "always"
    until: str = "always"
    # -m/--merge-request: include commits whose subject starts with "Merge ".
    merge_request: bool = True
    # -p/--path: repository to analyze.
    path: str = "."
    # -b/--branch: only this local branch; None means all local branches.
    branch: str | None = None
    # -e/--email: alias map, commit email -> grouping email (AGENTS.md §5.2).
    email_aliases: Mapping[str, str] = field(default_factory=dict[str, str])


DEFAULTS = Options()
