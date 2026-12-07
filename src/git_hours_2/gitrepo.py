"""Git repository access via the ``git`` executable (AGENTS.md §5.1).

The only module that touches subprocesses. Planned implementation:
``git rev-parse --is-shallow-repository``, ``git for-each-ref refs/heads/``,
``git log <ref> --pretty=format:%H%x1f%at%x1f%ae%x1f%an%x1f%s%x1e``, dedup by
sha, then strict since/until filtering and optional "Merge " exclusion.
"""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Commit:
    """A single commit as needed by the estimator (author date only, UTC)."""

    sha: str
    date: datetime
    author_name: str
    author_email: str
    subject: str


def collect_commits(
    path: str,
    *,
    branch: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    include_merges: bool = True,
) -> tuple[Commit, ...]:
    """Collect unique commits reachable from local branches, filtered per §5.1.

    Args:
        path: Repository directory.
        branch: Restrict to this local branch (None = all local branches).
        since: Exclusive lower bound on author date (None = unbounded).
        until: Exclusive upper bound on author date (None = unbounded).
        include_merges: When False, drop commits whose subject starts with "Merge ".

    Raises:
        RepositoryError: If the path is not a git repository or git is missing.
        ShallowRepositoryError: If the repository is shallow (AGENTS.md §5.1.1).
        UnknownBranchError: If ``branch`` does not exist locally.
    """
    raise NotImplementedError("scaffold: git commit collection is not implemented yet")
