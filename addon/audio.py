"""Multi-accent audio pronunciation manager with disk cache and offline fallback."""

from __future__ import annotations

import hashlib
import pathlib
import re
import sys
import threading
import urllib.parse
import urllib.request
from typing import Callable, Optional

AUDIO_CALLER = "english_word_hint"
MAX_CACHED_FILES = 2500
PRUNE_TARGET_FILES = 2000
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def _normalize_text(text: str, max_len: int = 220) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if len(cleaned) <= max_len:
        return cleaned
    cut = cleaned[:max_len]
    last_space = cut.rfind(" ")
    if last_space > max_len // 2:
        cut = cut[:last_space]
    return cut.strip()


def _looks_like_audio(data: bytes) -> bool:
    if len(data) < 256:
        return False
    head = data[:64].lstrip().lower()
    if head.startswith(b"<!doctype") or head.startswith(b"<html") or head.startswith(b"{"):
        return False
    return True


def _fetch_youdao(text: str, accent: str, timeout: int = 6) -> Optional[bytes]:
    # type=1 -> BrE (UK), type=2 -> AmE (US)
    voice_type = 1 if accent == "BrE" else 2
    url = (
        "https://dict.youdao.com/dictvoice?audio="
        + urllib.parse.quote(text, safe="")
        + f"&type={voice_type}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            data = resp.read()
            return data if _looks_like_audio(data) else None
    except Exception:
        return None


def _fetch_google_tts(text: str, accent: str, timeout: int = 6) -> Optional[bytes]:
    lang = "en-GB" if accent == "BrE" else "en-US"
    url = (
        "https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob"
        f"&tl={lang}&q=" + urllib.parse.quote(text, safe="")
    )
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Referer": "https://translate.google.com/",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            data = resp.read()
            return data if _looks_like_audio(data) else None
    except Exception:
        return None


def _synthesize_windows_sapi_wav(text: str, accent: str, dest_wav: pathlib.Path) -> bool:
    """100% offline Windows SAPI synthesis into a WAV file."""
    if sys.platform != "win32":
        return False
    try:
        import pythoncom  # type: ignore
        import win32com.client  # type: ignore
    except Exception:
        return False

    com_inited = False
    try:
        pythoncom.CoInitialize()
        com_inited = True

        voice = win32com.client.Dispatch("SAPI.SpVoice")
        # Pick matching English voice if available (409=en-US, 809=en-GB)
        preferred_lcid = "809" if accent == "BrE" else "409"
        fallback_en = None
        selected = None
        try:
            tokens = voice.GetVoices()
            for idx in range(tokens.Count):
                tok = tokens.Item(idx)
                desc = (tok.GetDescription() or "").lower()
                lang_attr = ""
                try:
                    lang_attr = (tok.GetAttribute("Language") or "").lower()
                except Exception:
                    pass
                if preferred_lcid in lang_attr:
                    selected = tok
                    break
                if fallback_en is None and (
                    "409" in lang_attr
                    or "809" in lang_attr
                    or "english" in desc
                    or "zira" in desc
                    or "david" in desc
                    or "hazel" in desc
                ):
                    fallback_en = tok
            if selected is not None:
                voice.Voice = selected
            elif fallback_en is not None:
                voice.Voice = fallback_en
        except Exception:
            pass

        stream = win32com.client.Dispatch("SAPI.SpFileStream")
        tmp_wav = dest_wav.with_suffix(".wav.tmp")
        # SSFMCreateForWrite = 3
        stream.Open(str(tmp_wav), 3, False)
        try:
            voice.AudioOutputStream = stream
            voice.Speak(text)
        finally:
            stream.Close()

        if tmp_wav.exists() and tmp_wav.stat().st_size > 128:
            tmp_wav.replace(dest_wav)
            return True
        if tmp_wav.exists():
            tmp_wav.unlink(missing_ok=True)
        return False
    except Exception:
        return False
    finally:
        if com_inited:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass


class AudioManager:
    """Fetch, cache, and play word/sentence pronunciations without blocking Anki UI."""

    def __init__(self, addon_dir: pathlib.Path) -> None:
        self.addon_dir = pathlib.Path(addon_dir)
        self.cache_dir = self.addon_dir / "user_files" / "audio_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._play_seq = 0

    def _cache_stem(self, text: str, accent: str, kind: str) -> str:
        key = f"{accent}:{kind}:{text.lower()}".encode("utf-8")
        return hashlib.sha256(key).hexdigest()[:24]

    def _find_cached(self, stem: str) -> Optional[pathlib.Path]:
        for ext in (".mp3", ".wav"):
            candidate = self.cache_dir / f"{stem}{ext}"
            if candidate.exists() and candidate.stat().st_size > 128:
                try:
                    candidate.touch()
                except Exception:
                    pass
                return candidate
        return None

    def resolve_audio_file(
        self,
        text: str,
        accent: str = "AmE",
        kind: str = "word",
        audio_source: str = "online_with_offline_fallback",
    ) -> Optional[pathlib.Path]:
        """Return a local audio file path (from cache, online dictionary, or offline SAPI)."""
        normalized = _normalize_text(text)
        if not normalized:
            return None

        accent_norm = "BrE" if accent == "BrE" else "AmE"
        kind_norm = "sentence" if (kind == "sentence" or len(normalized.split()) > 3) else "word"
        stem = self._cache_stem(normalized, accent_norm, kind_norm)

        cached = self._find_cached(stem)
        if cached is not None:
            return cached

        mp3_path = self.cache_dir / f"{stem}.mp3"
        wav_path = self.cache_dir / f"{stem}.wav"

        if audio_source != "offline_only":
            data: Optional[bytes] = None
            if kind_norm == "word":
                data = _fetch_youdao(normalized, accent_norm)
                if data is None:
                    data = _fetch_google_tts(normalized, accent_norm)
            else:
                data = _fetch_google_tts(normalized, accent_norm)
                if data is None and len(normalized) <= 60:
                    data = _fetch_youdao(normalized, accent_norm)

            if data is not None:
                tmp = mp3_path.with_suffix(".mp3.tmp")
                tmp.write_bytes(data)
                tmp.replace(mp3_path)
                self._maybe_prune_cache()
                return mp3_path

        # Offline fallback: Windows SAPI WAV synthesis
        if _synthesize_windows_sapi_wav(normalized, accent_norm, wav_path):
            self._maybe_prune_cache()
            return wav_path

        return None

    def speak_async(
        self,
        text: str,
        accent: str = "AmE",
        kind: str = "word",
        audio_source: str = "online_with_offline_fallback",
        on_ready_file: Optional[Callable[[pathlib.Path], None]] = None,
        on_fallback_js: Optional[Callable[[str, str], None]] = None,
    ) -> None:
        """Resolve and play pronunciation on a worker thread, cancelling stale requests."""
        normalized = _normalize_text(text)
        if not normalized:
            return

        with self._lock:
            self._play_seq += 1
            seq = self._play_seq

        def _worker() -> None:
            path = self.resolve_audio_file(
                normalized,
                accent=accent,
                kind=kind,
                audio_source=audio_source,
            )
            with self._lock:
                if seq != self._play_seq:
                    return
            if path is not None and on_ready_file is not None:
                on_ready_file(path)
            elif path is None and on_fallback_js is not None:
                on_fallback_js(normalized, "BrE" if accent == "BrE" else "AmE")

        thread = threading.Thread(target=_worker, name="ewh-audio", daemon=True)
        thread.start()

    def _maybe_prune_cache(self) -> None:
        try:
            files = [
                p
                for p in self.cache_dir.iterdir()
                if p.is_file() and p.suffix in (".mp3", ".wav")
            ]
            if len(files) <= MAX_CACHED_FILES:
                return
            files.sort(key=lambda p: p.stat().st_mtime)
            for p in files[: len(files) - PRUNE_TARGET_FILES]:
                p.unlink(missing_ok=True)
        except Exception:
            pass

    def cache_stats(self) -> tuple[int, int]:
        count = 0
        total = 0
        if not self.cache_dir.exists():
            return 0, 0
        for p in self.cache_dir.iterdir():
            if p.is_file() and p.suffix in (".mp3", ".wav"):
                count += 1
                try:
                    total += p.stat().st_size
                except Exception:
                    pass
        return count, total

    def clear_cache(self) -> int:
        removed = 0
        if not self.cache_dir.exists():
            return 0
        for p in self.cache_dir.iterdir():
            if p.is_file() and p.suffix in (".mp3", ".wav", ".tmp"):
                try:
                    p.unlink()
                    removed += 1
                except Exception:
                    pass
        return removed
