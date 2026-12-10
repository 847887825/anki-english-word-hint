"""Offline English dictionary engine with LRU shard caching, lemmatization, and cross-ref lookup."""

from __future__ import annotations

import gzip
import json
import pathlib
import re
import threading
import unicodedata
from collections import OrderedDict
from typing import Any, Optional

from .dict_downloader import get_dictionary_root, get_dictionary_status
from .formatter import extract_cross_reference, format_entry

_LETTERS = set("abcdefghijklmnopqrstuvwxyz")
_SHARD_CACHE_LIMIT = 8
_FORM_CACHE_LIMIT = 8

_CLEAN_EDGE_RE = re.compile(r"^[^A-Za-z]+|[^A-Za-z]+$")
_POSSESSIVE_RE = re.compile(r"(?:'s|s')$", re.IGNORECASE)

_COMMON_CONTRACTIONS = {
    "can't": "cannot",
    "won't": "will",
    "shan't": "shall",
    "don't": "do",
    "doesn't": "do",
    "didn't": "do",
    "isn't": "be",
    "aren't": "be",
    "wasn't": "be",
    "weren't": "be",
    "haven't": "have",
    "hasn't": "have",
    "hadn't": "have",
    "couldn't": "could",
    "wouldn't": "would",
    "shouldn't": "should",
    "mustn't": "must",
    "mightn't": "might",
    "needn't": "need",
    "i'm": "be",
    "you're": "be",
    "we're": "be",
    "they're": "be",
    "he's": "be",
    "she's": "be",
    "it's": "be",
    "that's": "that",
    "there's": "there",
    "let's": "let",
    "i've": "have",
    "you've": "have",
    "we've": "have",
    "they've": "have",
    "i'll": "will",
    "you'll": "will",
    "he'll": "will",
    "she'll": "will",
    "we'll": "will",
    "they'll": "will",
    "i'd": "would",
    "you'd": "would",
    "he'd": "would",
    "she'd": "would",
    "we'd": "would",
    "they'd": "would",
}


def english_key(value: str) -> str:
    """Normalize an English word key consistently with Itukas/japanese-word-hint."""
    normalized = unicodedata.normalize("NFKC", value or "")
    normalized = normalized.replace("\u2019", "'").replace("\u2018", "'").replace("\u2013", "-").replace("\u2014", "-")
    return normalized.strip().lower()


def _rule_based_candidates(word: str) -> list[str]:
    """Generate likely lemma candidates when neither exact lookup nor forms index hits."""
    key = english_key(word)
    candidates: list[str] = []

    def add(c: str) -> None:
        if c and c != key and c not in candidates and c[0] in _LETTERS:
            candidates.append(c)

    if key in _COMMON_CONTRACTIONS:
        add(_COMMON_CONTRACTIONS[key])

    if key.endswith("'s") or key.endswith("s'"):
        add(_POSSESSIVE_RE.sub("", key))

    if "'" in key:
        add(key.split("'", 1)[0])

    # Plurals & 3rd-person singular verbs
    if len(key) > 4 and key.endswith("ies"):
        add(key[:-3] + "y")
    if len(key) > 4 and key.endswith("ves"):
        add(key[:-3] + "f")
        add(key[:-3] + "fe")
    if len(key) > 3 and key.endswith("es"):
        add(key[:-2])
        add(key[:-1])
    if len(key) > 2 and key.endswith("s") and not key.endswith("ss"):
        add(key[:-1])

    # Past tense / past participle (-ed)
    if len(key) > 4 and key.endswith("ied"):
        add(key[:-3] + "y")
    if len(key) > 3 and key.endswith("ed"):
        stem = key[:-2]
        add(stem)
        add(stem + "e")
        if len(stem) >= 3 and stem[-1] == stem[-2]:
            add(stem[:-1])

    # Present participle / gerund (-ing)
    if len(key) > 4 and key.endswith("ying"):
        add(key[:-4] + "ie")
    if len(key) > 4 and key.endswith("ing"):
        stem = key[:-3]
        add(stem)
        add(stem + "e")
        if len(stem) >= 3 and stem[-1] == stem[-2]:
            add(stem[:-1])

    # Comparatives / superlatives (-er, -est)
    if len(key) > 4 and key.endswith("ier"):
        add(key[:-3] + "y")
    if len(key) > 3 and key.endswith("er"):
        stem = key[:-2]
        add(stem)
        add(stem + "e")
        if len(stem) >= 3 and stem[-1] == stem[-2]:
            add(stem[:-1])
    if len(key) > 5 and key.endswith("iest"):
        add(key[:-4] + "y")
    if len(key) > 4 and key.endswith("est"):
        stem = key[:-3]
        add(stem)
        add(stem + "e")
        if len(stem) >= 3 and stem[-1] == stem[-2]:
            add(stem[:-1])

    # Adverbs (-ly)
    if len(key) > 4 and key.endswith("ily"):
        add(key[:-3] + "y")
    if len(key) > 3 and key.endswith("ly"):
        add(key[:-2])
        add(key[:-2] + "e")

    return candidates


class EnglishDictionary:
    """Thread-safe offline English dictionary backed by gzipped per-letter shards."""

    def __init__(self, addon_dir: pathlib.Path) -> None:
        self.addon_dir = pathlib.Path(addon_dir)
        self.root = get_dictionary_root(self.addon_dir)
        self._lock = threading.RLock()
        self._shards: OrderedDict[str, dict[str, list[dict[str, Any]]]] = OrderedDict()
        self._forms: OrderedDict[str, dict[str, str]] = OrderedDict()
        self._ready: Optional[bool] = None

    def clear_cache(self) -> None:
        with self._lock:
            self._shards.clear()
            self._forms.clear()
            self._ready = None

    def is_ready(self) -> bool:
        if self._ready is True:
            return True
        ready = bool(self.status()["ready"])
        if ready:
            self._ready = True
        return ready

    def status(self) -> dict[str, Any]:
        return get_dictionary_status(self.addon_dir)

    def _load_shard(self, letter: str) -> dict[str, list[dict[str, Any]]]:
        with self._lock:
            cached = self._shards.get(letter)
            if cached is not None:
                self._shards.move_to_end(letter)
                return cached

        shard_path = self.root / "shards" / f"{letter}.json.gz"
        if not shard_path.exists():
            return {}

        with gzip.open(shard_path, "rt", encoding="utf-8") as fp:
            rows = json.load(fp)

        pron_map: dict[str, Any] = {}
        pron_path = self.root / "pronunciations" / f"{letter}.json.gz"
        if pron_path.exists():
            try:
                with gzip.open(pron_path, "rt", encoding="utf-8") as fp:
                    pron_map = json.load(fp)
            except Exception:
                pron_map = {}

        index: dict[str, list[dict[str, Any]]] = {}
        for entry in rows:
            word = entry.get("word")
            if not isinstance(word, str) or not word:
                continue
            key = english_key(word)
            if key in pron_map:
                entry["pronunciations"] = pron_map[key]
            index.setdefault(key, []).append(entry)

        with self._lock:
            self._shards[letter] = index
            self._shards.move_to_end(letter)
            while len(self._shards) > _SHARD_CACHE_LIMIT:
                self._shards.popitem(last=False)
        return index

    def _load_forms(self, letter: str) -> dict[str, str]:
        with self._lock:
            cached = self._forms.get(letter)
            if cached is not None:
                self._forms.move_to_end(letter)
                return cached

        forms_path = self.root / "forms" / f"{letter}.json.gz"
        if not forms_path.exists():
            return {}

        try:
            with gzip.open(forms_path, "rt", encoding="utf-8") as fp:
                forms = json.load(fp)
        except Exception:
            forms = {}

        with self._lock:
            self._forms[letter] = forms
            self._forms.move_to_end(letter)
            while len(self._forms) > _FORM_CACHE_LIMIT:
                self._forms.popitem(last=False)
        return forms

    def _exact_lookup(self, raw_word: str) -> Optional[dict[str, Any]]:
        key = english_key(raw_word)
        if not key or key[0] not in _LETTERS:
            return None
        index = self._load_shard(key[0])
        matches = index.get(key)
        if not matches:
            return None
        if len(matches) == 1:
            return matches[0]
        # Prefer exact case match if multiple headwords share the same lowercase key (e.g. Polish vs polish)
        stripped = raw_word.strip()
        for entry in matches:
            if entry.get("word") == stripped:
                return entry
        # Otherwise prefer lowercase/higher-frequency headword
        return sorted(
            matches,
            key=lambda e: (e.get("word", "") != key, e.get("rank") or 9999999),
        )[0]

    def _lookup_entry_with_lemma(
        self, raw_word: str, fallback_word: str = ""
    ) -> tuple[Optional[dict[str, Any]], str]:
        cleaned = _CLEAN_EDGE_RE.sub("", raw_word or "").strip()
        if not cleaned:
            return None, ""

        # 1. Exact lookup
        exact = self._exact_lookup(cleaned)
        if exact is not None:
            return exact, ""

        key = english_key(cleaned)
        if not key or key[0] not in _LETTERS:
            return None, ""

        # 2. Inflected forms index lookup (same mechanism as Itukas/japanese-word-hint)
        forms = self._load_forms(key[0])
        headword = forms.get(key)
        if isinstance(headword, str) and english_key(headword) != key:
            mapped = self._exact_lookup(headword)
            if mapped is not None:
                return mapped, cleaned

        # 3. Rule-based lemmatization fallback (possessives, contractions, regular inflections)
        for cand in _rule_based_candidates(cleaned):
            hit = self._exact_lookup(cand)
            if hit is not None:
                return hit, cleaned
            cand_forms = self._load_forms(cand[0])
            cand_head = cand_forms.get(cand)
            if isinstance(cand_head, str):
                mapped = self._exact_lookup(cand_head)
                if mapped is not None:
                    return mapped, cleaned

        # 4. If a hyphenated token failed, try the clicked sub-word fallback
        if fallback_word and english_key(fallback_word) != key:
            return self._lookup_entry_with_lemma(fallback_word)

        return None, ""

    def lookup(self, word: str, fallback_word: str = "") -> dict[str, Any]:
        """Look up an English word and return a formatted dict ready for the JS popup."""
        cleaned = _CLEAN_EDGE_RE.sub("", word or "").strip()
        if not cleaned:
            return {"found": False, "queried": word or "", "reason": "empty"}

        if not self.is_ready():
            return {
                "found": False,
                "queried": cleaned,
                "reason": "dictionary_missing",
                "message": "离线英文词库尚未下载（约 8.5 MB，包含 37,903 条词条与双语例句），下载完成后即可完全离线秒查。",
            }

        entry, inflected_from = self._lookup_entry_with_lemma(cleaned, fallback_word=fallback_word)
        if entry is None:
            return {
                "found": False,
                "queried": cleaned,
                "reason": "not_found",
                "message": f"离线词库中未收录 “{cleaned}”",
            }

        cross_ref_entry = None
        ref_word = extract_cross_reference(entry)
        if ref_word:
            cross_ref_entry = self._exact_lookup(ref_word)

        return format_entry(
            entry,
            queried_word=cleaned,
            inflected_from=inflected_from,
            cross_ref_entry=cross_ref_entry,
        )
