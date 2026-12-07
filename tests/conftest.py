"""Shared helpers: build throwaway git repositories with fully authored commits.

All git invocations pin identity via env/-c flags so tests never depend on the
machine's global git config, and use only plumbing-safe porcelain available in
the oldest supported git (CI runs an ubuntu:22.04 container, git 2.34).
"""

import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

requires_git = pytest.mark.skipif(shutil.which("git") is None, reason="git binary is required")

MakeRepo = Callable[..., "Repo"]


class Repo:
    """A real git repository in a tmp directory with deterministic commits."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def git(self, *args: str, env: dict[str, str] | None = None) -> str:
        full_env = dict(os.environ)
        full_env.update(
            {
                "GIT_AUTHOR_NAME": "Test Author",
                "GIT_AUTHOR_EMAIL": "author@example.com",
                "GIT_COMMITTER_NAME": "Test Committer",
                "GIT_COMMITTER_EMAIL": "committer@example.com",
            }
        )
        if env is not None:
            full_env.update(env)
        result = subprocess.run(
            ["git", "-c", "commit.gpgsign=false", *args],
            cwd=self.path,
            env=full_env,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout

    def commit(
        self,
        message: str,
        date: str,
        *,
        author_name: str = "Test Author",
        author_email: str = "author@example.com",
    ) -> str:
        """Create an empty commit with exact author/committer dates."""
        stamp = date.replace("Z", "+00:00")
        self.git(
            "commit",
            "--allow-empty",
            "--no-verify",
            f"--date={stamp}",
            "-m",
            message,
            env={
                "GIT_AUTHOR_NAME": author_name,
                "GIT_AUTHOR_EMAIL": author_email,
                "GIT_COMMITTER_DATE": stamp,
            },
        )
        return self.git("rev-parse", "HEAD").strip()

    def branch(self, name: str) -> None:
        self.git("branch", name)

    def checkout(self, name: str, *, create: bool = False) -> None:
        if create:
            self.git("checkout", "-b", name)
        else:
            self.git("checkout", name)

    def merge(self, name: str, date: str) -> str:
        stamp = date.replace("Z", "+00:00")
        # `git merge` has no --date flag (unlike git commit): set both dates
        # via environment.
        self.git(
            "merge",
            "--no-ff",
            "--no-verify",
            "-m",
            f"Merge branch '{name}'",
            name,
            env={"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp},
        )
        return self.git("rev-parse", "HEAD").strip()


@pytest.fixture
def make_repo(tmp_path: Path) -> Callable[[str], Repo]:
    """Factory fixture producing initialized repositories on branch ``main``."""

    def factory(name: str = "repo") -> Repo:
        path = tmp_path / name
        path.mkdir()
        repo = Repo(path)
        repo.git("init", "-b", "main", ".")
        repo.git("config", "user.email", "author@example.com")
        repo.git("config", "user.name", "Test Author")
        return repo

    return factory
