"""Golden tests for the estimation algorithm (AGENTS.md §5.2, §9).

Every case is pinned against the upstream JS behavior reviewed in §5.2 —
including the strict "<" threshold and half-up rounding.
"""

from datetime import datetime, timezone

from git_hours_2 import estimate
from git_hours_2.gitrepo import Commit


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 3, 2, hour, minute, tzinfo=timezone.utc)


class TestEstimateHours:
    def test_fewer_than_two_commits_is_zero(self) -> None:
        assert (
            estimate.estimate_hours([], max_commit_diff_minutes=120, first_commit_add_minutes=120)
            == 0
        )
        assert (
            estimate.estimate_hours(
                [at(10)], max_commit_diff_minutes=120, first_commit_add_minutes=120
            )
            == 0
        )

    def test_same_session_counts_the_gap(self) -> None:
        hours = estimate.estimate_hours(
            [at(10), at(11)], max_commit_diff_minutes=120, first_commit_add_minutes=120
        )
        assert hours == 1

    def test_session_spans_accumulate(self) -> None:
        # 10:00 -> 10:30 -> 11:00 is one session: 0.5 + 0.5 = 1h (§ step1/2).
        hours = estimate.estimate_hours(
            [at(10), at(10, 30), at(11)],
            max_commit_diff_minutes=120,
            first_commit_add_minutes=120,
        )
        assert hours == 1

    def test_gap_exactly_at_threshold_breaks_session(self) -> None:
        # Upstream code uses strict "<" despite the README's "or equal":
        # 120 minutes is NOT same-session; first-commit addition applies.
        hours = estimate.estimate_hours(
            [at(10), at(12)], max_commit_diff_minutes=120, first_commit_add_minutes=120
        )
        assert hours == 2  # 2h blunt estimate, not the 2h gap — same value here
        # ... so distinguish using a different addition:
        hours = estimate.estimate_hours(
            [at(10), at(12)], max_commit_diff_minutes=120, first_commit_add_minutes=300
        )
        assert hours == 5

    def test_gap_just_under_threshold_is_one_session(self) -> None:
        hours = estimate.estimate_hours(
            [at(10), at(11, 59)], max_commit_diff_minutes=120, first_commit_add_minutes=300
        )
        assert hours == 2  # 119/60 = 1.983h rounds to 2, NOT the 5h addition

    def test_unsorted_input_is_sorted(self) -> None:
        hours = estimate.estimate_hours(
            [at(12), at(10)], max_commit_diff_minutes=120, first_commit_add_minutes=120
        )
        assert hours == 2

    def test_duplicate_timestamps_add_zero(self) -> None:
        hours = estimate.estimate_hours(
            [at(10), at(10)], max_commit_diff_minutes=120, first_commit_add_minutes=120
        )
        assert hours == 0

    def test_long_gap_then_session(self) -> None:
        # 10:00, 10:30 (0.5h) ; big break ; 15:00 (last never bills)
        # total = 0.5 + 2.0 = 2.5 -> half-up -> 3  (Python round() would give 2!)
        hours = estimate.estimate_hours(
            [at(10), at(10, 30), at(15)],
            max_commit_diff_minutes=120,
            first_commit_add_minutes=120,
        )
        assert hours == 3
        assert hours != round(2.5)

    def test_first_commit_addition_configurable(self) -> None:
        hours = estimate.estimate_hours(
            [at(9), at(18)], max_commit_diff_minutes=120, first_commit_add_minutes=300
        )
        assert hours == 5


class TestRoundHalfUp:
    def test_half_up_semantics(self) -> None:
        assert estimate.round_half_up(0.5) == 1
        assert estimate.round_half_up(1.5) == 2
        assert estimate.round_half_up(2.5) == 3  # JS Math.round parity
        assert estimate.round_half_up(2.4999) == 2
        assert estimate.round_half_up(0.0) == 0


def commit_at(hour: int, minute: int = 0, *, email: str, name: str = "N") -> Commit:
    return Commit(
        sha=f"{hour}{minute}{email}",
        date=at(hour, minute),
        author_name=name,
        author_email=email,
        subject="s",
    )


class TestEstimateWork:
    def test_groups_by_email(self) -> None:
        work = estimate.estimate_work(
            [
                commit_at(10, email="a@x.com"),
                commit_at(11, email="b@x.com"),
                commit_at(12, email="a@x.com"),
            ],
            max_commit_diff_minutes=120,
            first_commit_add_minutes=120,
            email_aliases={},
        )
        by_email = {author.email: author for author in work.authors}
        assert by_email["a@x.com"].commits == 2
        assert by_email["b@x.com"].commits == 1
        assert work.total_commits == 3
        assert by_email["a@x.com"].hours == 2  # 10->12 is 120min == threshold -> add 2h
        assert by_email["b@x.com"].hours == 0  # single commit group

    def test_aliases_merge_groups(self) -> None:
        work = estimate.estimate_work(
            [
                commit_at(10, email="old@x.com", name="Old"),
                commit_at(10, 30, email="main@x.com", name="Main"),
            ],
            max_commit_diff_minutes=120,
            first_commit_add_minutes=120,
            email_aliases={"old@x.com": "main@x.com"},
        )
        assert [a.email for a in work.authors] == ["main@x.com"]
        assert work.authors[0].commits == 2
        # Name comes from the group's first SCANNED commit (upstream quirk).
        assert work.authors[0].name == "Old"

    def test_empty_email_becomes_unknown(self) -> None:
        work = estimate.estimate_work(
            [commit_at(10, email="", name="NoMail")],
            max_commit_diff_minutes=120,
            first_commit_add_minutes=120,
            email_aliases={},
        )
        assert work.authors[0].email == "unknown"

    def test_hours_ascending_ordering_is_stable(self) -> None:
        commits = [
            commit_at(10, email="busy@x.com"),
            commit_at(11, email="busy@x.com"),
            commit_at(10, email="idle@x.com"),  # single-commit group -> 0h
            commit_at(11, 30, email="medium@x.com"),
            commit_at(12, email="medium@x.com"),
        ]
        work = estimate.estimate_work(
            commits,
            max_commit_diff_minutes=120,
            first_commit_add_minutes=120,
            email_aliases={},
        )
        # idle=0h sorts first; busy and medium both round to 1h and keep their
        # insertion order (Python's sort is stable, like lodash sortBy).
        hours = [author.hours for author in work.authors]
        assert hours == sorted(hours)
        assert [author.email for author in work.authors] == [
            "idle@x.com",
            "busy@x.com",
            "medium@x.com",
        ]

    def test_total_hours_sum_rounded_values(self) -> None:
        # Two authors each with 0.4h sessions -> each rounds to 0; total must be
        # 0 (sum AFTER rounding), not round(0.8) == 1.
        commits = [
            commit_at(10, email="a@x.com"),
            commit_at(10, 24, email="a@x.com"),
            commit_at(11, email="b@x.com"),
            commit_at(11, 24, email="b@x.com"),
        ]
        work = estimate.estimate_work(
            commits,
            max_commit_diff_minutes=120,
            first_commit_add_minutes=120,
            email_aliases={},
        )
        assert all(author.hours == 0 for author in work.authors)
        assert work.total_hours == 0
        assert work.total_commits == 4
