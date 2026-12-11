# Anki English Word Hint

[简体中文](README.md) · English

A lightweight **Anki Desktop** add-on for instant English word lookup and pronunciation, inspired by [Itukas/japanese-word-hint](https://github.com/Itukas/japanese-word-hint).

Click (or hover) any English word while reviewing or previewing Anki cards to display a clean floating popover with **BrE / AmE IPA phonetics, concise Chinese glosses, etymology & morpheme roots, clickable related words, Oxford-style bilingual definitions, bilingual example sentences, and audio pronunciation**.

---

## Features

- **Non-intrusive word detection**: Uses `caretRangeFromPoint` + **Shadow DOM** CSS isolation. Never mutates card DOM nodes, never conflicts with custom card templates, and ignores links, buttons, `[sound:...]` replay icons, and text-selection drags.
- **Fast offline dictionary**: Supports ~37,903 English headwords, regional BrE/AmE IPA shards, and inflected form lookup (`< 1 ms` warm lookup) once downloaded.
- **One-click in-popup dictionary download**: On first use, clicking any word displays a **Download Offline Dictionary (~8.5 MB)** button with a live progress bar right inside the popup and automatically re-queries the clicked word once finished.
- **Lemmatization & irregular cross-references**: Automatically resolves inflected words (`children → child`, `swimming → swim`) and promotes full definitions & examples for irregular redirects (`kept → keep`, `went → go`, `knew → know`, `hello → hallo`).
- **Etymology, morpheme roots & word families (New in v1.1)**:
  - Built-in offline prefix/root/suffix breakdown (`transportation = trans- + port + -ation`) works with zero internet.
  - Fetches detailed **Chinese & English Wiktionary etymologies** asynchronously and caches them locally in SQLite (`user_files/etymology_cache.sqlite`) for instant offline reuse.
  - Displays clickable **related / derived words** inside the etymology card so you can jump through word families with `←` back history.
- **Word & sentence audio pronunciation**:
  - Dedicated **AmE** and **BrE** audio pills with optional auto-play on click (quick toggle directly in the popup header).
  - Clickable speaker icon next to every English example sentence.
  - Plays through Anki's built-in `av_player`, caches audio locally in `user_files/audio_cache/` for instant offline replay, and falls back to Windows SAPI / browser speech synthesis when offline.
- **Polished UX**: Automatic Anki Light / Night mode support, draggable header, nested lookup via double-click inside the popup with back history (`←`), collapsible senses, and auto-dismiss on `Esc` or card flip.

---

## Installation

### Option 1: Install `.ankiaddon` from Releases (Recommended)

1. Download the latest `english_word_hint-x.y.z.ankiaddon` from **Releases**.
2. Double-click the file (or in Anki go to **Tools → Add-ons → Install from file...**).
3. Restart Anki.
4. Click any English word on a card and click **"一键下载离线词库"** inside the popup to fetch and SHA256-verify the offline dictionary (~8.5 MB).

### Option 2: Install from Source

```bash
git clone https://github.com/847887825/anki-english-word-hint.git
cd anki-english-word-hint
python scripts/install_local.py
```

Restart Anki after syncing.

---

## Development & Packaging

```bash
# Run unit tests
python -m unittest discover -s tests -v

# Build a clean .ankiaddon package in dist/
python scripts/build_ankiaddon.py
```

---

## License & Credits

- Source code is licensed under **[GPL-3.0-only](LICENSE)**.
- Inspired by [Itukas/japanese-word-hint](https://github.com/Itukas/japanese-word-hint).
- This repository contains source code only; offline dictionary shards are downloaded on demand. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for full upstream attributions.
