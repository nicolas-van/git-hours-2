# git-hours-2 — Project Context & Directive

> This file is the authoritative context for humans and AI agents working in this
> repository. Read it fully before making changes, and keep it up to date when
> decisions change.

## 1. Mission

Re-implement [kimmobrunfeldt/git-hours](https://github.com/kimmobrunfeldt/git-hours)
("Estimate time spent on a git repository") in modern Python, because the original
Node.js project is unusable in 2026: it depends on `nodegit` (native libgit2
bindings) which fails to build/install on modern Node versions, and its whole
toolchain (Node 14, `np`, old eslint) is rotted.

The reimplementation must be a **faithful equivalent**: same CLI parameters and
default values, same internal work-time detection algorithm, same JSON output
shape — while being clean, typed, tested, and dependency-light Python.

Like the original (`"main": "./src/index.js"` in package.json), it is also meant
to be usable programmatically — but as a **first-class, side-effect-free Python
API** (§7). The original's module entry point exported nothing and ran the whole
CLI on `require()`; we design a real API instead of cloning that accident, using
Python conventions rather than JS ones.

Reference source studied: upstream commit `c589eea5174ee6439b68b4b437e443e7b6e4bf7b`
(master, as of 2026-12-07), notably `src/index.js` (the entire implementation is
that one file, ~350 lines) and `test/test-functional.js`. The algorithm matches
the README's illustrated description. If upstream files are needed again, clone
`https://github.com/kimmobrunfeldt/git-hours` into `/tmp/opencode/` (scratch
clones there are not permanent; this document is the durable record).

## 2. Hard requirements (from the project owner)

- **Python >= 3.11** (`requires-python = ">=3.11"`), fully type-annotated, modern
  stdlib usage (`pathlib`, `datetime`, `dataclasses`, `zoneinfo`, walrus, etc.).
- **Future-proof code**: zero third-party *runtime* dependencies; third-party deps
  only as dev dependencies. All I/O behind small seams so internals stay pure and
  testable. No deprecated APIs. `py.typed` marker shipped.
- **uv** manages everything: `pyproject.toml` + `uv.lock`, `uv_build` as build
  backend, `uv run ...` for all dev commands, `uv publish` for releases.
- **GitHub Actions CI**: lint + pyright + pytest/coverage on a
  Python 3.11 / 3.12 / 3.13 / 3.14 matrix (ubuntu-latest; a `git` binary is
  preinstalled there and is required for the functional tests).
- **Tests + coverage**: `pytest` + `pytest-cov` (coverage.py), `--cov-fail-under`
  gate, results uploaded/reportable in CI.
- **PyPI deployment** under the distribution name **`git-hours-2`**, via a release
  GitHub Actions workflow triggered on `v*` tags (PyPI trusted publishing or
  `UV_PUBLISH_TOKEN`).
- **pyright** for type checking, `strict` mode, in CI and in pre-commit-ish
  dev flow.

## 3. Distribution & naming decisions

| Aspect | Decision |
| --- | --- |
| PyPI package (distribution) name | `git-hours-2` |
| Import package | `git_hours_2` (avoids shadowing the old PyPI `git-hours` port) |
| Console script | `git-hours-2` (flags are the upstream-compatible part; a distinct binary avoids clobbering other `git-hours` installs) |
| Version | start at `0.1.0`, in `git_hours_2.__init__.__version__`, single source of truth read by `pyproject.toml` dynamically; `--version` prints it |
| License | MIT (upstream is MIT; keep attribution note in README) |
| Build backend | `uv_build` |
| Runtime deps | none — shell out to the `git` executable via `subprocess` |

Why subprocess-git instead of GitPython/pygit2: the original project's fatal flaw
was a native git binding (`nodegit`). `git log --pretty=format:...` needs nothing
but the git binary the user already has, which is the most 2026-proof and
0-dep-proof choice. The git access layer is isolated in one module so pygit2 could
be swapped in later without touching the algorithm.

## 4. CLI contract (argparse)

Flag names, short options, and defaults mirror upstream exactly. Deliberate,
documented divergences from commander.js parsing quirks are allowed where the
original behavior was accidental ("as-reasonably-similar-as-possible", not a
bug-for-bug parser clone).

```
usage: git-hours-2 [-h] [-V] [-d MINUTES] [-a MINUTES] [-s DATE] [-u DATE]
                   [-e OTHER=MAIN]... [-m {true,false}] [-p PATH] [-b BRANCH]
```

| Option | Dest | Default | Semantics |
| --- | --- | --- | --- |
| `-d`, `--max-commit-diff` | int minutes | `120` | Max gap between subsequent commits still counted as the same coding session. Must be a non-negative integer; invalid → usage error (exit 2). |
| `-a`, `--first-commit-add` | int minutes | `120` | Hours credited for the first commit of a session (whose prior work is invisible). Non-negative integer. |
| `-s`, `--since` | date keyword | `always` | One of `always`, `today`, `yesterday`, `thisweek`, `lastweek`, or `YYYY-MM-DD` / `YYYY-MM-DDTHH:MM[:SS]`. Inclusive-ish filter lower bound (see §5.3). |
| `-u`, `--until` | date keyword | `always` | Same keyword set as `--since`. |
| `-e`, `--email` | `OTHER=MAIN` alias | none | Repeatable (`action="append"`). Commits authored by `OTHER` are grouped under `MAIN`. Malformed value → usage error (exit 2). |
| `-m`, `--merge-request` | `true`/`false` (case-insensitive) | `true` | `false` excludes commits whose message starts with `Merge `. |
| `-p`, `--path` | directory | `.` | Repository to analyze. |
| `-b`, `--branch` | name | `None` (all local branches) | Analyze only `refs/heads/<branch>`; unknown branch → error exit 1. |
| `-h`, `--help` | — | — | argparse help, plus an epilog with upstream-style examples. |
| `-V`, `--version` | — | — | Prints package version (argparse `version` action). Upstream uses `-V` (commander), so keep `-V` (plus the Pythonic `--version`). |

Accepted date keywords follow **upstream code**, not its README (the README mentions
a `tonight` keyword that was never implemented; do not implement it either).
Weeks start on **Sunday** to match moment.js's default locale used upstream.
Keyword bounds are computed in the machine's **local timezone** at day/week start,
matching moment. Unlike moment ("parses anything"), non-keyword values are parsed
strictly (`YYYY-MM-DD` at local midnight, or full ISO 8601 date-time); anything
else → usage error (exit 2).

All options accept both `--opt value` and `--opt=value` forms. Unlike commander's
`[optional value]` quirk, every option **requires** its value when given.

Output goes to stdout as pretty-printed JSON (2-space indent). Errors go to
stderr. Exit codes: `0` success, `1` runtime error (not a repo, shallow clone,
unknown branch), `2` usage/argument error.

## 5. Algorithm contract (must match upstream exactly)

### 5.1 Commit collection

1. Refuse shallow repositories (upstream checks `.git/shallow`; we use
   `git rev-parse --is-shallow-repository` **on the resolved `-p` path** — fixes
   upstream's bug of always checking the current directory) → exit 1.
2. Enumerate **local branch refs only** (`git for-each-ref refs/heads/`); with
   `-b BRANCH`, only that ref. Remote branches/tags are not traversed (upstream
   `refs/heads/.*` match).
3. Walk commits reachable from each selected tip (`git log <ref>`), recording per
   commit: sha, **author date** (unix epoch, `%at` — upstream uses
   `commit.date()`, which is the author date), author name (`%an`), author
   email (`%ae`), subject (`%s`). Use `\x1f` field / `\x1e` record separators so
   odd names/subjects parse safely.
4. Deduplicate by sha across branches (shared commits counted once).
5. Apply the date-range filter (§5.3) and, if `-m false`, drop commits whose
   subject `startswith("Merge ")`. These filters happen **before** grouping —
   a commit outside the window contributes nothing to any session.

### 5.2 Grouping & hour estimation

Group commits by author email: apply the `-e` alias map (`OTHER → MAIN`), missing
email → `"unknown"`. Per group, sort author dates ascending (epoch seconds), then:

```
if len(dates) < 2: return 0 hours
total = 0.0
for each date except the last:
    diff_minutes = (next - date) / 60
    if diff_minutes < max_commit_diff_minutes:   # STRICT less-than, as in upstream code
        total += diff_minutes / 60               # same session: count the gap
    else:
        total += first_commit_add_minutes / 60   # session break: blunt estimate of
                                                 # the invisible work before `date`
return round_half_up(total)                      # int
```

Notes that are easy to get wrong:

- Upstream README says "smaller **or equal**"; the upstream **code** uses `<`
  (a gap exactly equal to the threshold ends the session). Follow the code: `<`.
- A long gap charges `first_commit_add` to the *earlier* commit (the presumed
  session's first commit), not the later one; and the **last** commit of each
  group never directly contributes.
- Rounding is per-author, then totals sum the *already rounded* per-author hours.
- Use `math.floor(x + 0.5)` to reproduce JS `Math.round` (half-up toward +∞),
  **not** Python's banker's `round()`.
- Hour diffs are computed on epoch timestamps, so commit timezone offsets don't
  matter (§5.3 date bounds are local-time, though).

### 5.3 Date window

`since`/`until` are the resolved keyword boundaries; commits are kept iff
`since < commit_date < until` (strict both sides — upstream uses moment
`isAfter`/`isBefore`). `always` means unbounded on that side.

## 6. Output contract

JSON object mapping author key → stats, keys inserted **sorted by hours
ascending** (Python dicts preserve insertion order, like JS objects), followed by
the special `total` key. `name` is the author name of the group's first commit.

```json
{
  "alice@example.com": { "name": "Alice", "hours": 3, "commits": 7 },
  "bob@example.com":   { "name": "Bob",   "hours": 11, "commits": 40 },
  "total": { "hours": 14, "commits": 47 }
}
```

`total.commits` counts all collected commits after dedup and filters (including
`unknown`-author ones). An empty repo yields `{"total": {"hours": 0, "commits": 0}}`.
The original prints a JS stack trace on failure; we print a one-line `git-hours-2:
error: <msg>` to stderr instead. A commit with a *null* author (upstream crashes
here) is treated as name `""`, email `"unknown"`.

## 7. Public Python API

The CLI (`cli.py`) is a thin wrapper around the public API, not the other way
around. `src/git_hours_2/__init__.py` re-exports the surface below, defines
`__all__`, and **must be import side-effect-free** (fixing upstream's
run-`main()`-on-import behavior). Everything not re-exported is internal.

Pythonic conventions, not JS ones: synchronous functions (no promises),
keyword-only options, frozen dataclasses instead of ad-hoc dict literals,
timezone-aware `datetime` instead of epoch numbers / `Date` / moment objects,
`str | os.PathLike[str]` repo paths normalized to `pathlib.Path`, exceptions
instead of exit codes, no global mutable `config` — options are explicit
arguments, defaulting to the §4 CLI defaults (single source of truth in
`options.py`).

### 7.1 Types

```python
@dataclass(frozen=True, slots=True)
class Commit:
    sha: str
    date: datetime            # author date (§5.1), aware, stored in UTC
    author_name: str          # "" when the commit has no author name
    author_email: str         # "" when absent; groups as "unknown" (§6)
    subject: str              # first line of the commit message

@dataclass(frozen=True, slots=True)
class AuthorWork:
    email: str                # grouping key: alias applied, or "unknown"
    name: str                 # author name of the group's first commit
    hours: int                # rounded per §5.2
    commits: int

@dataclass(frozen=True, slots=True)
class WorkReport:
    authors: tuple[AuthorWork, ...]  # ordered by hours ascending (§6)
    total_hours: int                   # sum of rounded per-author hours
    total_commits: int                 # after dedup + filters (§5.1)
```

### 7.2 Functions

```python
def get_commits(
    path: str | os.PathLike[str] = ".",
    *,
    branch: str | None = None,
    since: datetime | date | None = None,    # None = "always"
    until: datetime | date | None = None,    # None = "always"
    include_merges: bool = True,
) -> tuple[Commit, ...]: ...
    # git layer of §5.1; naive datetimes / plain dates mean local time;
    # window bounds are strict on both sides (§5.3)

def estimate_hours(
    dates: Iterable[datetime],
    *,
    max_commit_diff_minutes: int = 120,
    first_commit_add_minutes: int = 120,
) -> int: ...
    # pure core of §5.2, bit-for-bit upstream semantics incl. strict "<"
    # and math.floor(x + 0.5) rounding

def estimate_work(
    commits: Iterable[Commit],
    *,
    max_commit_diff_minutes: int = 120,
    first_commit_add_minutes: int = 120,
    email_aliases: Mapping[str, str] | None = None,   # OTHER → MAIN (§5.2)
) -> WorkReport: ...
    # grouping + per-author estimation (§5.2, §6); no I/O

def analyze_repository(
    path: str | os.PathLike[str] = ".",
    *,
    branch: str | None = None,
    since: datetime | date | None = None,
    until: datetime | date | None = None,
    include_merges: bool = True,
    max_commit_diff_minutes: int = 120,
    first_commit_add_minutes: int = 120,
    email_aliases: Mapping[str, str] | None = None,
) -> WorkReport: ...
    # convenience wrapper: get_commits + estimate_work

def to_dict(report: WorkReport) -> dict[str, dict[str, str | int]]: ...
    # the §6 structure as insertion-ordered dicts
    # (email keys → {"name", "hours", "commits"}, then "total"); JSON-safe,
    # no Any at the boundary

def to_json(report: WorkReport, *, indent: int = 2) -> str: ...
```

Date *keywords* (`today`, `yesterday`, `thisweek`, `lastweek`) are a CLI input
concern, resolved to `datetime`s in `dates.py` and passed to `get_commits`/
`analyze_repository` as such. The API takes real datetimes, not strings — that
is the main deliberate non-equivalence with the original, in the Pythonic
direction.

### 7.3 Errors

`git_hours_2.errors` (re-exported from the root package): `GitHoursError`
(base), `RepositoryError` (path is not a git repo / `git` executable missing),
`ShallowRepositoryError`, `UnknownBranchError`, `InvalidDateError`,
`InvalidAliasError`. API functions raise these; library callers must never see
`SystemExit` from them. Only `cli.py` converts errors to stderr + exit 1, and
bad argv (argparse, `InvalidDateError`, `InvalidAliasError` at the boundary) to
exit 2.

### 7.4 Example

```python
from git_hours_2 import analyze_repository, to_json

report = analyze_repository("/home/dev/projects/some-repo", include_merges=False)
print(report.total_hours, report.total_commits)
for author in report.authors:
    print(author.email, author.name, author.hours, author.commits)

print(to_json(report))  # upstream-compatible JSON
```

Repo paths are used as given (`pathlib.Path`; no automatic `~` expansion —
callers can `Path.home()` themselves).

## 8. Known upstream quirks — explicitly NOT reproduced

- The default `emailAliases = {'linus@torvalds.com': 'linus@linux.com'}` is dead
  code upstream (clobbered before use). Default alias map: empty.
- `--merge-request` accepted any string and compared `=== 'true'`; we validate.
- `-e` invalid values were logged to stderr and silently ignored; we exit 2.
- commander optional-argument quirks (e.g. `--since` flag with no value) — argparse
  requires values.
- Repo detection quirk: upstream needed you to be in the repo root *unless* `-p`
  was given; ours resolves `-p` properly.
- Module-entry quirk: `require('git-hours')` runs the CLI and exports nothing;
  ours imports cleanly and exposes the explicit API (§7).

## 9. Repository layout

```
git-hours-2/
├── AGENTS.md                  ← this file (keep updated)
├── README.md                  ← user-facing; usage, install via uv tool / pipx, examples
├── LICENSE                    ← MIT
├── pyproject.toml             ← project metadata, uv_build, ruff, pyright, pytest, coverage config
├── uv.lock
├── .github/workflows/
│   ├── ci.yml                 ← lint + pyright + pytest/coverage, matrix 3.11–3.14
│   └── release.yml            ← on tag v*: uv build + uv publish to PyPI
├── src/git_hours_2/
│   ├── __init__.py            ← __version__ (single source of truth) + public API re-exports, __all__ (§7)
│   ├── __main__.py            ← python -m git_hours_2
│   ├── cli.py                 ← argparse parsing → Options; main(argv) entry point; thin wrapper over the API
│   ├── options.py             ← frozen dataclass Options + defaults (shared with API defaults, §7)
│   ├── errors.py              ← exception hierarchy (§7.3)
│   ├── dates.py               ← keyword/date parsing → aware datetimes (clock injectable)
│   ├── gitrepo.py             ← subprocess git backend: commits enumeration; only module touching git
│   ├── estimate.py            ← estimate_hours(dates, ...) — pure function, the core algorithm
│   ├── report.py              ← grouping, aliasing, totals, JSON rendering
│   └── py.typed
└── tests/
    ├── test_estimate.py       ← algorithm edge cases (see §10)
    ├── test_dates.py          ← keyword resolution (frozen clock), strict parsing
    ├── test_gitrepo.py        ← parsing of git output; real mini-repos in tmp_path
    ├── test_report.py         ← grouping/alias/order/total/JSON shape
    ├── test_api.py            ← public surface: exports, purity of import, dataclasses, error types
    └── test_cli.py            ← end-to-end via main(argv) + real temp git repos; exit codes
```

Keep modules small and pure: `estimate.py` and `report.py` must have no I/O;
`cli.py` wires everything; only `gitrepo.py` invokes subprocesses; the clock is a
parameter/default so tests freeze time.

## 10. Testing strategy

- **Unit**: `estimate_hours` golden cases — <2 commits → 0; gap exactly == threshold
  → session break (strict `<`); multi-commit session accumulates the sum of gaps
  (i.e. last−first within a session); half-up rounding boundary (e.g. 2.5 → 3);
  zero/negative-free inputs.
- **Dates**: keywords with injected fixed "now" (Tue vs Sun edge behavior for
  week=Sunday-start), `YYYY-MM-DD` local midnight, strict rejection of garbage,
  `always` sentinel.
- **Git layer**: functional tests build throwaway repos with `git init -b main` +
  authored commits via `--date` and `GIT_AUTHOR_*` env (set `user.email/name`
  locally; CI has git preinstalled; skip with a clear reason if absent), including
  branch dedup (shared commits across two branches counted once), merge-commit
  exclusion, `-b` filtering, shallow-repo refusal (use `git clone --depth` or
  write `.git/shallow`).
- **CLI**: run `main([...])` against temp repos; assert JSON shape, per-author
  hours, totals, exit codes for error paths.
- **API**: `import git_hours_2` must have no side effects (no subprocesses, no
  time reads); `__all__` matches §7; error paths raise `errors.*` types, never
  `SystemExit`; API results and CLI output agree on the same repos.
- Coverage gate: `--cov-fail-under=90` (raise toward 95+ as the suite matures; do
  not game coverage with no-op tests).

## 11. Style & tooling conventions

- `ruff` for lint + format (`ruff check`, `ruff format`), line length 88–100,
  rules: default `E,F,I,UP,B,SIM,RSE`-ish; import sorting enforced.
- `pyright --outputjson` in **strict** mode; no `Any` leaks at module boundaries;
  no `# type: ignore` without a justification comment.
- Public functions: docstrings stating semantics (especially any that must match
  upstream bit-for-bit — cite the upstream line/decision in the docstring).
- Commit messages: imperative, focused; keep the repo linear with PRs.
- Never break the §4/§5/§6/§7 contracts casually: algorithm/CLI/API changes
  require a deliberate decision recorded in this file.

## 12. Common commands

```bash
uv sync                              # install dev env
uv run git-hours-2 --help            # run the CLI
uv run pytest                        # tests (config in pyproject: addopts incl. --cov)
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv build && uv publish               # local build / release (normally via tag in CI)
```

## 13. Status & next steps

- [x] Study upstream (`src/index.js` @ `c589eea`), capture CLI/algorithm/output contracts (this file).
- [x] Define the public Python API (§7): dataclasses, functions, exceptions; CLI is a thin wrapper.
- [ ] Scaffold: `pyproject.toml`, `src/`, `tests/`, workflows, README, LICENSE, uv init/lock.
- [ ] Core: `errors.py`, `gitrepo.py`, `estimate.py`, `report.py`, `dates.py`, `cli.py`, API exports in `__init__.py`.
- [ ] CI green: lint, pyright strict, pytest+coverage matrix.
- [ ] v0.1.0 tag → PyPI release of `git-hours-2`.
- [ ] Post-release: compare output against original expectations on a real repo (e.g. re-run upstream logic in JS or check README's bootstrap figure qualitatively).
