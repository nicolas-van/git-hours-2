"""Golden tests for the estimation algorithm (AGENTS.md §5.2, §9).

Every case is pinned against the session model in AGENTS.md §5.2: strict
"<" threshold, session durations + one --first-commit-add credit per
session (a lone commit is a zero-length credited session; no commits -> 0),
half-up rounding.
"""

from datetime import datetime, timezone

import pytest

from git_hours_2 import estimate
from git_hours_2.gitrepo import Commit


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 3, 2, hour, minute, tzinfo=timezone.utc)


class TestEstimateHours:
    def test_no_commits_is_zero(self) -> None:
        assert (
            estimate.estimate_hours([], max_commit_diff_minutes=120, first_commit_add_minutes=120)
            == 0
        )

    def test_single_commit_is_one_credited_zero_length_session(self) -> None:
        # Session model: a lone commit is a 0-minute session, and every
        # session gets the warm-up credit (upstream's code returned 0 here —
        # see AGENTS.md §5.2).
        assert (
            estimate.estimate_hours(
                [at(10)], max_commit_diff_minutes=120, first_commit_add_minutes=120
            )
            == 2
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
        # Strict "<" (upstream code, not its README): a 120-minute gap is NOT
        # same-session -> two sessions, each credited. With credit differing
        # from the gap length the two rules diverge, pinning "<" against a
        # "<=" regression:  "<" -> 2 x 1 h credits = 2 h; "<=" -> 120 min +
        # one 1 h credit = 3 h.
        assert (
            estimate.estimate_hours(
                [at(10), at(12)], max_commit_diff_minutes=120, first_commit_add_minutes=60
            )
            == 2
        )
        # Control where both rules agree (credit == gap length): 4 h either
        # way - documents why discriminating cases must vary credit vs gap.
        assert (
            estimate.estimate_hours(
                [at(10), at(12)], max_commit_diff_minutes=120, first_commit_add_minutes=120
            )
            == 4
        )

    def test_gap_over_threshold_uses_credit_not_gap_time(self) -> None:
        # 200-min gap, d=120, a=60: two sessions x 1 h credit = 2 h.
        # (Counting the gap as work would give 4.33 -> 4 h instead.)
        hours = estimate.estimate_hours(
            [at(10), at(13, 20)], max_commit_diff_minutes=120, first_commit_add_minutes=60
        )
        assert hours == 2

    def test_gap_just_under_threshold_is_one_session(self) -> None:
        # 100-min gap, d=120, a=60: one session: 1.667 h + 1 h credit -> 3.
        # (Treating it as a break would give 2 x 1 h = 2.)
        hours = estimate.estimate_hours(
            [at(10), at(11, 40)], max_commit_diff_minutes=120, first_commit_add_minutes=60
        )
        assert hours == 3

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
        # 9 h gap >= d=300: two sessions; the credit knob scales the total.
        assert (
            estimate.estimate_hours(
                [at(9), at(18)], max_commit_diff_minutes=300, first_commit_add_minutes=60
            )
            == 2
        )
        assert (
            estimate.estimate_hours(
                [at(9), at(18)], max_commit_diff_minutes=300, first_commit_add_minutes=120
            )
            == 4
        )

    def test_credit_larger_than_threshold_is_rejected(self) -> None:
        # AGENTS.md §4/§5.2 invariant: the CLI refuses it as usage error; the
        # pure function asserts it against programmatic misuse.
        with pytest.raises(AssertionError, match="must not exceed"):
            estimate.estimate_hours(
                [at(10), at(11)], max_commit_diff_minutes=120, first_commit_add_minutes=121
            )
        with pytest.raises(AssertionError, match="must not exceed"):
            estimate.estimate_hours([], max_commit_diff_minutes=0, first_commit_add_minutes=1)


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
        assert by_email["b@x.com"].hours == 2  # lone commit: one credited session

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
            commit_at(10, email="idle@x.com"),  # lone commit -> one 2 h session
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
