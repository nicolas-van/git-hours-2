"""Regenerate the session-model behavior snapshot.

Usage:

    uv run python tools/generate_session_snapshot.py

Writes `tests/data/session_model_snapshot.json`, which pins, for a
deterministic seeded corpus of 232 hour cases and 40 grouping scenarios:

- per-author hour estimates (session detection, strict "<" threshold,
  per-session credit), stored as unrounded floats;
- grouping: email aliasing, "unknown" fallback, stable hours-ascending
  author order, name-from-first-scanned-commit, totals as sum of per-author
  unrounded hours;
- the JSON-ready report document (`WorkReport.to_dict()`), including
  top-level and author key
  ORDER (the snapshot file is JSON and JSON objects keep insertion order).

This is a REGRESSION snapshot, produced by the package itself: it cannot
catch a semantic change made jointly to the code and this generator - that
is what the hand-written cases in tests/test_estimate.py and the contracts
in AGENTS.md §5.2 are for. Regenerate ONLY as part of an intentional,
reviewed behavior change, and read the snapshot diff carefully; the test
suite failing against a stale snapshot is the tripwire this file exists to
arm.
"""

import json
import random
from datetime import datetime, timezone
from pathlib import Path

from git_hours_2.estimate import estimate_hours, estimate_work
from git_hours_2.gitrepo import Commit

SEED = 20261207
BASE = 1767225600  # 2026-01-01T00:00:00Z; git's native resolution is seconds
OUT = Path(__file__).resolve().parent.parent / "tests" / "data" / "session_model_snapshot.json"

PEOPLE = ["a@x.com", "b@x.com", "c@x.com", "", "dup@x.com"]
DIFFICULTIES = [120, 120, 180, 60, 240, 300, 30, 1, 0]  # max_commit_diff values

# Hand-picked boundary scenarios: exact threshold, just-under, credit on
# breaks, duplicate timestamps, single commit, empty, half-up edges.
BOUNDARY_SPECS: list[tuple[list[int], int, int]] = [
    ([0, 120 * 60], 120, 120),  # gap exactly at threshold: two sessions
    ([0, 120 * 60], 120, 60),  # discriminating: "<" -> 2h, "<=" -> 3h
    ([0, 60 * 60], 60, 30),  # discriminating: "<" -> 1h, "<=" -> 1.5h->2
    ([0, 119], 120, 120),  # seconds-long gap, rounds to the credit alone
    ([0, 121], 120, 120),
    ([0, 90 * 60, 150 * 60], 120, 120),  # session tail + break
    ([0, 150 * 60, 151 * 60], 120, 120),  # break, then 1-min session
    ([0, 30 * 60], 300, 300),  # 5.5 h raw -> half-up
    ([0, 60, 24 * 3600], 120, 120),  # duplicate timestamp + break
    ([0], 120, 120),  # lone commit
    ([], 120, 120),  # no commits
    ([0, 24 * 3600, 48 * 3600], 150, 150),  # three 2.5 h sessions
]


def _dates(seconds: list[int]) -> list[datetime]:
    return [datetime.fromtimestamp(BASE + offset, timezone.utc) for offset in seconds]


def _hour_cases(rng: random.Random) -> list[dict[str, object]]:
    cases: list[dict[str, object]] = []
    for _ in range(220):
        threshold = rng.choice(DIFFICULTIES)
        credit = rng.randint(0, threshold)  # invariant: credit <= threshold
        cursor = rng.randrange(0, 100_000)
        seconds = [cursor]
        for _ in range(rng.randint(1, 14) - 1):
            cursor += rng.randrange(0, 40_000)
            seconds.append(cursor)
        expected = estimate_hours(
            _dates(seconds),
            max_commit_diff_minutes=threshold,
            first_commit_add_minutes=credit,
        )
        cases.append(
            {
                "seconds": seconds,
                "max_commit_diff_minutes": threshold,
                "first_commit_add_minutes": credit,
                "expected": expected,
            }
        )
    for offsets, threshold, credit in BOUNDARY_SPECS:
        expected = estimate_hours(
            _dates(offsets),
            max_commit_diff_minutes=threshold,
            first_commit_add_minutes=credit,
        )
        cases.append(
            {
                "seconds": offsets,
                "max_commit_diff_minutes": threshold,
                "first_commit_add_minutes": credit,
                "expected": expected,
            }
        )
    return cases


def _group_cases(rng: random.Random) -> list[dict[str, object]]:
    cases: list[dict[str, object]] = []
    for scenario in range(40):
        n = rng.randint(1, 20)
        commits = [
            {
                "sha": f"sha{scenario}-{index}",
                "seconds": rng.randrange(0, 100_000),
                "email": rng.choice(PEOPLE),
                "name": f"Name-{index}",
            }
            for index in range(n)
        ]
        aliases = {"dup@x.com": "a@x.com", "": "empty@x.com"} if rng.random() < 0.5 else {}
        threshold = rng.choice([120, 60])
        credit = rng.randint(0, threshold)
        work = estimate_work(
            [
                Commit(
                    sha=item["sha"],
                    date=datetime.fromtimestamp(BASE + item["seconds"], timezone.utc),
                    author_name=item["name"],
                    author_email=item["email"],
                    subject="whatever",
                )
                for item in commits
            ],
            max_commit_diff_minutes=threshold,
            first_commit_add_minutes=credit,
            email_aliases=aliases,
        )
        cases.append(
            {
                "commits": commits,
                "email_aliases": aliases,
                "max_commit_diff_minutes": threshold,
                "first_commit_add_minutes": credit,
                "expected": work.to_dict(),
            }
        )
    return cases


def main() -> None:
    rng = random.Random(SEED)
    payload = {
        "seed": SEED,
        "note": "regenerate with: uv run python tools/generate_session_snapshot.py",
        "hours_cases": _hour_cases(rng),
        "group_cases": _group_cases(rng),
    }
    OUT.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    print(
        f"wrote {OUT}: {len(payload['hours_cases'])} hour cases, "
        f"{len(payload['group_cases'])} group cases"
    )


if __name__ == "__main__":
    main()
