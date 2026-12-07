"""Golden tests for the estimation algorithm (AGENTS.md §5.2, §9).

Every case is pinned against the reference model in AGENTS.md §5.2:
strict "<" threshold, ONE --first-commit-add credit per session (the
documented deviation from upstream's k-1), half-up rounding, and the
<2-commit special case.
"""

from datetime import datetime, timezone

from git_hours_2 import estimate
from git_hours_2.gitrepo import Commit


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 3, 2, hour, minute, tzinfo=timezone.utc)


class TestEstimateHours:
    def test_fewer_than_two_commits_is_zero(self) -> None:
        # Upstream special case, kept: no session edges visible at all.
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

    def test_single_session_is_gaps_plus_one_credit(self) -> None:
        # 10:00 -> 11:00 one session: 1 h of gap + 2 h warm-up credit = 3.
        hours = estimate.estimate_hours(
            [at(10), at(11)], max_commit_diff_minutes=120, first_commit_add_minutes=120
        )
        assert hours == 3

    def test_session_spans_accumulate(self) -> None:
        # 10:00, 10:30, 11:00 is one session: 0.5 + 0.5 gaps + 2 credit = 3.
        hours = estimate.estimate_hours(
            [at(10), at(10, 30), at(11)],
            max_commit_diff_minutes=120,
            first_commit_add_minutes=120,
        )
        assert hours == 3

    def test_gap_exactly_at_threshold_breaks_session(self) -> None:
        # Strict "<" (upstream code, not its README): 120-minute gap opens a
        # second session -> TWO credits (this is where upstream gave one).
        hours = estimate.estimate_hours(
            [at(10), at(12)], max_commit_diff_minutes=120, first_commit_add_minutes=120
        )
        assert hours == 4
        hours = estimate.estimate_hours(
            [at(10), at(12)], max_commit_diff_minutes=120, first_commit_add_minutes=300
        )
        assert hours == 10

    def test_gap_just_under_threshold_is_one_session(self) -> None:
        hours = estimate.estimate_hours(
            [at(10), at(11, 59)], max_commit_diff_minutes=120, first_commit_add_minutes=300
        )
        # 119 min as work (1.983 h) + one 5 h credit = 6.98 -> 7, not 10.
        assert hours == 7

    def test_unsorted_input_is_sorted(self) -> None:
        hours = estimate.estimate_hours(
            [at(12), at(10)], max_commit_diff_minutes=120, first_commit_add_minutes=120
        )
        assert hours == 4  # same as sorted 10 -> 12: two sessions

    def test_duplicate_timestamps_still_credit_the_session(self) -> None:
        hours = estimate.estimate_hours(
            [at(10), at(10)], max_commit_diff_minutes=120, first_commit_add_minutes=120
        )
        assert hours == 2  # zero work counted, one session credited

    def test_two_sessions_then_open_tail_still_credited(self) -> None:
        # 10:00, 10:30 (0.5 h) | big break closes S1 | 15:00 starts S2 (tail).
        # Deviation: the tail session IS credited. 0.5 + 2 + 2 = 4.5 -> 5.
        hours = estimate.estimate_hours(
            [at(10), at(10, 30), at(15)],
            max_commit_diff_minutes=120,
            first_commit_add_minutes=120,
        )
        assert hours == 5
        assert hours != round(4.5)  # proves half-up, not banker's rounding

    def test_first_commit_addition_configurable(self) -> None:
        hours = estimate.estimate_hours(
            [at(9), at(18)], max_commit_diff_minutes=120, first_commit_add_minutes=300
        )
        # 9 h gap is a break: two sessions x 5 h credits = 10 h (gap uncounted).
        assert hours == 10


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
        assert by_email["a@x.com"].hours == 4  # 10->12 break: two sessions credited
        assert by_email["b@x.com"].hours == 0  # single commit, <2 special case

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
        assert [author.email for author in work.authors] == ["main@x.com"]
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
            commit_at(11, email="busy@x.com"),  # 1 h + 2 h credit = 3 h
            commit_at(10, email="idle@x.com"),  # single commit -> 0 h
            commit_at(11, 30, email="medium@x.com"),
            commit_at(12, email="medium@x.com"),  # 0.5 h + 2 h = 2.5 -> 3 h
        ]
        work = estimate.estimate_work(
            commits,
            max_commit_diff_minutes=120,
            first_commit_add_minutes=120,
            email_aliases={},
        )
        hours = [author.hours for author in work.authors]
        assert hours == sorted(hours)
        assert [author.email for author in work.authors] == [
            "idle@x.com",
            "busy@x.com",
            "medium@x.com",
        ]

    def test_total_hours_sum_rounded_values(self) -> None:
        # Two authors, each raw 2.4 h (24 min gap + 2 h credit). Rounded to 2
        # each -> total 4; rounding the raw sum (4.8) would give 5 instead.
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
        assert all(author.hours == 2 for author in work.authors)
        assert work.total_hours == 4
