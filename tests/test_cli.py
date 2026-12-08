"""CLI tests: argument surface, exit codes, output contracts, wiring."""

import json
import shutil
import subprocess
import sys
import unicodedata
from collections.abc import Sequence
from datetime import datetime, timezone

import pytest

from conftest import MakeRepo, requires_git
from git_hours_2 import __version__, cli
from git_hours_2.gitrepo import Commit
from git_hours_2.options import DEFAULTS, Options
from git_hours_2.report import AuthorWork, WorkReport


def _error_envelope(capsys: pytest.CaptureFixture[str]) -> dict[str, str]:
    """Parse and minimally validate the §6 stderr error envelope."""
    envelope: dict[str, dict[str, str]] = json.loads(capsys.readouterr().err)
    assert list(envelope) == ["error"], f"unexpected top-level error keys: {envelope}"
    return envelope["error"]


def test_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["--help"])
    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    assert "usage: git-hours-2" in captured.out
    assert "--max-commit-diff" in captured.out
    assert "git-hours-2 --since yesterday" in captured.out


@pytest.mark.parametrize("flag", ["-V", "--version"])
def test_version_prints_package_version(flag: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.main([flag])
    assert excinfo.value.code == 0
    assert __version__ in capsys.readouterr().out


@pytest.mark.parametrize("json_flag", ["--json", "-j"])
@requires_git
def test_end_to_end_json_output(
    json_flag: str, make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo()
    repo.commit(
        "a1", "2026-01-05T10:00:00+00:00", author_email="alice@example.com", author_name="Alice"
    )
    repo.commit(
        "a2", "2026-01-05T11:00:00+00:00", author_email="alice@example.com", author_name="Alice"
    )
    repo.commit(
        "b1", "2026-01-05T10:30:00+00:00", author_email="bob@example.com", author_name="Bob"
    )

    assert cli.main([json_flag, "-p", str(repo.path)]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed == {
        # hours ascending inside "authors": Bob (lone commit, one credited
        # 2 h session) before Alice (10->11 same session: 1 h gap + 2 h = 3 h).
        "authors": {
            "bob@example.com": {"name": "Bob", "hours": 2.0, "commits": 1},
            "alice@example.com": {"name": "Alice", "hours": 3.0, "commits": 2},
        },
        "totalHours": 5.0,
        "totalCommits": 3,
    }


@requires_git
def test_end_to_end_branch_merge_and_alias_options(
    make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo()
    repo.commit(
        "base", "2026-01-01T10:00:00+00:00", author_email="alice@example.com", author_name="Alice"
    )
    repo.checkout("feature", create=True)
    repo.commit(
        "feat", "2026-01-01T11:00:00+00:00", author_email="alice@example.com", author_name="Alice"
    )
    repo.checkout("main")
    repo.commit("main2", "2026-01-02T09:00:00+00:00", author_email="alt@x.com", author_name="Alt")
    repo.merge("feature", "2026-01-03T09:00:00+00:00")

    assert (
        cli.main(
            [
                "--json",
                "-p",
                str(repo.path),
                "-b",
                "main",
                "-m",
                "false",
                "-e",
                "alt@x.com=main@x.com",
            ]
        )
        == 0
    )
    parsed = json.loads(capsys.readouterr().out)
    # -m false drops only the merge commit itself; its parents (including the
    # feature commit) stay in main's history — upstream "Merge " semantics.
    # main2's alt@x.com author is aliased to main@x.com.
    assert parsed == {
        "authors": {
            "main@x.com": {"name": "Alt", "hours": 2.0, "commits": 1},
            "alice@example.com": {"name": "Alice", "hours": 3.0, "commits": 2},
        },
        "totalHours": 5.0,
        "totalCommits": 3,
    }


@requires_git
def test_end_to_end_since_window(make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]) -> None:
    repo = make_repo()
    repo.commit("old", "2020-01-01T10:00:00+00:00")
    repo.commit("new1", "2026-06-01T10:00:00+00:00")
    repo.commit("new2", "2026-06-01T12:30:00+00:00")

    assert cli.main(["--json", "-p", str(repo.path), "--since", "2026-01-01"]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["totalCommits"] == 2
    # new1 -> new2 is a 150-minute gap (>= default 120): closes one session
    # and opens another; both are credited the default 2 h -> 4 h.
    assert parsed["authors"]["author@example.com"]["hours"] == 4.0


@requires_git
def test_email_case_variants_report_single_author(
    make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo()
    repo.commit(
        "c1", "2026-01-05T10:00:00+00:00", author_email="Alice@Example.COM", author_name="Alice"
    )
    repo.commit(
        "c2", "2026-01-05T10:30:00+00:00", author_email="alice@example.com", author_name="Alice"
    )

    assert cli.main(["--json", "-p", str(repo.path)]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert list(parsed["authors"]) == ["alice@example.com"]
    assert parsed["authors"]["alice@example.com"]["commits"] == 2


@requires_git
def test_email_alias_matches_case_insensitively(
    make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo()
    repo.commit("c1", "2026-01-05T10:00:00+00:00", author_email="Old@X.com", author_name="Alt")

    # -e keys are normalized like emails; the alias VALUE is kept as entered
    # (AGENTS.md §5.2).
    assert cli.main(["--json", "-p", str(repo.path), "-e", "OLD@x.com=Main@X.com"]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert list(parsed["authors"]) == ["Main@X.com"]
    assert parsed["authors"]["Main@X.com"]["commits"] == 1


def test_runtime_errors_exit_one(capsys: pytest.CaptureFixture[str]) -> None:
    # AGENTS.md §4: path that is not a repository -> JSON error envelope, exit 1.
    assert cli.main(["-p", "/definitely-not-a-git-repo-dir-xyz123"]) == 1
    envelope: dict[str, dict[str, str]] = json.loads(capsys.readouterr().err)
    assert envelope["error"]["type"] == "RepositoryError"
    assert "not a git repository" in envelope["error"]["message"]


def test_invalid_since_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    # AGENTS.md §4: bad dates exit 2 with the JSON error envelope.
    assert cli.main(["--since", "tonight"]) == 2
    envelope: dict[str, dict[str, str]] = json.loads(capsys.readouterr().err)
    assert envelope["error"]["type"] == "InvalidDateError"
    assert "invalid date" in envelope["error"]["message"]


@pytest.mark.parametrize(
    "argv",
    [
        ["-d", "-1"],
        ["-d", "abc"],
        ["-a", "-5"],
        ["-m", "maybe"],
        ["-e", "bogus"],
        ["-e", "=main@example.com"],
        ["-e", "other@example.com="],
        ["--unknown-flag"],
        ["-a", "300"],
        ["--first-commit-add", "121", "--max-commit-diff", "120"],
    ],
)
def test_usage_errors_exit_two(argv: Sequence[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.main(list(argv))
    assert excinfo.value.code == 2
    # Usage errors are machine-readable too (§6 error envelope).
    envelope: dict[str, dict[str, str]] = json.loads(capsys.readouterr().err)
    assert envelope["error"]["type"] == "UsageError"
    assert envelope["error"]["message"]


def test_credit_may_equal_threshold_but_not_exceed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    captured: dict[str, Options] = {}

    def fake_analyze(options: Options) -> WorkReport:
        captured["options"] = options
        return WorkReport((), 0.0, 0)

    monkeypatch.setattr(cli, "_analyze", fake_analyze)
    assert cli.main(["-a", "120", "-d", "120"]) == 0  # equal: allowed
    assert captured["options"].first_commit_add_minutes == 120
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["-a", "120", "-d", "119"])  # 120 > 119: refused
    assert excinfo.value.code == 2
    envelope: dict[str, dict[str, str]] = json.loads(capsys.readouterr().err)
    assert "--first-commit-add must not exceed --max-commit-diff" in envelope["error"]["message"]


def test_defaults_produce_upstream_option_values(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Options] = {}

    def fake_analyze(options: Options) -> WorkReport:
        captured["options"] = options
        return WorkReport((), 0.0, 0)

    monkeypatch.setattr(cli, "_analyze", fake_analyze)
    assert cli.main([]) == 0
    assert captured["options"] == DEFAULTS


def test_all_flags_parse_into_options(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Options] = {}

    def fake_analyze(options: Options) -> WorkReport:
        captured["options"] = options
        return WorkReport((), 0.0, 0)

    monkeypatch.setattr(cli, "_analyze", fake_analyze)
    code = cli.main(
        [
            "-d",
            "360",
            "--first-commit-add=300",
            "-s",
            "yesterday",
            "-u",
            "2015-01-31",
            "-e",
            "A@x.com=b@y.com",
            "--email",
            " c@x.com = d@y.com ",
            "-m",
            "False",
            "-p",
            "/tmp/repo",
            "--branch",
            "main",
        ]
    )
    assert code == 0
    assert captured["options"] == Options(
        max_commit_diff_minutes=360,
        first_commit_add_minutes=300,
        since="yesterday",
        until="2015-01-31",
        merge_request=False,
        path="/tmp/repo",
        branch="main",
        email_aliases={"a@x.com": "b@y.com", "c@x.com": "d@y.com"},
    )


def test_analyze_wires_options_through_pipeline_modules(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    morning = datetime(2026, 12, 7, 8, 0, tzinfo=timezone.utc)
    resolved_bounds: list[str] = []
    collect_kwargs: dict[str, object] = {}
    estimate_kwargs: dict[str, object] = {}

    def fake_resolve_bound(value: str, *, now: datetime | None = None) -> datetime | None:
        resolved_bounds.append(value)
        return morning if value == "yesterday" else None

    def fake_collect_commits(
        path: str,
        *,
        branch: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        include_merges: bool = True,
    ) -> tuple[Commit, ...]:
        collect_kwargs.update(
            path=path, branch=branch, since=since, until=until, include_merges=include_merges
        )
        return ()

    def fake_estimate_work(
        commits: tuple[Commit, ...],
        *,
        max_commit_diff_minutes: int,
        first_commit_add_minutes: int,
        email_aliases: dict[str, str],
    ) -> WorkReport:
        estimate_kwargs.update(
            commits=commits,
            max_commit_diff_minutes=max_commit_diff_minutes,
            first_commit_add_minutes=first_commit_add_minutes,
            email_aliases=email_aliases,
        )
        return WorkReport(
            authors=(AuthorWork("me@x.com", "Me", 3, 5),), total_hours=3, total_commits=5
        )

    monkeypatch.setattr(cli.dates, "resolve_date_bound", fake_resolve_bound)
    monkeypatch.setattr(cli.gitrepo, "collect_commits", fake_collect_commits)
    monkeypatch.setattr(cli.estimate, "estimate_work", fake_estimate_work)

    code = cli.main(
        [
            "--json",
            "-s",
            "yesterday",
            "-u",
            "always",
            "-p",
            "/tmp/repo",
            "-b",
            "dev",
            "-m",
            "false",
            "-e",
            "a@x=b@y",
        ]
    )
    assert code == 0
    # Both bounds are resolved, commits are collected, work is estimated, and
    # the rendered JSON (CLI layer) is printed.
    assert resolved_bounds == ["yesterday", "always"]
    assert collect_kwargs == {
        "path": "/tmp/repo",
        "branch": "dev",
        "since": morning,
        "until": None,
        "include_merges": False,
    }
    assert estimate_kwargs["commits"] == ()
    assert estimate_kwargs["max_commit_diff_minutes"] == DEFAULTS.max_commit_diff_minutes
    assert estimate_kwargs["first_commit_add_minutes"] == DEFAULTS.first_commit_add_minutes
    assert estimate_kwargs["email_aliases"] == {"a@x": "b@y"}

    printed = json.loads(capsys.readouterr().out)
    assert printed == {
        "authors": {"me@x.com": {"name": "Me", "hours": 3.0, "commits": 5}},
        "totalHours": 3.0,
        "totalCommits": 5,
    }


@requires_git
def test_end_to_end_empty_repository(
    make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo()
    assert cli.main(["--json", "-p", str(repo.path)]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "authors": {},
        "totalHours": 0.0,
        "totalCommits": 0,
    }


class TestExitCodeContract:
    """The tool must exit non-zero whenever it cannot fulfill its role
    (AGENTS.md §4). One test per failure class, through main()."""

    @requires_git
    def test_success_exits_zero(
        self, make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]
    ) -> None:
        repo = make_repo()
        repo.commit("base", "2026-01-01T10:00:00+00:00")
        assert cli.main(["--json", "-p", str(repo.path)]) == 0
        assert json.loads(capsys.readouterr().out)["totalCommits"] == 1

    @requires_git
    def test_unknown_branch_exits_one(
        self, make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]
    ) -> None:
        repo = make_repo()
        repo.commit("base", "2026-01-01T10:00:00+00:00")
        assert cli.main(["-p", str(repo.path), "-b", "ghost"]) == 1
        error = _error_envelope(capsys)
        assert error["type"] == "UnknownBranchError"
        assert "unknown branch" in error["message"]

    @requires_git
    def test_shallow_repository_exits_one(
        self, make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]
    ) -> None:
        repo = make_repo()
        head = repo.commit("base", "2026-01-01T10:00:00+00:00")
        (repo.path / ".git" / "shallow").write_text(f"{head}\n")
        assert cli.main(["-p", str(repo.path)]) == 1
        error = _error_envelope(capsys)
        assert error["type"] == "ShallowRepositoryError"
        assert "shallow" in error["message"]

    @requires_git
    def test_window_excluding_all_still_returns_report(
        self, make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # Integration contract: a valid run whose window contains nothing is
        # still a success with the standard report structure (§6).
        repo = make_repo()
        repo.commit("old", "2020-01-01T10:00:00+00:00")
        assert cli.main(["--json", "-p", str(repo.path), "--since", "2035-01-01"]) == 0
        assert json.loads(capsys.readouterr().out) == {
            "authors": {},
            "totalHours": 0.0,
            "totalCommits": 0,
        }

    def test_missing_git_exits_one(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        def explode(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
            raise FileNotFoundError("git not found")

        monkeypatch.setattr(cli.gitrepo.subprocess, "run", explode)
        assert cli.main(["-p", "."]) == 1
        assert _error_envelope(capsys)["type"] == "RepositoryError"

    def test_usage_error_exits_two_via_systemexit(self) -> None:
        # argparse exits(2) directly — a caller's process gets exit code 2.
        with pytest.raises(SystemExit) as excinfo:
            cli.main(["--bogus"])
        assert excinfo.value.code == 2

    def test_broken_pipe_exits_one_without_traceback(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        class BrokenStdout:
            def write(self, data: str) -> int:
                raise BrokenPipeError("stdout closed")

            def flush(self) -> None:
                raise BrokenPipeError("stdout closed")

            def fileno(self) -> int:
                raise OSError("no file descriptor")

        monkeypatch.setattr(sys, "stdout", BrokenStdout())
        assert cli.main([]) == 1  # must not raise; error is the exit code


def test_module_entry_point_runs() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "git_hours_2", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert __version__ in result.stdout


@pytest.mark.skipif(shutil.which("git-hours-2") is None, reason="console script not installed")
def test_installed_console_script_runs() -> None:
    result = subprocess.run(
        ["git-hours-2", "--version"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0
    assert __version__ in result.stdout


@requires_git
def test_end_to_end_text_output_default(
    make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo()
    repo.commit(
        "a1", "2026-01-05T10:00:00+00:00", author_email="alice@example.com", author_name="Alice"
    )
    repo.commit(
        "a2", "2026-01-05T11:00:00+00:00", author_email="alice@example.com", author_name="Alice"
    )
    repo.commit(
        "b1", "2026-01-05T10:30:00+00:00", author_email="bob@example.com", author_name="Bob"
    )

    assert cli.main(["-p", str(repo.path)]) == 0
    out = capsys.readouterr().out
    # Default is human-readable text, not JSON.
    with pytest.raises(json.JSONDecodeError):
        json.loads(out)
    assert "Author" in out
    assert "Email" in out
    assert "Time" in out
    assert "Commits" in out
    assert "alice@example.com" in out
    assert "bob@example.com" in out
    # Most-contributing first in text view (Alice 3h > Bob 2h).
    assert out.index("alice@example.com") < out.index("bob@example.com")
    assert "Total: 5h (3 commits, 2 authors)" in out


@requires_git
def test_text_output_limits_to_50_authors(
    make_repo: MakeRepo, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Build a synthetic report with 55 authors; no git needed for the limit.
    authors = tuple(
        AuthorWork(email=f"u{i:02d}@example.com", name=f"User {i}", hours=float(i), commits=i)
        for i in range(1, 56)
    )
    work = WorkReport(
        authors=authors,
        total_hours=sum(a.hours for a in authors),
        total_commits=sum(a.commits for a in authors),
    )

    def _fake_analyze(_options: Options) -> WorkReport:
        return work

    monkeypatch.setattr(cli, "_analyze", _fake_analyze)

    assert cli.main([]) == 0
    out = capsys.readouterr().out
    # 50 shown, 5 hidden.
    assert "u55@example.com" in out
    assert "u06@example.com" in out
    assert "u05@example.com" not in out
    assert "... and 5 more author(s) not shown" in out
    assert "55 authors" in out


def test_text_table_aligns_wide_characters(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # CJK ideographs/kana occupy two terminal cells each (East Asian Width
    # W/F). Naive len()-based padding misaligns the table whenever such a
    # name appears; every table row must end at the same display column.
    work = WorkReport(
        authors=(
            AuthorWork("akari@example.com", "\u6771\u96f2 \u3042\u304b\u308a", 12.0, 40),
            AuthorWork("alice@example.com", "Alice", 3.0, 7),
            AuthorWork(
                "kim@example.com", "\u1100\u1161\u11a8 Kim", 5.0, 9
            ),  # Hangul + combining jamos
        ),
        total_hours=20.0,
        total_commits=56,
    )

    def fake_analyze(_options: Options) -> WorkReport:
        return work

    monkeypatch.setattr(cli, "_analyze", fake_analyze)
    assert cli.main([]) == 0
    out = capsys.readouterr().out

    def cells(text: str) -> int:
        # Independent width oracle: the terminal's own rule.
        width = 0
        for char in text:
            if unicodedata.combining(char):
                continue
            width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
        return width

    table_rows = out.splitlines()[:5]  # header, separator, three author rows
    assert len(table_rows) == 5
    assert len({cells(row) for row in table_rows}) == 1, "\n".join(table_rows)
    assert cells("\u6771\u96f2") == 4  # sanity: the oracle really counts wide twice


def test_format_duration_human_units() -> None:
    f = cli.format_duration
    assert f(0) == "0h"
    assert f(0.5) == "30m"
    assert f(1.0) == "1h"
    assert f(2.4) == "2h 24m"
    assert f(5.0) == "5h"
    # 1 work day = 8h
    assert f(8.0) == "1d"
    assert f(9.5) == "1d 1h 30m"
    # 250 work days = 1y
    assert f(2000.0) == "1y"
    assert f(2008.0) == "1y 1d"


def test_json_mode_emits_unrounded_hours(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    work = WorkReport(
        authors=(AuthorWork("a@x.com", "A", 2.4, 2), AuthorWork("b@x.com", "B", 2.4, 2)),
        total_hours=4.8,
        total_commits=4,
    )

    def _fake_analyze(_options: Options) -> WorkReport:
        return work

    monkeypatch.setattr(cli, "_analyze", _fake_analyze)
    assert cli.main(["--json"]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["authors"]["a@x.com"]["hours"] == pytest.approx(2.4)
    assert parsed["totalHours"] == pytest.approx(4.8)


def test_json_error_envelope_still_on_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Errors remain JSON on stderr regardless of output mode.
    assert cli.main(["-p", "/definitely-not-a-git-repo-dir-xyz123"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    envelope = json.loads(captured.err)
    assert envelope["error"]["type"] == "RepositoryError"
