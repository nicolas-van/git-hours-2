"""Estimate time spent on a git repository.

Modern Python reimplementation of kimmobrunfeldt/git-hours (MIT).
See AGENTS.md in the repository root for the CLI/algorithm contracts.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    # pyproject.toml is the single source of truth for the version.
    __version__ = version("git-hours-2")
except PackageNotFoundError:  # pragma: no cover - only from a bare source tree
    __version__ = "0.0.0+unknown"

__all__ = ["__version__"]
