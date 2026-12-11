# Third-Party Notices & Attribution

This Anki add-on is licensed under **GPL-3.0-only** (see [LICENSE](LICENSE)).

## Upstream Inspiration & Dictionary Format

The English dictionary lookup, lemmatization index, regional pronunciation pairing, and Oxford-style bilingual sense/example formatting are inspired by and compatible with the English dictionary system of **[Itukas/japanese-word-hint](https://github.com/Itukas/japanese-word-hint)** (licensed under GPL-3.0-only).

## Optional Offline English Dictionary Data (Downloaded on Demand)

This GitHub repository contains **source code only** and does **not** redistribute dictionary definition shards.

When a user clicks **"一键下载离线词库" (Download Offline Dictionary)** in the popup or Settings dialog, the add-on downloads and SHA256-verifies the separately hosted English dictionary release assets (`english-dictionary-v2026-12-04`) along with the inflected forms index and regional IPA files directly from the upstream release:

- **Dictionary shards & upstream notice**: As documented in [`Itukas/japanese-word-hint/THIRD_PARTY_NOTICES.md`](https://github.com/Itukas/japanese-word-hint/blob/main/THIRD_PARTY_NOTICES.md) and [`wushuaibuaa/vsautocomplete-en-en/DATA_SOURCE.md`](https://github.com/wushuaibuaa/vsautocomplete-en-en/blob/master/DATA_SOURCE.md), the inherited English definitions originate from Oxford dictionary content and the upstream GPL license covers code only. Word frequency ranks are attributed upstream to `subtlex-word-frequencies` (ISC).
- **Regional English IPA pronunciations**: Derived from [`open-dict-data/ipa-dict`](https://github.com/open-dict-data/ipa-dict) (MIT):
  - `BrE` based on [`melissaboiko/ipacards`](https://github.com/melissaboiko/ipacards) (GPL-3.0)
  - `AmE` based on [`lingz/cmudict-ipa`](https://github.com/lingz/cmudict-ipa) (MIT), with stress processing credited upstream to [`kylebgorman/syllabify`](https://github.com/kylebgorman/syllabify)
- License texts for the pronunciation datasets are downloaded alongside the pronunciation shards into `user_files/dictionary/pronunciations/`.

## Audio Pronunciation

Word and example sentence audio is fetched on demand from public dictionary/TTS endpoints (Youdao Dictvoice / Google Translate TTS) and cached locally in `user_files/audio_cache/` for offline replay, with local Windows SAPI and Web Speech API (`window.speechSynthesis`) as offline fallbacks.

## Etymology & Morpheme Breakdown

- Built-in offline prefix, root, and suffix rules in `addon/etymology.py` are original code authored for this add-on (GPL-3.0-only).
- Detailed Chinese/English etymology notes and related words are queried on demand from public dictionary endpoints (Youdao public dictionary API and [English Wiktionary](https://en.wiktionary.org/), whose text is licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)) and cached locally per user in `user_files/etymology_cache.sqlite`. No third-party etymology datasets are bundled in this repository.
