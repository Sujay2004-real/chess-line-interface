"""Print the version, or its changelog section as GitHub release notes."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "https://github.com/Sujay2004-real/chess-line-interface"


def project_version() -> str:
    source = (ROOT / "src/chess_line_interface/__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__ = "([^"]+)"$', source, re.MULTILINE)
    if not match:
        raise ValueError("No __version__ in src/chess_line_interface/__init__.py.")
    return match[1]


def changelog_section(changelog: str, version: str) -> str:
    match = re.search(
        rf"^## {re.escape(version)} — \d{{4}}-\d\d-\d\d\n(.*?)(?=^## |\Z)",
        changelog,
        re.MULTILINE | re.DOTALL,
    )
    if not match or not match[1].strip():
        raise ValueError(f'CHANGELOG.md needs a "## {version} — YYYY-MM-DD" section with notes.')
    # GitHub shows every newline in release notes, so rejoin wrapped lines.
    return re.sub(r"(?<=\S)\n[ ]*(?![-#\s])", " ", match[1].strip())


def release_notes(version: str) -> str:
    section = changelog_section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), version)
    return f"""{section}

### Install or update

With Python 3.11+ and [pipx](https://pipx.pypa.io/stable/installation/):

```sh
pipx install chess-line-interface
chess-line
```

Already installed? Run `pipx upgrade chess-line-interface`.

[Full instructions]({REPOSITORY}/tree/v{version}#readme) · \
[Changelog]({REPOSITORY}/blob/v{version}/CHANGELOG.md)
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version-only", action="store_true", help="Print only the version.")
    parser.add_argument("--output", type=Path, help="Write the notes to a file.")
    args = parser.parse_args()
    version = project_version()
    text = version + "\n" if args.version_only else release_notes(version)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
