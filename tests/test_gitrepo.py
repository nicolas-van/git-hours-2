"""Functional git-layer tests against real throwaway repos (AGENTS.md §5.1).

These run on CI inside an ubuntu:22.04 container (git 2.34) on purpose.
"""

import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from conftest import MakeRepo, Repo, requires_git
from git_hours_2 import gitrepo
from git_hours_2.gitrepo import (
    RepositoryError,
    ShallowRepositoryError,
    UnknownBranchError,
)


def bound(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(timezone.utc)


@requires_git
class TestCollectCommits:
    def test_collects_all_commits_with_metadata(self, make_repo: MakeRepo) -> None:
        repo = make_repo()
        sha1 = repo.commit("first", "2026-01-05T10:00:00+00:00")
        sha2 = repo.commit("second", "2026-01-05T11:00:00+00:00")

        commits = gitrepo.collect_commits(str(repo.path))
        assert {c.sha for c in commits} == {sha1, sha2}
        by_subject = {c.subject: c for c in commits}
        assert by_subject["first"].date == bound("2026-01-05T10:00:00+00:00")
        assert by_subject["first"].date.tzinfo is not None
        assert by_subject["second"].author_email == "author@example.com"
        assert by_subject["second"].author_name == "Test Author"

    def test_author_email_is_lowercased_at_import(self, make_repo: MakeRepo) -> None:
        # Emails are case-insensitive; the git seam normalizes once (AGENTS.md
        # §5.2/§7) so grouping keys and displayed addresses are lowercase.
        repo = make_repo()
        repo.commit("mixed", "2026-01-05T10:00:00+00:00", author_email="MixedCase@Example.COM")
        (commit,) = gitrepo.collect_commits(str(repo.path))
        assert commit.author_email == "mixedcase@example.com"

    def test_empty_repository_has_no_commits(self, make_repo: MakeRepo) -> None:
        repo = make_repo()
        assert gitrepo.collect_commits(str(repo.path)) == ()

    def test_all_local_branches_deduplicated(self, make_repo: MakeRepo) -> None:
        repo = make_repo()
        repo.commit("base", "2026-01-01T10:00:00+00:00")
        repo.commit("main-work", "2026-01-02T10:00:00+00:00")
        repo.checkout("feature", create=True)
        repo.commit("feature-work", "2026-01-03T10:00:00+00:00")
        repo.checkout("topic", create=True)
        repo.commit("topic-work", "2026-01-04T10:00:00+00:00")

        subjects = {c.subject for c in gitrepo.collect_commits(str(repo.path))}
        # The two base commits are shared by branches but counted once.
        assert subjects == {"base", "main-work", "feature-work", "topic-work"}

    def test_single_branch_selection(self, make_repo: MakeRepo) -> None:
        repo = make_repo()
        repo.commit("base", "2026-01-01T10:00:00+00:00")
        repo.commit("main-work", "2026-01-02T10:00:00+00:00")
        repo.checkout("feature", create=True)
        repo.commit("feature-work", "2026-01-03T10:00:00+00:00")

        on_main = {c.subject for c in gitrepo.collect_commits(str(repo.path), branch="main")}
        on_feature = {c.subject for c in gitrepo.collect_commits(str(repo.path), branch="feature")}
        assert on_main == {"base", "main-work"}
        # feature branches off main's tip, so it also carries main-work.
        assert on_feature == {"base", "main-work", "feature-work"}

    def test_unknown_branch_raises(self, make_repo: MakeRepo) -> None:
        repo = make_repo()
        repo.commit("base", "2026-01-01T10:00:00+00:00")
        with pytest.raises(UnknownBranchError):
            gitrepo.collect_commits(str(repo.path), branch="does-not-exist")

    def test_branch_names_with_slashes(self, make_repo: MakeRepo) -> None:
        repo = make_repo()
        repo.commit("base", "2026-01-01T10:00:00+00:00")
        repo.checkout("feature/nested", create=True)
        repo.commit("nested-work", "2026-01-02T10:00:00+00:00")
        subjects = {
            c.subject for c in gitrepo.collect_commits(str(repo.path), branch="feature/nested")
        }
        assert subjects == {"base", "nested-work"}

    def test_remote_refs_are_not_traversed(self, make_repo: MakeRepo, tmp_path: Path) -> None:
        origin = make_repo("origin")
        origin.commit("base", "2026-01-01T10:00:00+00:00")
        clone_path = tmp_path / "clone"
        subprocess.run(
            [
                "git",
                "-c",
                "protocol.file.allow=always",
                "clone",
                f"file://{origin.path}",
                str(clone_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        clone = Repo(clone_path)
        # A new upstream commit reaches only the remote-tracking ref; local
        # branch traversal must ignore it (upstream filters refs/heads/*).
        origin.commit("upstream-new", "2026-01-02T10:00:00+00:00")
        clone.git("fetch", "origin")

        subjects = {c.subject for c in gitrepo.collect_commits(str(clone_path))}
        assert subjects == {"base"}

    def test_strict_exclusive_date_window(self, make_repo: MakeRepo) -> None:
        repo = make_repo()
        repo.commit("c1", "2026-01-01T10:00:00+00:00")
        repo.commit("c2", "2026-01-02T10:00:00+00:00")
        repo.commit("c3", "2026-01-03T10:00:00+00:00")
        path = str(repo.path)
        since = bound("2026-01-02T10:00:00+00:00")
        until = bound("2026-01-02T10:00:00+00:00")

        # Upstream isAfter/isBefore parity: a commit exactly ON a bound is out.
        assert {c.subject for c in gitrepo.collect_commits(path, since=since)} == {"c3"}
        assert {c.subject for c in gitrepo.collect_commits(path, until=until)} == {"c1"}
        assert gitrepo.collect_commits(path, since=since, until=until) == ()

    def test_merge_commit_exclusion(self, make_repo: MakeRepo) -> None:
        repo = make_repo()
        repo.commit("base", "2026-01-01T10:00:00+00:00")
        repo.checkout("feature", create=True)
        repo.commit("feature-work", "2026-01-02T10:00:00+00:00")
        repo.checkout("main")
        repo.merge("feature", "2026-01-03T10:00:00+00:00")
        path = str(repo.path)

        everything = gitrepo.collect_commits(path)
        assert any(c.subject.startswith("Merge ") for c in everything)
        no_merges = gitrepo.collect_commits(path, include_merges=False)
        assert {c.subject for c in no_merges} == {"base", "feature-work"}
        assert len(no_merges) == len(everything) - 1

    def test_subjects_starting_like_merge_get_dropped(self, make_repo: MakeRepo) -> None:
        repo = make_repo()
        repo.commit("Merge logic for parser", "2026-01-01T10:00:00+00:00")
        repo.commit("mergefast", "2026-01-02T10:00:00+00:00")
        kept = gitrepo.collect_commits(str(repo.path), include_merges=False)
        # Upstream drops any subject starting with "Merge " (even non-merges).
        assert {c.subject for c in kept} == {"mergefast"}

    def test_unicode_names_and_awkward_subjects(self, make_repo: MakeRepo) -> None:
        repo = make_repo()
        repo.commit(
            'weird "subject", with quotes and commas',
            "2026-01-01T10:00:00+00:00",
            author_name="Ünïcodé, Ñamé",
            author_email="u+x@example.com",
        )
        (commit,) = gitrepo.collect_commits(str(repo.path))
        assert commit.author_name == "Ünïcodé, Ñamé"
        assert commit.subject == 'weird "subject", with quotes and commas'


@requires_git
class TestShallow:
    def test_real_shallow_clone_is_refused(self, make_repo: MakeRepo, tmp_path: Path) -> None:
        origin = make_repo("origin")
        origin.commit("base", "2026-01-01T10:00:00+00:00")
        origin.commit("later", "2026-01-02T10:00:00+00:00")
        shallow_path = tmp_path / "shallow"
        result = subprocess.run(
            ["git", "clone", "--depth", "1", f"file://{origin.path}", str(shallow_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            pytest.skip(f"local shallow clone unsupported here: {result.stderr.strip()}")
        assert (shallow_path / ".git" / "shallow").exists()
        with pytest.raises(ShallowRepositoryError):
            gitrepo.collect_commits(str(shallow_path))

    def test_shallow_marker_file_is_also_refused(self, make_repo: MakeRepo) -> None:
        repo = make_repo()
        head = repo.commit("base", "2026-01-01T10:00:00+00:00")
        # Fallback detection: a well-formed shallow file even if rev-parse
        # reports false. (Garbage content would make git itself fail — which
        # now also exits non-zero, as tested in TestGitCommandFailuresSurface.)
        (repo.path / ".git" / "shallow").write_text(f"{head}\n")
        with pytest.raises(ShallowRepositoryError):
            gitrepo.collect_commits(str(repo.path))


class TestErrorWrapping:
    def test_not_a_repository(self, tmp_path: Path) -> None:
        plain = tmp_path / "plain"
        plain.mkdir()
        with pytest.raises(RepositoryError, match="not a git repository"):
            gitrepo.collect_commits(str(plain))

    def test_missing_git_executable_wrapped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def explode(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
            raise FileNotFoundError("git not found")

        monkeypatch.setattr(gitrepo.subprocess, "run", explode)
        with pytest.raises(RepositoryError, match="git executable was not found"):
            gitrepo.collect_commits(str(tmp_path))


@requires_git
class TestGitCommandFailuresSurface:
    """A git command that cannot run must abort with an error, never silently
    succeed with empty/partial output (exit-code contract, AGENTS.md §4)."""

    @staticmethod
    def _fail_git_subcommand(
        monkeypatch: pytest.MonkeyPatch, subcommand: str, stderr: str
    ) -> None:
        real_run = subprocess.run

        def flaky_run(
            args: list[str],
            *,
            cwd: str,
            capture_output: bool,
            text: bool,
            check: bool,
        ) -> subprocess.CompletedProcess[str]:
            if args[1:2] == [subcommand]:
                return subprocess.CompletedProcess(args, 128, "", stderr)
            return real_run(args, cwd=cwd, capture_output=capture_output, text=text, check=check)

        monkeypatch.setattr(gitrepo.subprocess, "run", flaky_run)

    def test_log_failure_raises(
        self, make_repo: MakeRepo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        repo = make_repo()
        repo.commit("base", "2026-01-01T10:00:00+00:00")
        self._fail_git_subcommand(monkeypatch, "log", "fatal: bad object HEAD")
        with pytest.raises(
            RepositoryError, match=r"git log failed with exit code 128.*bad object"
        ):
            gitrepo.collect_commits(str(repo.path))

    def test_for_each_ref_failure_raises(
        self, make_repo: MakeRepo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        repo = make_repo()
        repo.commit("base", "2026-01-01T10:00:00+00:00")
        self._fail_git_subcommand(monkeypatch, "for-each-ref", "fatal: internal error")
        with pytest.raises(RepositoryError, match="git for-each-ref failed"):
            gitrepo.collect_commits(str(repo.path))

    def test_shallow_probe_failure_raises(
        self, make_repo: MakeRepo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        repo = make_repo()
        repo.commit("base", "2026-01-01T10:00:00+00:00")

        real_run = subprocess.run

        def ancient_git(
            args: list[str],
            *,
            cwd: str,
            capture_output: bool,
            text: bool,
            check: bool,
        ) -> subprocess.CompletedProcess[str]:
            if "--is-shallow-repository" in args:
                # Behaves like git < 2.15: unknown option, non-zero exit.
                return subprocess.CompletedProcess(args, 129, "", "error: unknown option")
            return real_run(args, cwd=cwd, capture_output=capture_output, text=text, check=check)

        monkeypatch.setattr(gitrepo.subprocess, "run", ancient_git)
        with pytest.raises(RepositoryError, match="git rev-parse failed with exit code 129"):
            gitrepo.collect_commits(str(repo.path))
