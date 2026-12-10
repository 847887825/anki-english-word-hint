"""Format English dictionary entries into structured meanings, IPA, and bilingual examples.

Formatting rules are inspired by lib/english-format.js in Itukas/japanese-word-hint,
extended with summary POS parsing, sub-sense splitting, and cross-reference detection.
"""

from __future__ import annotations

import re
from typing import Any, Optional

_POS_LINE_SPLIT_RE = re.compile(
    r",\s+(?=(?:vi|vt|vbl|v|n|adj|adv|prep|conj|pron|interj|int|det|aux|num|art|abbr)\.,)"
)
_POS_PREFIX_RE = re.compile(
    r"^(vi|vt|vbl|v|n|adj|adv|prep|conj|pron|interj|int|det|aux|num|art|abbr)\.,\s*(.+)$"
)
_LEADING_PHONETIC_RE = re.compile(r"^\s*(?:\[[^\]\r\n]+\]|/[^/\r\n]+/)\s*,?\s*")

_SENSE_POS_RE = re.compile(
    r"^(adv\s+part|modal\s+v|aux\s+v|interj|int|prep|conj|pron|det|aux|adv|adj|vi|vt|v|n)\.?(?=\s|$)\s*"
)
_LEADING_PAREN_NOTE_RE = re.compile(r"^\(([^)]{1,180})\)\s*")
_TOPIC_HEADING_RE = re.compile(
    r"^([A-Z][A-Z0-9 ,/'-]{2,60})\s+([\u4e00-\u9fff][\u4e00-\u9fff、，；（）\s]{1,40})\s+(?=\d{1,2}\s+)"
)
_FIRST_NUMBER_RE = re.compile(r"^(\d{1,2})\s+(?=[A-Za-z~\[(\u4e00-\u9fff])")
_NEXT_NUMBER_RE = re.compile(r"[.!?。！？]\s+(\d{1,2})\s+(?=[A-Za-z~\[(\u4e00-\u9fff])")
_SUBSENSE_START_RE = re.compile(r"^\(([a-z])\)\s+")
_NEXT_SUBSENSE_RE = re.compile(r"(?<=[.!?。！？])\s+\(([a-z])\)\s+")

_GRAMMAR_RE = re.compile(r"^\[([A-Z][A-Za-z., /]*?)\]\s*")
_ZH_COLON_EXAMPLE_RE = re.compile(
    r"(?<=[\u4e00-\u9fff）)\]】])[:：]\s+(?=[A-Za-z'\"“‘`(])"
)
_PATTERN_RE = re.compile(
    r"^(~.*?\((?:together|up|down|on|off|in|out)(?:/(?:together|up|down|on|off|in|out))*\))\s+(?=[a-z][a-z]+\s)"
)
_BILINGUAL_SPLIT_RE = re.compile(
    r"^([A-Za-z~(\"'`“‘\[][\s\S]*?)\s+([\u4e00-\u9fff（【《][\s\S]*)$"
)

_CROSS_REF_PATTERNS = [
    re.compile(r"^=\s*([A-Za-z][A-Za-z' -]{0,40}?)\d*\.?\s*$"),
    re.compile(
        r"^(?:pt|pp|pres\s+p|p|pl|compar|comparative|superl|superlative|past|fem|masc|var|variant|short|abbr|infml)"
        r"(?:\s*,\s*(?:pt|pp|pres\s+p|p|pl|compar|superl))*\s+of\s+([A-Za-z][A-Za-z'-]{0,40}?)\d*\.?\s*$",
        re.IGNORECASE,
    ),
    re.compile(r"^=>\s*([A-Za-z][A-Za-z'-]{0,40}?)\d*\.?\s*$"),
]


def extract_cross_reference(entry: dict[str, Any]) -> Optional[str]:
    """Detect if an entry's senses only redirect to a base headword (e.g. 'pt, pp of keep1.' or '= hallo.')."""
    english = entry.get("english") or {}
    senses = english.get("senses") or []
    if not senses or len(senses) > 2:
        return None
    non_empty = [s.get("desc", "").strip() for s in senses if s.get("desc", "").strip()]
    if len(non_empty) != 1:
        return None
    desc = non_empty[0]
    for pattern in _CROSS_REF_PATTERNS:
        m = pattern.match(desc)
        if m:
            target = m.group(1).strip()
            if target and target.lower() != str(entry.get("word", "")).lower():
                return target
    return None


def parse_summary(set_text: str, strip_phonetic: bool = True) -> list[dict[str, str]]:
    """Parse concise Chinese header summary into [{pos, text}, ...] items."""
    text = (set_text or "").strip()
    if not text:
        return []
    if strip_phonetic:
        text = _LEADING_PHONETIC_RE.sub("", text).strip()
    if not text:
        return []

    parts = _POS_LINE_SPLIT_RE.split(text)
    items: list[dict[str, str]] = []
    for part in parts:
        chunk = part.strip().rstrip(",")
        if not chunk:
            continue
        m = _POS_PREFIX_RE.match(chunk)
        if m:
            items.append({"pos": f"{m.group(1)}.", "text": m.group(2).strip()})
        else:
            items.append({"pos": "", "text": chunk})
    return items


def _split_numbered_sections(text: str) -> list[dict[str, Any]]:
    first = _FIRST_NUMBER_RE.match(text)
    if not first:
        return [{"number": None, "text": text}]
    sections: list[dict[str, Any]] = []
    current_num = int(first.group(1))
    start = first.end()
    for match in _NEXT_NUMBER_RE.finditer(text):
        next_num = int(match.group(1))
        if next_num != current_num + 1:
            continue
        sections.append({"number": current_num, "text": text[start : match.start() + 1].strip()})
        current_num = next_num
        start = match.end()
    sections.append({"number": current_num, "text": text[start:].strip()})
    return sections


def _split_subsenses(text: str) -> list[dict[str, Any]]:
    first = _SUBSENSE_START_RE.match(text)
    if not first:
        return [{"sub": None, "text": text}]
    items: list[dict[str, Any]] = []
    current_letter = first.group(1)
    start = first.end()
    for match in _NEXT_SUBSENSE_RE.finditer(text):
        next_letter = match.group(1)
        if ord(next_letter) != ord(current_letter) + 1:
            continue
        items.append({"sub": current_letter, "text": text[start : match.start()].strip()})
        current_letter = next_letter
        start = match.end()
    items.append({"sub": current_letter, "text": text[start:].strip()})
    return items


def _split_bilingual(text: str) -> tuple[str, str]:
    m = _BILINGUAL_SPLIT_RE.match(text.strip())
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return text.strip(), ""


def _clean_example_for_tts(en_text: str) -> str:
    """Clean Oxford dictionary markup so TTS reads example sentences naturally."""
    cleaned = en_text.strip()
    # Remove bracketed editorial glosses like "(ie Do not walk on)" or "[attrib 作定语]"
    cleaned = re.sub(r"\[[^\]]*[\u4e00-\u9fff][^\]]*\]", "", cleaned)
    cleaned = re.sub(r"\(ie\s+[^)]+\)", "", cleaned)
    cleaned = re.sub(r"^\s*`", "'", cleaned)
    cleaned = cleaned.replace("`", "'")
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ;,")
    return cleaned


def _parse_leaf_section(
    raw_text: str,
    pos: str,
    number: Optional[int],
    sub: Optional[str],
    topic: str = "",
) -> dict[str, Any]:
    text = raw_text.strip()
    grammar = ""
    gm = _GRAMMAR_RE.match(text)
    if gm:
        grammar = gm.group(0).strip()
        text = text[gm.end() :].strip()

    parts = re.split(r"\s+\*\s+", text)
    lead = parts[0].strip()
    raw_examples = [p.strip() for p in parts[1:] if p.strip()]

    boundary = _ZH_COLON_EXAMPLE_RE.search(lead)
    definition_raw = lead
    if boundary:
        definition_raw = lead[: boundary.start()].strip()
        first_ex = lead[boundary.end() :].strip()
        if first_ex:
            raw_examples.insert(0, first_ex)

    pattern = ""
    pm = _PATTERN_RE.match(definition_raw)
    if pm:
        pattern = pm.group(1).strip()
        definition_raw = definition_raw[pm.end() :].strip()

    def_en, def_zh = _split_bilingual(definition_raw)

    examples: list[dict[str, str]] = []
    for raw_ex in raw_examples:
        ex_en, ex_zh = _split_bilingual(raw_ex)
        # Drop cross-reference tails accidentally glued to the last example
        cf_split = re.split(r"\s+(?:Cf\s+参看|=>\s*illus)\s+", ex_zh, maxsplit=1)
        if len(cf_split) == 2:
            ex_zh = cf_split[0].strip()
        if ex_en or ex_zh:
            examples.append(
                {
                    "en": ex_en,
                    "zh": ex_zh,
                    "tts": _clean_example_for_tts(ex_en) if ex_en else "",
                }
            )

    heading_parts = []
    if pos:
        heading_parts.append(pos)
    if number is not None:
        heading_parts.append(str(number))
    if sub:
        heading_parts.append(f"({sub})")

    return {
        "heading": " ".join(heading_parts),
        "pos": pos,
        "topic": topic,
        "grammar": grammar,
        "pattern": pattern,
        "definitionEn": def_en,
        "definitionZh": def_zh,
        "examples": examples,
    }


def format_senses(raw_senses: list[dict[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    """Parse raw dictionary senses into (morphology_notes, formatted_sections)."""
    notes: list[str] = []
    formatted: list[dict[str, Any]] = []
    last_pos = ""

    for sense in raw_senses or []:
        desc = (sense.get("desc") or "").strip()
        usage = (sense.get("usage") or "").strip()

        if desc:
            body = desc
            pos = ""
            pm = _SENSE_POS_RE.match(body)
            if pm:
                pos = pm.group(1).strip()
                last_pos = pos
                body = body[pm.end() :].strip()

            # Leading inflection/grammar parenthetical like "(pt, pp kept / kept; kZpt/)"
            nm = _LEADING_PAREN_NOTE_RE.match(body)
            if nm and not _SUBSENSE_START_RE.match(body):
                note_inner = nm.group(1).strip()
                rest = body[nm.end() :].strip()
                if not rest:
                    label = f"{pos} ({note_inner})" if pos else f"({note_inner})"
                    notes.append(label)
                    body = ""
                else:
                    # Only pull out short inflection notes like pt/pp/pl/comparative
                    if re.match(
                        r"^(?:pt|pp|pl|compar|superl|also|US|Brit|esp|For special uses)",
                        note_inner,
                        re.IGNORECASE,
                    ):
                        if len(note_inner) <= 90:
                            label = f"{pos} ({note_inner})" if pos else f"({note_inner})"
                            if label not in notes:
                                notes.append(label)
                        body = rest

            topic = ""
            if body:
                tm = _TOPIC_HEADING_RE.match(body)
                if tm:
                    topic = f"{tm.group(1).strip()} · {tm.group(2).strip()}"
                    body = body[tm.end() :].strip()

            if body:
                effective_pos = pos or last_pos
                for sec in _split_numbered_sections(body):
                    subs = _split_subsenses(sec["text"])
                    for idx, sub_item in enumerate(subs):
                        parsed = _parse_leaf_section(
                            sub_item["text"],
                            pos=effective_pos if idx == 0 else "",
                            number=sec["number"] if idx == 0 else None,
                            sub=sub_item["sub"],
                            topic=topic if (idx == 0 and sec["number"] in (None, 1)) else "",
                        )
                        if parsed["definitionEn"] or parsed["definitionZh"] or parsed["examples"]:
                            formatted.append(parsed)

        if usage:
            formatted.append(
                {
                    "heading": "用法",
                    "pos": "usage",
                    "topic": "",
                    "grammar": "",
                    "pattern": "",
                    "definitionEn": "",
                    "definitionZh": usage,
                    "examples": [],
                }
            )

    return notes, formatted


def format_entry(
    entry: dict[str, Any],
    *,
    queried_word: str = "",
    inflected_from: str = "",
    cross_ref_entry: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Build a complete JSON-serializable payload for the popup UI."""
    word = str(entry.get("word", ""))
    pron = entry.get("pronunciations") or {}
    br_ipa = list(pron.get("BrE") or [])
    am_ipa = list(pron.get("AmE") or [])
    fallback_ipa = str(entry.get("phonetic") or "")

    english = entry.get("english") or {}
    summary = parse_summary(
        english.get("set", ""),
        strip_phonetic=bool(br_ipa or am_ipa or fallback_ipa),
    )

    notes, sections = format_senses(english.get("senses") or [])

    cross_ref_info = None
    if cross_ref_entry:
        ref_english = cross_ref_entry.get("english") or {}
        ref_notes, ref_sections = format_senses(ref_english.get("senses") or [])
        ref_summary = parse_summary(ref_english.get("set", ""), strip_phonetic=True)
        cross_ref_info = {
            "word": str(cross_ref_entry.get("word", "")),
            "summary": ref_summary,
        }
        # If the clicked entry itself only had a one-line redirect, promote the target senses!
        if len(sections) <= 1 and ref_sections:
            sections = ref_sections
            for n in ref_notes:
                if n not in notes:
                    notes.append(n)
            if not summary and ref_summary:
                summary = ref_summary

    return {
        "found": True,
        "queried": queried_word or word,
        "word": word,
        "inflectedFrom": inflected_from,
        "crossRef": cross_ref_info,
        "rank": entry.get("rank"),
        "phonetics": {
            "BrE": br_ipa,
            "AmE": am_ipa,
            "fallback": fallback_ipa,
        },
        "summary": summary,
        "notes": notes,
        "senses": sections,
    }
