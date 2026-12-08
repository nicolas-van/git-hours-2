# Changelog

All notable changes to this project are documented here. The format is based
on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- Author emails are now treated case-insensitively: `Same@X.com` and
  `same@x.com` group as one author instead of two. Emails are lowercased at
  the git import (so displayed addresses are lowercase); `-e` alias keys
  match case-insensitively, and alias values keep the case they were
  entered with.

## [0.2.0] - 2026-12-08

### Changed

- Default output is now a human-readable text table (top 50 authors by
  estimated time, with a total line); use `-j`/`--json` for the
  machine-readable JSON document.
- Hour values are no longer rounded in the report; the JSON carries exact
  values, and the text view formats durations in working units (1 work-day
  = 8 h, 1 work-year = 250 work-days).
- In JSON mode, the `total` object is replaced by top-level `totalHours` and
  `totalCommits` keys (breaking change).

## [0.1.3] - 2026-12-07

Re-publication without feature changes.

## [0.1.2] - 2026-12-07

### Fixed

- Fixes estimation algorithm that didn't behaved exactly as specified.

### Changed

- Estimation rewritten as the **documented session model** (owner decision,
  correcting upstream's minimalistic implementation, which contradicted its
  own README/diagrams): sessions are detected from gaps (strict `<`
  threshold kept), each session counts its first-to-last duration, and
  **every** session receives one `--first-commit-add` warm-up credit —
  including each author's first session and a lone commit's zero-length
  session (upstream returned 0 hours there). Net difference vs. upstream's
  code: exactly one credit per author. Verified on Vite's real history:
  14,789 h vs. upstream's 11,925 h = +2 h x 1,432 authors, zero exceptions.
- New CLI invariant: `--first-commit-add` must not exceed
  `--max-commit-diff`; violations are refused as `UsageError` with exit 2
  (and asserted in `estimate_hours` for programmatic misuse). Help text
  and README document the pairing (`-a 300` examples now require `-d 300`).
- Parity goldens regenerated from the JS reference, which now implements
  the same session model with identical float operation order (they pin
  both implementations against each other, not against upstream's bug).
- README example (Vite) re-estimated with the corrected algorithm:
  14,789 h across 10,010 commits; "How it works" steps, notes, and the
  `assets/how-it-works.svg` diagram updated (work example now 420 min = 7 h).
- Minimum supported Python lowered from 3.11 to **3.10** (`requires-python
  >=3.10`): the 3.11-only `datetime.UTC` alias was replaced by
  `datetime.timezone.utc`, and a trailing `Z` in ISO date-times is normalized
  to `+00:00` before parsing (3.10's `fromisoformat` rejects it).
- CI test matrix widened to Python **3.10–3.15**.

## [0.1.0] - 2026-12-07

First release.

### Added

- `git-hours-2` CLI estimating time spent on a git repository, reproducing
  the algorithm, options and defaults of the original
  [git-hours](https://github.com/kimmobrunfeldt/git-hours)
  (commit `c589eea`): `-d/--max-commit-diff`, `-a/--first-commit-add`,
  `-s/--since`, `-u/--until`, `-e/--email` (repeatable aliases),
  `-m/--merge-request`, `-p/--path`, `-b/--branch`, `-V/--version`.
- JSON report on stdout: `{"authors": {email: {"name", "hours", "commits"}}
  sorted by hours ascending, "total": {"hours", "commits"}}`. The nested
  `authors` key is a deliberate deviation from upstream's flat mapping; it is
  always present, including for empty repositories or fully filtered date
  windows (exit 0 with zeroes).
- JSON error envelope on stderr (`{"error": {"type", "message"}}`) with exit
  codes: `0` success, `1` runtime errors (not a git repository, shallow clone,
  unknown branch, failing `git` command, broken stdout pipe), `2` usage errors.
- Zero third-party runtime dependencies: history is read via the `git`
  executable (subprocess), avoiding the native-binding failure that broke the
  original project.
- Test suite (pytest, ≥90% coverage gate) including golden parity cases
  generated from upstream's verbatim JS, end-to-end tests over real temporary
  repositories, and a README/CLI drift guard.
- GitHub Actions CI (Python matrix inside an `ubuntu:22.04` container with git
  2.34), coverage publishing to Coveralls, PyPI publishing via trusted
  publishing on version tags.

[Unreleased]: https://github.com/nicolas-van/git-hours-2/compare/v0.2.0...HEAD
[0.1.2]: https://github.com/nicolas-van/git-hours-2/compare/v0.1.1...v0.1.2
[0.1.0]: https://github.com/nicolas-van/git-hours-2/releases/tag/v0.1.0
