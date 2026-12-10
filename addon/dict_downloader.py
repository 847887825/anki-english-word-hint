"""Download and verify offline English dictionary data derived from Itukas/japanese-word-hint."""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import pathlib
import string
import urllib.request
from typing import Callable, Optional

RELEASE_TAG = "english-dictionary-v2026-12-04"
RELEASE_BASE_URL = (
    f"https://github.com/Itukas/japanese-word-hint/releases/download/{RELEASE_TAG}/"
)
RAW_BASE_URL = "https://raw.githubusercontent.com/Itukas/japanese-word-hint/main/"
USER_AGENT = "AnkiEnglishWordHint/1.0"

EXTRA_FILES = [
    ("THIRD_PARTY_NOTICES.md", ("THIRD_PARTY_NOTICES.md",)),
    (
        "dictionary/english-pronunciations/CMUDICT-IPA-LICENSE.txt",
        ("pronunciations", "CMUDICT-IPA-LICENSE.txt"),
    ),
    (
        "dictionary/english-pronunciations/IPA-DICT-LICENSE.txt",
        ("pronunciations", "IPA-DICT-LICENSE.txt"),
    ),
    (
        "dictionary/english-pronunciations/IPACARDS-LICENSE.txt",
        ("pronunciations", "IPACARDS-LICENSE.txt"),
    ),
]


def _fetch_bytes(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def get_dictionary_root(addon_dir: pathlib.Path) -> pathlib.Path:
    return addon_dir / "user_files" / "dictionary"


def get_dictionary_status(addon_dir: pathlib.Path) -> dict:
    """Return completeness stats for the offline English dictionary."""
    root = get_dictionary_root(addon_dir)
    shards_dir = root / "shards"
    pron_dir = root / "pronunciations"
    forms_dir = root / "forms"

    manifest_path = shards_dir / "manifest.json"
    entries = 0
    version = ""
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            entries = int(manifest.get("entries", 0))
            version = str(manifest.get("version", ""))
        except Exception:
            pass

    shards_ok = sum(1 for ch in string.ascii_lowercase if (shards_dir / f"{ch}.json.gz").exists())
    pron_ok = sum(1 for ch in string.ascii_lowercase if (pron_dir / f"{ch}.json.gz").exists())
    forms_ok = sum(1 for ch in string.ascii_lowercase if (forms_dir / f"{ch}.json.gz").exists())

    return {
        "ready": shards_ok == 26 and manifest_path.exists(),
        "version": version,
        "entries": entries,
        "shards": shards_ok,
        "pronunciations": pron_ok,
        "forms": forms_ok,
    }


def download_dictionary(
    addon_dir: pathlib.Path,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
    force: bool = False,
) -> dict:
    """Download and SHA256-verify the full offline English dictionary dataset."""
    root = get_dictionary_root(addon_dir)
    shards_dir = root / "shards"
    pron_dir = root / "pronunciations"
    forms_dir = root / "forms"
    for d in (shards_dir, pron_dir, forms_dir):
        d.mkdir(parents=True, exist_ok=True)

    manifest_path = shards_dir / "manifest.json"
    if force or not manifest_path.exists():
        manifest_bytes = _fetch_bytes(RELEASE_BASE_URL + "manifest.json")
        manifest_path.write_bytes(manifest_bytes)
    else:
        manifest_bytes = manifest_path.read_bytes()

    manifest = json.loads(manifest_bytes.decode("utf-8"))
    shards_meta = manifest.get("shards", {})

    tasks = []
    for letter, meta in sorted(shards_meta.items()):
        tasks.append(
            (
                "shard",
                letter,
                f"{RELEASE_BASE_URL}{letter}.json.gz",
                shards_dir / f"{letter}.json.gz",
                meta.get("sha256"),
                meta.get("size"),
            )
        )
    for letter in string.ascii_lowercase:
        tasks.append(
            (
                "pron",
                letter,
                f"{RAW_BASE_URL}dictionary/english-pronunciations/{letter}.json.gz",
                pron_dir / f"{letter}.json.gz",
                None,
                None,
            )
        )
        tasks.append(
            (
                "form",
                letter,
                f"{RAW_BASE_URL}dictionary/english-forms/{letter}.json.gz",
                forms_dir / f"{letter}.json.gz",
                None,
                None,
            )
        )
    for remote_rel, local_parts in EXTRA_FILES:
        tasks.append(
            (
                "notice",
                local_parts[-1],
                f"{RAW_BASE_URL}{remote_rel}",
                root.joinpath(*local_parts),
                None,
                None,
            )
        )

    def _download_one(item):
        kind, key, url, dest, expected_sha, expected_size = item
        if not force and dest.exists():
            existing = dest.read_bytes()
            if expected_sha and expected_size is not None:
                if (
                    len(existing) == expected_size
                    and hashlib.sha256(existing).hexdigest() == expected_sha
                ):
                    return kind, key, "cached", len(existing)
            elif len(existing) > 0:
                return kind, key, "cached", len(existing)

        data = _fetch_bytes(url)
        if expected_size is not None and len(data) != expected_size:
            raise ValueError(f"Size mismatch for {url}: {len(data)} != {expected_size}")
        if expected_sha is not None:
            actual = hashlib.sha256(data).hexdigest()
            if actual != expected_sha:
                raise ValueError(f"SHA256 mismatch for {url}: {actual} != {expected_sha}")

        tmp_path = dest.with_suffix(dest.suffix + ".tmp")
        tmp_path.write_bytes(data)
        tmp_path.replace(dest)
        return kind, key, "downloaded", len(data)

    total = len(tasks)
    completed = 0
    bytes_by_kind = {"shard": 0, "pron": 0, "form": 0, "notice": 0}
    files_by_kind = {"shard": 0, "pron": 0, "form": 0, "notice": 0}

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(_download_one, item) for item in tasks]
        for fut in concurrent.futures.as_completed(futures):
            kind, key, status, size = fut.result()
            completed += 1
            bytes_by_kind[kind] += size
            files_by_kind[kind] += 1
            if progress_cb:
                progress_cb(completed, total, f"{kind}:{key} ({status})")

    return {
        "version": manifest.get("version", ""),
        "entries": manifest.get("entries", 0),
        "bytes": bytes_by_kind,
        "files": files_by_kind,
    }


if __name__ == "__main__":
    here = pathlib.Path(__file__).resolve().parent
    result = download_dictionary(here)
    print(f"Dictionary ready: version={result['version']}, entries={result['entries']}")
    for k in ("shard", "pron", "form", "notice"):
        mb = result["bytes"][k] / (1024 * 1024)
        print(f"  {k}: {result['files'][k]} files ({mb:.2f} MB)")
