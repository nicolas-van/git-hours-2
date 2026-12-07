"""Git repository access via the ``git`` executable (AGENTS.md §5.1).

The only module that touches subprocesses. Zero runtime dependencies: the
original project's fatal flaw was its native git binding (nodegit).

Minimum supported git: 2.15 (``rev-parse --is-shallow-repository``); CI runs
in an ubuntu:22.04 container (git 2.34) to keep validation on an old git.
"""

import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

_DATE_FORMAT = "%at"  # author date, unix epoch (upstream uses commit author date)
_FIELD_SEP = "\x1f"
_RECORD_SEP = "\x1e"
_PRETTY = f"%H{_FIELD_SEP}%at{_FIELD_SEP}%ae{_FIELD_SEP}%an{_FIELD_SEP}%s{_RECORD_SEP}"


class GitHoursError(RuntimeError):
    """Base class for runtime failures surfaced by the CLI as exit 1."""


class RepositoryError(GitHoursError):
    """The path is not a git repository, or the git executable is unusable."""


class ShallowRepositoryError(GitHoursError):
    """Shallow clones have truncated history and cannot be estimated (§5.1)."""


class UnknownBranchError(GitHoursError):
    """The requested branch does not exist as a local ref."""


@dataclass(frozen=True, slots=True)
class Commit:
    """A single commit as needed by the estimator (author date, UTC)."""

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

    Returns:
        Commits ordered newest-first per git traversal, deduplicated by sha.

    Raises:
        RepositoryError: If the path is not a git repository or git is missing.
        ShallowRepositoryError: If the repository is shallow (§5.1.1).
        UnknownBranchError: If ``branch`` does not exist locally (§5.1.2).
    """
    repo_dir = _resolve_repository(path)
    _exit_if_shallow(repo_dir)
    revisions = _select_revisions(repo_dir, branch)
    commits = _traverse(repo_dir, revisions)
    return tuple(_apply_filters(commits, since=since, until=until, include_merges=include_merges))


def _resolve_repository(path: str) -> Path:
    """Validate ``path`` is inside a git work tree and return its directory."""
    if not Path(path).is_dir():
        raise RepositoryError(f"not a git repository: {path!r}")
    result = _run_git(["rev-parse", "--is-inside-work-tree"], cwd=path)
    if result.stdout.strip() != "true":
        reason = result.stderr.strip().splitlines()
        suffix = f" (git: {reason[0]})" if result.returncode != 0 and reason else ""
        raise RepositoryError(f"not a git repository: {path!r}{suffix}")
    return Path(path)


def _exit_if_shallow(repo_dir: Path) -> None:
    """Refuse shallow repositories (fixes upstream checking CWD instead of -p)."""
    shallow_file = _git_dir_path(repo_dir) / "shallow"
    result = _run_git(["rev-parse", "--is-shallow-repository"], cwd=str(repo_dir))
    if result.stdout.strip() == "true" or shallow_file.exists():
        raise ShallowRepositoryError(
            f"cannot analyze a shallow copy of {str(repo_dir)!r}; "
            "run: git fetch --unshallow, before estimating"
        )


def _git_dir_path(repo_dir: Path) -> Path:
    """Absolute path of the repository's git directory (handles worktrees etc.)."""
    result = _run_git(["rev-parse", "--absolute-git-dir"], cwd=str(repo_dir))
    return Path(result.stdout.strip())


def _select_revisions(repo_dir: Path, branch: str | None) -> list[str]:
    """Resolve the revision to traverse: one branch, or all local branches.

    ``--branches`` covers exactly ``refs/heads/*`` (upstream's ref filter), in a
    single traversal that deduplicates shared commits for free.
    """
    if branch is None:
        return ["--branches"]
    refs = _run_git(["for-each-ref", f"refs/heads/{branch}"], cwd=str(repo_dir))
    if not refs.stdout.strip():
        raise UnknownBranchError(f"unknown branch {branch!r} (local branches only)")
    return [branch]


def _traverse(repo_dir: Path, revisions: list[str]) -> tuple[Commit, ...]:
    """Walk commits, unique by sha, parsing the separator-safe pretty format."""
    result = _run_git(
        ["log", *revisions, "--date=unix", f"--pretty=format:{_PRETTY}"],
        cwd=str(repo_dir),
    )
    commits: dict[str, Commit] = {}
    for record in result.stdout.split(_RECORD_SEP):
        record = record.strip("\n")
        if not record:
            continue
        fields = record.split(_FIELD_SEP)
        if len(fields) != 5:
            continue  # defensive: never seen with fixed separators
        sha, timestamp, email, name, subject = fields
        commits.setdefault(
            sha,
            Commit(
                sha=sha,
                date=datetime.fromtimestamp(int(timestamp), tz=UTC),
                author_name=name,
                author_email=email,
                subject=subject,
            ),
        )
    return tuple(commits.values())


def _apply_filters(
    commits: tuple[Commit, ...],
    *,
    since: datetime | None,
    until: datetime | None,
    include_merges: bool,
) -> tuple[Commit, ...]:
    """Date window (strict both sides, upstream isAfter/isBefore) + merges (§5.1)."""
    selected: list[Commit] = []
    for commit in commits:
        if since is not None and commit.date <= since:
            continue
        if until is not None and commit.date >= until:
            continue
        if not include_merges and commit.subject.startswith("Merge "):
            continue
        selected.append(commit)
    return tuple(selected)


def _run_git(args: list[str], cwd: str) -> subprocess.CompletedProcess[str]:
    """Run a git subcommand, translating environment failures into GitHoursError."""
    try:
        return subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RepositoryError("the git executable was not found — is git installed?") from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise RepositoryError(f"failed to run git ({exc.__class__.__name__}): {exc}") from exc
