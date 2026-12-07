# Changelog

All notable changes to this project are documented here. The format is based
on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.2] - 2026-12-07

### Changed

- The estimation algorithm now behaves exactly as documented — the session
  model: sessions are detected from commit gaps (strict `<` threshold
  kept), each session counts the time between its first and last commit,
  and **every** session receives one `--first-commit-add` warm-up credit,
  including each author's first session and a lone commit's zero-length
  session. Upstream's implementation dropped those warm-ups (k−1 credits
  per author, 0 h for single-commit authors), contradicting its own
  README and diagrams. The net difference against the original is exactly
  one credit per author — verified on Vite's real history: 14,789 h vs.
  upstream's 11,925 h = +2 h x 1,432 authors, zero exceptions.
- Parity goldens regenerated from the JS reference, which now implements
  the same session model with the identical float operation order as the
  Python code (they pin both implementations against each other).
- README headline example re-measured with the corrected algorithm
  (14,789 h over 10,010 commits) and author identities hidden.

### Added

- Invariant `--first-commit-add <= --max-commit-diff`: the CLI refuses
  violations as `UsageError` with exit 2, `estimate_hours` asserts it,
  and the help text / README document the pairing.
- README "How it works" section with an annotated timeline diagram
  (`assets/how-it-works.svg`) explaining session detection and credits,
  including a worked example (420 min = 7 h).

## [0.1.1] - 2026-12-07

### Changed

- Minimum supported Python lowered to **3.10** (`requires-python >=3.10`):
  3.11-only conveniences replaced (e.g. `datetime.UTC` ->
  `datetime.timezone.utc`), and a trailing `Z` in ISO date-times is
  normalized before parsing (3.10's `fromisoformat` rejects it).
- CI test matrix widened to Python **3.10–3.15**.

### Added

- `CHANGELOG.md` with its upkeep rule (AGENTS.md §2).
- README: pip-first installation recipes and PyPI/Python version shields.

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
  generated from upstream's own JS, end-to-end tests over real temporary
  repositories, and a README/CLI drift guard.
- GitHub Actions CI (Python matrix inside an `ubuntu:22.04` container with git
  2.34), coverage publishing to Coveralls, PyPI publishing via trusted
  publishing on version tags.

[Unreleased]: https://github.com/nicolas-van/git-hours-2/compare/v0.1.2...HEAD
[0.1.2]: https://github.com/nicolas-van/git-hours-2/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/nicolas-van/git-hours-2/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/nicolas-van/git-hours-2/releases/tag/v0.1.0
