"""Package addon/ into a clean .ankiaddon archive for GitHub Releases or AnkiWeb."""

from __future__ import annotations

import argparse
import json
import pathlib
import zipfile

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ADDON_SRC = REPO_ROOT / "addon"
DIST_DIR = REPO_ROOT / "dist"

EXCLUDED_DIRS = {"user_files", "__pycache__", ".pytest_cache"}
EXCLUDED_FILES = {"meta.json", ".DS_Store", "Thumbs.db"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".ankiaddon"}

ROOT_EXTRA_FILES = ("LICENSE", "THIRD_PARTY_NOTICES.md")
REQUIRED_ARCHIVE_ENTRIES = {
    "manifest.json",
    "__init__.py",
    "config.json",
    "web/popup.js",
    "web/popup.css",
}


def build_package(output_path: pathlib.Path | None = None) -> pathlib.Path:
    manifest = json.loads((ADDON_SRC / "manifest.json").read_text(encoding="utf-8"))
    package_name = str(manifest.get("package", "english_word_hint"))
    version = str(manifest.get("human_version") or manifest.get("version") or "1.0.0")

    if output_path is None:
        DIST_DIR.mkdir(parents=True, exist_ok=True)
        output_path = DIST_DIR / f"{package_name}-{version}.ankiaddon"
    else:
        output_path.parent.mkdir(parents=True, exist_ok=True)

    archived: list[str] = []
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(ADDON_SRC.rglob("*")):
            if path.is_dir():
                continue
            rel = path.relative_to(ADDON_SRC)
            if any(part in EXCLUDED_DIRS for part in rel.parts):
                continue
            if rel.name in EXCLUDED_FILES or path.suffix in EXCLUDED_SUFFIXES:
                continue
            arcname = rel.as_posix()
            zf.write(path, arcname=arcname)
            archived.append(arcname)

        for extra_name in ROOT_EXTRA_FILES:
            extra_path = REPO_ROOT / extra_name
            if extra_path.exists():
                zf.write(extra_path, arcname=extra_name)
                archived.append(extra_name)

    missing = REQUIRED_ARCHIVE_ENTRIES - set(archived)
    if missing:
        raise RuntimeError(f"Missing required entries in .ankiaddon archive: {sorted(missing)}")

    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build .ankiaddon package from addon/")
    parser.add_argument("--output", "-o", type=pathlib.Path, default=None, help="Output .ankiaddon file path")
    args = parser.parse_args()

    out = build_package(args.output)
    size_kb = out.stat().st_size / 1024
    print(f"Built {out} ({size_kb:.1f} KB)")
    with zipfile.ZipFile(out, "r") as zf:
        for info in zf.infolist():
            print(f"  {info.filename} ({info.file_size} bytes)")


if __name__ == "__main__":
    main()
