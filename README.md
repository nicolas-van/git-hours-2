# git-hours-2

[![CI](https://github.com/nicolas-van/git-hours-2/actions/workflows/ci.yml/badge.svg)](https://github.com/nicolas-van/git-hours-2/actions/workflows/ci.yml)
[![Coverage Status](https://coveralls.io/repos/github/nicolas-van/git-hours-2/badge.svg?branch=main)](https://coveralls.io/github/nicolas-van/git-hours-2?branch=main)
[![PyPI version](https://img.shields.io/pypi/v/git-hours-2)](https://pypi.org/project/git-hours-2/)
[![Python versions](https://img.shields.io/pypi/pyversions/git-hours-2)](https://pypi.org/project/git-hours-2/)

Estimate time spent on a git repository.

Run it inside a git repository and it prints, as a human-readable table
(or JSON with `-j`), how many hours each author most likely spent coding
there, derived from their commit timestamps.

**For example, the effort hidden in [Vite](https://github.com/vitejs/vite)**
(real run; author identities replaced, only the top five contributors
listed):

```text
Author   Email                      Time  Commits
-------  ------------------  -----------  -------
User 01  user01@example.com    1y 26d 2h     1528
User 02  user02@example.com  173d 1h 59m     1910
User 03  user03@example.com  158d 5h 16m      919
User 04  user04@example.com  121d 2h 39m      591
User 05  user05@example.com   94d 5h 30m      495

Total: 7y 99d (10010 commits, 1432 authors)
```

**More than seven years of full-time work** went into the build tool you
`npm install` without thinking. Run `git-hours-2` on your own repo and see.

> **Note on accuracy:** the figures are heuristics based on commit timing.
> They are useful as a rough sense of the effort invested in a repository,
> but they are not reliable enough to be used for billing.

## How it works

`git-hours-2` cannot know how long you worked on each commit — so it infers
*coding sessions* from commit timing, per author:

![Session accounting on a true time scale: the author's five commits shown as dots with their exact times; each session is a 2 h warm-up credit bar ending at its first commit followed by its counted span; the 5 h gap between sessions comprises 3 uncounted hours plus the 2 credited as session 2's warm-up; total 420 min](https://raw.githubusercontent.com/nicolas-van/git-hours-2/main/assets/how-it-works.svg)

1. **Sort each author's commits by time** and look at every gap between
   consecutive commits.
2. **A gap under the threshold** (`--max-commit-diff`, default 120 min) is
   assumed to be continued work: it counts.
3. **A gap at or over the threshold** closes the current session and starts a
   new one; the gap itself never counts.
4. **Every session receives one fixed warm-up credit**
   (`--first-commit-add`, default 120 min) — nobody commits while they work,
   so the lead-up to a session's first commit is invisible in git. Even a
   lone commit forms a (zero-length) session and is credited. The text view
   formats the hour figures for readability (work-days, work-years).

A repo where people commit constantly is measured mostly by the gaps between
commits; a repo of rare, big commits is measured by the warm-up estimates.
The two knobs (`-d`, `-a`) let you tune the estimator to your team's
committing habits.

## Install

All you need is Python 3.10+ and the `git` command line. Pick any installer —
none of them is a prerequisite:

```bash
# pip — bundled with Python on most systems
python3 -m pip install git-hours-2

# pipx — keeps CLI tools in isolated virtual environments
pipx install git-hours-2

# uv — fast, modern Python tooling
uv tool install git-hours-2
```

## Usage

In the root of a git repository run:

```bash
$ git-hours-2
```

```
options:
  -h, --help                     output usage information
  -V, --version                  output the version number
  -j, --json                     output the report as JSON (default: human-readable text)
  -d, --max-commit-diff MINUTES  maximum difference in minutes between commits
                                 counted to one session. Default: 120
                                 (must be >= --first-commit-add)
  -a, --first-commit-add MINUTES how many minutes first commit of session
                                 should add to total. Default: 120
                                 (must be <= --max-commit-diff)
  -s, --since DATE               analyze data since certain date.
                                 [always|yesterday|today|lastweek|thisweek|yyyy-mm-dd]
                                 Default: always
  -u, --until DATE               analyze data until certain date. Same values.
                                 Default: always
  -e, --email emailOther=emailMain  group person by email address (repeatable).
                                 Default: none
  -m, --merge-request true|false include merge requests into calculation.
                                 Default: true
  -p, --path GIT_REPO            git repository to analyze. Default: .
  -b, --branch BRANCH            analyze only data on the specified branch.
                                 Default: all branches
```

Examples:

```bash
git-hours-2 -j                         # machine-readable report instead of the table
git-hours-2 --max-commit-diff 240    # developers pause up to 4h between commits
git-hours-2 --first-commit-add 60    # ~1 h of warm-up work before a session's first commit
git-hours-2 --since yesterday
git-hours-2 --since 2015-01-31
git-hours-2 --branch master
```

The default table lists the biggest contributors first (top 50 shown) and
ends with the total line, as in the Vite example above. Duration figures are
counted in **working units**: a *work-day* is 8 hours and a *work-year* is
250 work-days (2,000 hours) — the classic full-time schedule. Amounts under
a day display as hours and minutes; JSON mode always reports plain hours.

For machine use, `-j`/`--json` emits a JSON document with three top-level
keys: `authors` (a map of author email to their name, estimated hours and
commit count, sorted by hours ascending), `totalHours` and `totalCommits`.
Email addresses are case-insensitive: they are compared and displayed in
lowercase.

```json
{
  "authors": {
    "alice@example.com": { "name": "Alice", "hours": 3.0, "commits": 42 },
    "bob@example.com":   { "name": "Bob", "hours": 9.0, "commits": 130 }
  },
  "totalHours": 12.0,
  "totalCommits": 172
}
```

## Output contract (for scripting)

The CLI is designed to be embedded in other applications:

- **Default (text)**: stdout carries a human-readable table (top 50 authors
  by estimated time, descending) and a total line.
- **`-j`/`--json`**: stdout carries the report JSON — including "nothing to
  report" cases such as an empty repository or a date window that contains
  no commits, which return the same structure with zeroes (the `authors`
  key is always present, never omitted):
  `{"authors": {}, "totalHours": 0.0, "totalCommits": 0}`.
- **stderr** carries a JSON error envelope whenever the exit code is
  non-zero: `{"error": {"type": "...", "message": "..."}}` where `type` is
  one of `UsageError`, `InvalidDateError`, `RepositoryError`,
  `ShallowRepositoryError`, `UnknownBranchError`.
- Exit codes: `0` success, `1` runtime error, `2` usage/argument error.
- `--help` and `--version` print plain text.

```bash
git-hours-2 -j -p /some/repo | jq .totalHours   # parse the report
git-hours-2 -p /missing 2>&1 >/dev/null | jq .error.type   # → "RepositoryError"
```

## Development

The project is managed with [uv](https://docs.astral.sh/uv/).

```bash
uv sync                      # install dev environment
uv run pytest                # tests + coverage (fail-under gate in pyproject)
uv run ruff check .          # lint
uv run ruff format .         # format
uv run pyright               # strict type checking
uv build                     # build sdist/wheel
```

CI runs all of the above on Python 3.10–3.15, inside an `ubuntu:22.04`
container using that release's own git (2.34), so the tool stays validated
against an older git. See `AGENTS.md` for the full project directive and
`CHANGELOG.md` for release history.

## License & attribution

MIT — see [LICENSE](LICENSE).

This project is a Python reimplementation of the original
[git-hours](https://github.com/kimmobrunfeldt/git-hours) by Kimmo
Brunfeldt (MIT licensed).
