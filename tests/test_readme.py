"""README/CLI drift protection: the documented interface must be the real one.

These tests fail CI whenever README.md mentions flags that don't exist, omits
existing ones, states wrong defaults, or carries examples that no longer
parse. (README.md is also the PyPI long description, so drift there is
user-facing twice over.)
"""

import re
import shlex
from pathlib import Path
from typing import Final

import pytest

from git_hours_2 import cli
from git_hours_2.options import DEFAULTS

README: Final = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")


def _options_text() -> str:
    match = re.search(r"```\noptions:(.*?)```", README, re.DOTALL)
    assert match is not None, "README must contain an ```options: ...``` code block"
    return match.group(1)


def _example_commands() -> list[str]:
    # Only pure CLI lines are parse-checked; shell-composed examples (pipes,
    # redirections in the scripting section) are documentation, not argv.
    return re.findall(r"^\$? ?git-hours-2 [^|>\n]*$", README, re.MULTILINE)


def _real_option_strings() -> set[str]:
    """All option strings the parser advertises, from its own help output."""
    help_text = cli.build_parser().format_help()
    return set(re.findall(r"(?<![\w/])-{1,2}[a-z][a-z0-9-]*", help_text))


def test_readme_wellformed_code_fences() -> None:
    assert README.count("```") % 2 == 0, "unbalanced code fences in README"


def test_every_cli_flag_is_documented() -> None:
    options_block = _options_text()
    missing = sorted(option for option in _real_option_strings() if option not in options_block)
    assert not missing, f"README options block is missing flags: {missing}"


def test_readme_documents_no_stale_flags() -> None:
    documented = set(re.findall(r"(?<![\w/])-{1,2}[a-z][a-z0-9-]*", _options_text()))
    real = _real_option_strings()
    stale = sorted(documented - real)
    assert not stale, f"README documents flags that the CLI does not have: {stale}"


def test_documented_defaults_match_options_module() -> None:
    block = _options_text()
    assert f"Default: {DEFAULTS.max_commit_diff_minutes}" in block
    assert f"Default: {DEFAULTS.first_commit_add_minutes}" in block
    assert block.count(f"Default: {DEFAULTS.since}") >= 2  # --since and --until
    assert f"Default: {str(DEFAULTS.merge_request).lower()}" in block
    assert f"Default: {DEFAULTS.path}" in block


def test_documented_date_keywords_are_resolvable() -> None:
    from git_hours_2 import dates

    for keyword in re.findall(r"\b(always|today|yesterday|thisweek|lastweek)\b", _options_text()):
        dates.resolve_date_bound(keyword)  # must not raise InvalidDateError


def test_readme_examples_parse_with_the_real_parser() -> None:
    examples = _example_commands()
    assert len(examples) >= 3, "README should keep its examples section"
    parser = cli.build_parser()
    for line in examples:
        argv = shlex.split(line, comments=True)[1:]  # drop program name + shell comments
        try:
            parser.parse_args(argv)
        except SystemExit as exc:  # argparse errors call sys.exit
            pytest.fail(f"README example no longer parses: {line!r} ({exc})")
