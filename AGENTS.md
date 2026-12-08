# git-hours-2 — Project Context & Directive

> This file is the authoritative context for humans and AI agents working in this
> repository. Read it fully before making changes, and keep it up to date when
> decisions change.

## 1. Mission

Re-implement [kimmobrunfeldt/git-hours](https://github.com/kimmobrunfeldt/git-hours)
("Estimate time spent on a git repository") in modern Python, because the original
Node.js project is unusable in 2026: it depends on `nodegit` (native libgit2
bindings) which fails to build/install on modern Node versions, and its whole
toolchain (Node 14, `np`, old eslint) is no longer maintained.

The reimplementation must be a **faithful equivalent**: same CLI parameters and
default values, same report structure semantics (estimates, grouping,
ordering) — with owner-approved deviations, recorded in §5.2 and §6: (1) the
JSON nests per-author entries under an `authors` key instead of mixing them
with `total` at top level; (2) the default report is a human-readable text
table with `-j`/`--json` opting into the JSON document; (3) the estimation follows the *session model*
that upstream's README and diagrams describe — every session (including a
lone commit's) receives one `--first-commit-add` credit — correcting
upstream's accumulator code, which credited only gap-closed sessions and
zeroed single-commit authors; (4) `--first-commit-add <= --max-commit-diff`
is a hard constraint (§4). Everything else — strict `<` thresholds, alias
grouping, unrounded float hours, per-author totals — is pinned by hand-written
unit tests plus a committed regression snapshot
(`tools/generate_session_snapshot.py`). All of this in clean, typed,
tested, dependency-light Python.

**No public API product.** The original was never designed as an importable
library: its `package.json` declared a `main` entry, but the module exported
nothing and ran the entire CLI on `require()` (an accident, not an API). We
therefore do *not* ship a documented public API surface. The deliverable is the
CLI. Code is still modular with pure internal functions (`estimate.py`,
`report.py`, ...) so it is trivially importable in tests and easy to build on
informally, but only CLI behavior (§4–§6) is a compatibility contract.

Reference source studied: upstream commit `c589eea5174ee6439b68b4b437e443e7b6e4bf7b`
(master, as of 2026-12-07), notably `src/index.js` (the entire implementation is
that one file, ~350 lines) and `test/test-functional.js`. The algorithm matches
the README's illustrated description. If upstream files are needed again, clone
`https://github.com/kimmobrunfeldt/git-hours` into `/tmp/opencode/` (scratch
clones there are not permanent; this document is the durable record).

## 2. Hard requirements (from the project owner)

- **Python >= 3.10** (`requires-python = ">=3.10"`), fully type-annotated, modern
  stdlib usage (`pathlib`, `datetime`, `dataclasses`, `zoneinfo`, walrus, etc.).
  When 3.11+-only conveniences exist (e.g. the `datetime.UTC` alias,
  extended `fromisoformat` incl. bare `Z`), code must still hold on 3.10.
- **Future-proof code**: zero third-party *runtime* dependencies; third-party deps
  only as dev dependencies. All I/O behind small seams so internals stay pure and
  testable. No deprecated APIs. `py.typed` marker shipped.
- **uv** manages everything: `pyproject.toml` + `uv.lock`, `uv_build` as build
  backend, `uv run ...` for all dev commands, `uv publish` for releases.
- **GitHub Actions CI**: lint + pyright + pytest/coverage on a
  Python 3.10 / 3.11 / 3.12 / 3.13 / 3.14 / 3.15 matrix, running **inside an
  `ubuntu:22.04` container** to validate against that release's old git (2.34).
  Caveat discovered empirically: the *bare* `ubuntu-22.04` runner image ships a
  PPA git (~2.56), so the container (git installed from jammy apt) is what makes
  the pin meaningful. Keep it unless the minimum-supported-git decision changes.
- **Tests + coverage**: `pytest` + `pytest-cov` (coverage.py), `--cov-fail-under`
  gate. Coverage is published to **Coveralls**
  (https://coveralls.io/github/nicolas-van/git-hours-2) from CI using the
  matrix-parallel upload + finish pattern (`coverallsapp/github-action@v2`,
  flag per Python version). Owner one-time setup: connect the repo on
  coveralls.io, set the `COVERALLS_REPO_TOKEN` repo secret — until then the
  upload steps self-skip (guarded by `if: env.COVERALLS_REPO_TOKEN != ''`) so
  CI stays green; no workflow edit needed to activate. The README shows CI +
  Coveralls shields.
- **PyPI deployment** under the distribution name **`git-hours-2`**, via a release
  GitHub Actions workflow triggered on `v*` tags (PyPI trusted publishing or
  `UV_PUBLISH_TOKEN`).
- **pyright** for type checking, `strict` mode, in CI and in pre-commit-ish
  dev flow.

- **Changelog**: `CHANGELOG.md` (Keep a Changelog format, SemVer) is the
  release history. Any commit changing user-visible behavior adds an entry
  under `[Unreleased]` in the same commit; a release bumps `version` in
  `pyproject.toml`, renames `[Unreleased]` to a dated version section, and
  tags `vX.Y.Z`.

## 3. Distribution & naming decisions

| Aspect | Decision |
| --- | --- |
| PyPI package (distribution) name | `git-hours-2` |
| Import package | `git_hours_2` (avoids shadowing the old PyPI `git-hours` port) |
| Console script | `git-hours-2` (flags are the upstream-compatible part; a distinct binary avoids clobbering other `git-hours` installs) |
| Version | start at `0.1.0`, declared once in `pyproject.toml` (uv_build has no dynamic-version support); exposed at runtime as `git_hours_2.__version__` via `importlib.metadata`; `-V/--version` prints it |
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
usage: git-hours-2 [-h] [-V] [-j] [-d MINUTES] [-a MINUTES] [-s DATE] [-u DATE]
                   [-e OTHER=MAIN]... [-m {true,false}] [-p PATH] [-b BRANCH]
```

| Option | Dest | Default | Semantics |
| --- | --- | --- | --- |
| `-d`, `--max-commit-diff` | int minutes | `120` | Max gap between subsequent commits still counted as the same coding session. Must be a non-negative integer; invalid → usage error (exit 2). Must be >= `--first-commit-add` (cross-option check → UsageError exit 2). |
| `-a`, `--first-commit-add` | int minutes | `120` | Warm-up minutes credited per detected session (§5.2). Non-negative integer; must be <= `--max-commit-diff` (else UsageError exit 2). |
| `-s`, `--since` | date keyword | `always` | One of `always`, `today`, `yesterday`, `thisweek`, `lastweek`, or `YYYY-MM-DD` / `YYYY-MM-DDTHH:MM[:SS]`. Inclusive-ish filter lower bound (see §5.3). |
| `-u`, `--until` | date keyword | `always` | Same keyword set as `--since`. |
| `-e`, `--email` | `OTHER=MAIN` alias | none | Repeatable (`action="append"`). Commits authored by `OTHER` are grouped under `MAIN`. `OTHER` is matched case-insensitively (keys lowercased at parse); `MAIN` is kept and displayed as entered. Malformed value → usage error (exit 2). |
| `-m`, `--merge-request` | `true`/`false` (case-insensitive) | `true` | `false` excludes commits whose message starts with `Merge `. |
| `-p`, `--path` | directory | `.` | Repository to analyze. |
| `-b`, `--branch` | name | `None` (all local branches) | Analyze only `refs/heads/<branch>`; unknown branch → error exit 1. |
| `-h`, `--help` | — | — | argparse help, plus an epilog with upstream-style examples. |
| `-V`, `--version` | — | — | Prints package version (argparse `version` action). Upstream uses `-V` (commander), so keep `-V` (plus the Pythonic `--version`). |
| `-j`, `--json` | bool | `False` | Select JSON output instead of the default human-readable text report (owner decision; breaking change). |

Accepted date keywords follow **upstream code**, not its README (the README mentions
a `tonight` keyword that was never implemented; do not implement it either).
Weeks start on **Sunday** to match moment.js's default locale used upstream.
Keyword bounds are computed in the machine's **local timezone** at day/week start,
matching moment. Unlike moment ("parses anything"), non-keyword values are parsed
strictly (`YYYY-MM-DD` at local midnight, or full ISO 8601 date-time); anything
else → usage error (exit 2).

All options accept both `--opt value` and `--opt=value` forms. Unlike commander's
`[optional value]` quirk, every option **requires** its value when given.

By default stdout carries a human-readable text table (top 50 authors by
estimated hours, descending, with a total line); `--json` selects the
pretty-printed JSON document (2-space indent). Errors go to
**stderr as a JSON envelope**: `{"error": {"type": "<ErrorClassName>",
"message": "<text>"}}` (types: `UsageError`, `InvalidDateError`,
`RepositoryError`, `ShallowRepositoryError`, `UnknownBranchError`), so every
machine-facing case speaks JSON — stdout carries the report on success
(including empty repos:
`{"authors": {}, "totalHours": 0, "totalCommits": 0}`),
stderr
carries the error on failure; only `--help`/`--version` are plain text.
Exit codes: `0` success, `1` runtime error (not a repo, shallow clone,
unknown branch, any failing `git` command, broken stdout pipe), `2`
usage/argument error. **Hard constraint: any condition where the tool cannot
fulfill its role — including a `git` subcommand failing mid-analysis — MUST
exit non-zero; silently producing empty or partial results with exit 0 is a
bug** (enforced by `tests/test_cli.py::TestExitCodeContract` and
`tests/test_gitrepo.py::TestGitCommandFailuresSurface`).

## 5. Algorithm contract (upstream-faithful, with documented deviations)

### 5.1 Commit collection

**Minimum supported git: 2.15** (for `rev-parse --is-shallow-repository`). CI
runs in an `ubuntu:22.04` container, validating everything against git 2.34 from
jammy's apt; do not use newer git plumbing without raising the floor and
recording it here. (The bare `ubuntu-22.04` runner image is useless for this: it
overrides git with a ~2.56 PPA build.)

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

### 5.2 Grouping & hour estimation (the session model)

Group commits by author email: apply the `-e` alias map (`OTHER → MAIN`),
missing email → `"unknown"`. Per group, sort dates ascending, then the
model as documented (owner-approved 2026-12-07, superseding upstream's
accumulator code wherever they disagree):

```
assert first_commit_add_minutes <= max_commit_diff_minutes  # CLI refuses too (§4)

sessions = split ascending dates wherever a gap >= max_commit_diff_minutes
           # strict "<" keeps gaps inside a session; no commits -> no sessions
session_minutes = sum(last - first for each session)   # 0 for a lone commit
hours = (session_minutes + first_commit_add_minutes * len(sessions)) / 60
return hours   # unrounded float; text display may format/round
```

Notes that are easy to get wrong:

- Upstream README says "smaller **or equal**"; the upstream **code** uses `<`
  (a gap exactly equal to the threshold starts a new session). Follow the
  code: `<`.
- **Every session gets exactly one `first_commit_add` credit** — including
  each author's first session and a lone commit's zero-length session
  (upstream's code credited only gap-closed sessions, k-1, and returned 0
  for single-commit authors; that contradicted its own README/diagrams and
  is treated as the bug it is). Net difference vs. upstream's code: exactly
  one `first_commit_add` per author, verified on Vite's real history
  (14,789 h vs. 11,925 h = +2 h x 1,432 authors, zero exceptions).
- **Constraint** `--first-commit-add <= --max-commit-diff` (an invisible
  warm-up may not outweigh a whole session): enforced at the CLI as
  UsageError exit 2 (AGENTS §4) and asserted in `estimate_hours`.
- The **last** commit of each group never bills directly; time after the
  last commit is never counted (session durations stop at the commit).
- No rounding in the report data: per-author hours and totals are unrounded
  floats. Text display rounds/formats for readability; JSON preserves precision.
- Behavior (hour values, grouping, aliasing, key order) is
  regression-pinned by `tests/data/session_model_snapshot.json`, a seeded
  272-case corpus generated by `tools/generate_session_snapshot.py`.
  Regenerate only with an intentional, reviewed semantic change; a failing
  snapshot test without a matching AGENTS.md/§5.2 update is a bug.
- Durations are computed on epoch timestamps, so commit timezone offsets
  don't matter (§5.3 date bounds are local-time, though).

### 5.3 Date window

`since`/`until` are the resolved keyword boundaries; commits are kept iff
`since < commit_date < until` (strict both sides — upstream uses moment
`isAfter`/`isBefore`). `always` means unbounded on that side.

## 6. Output contract

**Default output is human-readable text** (owner decision): a table of
authors ordered by estimated hours descending (limited to 50), followed by a
total line. Hours are formatted for readability in text mode only, using
**working units**: 1 work-day = 8 hours, 1 work-year = 250 work-days
(2,000 h) — the owner-approved convention behind the `1y 26d`-style
figures. Column padding counts terminal cells, not code points (East Asian
Wide/Fullwidth characters are two cells), via stdlib `unicodedata` — no
third-party dependency.

**JSON mode (`-j`/`--json`) — deliberate structural deviation from upstream
(owner decision, 2026-12-07):**
upstream emits a flat object mixing email keys with a reserved `total` key;
ours nests authors under an `authors` key so the two top-level keys never
collide and the document is unambiguous for integrators. Hour values are
unrounded numbers.

```json
{
  "authors": {
    "alice@example.com": { "name": "Alice", "hours": 3, "commits": 7 },
    "bob@example.com":   { "name": "Bob",   "hours": 11, "commits": 40 }
  },
  "totalHours": 14,
  "totalCommits": 47
}
```

Inside `authors`, entries stay **sorted by hours ascending** (Python dicts
preserve insertion order, like JS objects — upstream semantics, kept).
`name` is the author name of the group's first commit. Top-level key order is
fixed: `authors`, then `totalHours`, then `totalCommits`. The `authors` key is
**always present**, even when the repo is empty or the window filters
everything out (then: `{}`).

`totalCommits` counts all collected commits after dedup and filters (including
`unknown`-author ones). An empty repo yields
`{"authors": {}, "totalHours": 0, "totalCommits": 0}` — same structure, exit 0.
The original prints a JS stack trace on failure; we print the JSON error
envelope (`{"error": {"type", "message"}}`, §4) to stderr instead, keeping
stdout free of non-report content. A commit with a *null* author (upstream crashes
here) is treated as name `""`, email `"unknown"`.

## 7. Known upstream quirks — explicitly NOT reproduced

- The default `emailAliases = {'linus@torvalds.com': 'linus@linux.com'}` is dead
  code upstream (clobbered before use). Default alias map: empty.
- `--merge-request` accepted any string and compared `=== 'true'`; we validate.
- `-e` invalid values were logged to stderr and silently ignored; we exit 2.
- commander optional-argument quirks (e.g. `--since` flag with no value) — argparse
  requires values.
- Repo detection quirk: upstream needed you to be in the repo root *unless* `-p`
  was given; ours resolves `-p` properly.
- **Session-credit bug**: upstream's `estimateHours` credits
  `first_commit_add` only to sessions closed by a big gap (k-1 credits per
  author) and returns 0 for single-commit authors, contradicting its own
  README/step-3 diagram; each author's first session's warm-up is lost. We
  implement the documented session model (see §5.2): every session — lone
  commits included — is credited once.
- **`--first-commit-add` > `--max-commit-diff`**: silently nonsensical
  upstream; we refuse it at the CLI (UsageError exit 2) and assert it in
  the pure function.

## 8. Repository layout

```
git-hours-2/
├── AGENTS.md                  ← this file (keep updated)
├── CHANGELOG.md               ← release history (Keep a Changelog; Unreleased on every user-visible change)
├── README.md                  ← user-facing; usage, install via uv tool / pipx, examples
├── LICENSE                    ← MIT
├── pyproject.toml             ← project metadata, uv_build, ruff, pyright, pytest, coverage config
├── uv.lock
├── .github/workflows/
│   ├── ci.yml                 ← lint + pyright + pytest/coverage, matrix 3.10–3.15 on ubuntu-22.04
│   └── release.yml            ← on tag v*: uv build + uv publish to PyPI (trusted publishing)
├── src/git_hours_2/
│   ├── __init__.py            ← __version__ (read from pyproject metadata via importlib)
│   ├── __main__.py            ← python -m git_hours_2
│   ├── cli.py                 ← argparse parsing → Options; main(argv) entry point
│   ├── options.py             ← frozen dataclass Options + defaults
│   ├── dates.py               ← keyword/date parsing → aware datetimes (clock injectable)
│   ├── gitrepo.py             ← subprocess git backend: commits enumeration; only module touching git
│   ├── estimate.py            ← estimate_hours(dates, ...) — pure function, the core algorithm
│   ├── report.py              ← grouping, aliasing, totals, JSON rendering
│   └── py.typed               ← PEP 561 marker; intentionally empty, keep shipped
└── tests/
    ├── data/session_model_snapshot.json ← seeded 270-case behavior snapshot
    ├── test_estimate.py       ← algorithm edge cases (see §9)
    ├── test_session_snapshot.py ← snapshot regression corpus (regenerate via tools/)
    ├── test_dates.py          ← keyword resolution (frozen clock), strict parsing
    ├── test_gitrepo.py        ← parsing of git output; real mini-repos in tmp_path
    ├── test_report.py         ← grouping/alias/order/total/JSON shape
    ├── test_options.py        ← CLI defaults table (§4) + Options frozen
    ├── test_readme.py         ← README/CLI drift guard: flags, defaults, examples
    └── test_cli.py            ← end-to-end via main(argv) + real temp git repos; exit codes
tools/
└── generate_session_snapshot.py ← regenerates the snapshot; run ONLY with intended changes
```

Keep modules small and pure: `estimate.py` and `report.py` must have no I/O;
`cli.py` wires everything; only `gitrepo.py` invokes subprocesses; the clock is a
parameter/default so tests freeze time.

## 9. Testing strategy

- **Unit**: hand-written `estimate_hours` cases — no commits → 0; a lone
  commit → one zero-length credited session; gap exactly == threshold starts
  a new session (strict `<`); within a session the span is last − first
  (== sum of its gaps); every session credited once; hours are unrounded
  floats (`first_commit_add > max_commit_diff` asserts).
- **Snapshot**: `test_session_snapshot.py` replays the seeded 272-case
  corpus (hours + grouping + key order) against
  `tests/data/session_model_snapshot.json`. It is generated by the package
  itself — a *regression pin*, not an oracle: semantic truth lives in §5.2
  and the hand-written units. After an intentional behavior change, rerun
  `uv run python tools/generate_session_snapshot.py` and review the diff.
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
- **Docs drift**: `test_readme.py` cross-checks README.md (also the PyPI long
  description) against the live parser — every flag documented, no stale ones,
  defaults consistent with `options.py`, examples actually parse. Any README
  §4-table change must keep these tests green.
- Coverage gate: `--cov-fail-under=90` (raise toward 95+ as the suite matures; do
  not game coverage with no-op tests).

## 10. Style & tooling conventions

- `ruff` for lint + format (`ruff check`, `ruff format`), line length 88–100,
  rules: default `E,F,I,UP,B,SIM,RSE`-ish; import sorting enforced.
- `pyright --outputjson` in **strict** mode; no `Any` leaks at module boundaries;
  no `# type: ignore` without a justification comment.
- Public functions: docstrings stating semantics (especially any that must match
  upstream bit-for-bit — cite the upstream line/decision in the docstring).
- Commit messages: imperative, focused; keep the repo linear with PRs.
- Never break the §4/§5/§6 contracts casually: algorithm/CLI changes require a
  deliberate decision recorded in this file.

## 11. Common commands

```bash
uv sync                              # install dev env
uv run git-hours-2 --help            # run the CLI
uv run pytest                        # tests (config in pyproject: addopts incl. --cov)
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv build && uv publish               # local build / release (normally via tag in CI)
```

## 12. Status & next steps

- [x] Study upstream (`src/index.js` @ `c589eea`), capture CLI/algorithm/output contracts (this file).
- [x] Scaffold: `pyproject.toml` (uv_build, ruff, pyright strict, pytest+cov gate 90),
      `src/`, `tests/`, CI + release workflows, README, LICENSE, `.gitignore`,
      `.python-version`, uv.lock. CLI parses all §4 flags; pipeline modules are stubs.
- [x] CI green on GitHub (verified for the containerized scaffold push: all
      4 matrix jobs, git 2.34.1 inside ubuntu:22.04, pyright 0 errors,
      27 tests, coverage 95.83%).
- [x] Core: `dates.py`, `gitrepo.py`, `estimate.py`, `report.py`, `cli.py` wired
      end-to-end; hand-written unit corpus + a seeded 272-case behavior
      snapshot + e2e tests over real temp repos.
- [x] v0.1.0 tag → PyPI release of `git-hours-2` published (2026-12-07, via
      trusted publishing from release.yml).
- [ ] Post-release: compare output against original expectations on a real repo (e.g. check README's bootstrap figure qualitatively).
