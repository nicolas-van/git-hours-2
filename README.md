# git-hours-2

Estimate time spent on a git repository.

Run it inside a git repository and it prints, as JSON, how many hours each
author most likely spent coding there, derived from their commit timestamps.

> **Status: released.** The tool is published on PyPI as `git-hours-2`. The
> estimation engine is complete and verified for bit-for-bit parity with the
> original algorithm.

## Install

All you need is Python 3.11+ and the `git` command line. Pick any installer —
none of them is a prerequisite:

```bash
# pip — bundled with Python on most systems
python3 -m pip install git-hours-2

# pipx — keeps CLI tools in isolated virtual environments
pipx install git-hours-2

# uv — fast, modern Python tooling
uv tool install git-hours-2
```

If your distro blocks system-wide pip installs with an
`externally-managed-environment` error (recent Debian/Ubuntu, Fedora), use a
virtual environment — pure stdlib, no extra tools:

```bash
python3 -m venv ~/.venvs/git-hours-2
~/.venvs/git-hours-2/bin/pip install git-hours-2
~/.venvs/git-hours-2/bin/git-hours-2  # or symlink it into ~/.local/bin
```

You can also install straight from GitHub instead of PyPI:
`python3 -m pip install git+https://github.com/nicolas-van/git-hours-2.git`

## Usage

In the root of a git repository run:

```bash
$ git-hours-2
```

```
options:
  -V, --version                  output the version number
  -d, --max-commit-diff MINUTES  maximum difference in minutes between commits
                                 counted to one session. Default: 120
  -a, --first-commit-add MINUTES how many minutes first commit of session
                                 should add to total. Default: 120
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
git-hours-2 --first-commit-add 300   # ~5h worked before a day's first commit
git-hours-2 --since yesterday
git-hours-2 --since 2015-01-31
git-hours-2 --branch master
```

Output is a JSON document mapping each author email to their estimated hours
and commit count, plus a `total` entry.

*Please note that the information might not be accurate enough to be used in billing.*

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

CI runs all of the above on Python 3.11–3.14, inside an `ubuntu:22.04`
container using that release's own git (2.34), so the tool stays validated
against an older git. See `AGENTS.md` for the full project directive.

## License & attribution

MIT — see [LICENSE](LICENSE).

This project follows the CLI interface and hour-estimation algorithm of the
original [git-hours](https://github.com/kimmobrunfeldt/git-hours) by Kimmo
Brunfeldt (MIT licensed); its output is JSON-compatible. It is otherwise a
clean reimplementation with no runtime dependencies beyond Python and `git`.
