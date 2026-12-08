"""Keep the owner's first name and user-folder paths out of the working files.

People who fork or clone this repo reuse its code, tests, scripts and configuration, so
those files must not carry the owner's first name or a path under his Windows user folder
(round 25). The project's own records under `docs/` keep his name, and so do the credits
in `README.md` (checked for paths only).

The test holds neither the name nor the folder: it reads the first name from git's author
identity (`git config user.name`, or the GIT_AUTHOR_NAME override) and the folder name from
the home directory, and skips where neither is available (another machine, CI). Lines left
on purpose are held as hashes of file and line content, never as text. A failure names
file and line number only.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]

# Records that keep the name on purpose (round 25 scope correction).
SKIPPED_PREFIXES = ("docs/",)
NAME_ALLOWED_FILES = {"README.md"}  # credits stay; still checked for paths

# sha256 of "<file>\n<line content>" for lines left on purpose:
# LICENSE line 3, the copyright credit.
ALLOWED_LINE_HASHES = {
    "459e1c346c609218a3fc52ea45d52296297571696e7f1d72c184c72c84a2ee7a",
}


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", *args], cwd=REPO, capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout if out.returncode == 0 else None


def _first_name() -> str | None:
    # An identity set on purpose (`git config user.name` or GIT_AUTHOR_NAME) is guarded.
    # Without one, `git var` falls back to the system account (a login such as "runner"
    # on CI), which is guarded only when it matches the home folder under a Users folder.
    explicit = (os.environ.get("GIT_AUTHOR_NAME") or _git("config", "user.name") or "").strip()
    if explicit:
        name = explicit
    else:
        ident = _git("var", "GIT_AUTHOR_IDENT") or ""
        name = ident.split("<", 1)[0].strip()
    first = name.split()[0] if name else ""
    if len(first) < 3 or not first.isalpha():
        return None
    if not explicit and first.lower() != (_home_folder() or "").lower():
        return None
    return first


def _home_folder() -> str | None:
    home = Path.home()
    return home.name if home.parent.name.lower() == "users" and home.name else None


def _line_hash(path: str, line: str) -> str:
    return hashlib.sha256(f"{path}\n{line}".encode()).hexdigest()


def _tracked_files() -> list[str]:
    listing = _git("ls-files", "-z")
    if listing is None:
        pytest.skip("not a git checkout, or git is not available")
    return [p for p in listing.split("\0") if p and not p.startswith(SKIPPED_PREFIXES)]


def find_personal_details(
    root: Path, files: list[str], first_name: str | None, home_folder: str | None
) -> list[str]:
    """Return "file:line (kind)" for each line holding a personal detail."""
    name_re = re.compile(rf"\b{re.escape(first_name)}\b", re.I) if first_name else None
    path_re = (
        re.compile(rf"users[\\/]+{re.escape(home_folder)}\b", re.I) if home_folder else None
    )
    hits = []
    for rel in files:
        try:
            text = (root / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue  # binary or missing (deleted but not staged)
        # Whole-file search first: almost every file is clean, and this keeps the test fast.
        if not any(r and r.search(text) for r in (path_re, name_re)):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if path_re and path_re.search(line):
                hits.append(f"{rel}:{number} (user-folder path)")
            if (
                name_re
                and rel not in NAME_ALLOWED_FILES
                and name_re.search(line)
                and _line_hash(rel, line) not in ALLOWED_LINE_HASHES
            ):
                hits.append(f"{rel}:{number} (owner's first name)")
    return hits


def test_tracked_files_hold_no_personal_details():
    first_name, home_folder = _first_name(), _home_folder()
    if not first_name and not home_folder:
        pytest.skip("no git author name and no user-folder home: nothing to check against")
    hits = find_personal_details(REPO, _tracked_files(), first_name, home_folder)
    assert not hits, "personal details in tracked files:\n" + "\n".join(hits)


def test_system_login_is_not_taken_as_a_first_name(monkeypatch):
    # Review of round 25: a CI login ("runner") flagged every use of the ordinary word.
    monkeypatch.delenv("GIT_AUTHOR_NAME", raising=False)
    answers = {"config": None, "var": "runner <runner@host> 0 +0000\n"}
    monkeypatch.setattr(sys.modules[__name__], "_git", lambda *a: answers[a[0]], raising=True)
    monkeypatch.setattr(sys.modules[__name__], "_home_folder", lambda: None)
    assert _first_name() is None
    monkeypatch.setattr(sys.modules[__name__], "_home_folder", lambda: "Runner")
    assert _first_name() == "runner"
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Zelda Smith")
    assert _first_name() == "Zelda"


def test_planted_lines_are_found(tmp_path):
    # Synthetic name and folder, so this test runs on any machine.
    (tmp_path / "a.py").write_text("x = 1\n# asked Zelda about it\n", encoding="utf-8")
    (tmp_path / "b.ps1").write_text("$p = 'C:\\Users\\zfolder\\x'\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("By Zelda. See /c/Users/zfolder/y\n", encoding="utf-8")
    (tmp_path / "c.py").write_text("Zeldas = 2  # a longer word is fine\n", encoding="utf-8")
    hits = find_personal_details(
        tmp_path, ["a.py", "b.ps1", "README.md", "c.py"], "Zelda", "zfolder"
    )
    assert hits == [
        "a.py:2 (owner's first name)",
        "b.ps1:1 (user-folder path)",
        "README.md:1 (user-folder path)",
    ]
