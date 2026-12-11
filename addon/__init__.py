"""English Word Hint — Anki add-on for instant click-to-lookup meanings, examples, and audio.

Inspired by Itukas/japanese-word-hint (https://github.com/Itukas/japanese-word-hint).
"""

from __future__ import annotations

import json
import pathlib
import threading
from typing import Any, Optional

from aqt import gui_hooks, mw
from aqt.qt import QAction, QMenu
from aqt.sound import av_player
from aqt.utils import tooltip

from .audio import AUDIO_CALLER, AudioManager
from .dict_downloader import download_dictionary
from .dictionary import EnglishDictionary
from .etymology import EtymologyManager
from .settings_dialog import SettingsDialog

ADDON_DIR = pathlib.Path(__file__).resolve().parent
ADDON_PACKAGE = mw.addonManager.addonFromModule(__name__)

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "triggerMode": "click",
    "hoverDelayMs": 320,
    "autoPlayOnClick": True,
    "defaultAccent": "AmE",
    "audioSource": "online_with_offline_fallback",
    "maxInitialSenses": 3,
    "maxInitialExamplesPerSense": 3,
    "showEnglishDefinitions": True,
    "showGrammarTags": True,
    "showExampleAudioButton": True,
    "showEtymology": True,
    "etymologyDefaultExpanded": True,
    "etymologyLanguage": "zh_first",
    "etymologySource": "online_with_offline_fallback",
    "showRelatedWords": True,
    "enableInReviewer": True,
    "enableInPreviewer": True,
    "enableInCardLayout": False,
    "popupMaxWidth": 460,
    "popupFontSize": 14,
    "toggleShortcut": "Ctrl+Shift+D",
}

_dictionary = EnglishDictionary(ADDON_DIR)
_audio = AudioManager(ADDON_DIR)
_etymology = EtymologyManager(ADDON_DIR)
_toggle_action: Optional[QAction] = None
_download_lock = threading.Lock()
_download_in_progress = False
_download_webs: list[Any] = []


def get_config() -> dict[str, Any]:
    raw = mw.addonManager.getConfig(__name__) or {}
    merged = dict(DEFAULT_CONFIG)
    merged.update(raw)
    return merged


def _frontend_config(cfg: dict[str, Any]) -> dict[str, Any]:
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "triggerMode": str(cfg.get("triggerMode", "click")),
        "hoverDelayMs": int(cfg.get("hoverDelayMs", 320)),
        "autoPlayOnClick": bool(cfg.get("autoPlayOnClick", True)),
        "defaultAccent": str(cfg.get("defaultAccent", "AmE")),
        "maxInitialSenses": int(cfg.get("maxInitialSenses", 3)),
        "maxInitialExamplesPerSense": int(cfg.get("maxInitialExamplesPerSense", 3)),
        "showEnglishDefinitions": bool(cfg.get("showEnglishDefinitions", True)),
        "showGrammarTags": bool(cfg.get("showGrammarTags", True)),
        "showExampleAudioButton": bool(cfg.get("showExampleAudioButton", True)),
        "showEtymology": bool(cfg.get("showEtymology", True)),
        "etymologyDefaultExpanded": bool(cfg.get("etymologyDefaultExpanded", True)),
        "etymologyLanguage": str(cfg.get("etymologyLanguage", "zh_first")),
        "showRelatedWords": bool(cfg.get("showRelatedWords", True)),
        "popupMaxWidth": int(cfg.get("popupMaxWidth", 460)),
        "popupFontSize": int(cfg.get("popupFontSize", 14)),
    }


def _push_config_to_reviewer(cfg: dict[str, Any]) -> None:
    payload = json.dumps(_frontend_config(cfg), ensure_ascii=False)
    try:
        if mw.reviewer and mw.reviewer.web:
            mw.reviewer.web.eval(
                f"window.__EWH_CONFIG__ = {payload};"
                "if (window.__EWH__ && window.__EWH__.updateConfig) {"
                f"  window.__EWH__.updateConfig({payload});"
                "}"
            )
    except Exception:
        pass


def save_config(new_cfg: dict[str, Any]) -> None:
    mw.addonManager.writeConfig(__name__, new_cfg)
    if _toggle_action is not None:
        _toggle_action.setChecked(bool(new_cfg.get("enabled", True)))
    _push_config_to_reviewer(new_cfg)


def _should_inject_for_context(context: Any, cfg: dict[str, Any]) -> bool:
    cls_name = type(context).__name__
    if cls_name == "Reviewer":
        return bool(cfg.get("enableInReviewer", True))
    if "Previewer" in cls_name:
        return bool(cfg.get("enableInPreviewer", True))
    if cls_name == "CardLayout":
        return bool(cfg.get("enableInCardLayout", False))
    return False


def _on_webview_will_set_content(web_content: Any, context: Any) -> None:
    cfg = get_config()
    if not _should_inject_for_context(context, cfg):
        return

    css_url = f"/_addons/{ADDON_PACKAGE}/web/popup.css"
    web_content.js.append(f"/_addons/{ADDON_PACKAGE}/web/popup.js")
    cfg_json = json.dumps(_frontend_config(cfg), ensure_ascii=False)
    css_json = json.dumps(css_url, ensure_ascii=False)
    web_content.head += (
        f"<script>window.__EWH_CONFIG__ = {cfg_json};"
        f"window.__EWH_CSS_URL__ = {css_json};</script>"
    )


def _play_local_audio_on_main(audio_path: pathlib.Path) -> None:
    def _run() -> None:
        try:
            av_player.stop_and_clear_queue_if_caller(AUDIO_CALLER)
            av_player.play_file_with_caller(str(audio_path), AUDIO_CALLER)
        except Exception:
            try:
                av_player.play_file(str(audio_path))
            except Exception:
                pass

    mw.taskman.run_on_main(_run)


def _get_context_web(context: Any):
    if context is None:
        return None
    web = getattr(context, "web", None) or getattr(context, "_web", None)
    if web is not None and hasattr(web, "eval"):
        return web
    return None


def _speak_via_js_fallback(context: Any, text: str, accent: str) -> None:
    web = _get_context_web(context)
    if web is None:
        return
    js_text = json.dumps(text, ensure_ascii=False)
    js_accent = json.dumps(accent, ensure_ascii=False)
    mw.taskman.run_on_main(
        lambda: web.eval(
            f"window.__EWH__ && window.__EWH__.speakFallback({js_text}, {js_accent});"
        )
    )


def _broadcast_download_event(method_name: str, payload: dict[str, Any]) -> None:
    js_payload = json.dumps(payload, ensure_ascii=False)
    js = f"window.__EWH__ && window.__EWH__.{method_name} && window.__EWH__.{method_name}({js_payload});"

    def _run() -> None:
        targets: list[Any] = []
        seen_ids: set[int] = set()
        with _download_lock:
            candidates = list(_download_webs)
        if mw.reviewer and getattr(mw.reviewer, "web", None) is not None:
            candidates.append(mw.reviewer.web)
        for web in candidates:
            if web is None or id(web) in seen_ids:
                continue
            seen_ids.add(id(web))
            targets.append(web)

        alive: list[Any] = []
        for web in targets:
            try:
                web.eval(js)
                alive.append(web)
            except Exception:
                pass
        with _download_lock:
            _download_webs[:] = alive

    mw.taskman.run_on_main(_run)


def _start_dictionary_download(context: Any) -> str:
    global _download_in_progress
    req_web = _get_context_web(context)

    with _download_lock:
        if req_web is not None and req_web not in _download_webs:
            _download_webs.append(req_web)
        if _download_in_progress:
            return "already_running"
        _download_in_progress = True

    def _on_progress(completed: int, total: int, _label: str) -> None:
        if completed == 1 or completed == total or completed % 3 == 0:
            pct = int(round((completed / total) * 100)) if total > 0 else 0
            _broadcast_download_event(
                "onDownloadProgress",
                {"completed": completed, "total": total, "percent": pct},
            )

    def _task() -> dict[str, Any]:
        return download_dictionary(ADDON_DIR, progress_cb=_on_progress, force=False)

    def _on_done(fut) -> None:
        global _download_in_progress
        try:
            res = fut.result()
            _dictionary.clear_cache()
            entries = int(res.get("entries", 0))
            tooltip(f"English Word Hint: 离线英文词库下载完成（{entries:,} 条词条）")
            _broadcast_download_event(
                "onDownloadComplete",
                {"ok": True, "entries": entries},
            )
        except Exception as err:
            _broadcast_download_event(
                "onDownloadComplete",
                {"ok": False, "error": str(err)},
            )
        finally:
            with _download_lock:
                _download_in_progress = False
                _download_webs.clear()

    mw.taskman.run_in_background(_task, _on_done)
    return "started"


def _send_etymology_to_web(context: Any, word: str, etym_data: dict[str, Any]) -> None:
    web = _get_context_web(context)
    if web is None and mw.reviewer and getattr(mw.reviewer, "web", None) is not None:
        web = mw.reviewer.web
    if web is None:
        return
    js_word = json.dumps(word, ensure_ascii=False)
    js_data = json.dumps(etym_data, ensure_ascii=False)

    def _run() -> None:
        try:
            web.eval(
                f"window.__EWH__ && window.__EWH__.onEtymologyLoaded && "
                f"window.__EWH__.onEtymologyLoaded({js_word}, {js_data});"
            )
        except Exception:
            pass

    mw.taskman.run_on_main(_run)


def _on_js_message(handled: tuple[bool, Any], message: str, context: Any) -> tuple[bool, Any]:
    if not isinstance(message, str) or not message.startswith("ewh:"):
        return handled

    if message.startswith("ewh:lookup:"):
        raw_payload = message[len("ewh:lookup:") :]
        try:
            data = json.loads(raw_payload)
            word = str(data.get("word", ""))
            fallback = str(data.get("fallback", ""))
        except Exception:
            word = raw_payload
            fallback = ""
        result = _dictionary.lookup(word, fallback_word=fallback)
        if result.get("reason") == "dictionary_missing":
            with _download_lock:
                result["downloadInProgress"] = _download_in_progress
        else:
            cfg = get_config()
            if cfg.get("showEtymology", True):
                cross_ref = result.get("crossRef") or {}
                etym_word = str(
                    cross_ref.get("word")
                    or (result.get("word") if result.get("found") else result.get("queried"))
                    or ""
                ).strip()
                if etym_word:
                    etym_data, needs_fetch = _etymology.get_cached_or_offline(etym_word)
                    result["etymology"] = etym_data
                    result["etymologyWord"] = etym_word
                    result["etymologyNeedsFetch"] = bool(
                        needs_fetch
                        and cfg.get("etymologySource", "online_with_offline_fallback")
                        != "offline_only"
                    )
        return (True, result)

    if message.startswith("ewh:etymology:"):
        raw_payload = message[len("ewh:etymology:") :]
        try:
            data = json.loads(raw_payload)
            word = str(data.get("word", "")).strip()
        except Exception:
            word = raw_payload.strip()
        cfg = get_config()
        source_mode = str(cfg.get("etymologySource", "online_with_offline_fallback"))
        if word:
            _etymology.fetch_async(
                word,
                source_mode=source_mode,
                on_done=lambda res, w=word: _send_etymology_to_web(context, w, res),
            )
        return (True, {"ok": True})

    if message == "ewh:download_dictionary":
        status = _start_dictionary_download(context)
        return (True, {"ok": True, "status": status})

    if message.startswith("ewh:speak:"):
        raw_payload = message[len("ewh:speak:") :]
        try:
            data = json.loads(raw_payload)
        except Exception:
            return (True, {"ok": False})
        text = str(data.get("text", "")).strip()
        cfg = get_config()
        accent = str(data.get("accent") or cfg.get("defaultAccent", "AmE"))
        kind = str(data.get("kind") or "word")
        audio_source = str(cfg.get("audioSource", "online_with_offline_fallback"))
        if text:
            _audio.speak_async(
                text,
                accent=accent,
                kind=kind,
                audio_source=audio_source,
                on_ready_file=_play_local_audio_on_main,
                on_fallback_js=lambda t, a: _speak_via_js_fallback(context, t, a),
            )
        return (True, {"ok": True})

    if message.startswith("ewh:toggle_autoplay:"):
        cfg = get_config()
        new_val = not bool(cfg.get("autoPlayOnClick", True))
        cfg["autoPlayOnClick"] = new_val
        save_config(cfg)
        return (True, {"autoPlayOnClick": new_val})

    if message == "ewh:open_settings":
        mw.taskman.run_on_main(open_settings_dialog)
        return (True, {"ok": True})

    return handled


def _hide_reviewer_popup(*_args: Any) -> None:
    try:
        if mw.reviewer and mw.reviewer.web:
            mw.reviewer.web.eval("window.__EWH__ && window.__EWH__.hide();")
    except Exception:
        pass


def open_settings_dialog() -> None:
    dlg = SettingsDialog(
        parent=mw,
        addon_dir=ADDON_DIR,
        config=get_config(),
        audio_manager=_audio,
        etymology_manager=_etymology,
        on_save=save_config,
        on_dictionary_updated=_dictionary.clear_cache,
    )
    dlg.exec()


def _on_toggle_enabled(checked: bool) -> None:
    cfg = get_config()
    cfg["enabled"] = bool(checked)
    save_config(cfg)
    tooltip("English Word Hint: 已启用点击查词" if checked else "English Word Hint: 已暂停点击查词")


def _setup_menu() -> None:
    global _toggle_action
    cfg = get_config()

    submenu = QMenu("English Word Hint (点击查词)", mw)

    toggle_action = QAction("启用点击查词", mw)
    toggle_action.setCheckable(True)
    toggle_action.setChecked(bool(cfg.get("enabled", True)))
    shortcut = str(cfg.get("toggleShortcut", "Ctrl+Shift+D")).strip()
    if shortcut:
        toggle_action.setShortcut(shortcut)
    toggle_action.toggled.connect(_on_toggle_enabled)
    submenu.addAction(toggle_action)
    _toggle_action = toggle_action

    settings_action = QAction("设置与词库管理...", mw)
    settings_action.triggered.connect(open_settings_dialog)
    submenu.addAction(settings_action)

    mw.form.menuTools.addMenu(submenu)


def _init() -> None:
    mw.addonManager.setWebExports(__name__, r"web/.*")
    mw.addonManager.setConfigAction(__name__, open_settings_dialog)

    gui_hooks.webview_will_set_content.append(_on_webview_will_set_content)
    gui_hooks.webview_did_receive_js_message.append(_on_js_message)
    gui_hooks.reviewer_did_show_question.append(_hide_reviewer_popup)
    gui_hooks.reviewer_did_show_answer.append(_hide_reviewer_popup)
    _setup_menu()


_init()
