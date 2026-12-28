"""A version cannot be released without its changelog notes."""

import runpy
from pathlib import Path

import pytest

from chess_line_interface import __version__

release = runpy.run_path(str(Path(__file__).parents[1] / "scripts/release_notes.py"))


def test_the_current_version_has_release_notes():
    assert release["project_version"]() == __version__
    assert "pipx install chess-line-interface" in release["release_notes"](__version__)


def test_notes_contain_only_their_version_and_rejoin_wrapped_lines():
    changelog = "# Changelog\n\n## 1.1.0 — 2027-01-02\n\n### New\n\n- One\n  two.\n- Three.\n\n"
    changelog += "## 1.0.0 — 2027-01-01\n\n- Old.\n"
    section = release["changelog_section"](changelog, "1.1.0")
    assert section == "### New\n\n- One two.\n- Three."


def test_missing_notes_stop_the_release():
    with pytest.raises(ValueError, match="CHANGELOG.md needs"):
        release["changelog_section"]("# Changelog\n", "1.0.0")
