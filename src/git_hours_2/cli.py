"""Command-line interface (AGENTS.md §4).

argparse equivalent of upstream commander.js usage, with identical flag names,
short options, and default values. Deliberate divergences (required option
values, validated inputs) are documented in AGENTS.md §4 and §7.

The pipeline is: resolve date bounds -> collect commits -> estimate work ->
render JSON (AGENTS.md §5, §6).
"""

import argparse
import json
import os
import sys
from collections.abc import Sequence
from typing import NoReturn

from git_hours_2 import __version__, dates, estimate, gitrepo, report
from git_hours_2.options import DEFAULTS, Options

_EPILOG = """\
examples:
  Estimate hours of the current project:
      $ git-hours-2

  Repository where developers commit more seldom (4h = 240min between commits):
      $ git-hours-2 --max-commit-diff 240

  Developer works 5 hours before the first commit of a day:
      $ git-hours-2 --first-commit-add 300 --max-commit-diff 300

  Work in the repository since yesterday:
      $ git-hours-2 --since yesterday

  Work since a specific date:
      $ git-hours-2 --since 2015-01-31

  Work on the "master" branch only:
      $ git-hours-2 --branch master

For more details, visit https://github.com/nicolas-van/git-hours-2
"""


def _non_negative_int(raw: str) -> int:
    """argparse type: a non-negative integer number of minutes."""
    try:
        value = int(raw)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected an integer, got {raw!r}") from None
    if value < 0:
        raise argparse.ArgumentTypeError(f"expected a non-negative integer, got {value}")
    return value


def _bool_value(raw: str) -> bool:
    """argparse type: 'true'/'false' (case-insensitive), like upstream -m."""
    lowered = raw.strip().lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    raise argparse.ArgumentTypeError(f"expected 'true' or 'false', got {raw!r}")


def _email_alias(raw: str) -> tuple[str, str]:
    """argparse type: an ``OTHER=MAIN`` email alias pair."""
    other, separator, email_main = raw.partition("=")
    other, email_main = other.strip(), email_main.strip()
    if not separator or not other or not email_main:
        raise argparse.ArgumentTypeError(f"expected emailOther=emailMain, got {raw!r}")
    return other, email_main


def _emit_error(kind: str, message: str) -> None:
    """Print the machine-readable error envelope (AGENTS.md §6) on stderr.

    Shape: {"error": {"type": <stable identifier>, "message": <text>}} — keeps
    stdout strictly for report JSON so integrators can branch on the exit code
    and parse one stream each.
    """
    print(json.dumps({"error": {"type": kind, "message": message}}, indent=2), file=sys.stderr)


class _JsonErrorArgumentParser(argparse.ArgumentParser):
    """Parser that reports usage errors as JSON on stderr (still exit code 2)."""

    def error(self, message: str) -> NoReturn:
        _emit_error("UsageError", message)
        sys.exit(2)


def build_parser() -> argparse.ArgumentParser:
    """Create the argparse parser mirroring the upstream CLI contract (§4)."""
    parser = _JsonErrorArgumentParser(
        prog="git-hours-2",
        description="Estimate time spent on a git repository.",
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="output the version number",
    )
    parser.add_argument(
        "-d",
        "--max-commit-diff",
        type=_non_negative_int,
        default=DEFAULTS.max_commit_diff_minutes,
        metavar="MINUTES",
        help="maximum difference in minutes between commits counted to one "
        f"session. Default: {DEFAULTS.max_commit_diff_minutes} "
        "(must be >= --first-commit-add)",
    )
    parser.add_argument(
        "-a",
        "--first-commit-add",
        type=_non_negative_int,
        default=DEFAULTS.first_commit_add_minutes,
        metavar="MINUTES",
        help="how many minutes first commit of session should add to total. "
        f"Default: {DEFAULTS.first_commit_add_minutes} (must be <= --max-commit-diff)",
    )
    parser.add_argument(
        "-s",
        "--since",
        type=str,
        default=DEFAULTS.since,
        metavar="DATE",
        help="analyze data since certain date. "
        "[always|yesterday|today|lastweek|thisweek|yyyy-mm-dd] "
        f"Default: {DEFAULTS.since}",
    )
    parser.add_argument(
        "-u",
        "--until",
        type=str,
        default=DEFAULTS.until,
        metavar="DATE",
        help="analyze data until certain date. "
        "[always|yesterday|today|lastweek|thisweek|yyyy-mm-dd] "
        f"Default: {DEFAULTS.until}",
    )
    parser.add_argument(
        "-e",
        "--email",
        type=_email_alias,
        action="append",
        default=None,
        metavar="emailOther=emailMain",
        help="group person by email address. Default: none (repeatable)",
    )
    parser.add_argument(
        "-m",
        "--merge-request",
        type=_bool_value,
        default=DEFAULTS.merge_request,
        metavar="true|false",
        help=f"include merge requests into calculation. Default: {DEFAULTS.merge_request}",
    )
    parser.add_argument(
        "-p",
        "--path",
        type=str,
        default=DEFAULTS.path,
        metavar="GIT_REPO",
        help=f"git repository to analyze. Default: {DEFAULTS.path}",
    )
    parser.add_argument(
        "-b",
        "--branch",
        type=str,
        default=DEFAULTS.branch,
        metavar="BRANCH",
        help=f"analyze only data on the specified branch. Default: {DEFAULTS.branch}",
    )
    return parser


def to_options(args: argparse.Namespace) -> Options:
    """Convert parsed argparse values into an immutable `Options` snapshot."""
    aliases: dict[str, str] = dict(args.email) if args.email else {}
    return Options(
        max_commit_diff_minutes=args.max_commit_diff,
        first_commit_add_minutes=args.first_commit_add,
        since=args.since,
        until=args.until,
        merge_request=args.merge_request,
        path=args.path,
        branch=args.branch,
        email_aliases=aliases,
    )


def _analyze(options: Options) -> str:
    """Run the pipeline for parsed options and return the JSON document to print."""
    since = dates.resolve_date_bound(options.since)
    until = dates.resolve_date_bound(options.until)
    commits = gitrepo.collect_commits(
        options.path,
        branch=options.branch,
        since=since,
        until=until,
        include_merges=options.merge_request,
    )
    work = estimate.estimate_work(
        commits,
        max_commit_diff_minutes=options.max_commit_diff_minutes,
        first_commit_add_minutes=options.first_commit_add_minutes,
        email_aliases=options.email_aliases,
    )
    return report.render_json(work)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point; returns the process exit code (AGENTS.md §4).

    Exit codes: 0 success, 1 runtime error (repo access, shallow clone,
    unknown branch, failing git command, broken pipe), 2 usage/argument error.
    Every failure prints an {"error": {...}} JSON envelope on stderr; every
    analysis run (including empty repos) prints the report JSON on stdout.
    Only --help/--version are plain text.
    """
    parser = build_parser()
    options = to_options(parser.parse_args(argv))
    if options.first_commit_add_minutes > options.max_commit_diff_minutes:
        # A warm-up credit larger than the session threshold is meaningless
        # (it would value "invisible starts" above entire sessions).
        parser.error(
            "--first-commit-add must not exceed --max-commit-diff "
            f"({options.first_commit_add_minutes} > {options.max_commit_diff_minutes})"
        )
    try:
        output = _analyze(options)
    except dates.InvalidDateError as exc:
        # AGENTS.md §4: bad date values are usage errors (exit 2).
        _emit_error("InvalidDateError", str(exc))
        return 2
    except gitrepo.GitHoursError as exc:
        # AGENTS.md §4/§6: runtime errors get the JSON error envelope, exit 1.
        _emit_error(type(exc).__name__, str(exc))
        return 1
    try:
        print(output)
        sys.stdout.flush()
    except BrokenPipeError:
        # Consumer closed the pipe (e.g. `| head`): we could not deliver the
        # result -> non-zero exit, without an interpreter-shutdown traceback
        # (stdout is redirected to devnull per the Python docs recipe).
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
        except OSError:  # no real fd to redirect (e.g. mocked streams)
            pass
        return 1
    return 0
