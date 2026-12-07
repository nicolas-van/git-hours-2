# git-hours-2

[![CI](https://github.com/nicolas-van/git-hours-2/actions/workflows/ci.yml/badge.svg)](https://github.com/nicolas-van/git-hours-2/actions/workflows/ci.yml)
[![Coverage Status](https://coveralls.io/repos/github/nicolas-van/git-hours-2/badge.svg?branch=main)](https://coveralls.io/github/nicolas-van/git-hours-2?branch=main)
[![PyPI version](https://img.shields.io/pypi/v/git-hours-2)](https://pypi.org/project/git-hours-2/)
[![Python versions](https://img.shields.io/pypi/pyversions/git-hours-2)](https://pypi.org/project/git-hours-2/)

Estimate time spent on a git repository.

Run it inside a git repository and it prints, as JSON, how many hours each
author most likely spent coding there, derived from their commit timestamps.

**For example, the effort hidden in [Vite](https://github.com/vitejs/vite)**
(1,432 authors, names hidden here — the tool reports them as recorded in
commits):

```json
{
  "authors": {
    "...": "...",
    "...": { "name": "...", "hours": 1269, "commits": 919 },
    "...": { "name": "...", "hours": 1386, "commits": 1910 },
    "...": { "name": "...", "hours": 2210, "commits": 1528 }
  },
  "total": { "hours": 14789, "commits": 10010 }
}
```

**More than five years of full-time work** went into the build tool you
`npm install` without thinking. Run `git-hours-2` on your own repo and see.

> **Note on accuracy:** the figures are heuristics based on commit timing.
> They are useful as a rough sense of the effort invested in a repository,
> but they are not reliable enough to be used for billing.

## Why git-hours-2?

`git-hours-2` is a modern Python reimplementation of
[git-hours](https://github.com/kimmobrunfeldt/git-hours), the classic hours
estimator by Kimmo Brunfeldt — which no longer installs. Why it's the way to
run that idea today:

- **It installs in 2026.** The original's native git binding (nodegit) was
  never updated for modern Node versions, so it no longer builds. This port
  has **zero runtime dependencies** — just Python and the `git` you already
  have.
- **The same tool you remember.** Identical CLI options, defaults, and
  session detection as the original — plus one fix: *every* coding session
  gets its warm-up credit (see below; the original's code missed each
  author's very first session, contradicting its own documentation).
- **Built to be trusted.** The algorithm is pinned by golden tests generated
  from an independent JS reference, and cross-checked on Vite's 10,010-commit
  history, where the difference against the original is *exactly*
  `--first-commit-add` for every one of its 1,432 authors — no exceptions,
  no surprises.

## How it works

`git-hours-2` cannot know how long you worked on each commit — so it infers
*coding sessions* from commit timing, per author:

![Session inference: gaps under the threshold count as work, a big gap closes one session and starts a new one, and every session receives one fixed warm-up credit](assets/how-it-works.svg)

1. **Sort each author's commits by time** and look at every gap between
   consecutive commits.
2. **A gap under the threshold** (`--max-commit-diff`, default 120 min) is
   assumed to be continued work: it counts.
3. **A gap at or over the threshold** closes the current session and starts a
   new one; the gap itself never counts.
4. **Every session receives one fixed warm-up credit**
   (`--first-commit-add`, default 120 min) — nobody commits while they work,
   so the lead-up to a session's first commit is invisible in git. Even a
   lone commit forms a (zero-length) session and is credited; the last
   commit never bills directly, and time after it stays invisible. Hours
   are rounded per author, then summed. The credit may never exceed the
   threshold itself (`-a` ≤ `-d`) — an invisible warm-up should not be worth
   more than a full session.

> **A note on the original.** git-hours' own README and diagrams describe
> this sessions-first model with a credit per session, but its
> implementation only credited sessions *closed* by a gap (losing every
> author's first warm-up) and returned 0 for authors with a single commit.
> We implement the documented model; against upstream's code our numbers
> differ by exactly one `--first-commit-add` per author, and nothing else.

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
git-hours-2 --max-commit-diff 240    # developers pause up to 4h between commits
git-hours-2 --first-commit-add 60    # ~1 h of warm-up work before a session's first commit
git-hours-2 --since yesterday
git-hours-2 --since 2015-01-31
git-hours-2 --branch master
```

Output is a JSON document with two top-level keys: `authors` (a map of
author email to their name, estimated hours and commit count, sorted by
hours ascending) and `total`.

```json
{
  "authors": {
    "alice@example.com": { "name": "Alice", "hours": 3, "commits": 42 },
    "bob@example.com":   { "name": "Bob", "hours": 9, "commits": 130 }
  },
  "total": { "hours": 12, "commits": 172 }
}
```

## Output contract (for scripting)

The CLI is designed to be embedded in other applications:

- **stdout** carries the report JSON in every successful run — including
  "nothing to report" cases such as an empty repository or a date window
  that contains no commits, which return the same structure with zeroes
  (the `authors` key is always present, never omitted):
  `{"authors": {}, "total": {"hours": 0, "commits": 0}}`.
- **stderr** carries a JSON error envelope whenever the exit code is
  non-zero: `{"error": {"type": "...", "message": "..."}}` where `type` is
  one of `UsageError`, `InvalidDateError`, `RepositoryError`,
  `ShallowRepositoryError`, `UnknownBranchError`.
- Exit codes: `0` success, `1` runtime error, `2` usage/argument error.
- Only `--help` and `--version` print plain text.

```bash
git-hours-2 -p /some/repo | jq .total          # parse the report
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
