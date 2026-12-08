"""Work-time estimation — the core algorithm (AGENTS.md §5.2).

Implements the coding-session model exactly as upstream git-hours' README
and diagrams describe it — detect sessions from commit gaps, count the
sessions' durations, credit each session one ``--first-commit-add`` for the
invisible warm-up before its first commit:

    hours = (sum(session_durations) + first_commit_add * session_count) / 60

Upstream's *implementation* was more minimalistic and, in places,
contradicted its own documentation (it credited only sessions closed by a
gap and returned 0 for single-commit authors). This port follows the
documented intent; the deviations from upstream's literal code are recorded
in AGENTS.md §1 and §5.2.

Detail easy to get wrong, inherited from upstream's code where upstream was
self-consistent: the session-gap comparison is strict ``<`` (a gap exactly
equal to the threshold starts a new session).

Hours are returned as unrounded floats; formatting/rounding is a display
concern handled by the CLI layer.
"""

from collections.abc import Iterable, Mapping
from datetime import datetime

from git_hours_2.gitrepo import Commit
from git_hours_2.report import AuthorWork, WorkReport


def estimate_hours(
    dates: Iterable[datetime],
    *,
    max_commit_diff_minutes: int,
    first_commit_add_minutes: int,
) -> float:
    """Estimate spent hours from one author's commit dates (AGENTS.md §5.2).

    The model, straightforwardly:
    1. detect the coding *sessions* — consecutive commits whose mutual gaps
       are strictly under ``max_commit_diff_minutes`` stay in one session; a
       gap at or over it starts a new session;
    2. each session's duration is the time between its first and last commit;
    3. the estimate is the sum of session durations plus one
       ``first_commit_add_minutes`` warm-up credit per session.

    Returns unrounded hours (float). Presentation/rounding is a display concern.

    Raises:
        AssertionError: if ``first_commit_add_minutes`` exceeds
        ``max_commit_diff_minutes`` (rejected as usage error at the CLI
        boundary; asserted here for programmatic misuse).
    """
    sorted_dates = sorted(dates)

    # Invariant (enforced at the CLI boundary too, AGENTS.md §4): a credit
    # larger than the session threshold would make "breaks" more generous
    # than whole sessions - meaningless.
    assert first_commit_add_minutes <= max_commit_diff_minutes, (
        f"first_commit_add_minutes ({first_commit_add_minutes}) must not exceed "
        f"max_commit_diff_minutes ({max_commit_diff_minutes})"
    )

    sessions = _detect_sessions(sorted_dates, max_commit_diff_minutes)
    session_minutes = sum((session[-1] - session[0]).total_seconds() / 60 for session in sessions)
    return (session_minutes + first_commit_add_minutes * len(sessions)) / 60


def _detect_sessions(
    sorted_dates: list[datetime], max_commit_diff_minutes: int
) -> list[tuple[datetime, ...]]:
    """Group ascending commit dates into coding sessions (§5.2 step 1).

    A gap of exactly ``max_commit_diff_minutes`` or more starts a new session
    (strict ``<``, as upstream's code has always behaved). No commits at all
    yields no sessions — emptiness needs no special case anywhere.
    """
    sessions: list[list[datetime]] = []
    for date in sorted_dates:
        if sessions:
            gap_minutes = (date - sessions[-1][-1]).total_seconds() / 60
            if gap_minutes < max_commit_diff_minutes:
                sessions[-1].append(date)
                continue
        sessions.append([date])
    return [tuple(session) for session in sessions]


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
    totals summed from unrounded per-author hours, ``"unknown"`` for empty
    emails. Emails are lowercased before grouping (case-insensitive matching,
    §7): the git import already lowercases, this makes hand-built `Commit`
    sequences behave identically; alias keys AND values are lowercased at
    CLI parse.
    """
    commit_list = tuple(commits)
    groups: dict[str, list[Commit]] = {}
    for commit in commit_list:
        email = (commit.author_email or "unknown").lower()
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
