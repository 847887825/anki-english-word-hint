"""Sync addon/ source files into your local Anki addons21 folder (preserving user_files & meta.json)."""

from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ADDON_SRC = REPO_ROOT / "addon"
PACKAGE_DIR_NAME = "english_word_hint"

EXCLUDED_DIRS = {"user_files", "__pycache__", ".pytest_cache"}
EXCLUDED_FILES = {"meta.json", ".DS_Store", "Thumbs.db"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}


def default_addons21_dir() -> pathlib.Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return pathlib.Path(appdata) / "Anki2" / "addons21"
        return pathlib.Path.home() / "AppData" / "Roaming" / "Anki2" / "addons21"
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Application Support" / "Anki2" / "addons21"
    return pathlib.Path.home() / ".local" / "share" / "Anki2" / "addons21"


def install_to(target_dir: pathlib.Path) -> list[pathlib.Path]:
    target_dir.mkdir(parents=True, exist_ok=True)
    copied: list[pathlib.Path] = []
    for path in sorted(ADDON_SRC.rglob("*")):
        if path.is_dir():
            continue
        rel = path.relative_to(ADDON_SRC)
        if any(part in EXCLUDED_DIRS for part in rel.parts):
            continue
        if rel.name in EXCLUDED_FILES or path.suffix in EXCLUDED_SUFFIXES:
            continue
        dest = target_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        copied.append(rel)
    return copied


def main() -> None:
    parser = argparse.ArgumentParser(description="Install/sync add-on source to local Anki addons21 folder")
    parser.add_argument(
        "--target",
        type=pathlib.Path,
        default=None,
        help="Target add-on directory (defaults to <Anki2>/addons21/english_word_hint)",
    )
    args = parser.parse_args()
    target = args.target or (default_addons21_dir() / PACKAGE_DIR_NAME)

    copied = install_to(target)
    print(f"Synced {len(copied)} files into: {target}")
    for rel in copied:
        print(f"  {rel.as_posix()}")
    print("Preserved existing user_files/ and meta.json (if any). Restart Anki to reload.")


if __name__ == "__main__":
    main()
