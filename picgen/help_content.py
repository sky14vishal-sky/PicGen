"""Help text loading for the in-app Help window."""

from __future__ import annotations

from pathlib import Path

from .config import REPO_ROOT


def help_file() -> Path:
    return REPO_ROOT / "docs" / "HELP.md"


def help_text() -> str:
    path = help_file()
    try:
        return path.read_text()
    except OSError:
        return (
            "# PicGen help\n\n"
            "The help file could not be read.\n\n"
            f"Expected: {path}\n"
        )
