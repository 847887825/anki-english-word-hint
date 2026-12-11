"""Unit and integration tests for Anki English Word Hint.

Works 100% offline in CI using synthetic dictionary fixtures, and also validates
against a locally installed full dictionary when available.
"""

from __future__ import annotations

import gzip
import importlib
import json
import os
import pathlib
import string
import sys
import tempfile
import types
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ADDON_DIR = REPO_ROOT / "addon"


def _write_gzip_json(path: pathlib.Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as fp:
        json.dump(obj, fp, ensure_ascii=False)


def _create_fixture_dictionary(base_dir: pathlib.Path) -> None:
    dict_root = base_dir / "user_files" / "dictionary"
    shards_dir = dict_root / "shards"
    pron_dir = dict_root / "pronunciations"
    forms_dir = dict_root / "forms"
    for d in (shards_dir, pron_dir, forms_dir):
        d.mkdir(parents=True, exist_ok=True)

    sample_shards = {
        "c": [
            {
                "id": "en:child",
                "word": "child",
                "rank": 200,
                "phonetic": "/tʃaild/",
                "english": {
                    "set": "[tʃaild], n., 孩子, 儿童",
                    "senses": [
                        {
                            "desc": "n 1 young human being 儿童: a child of six 六岁的儿童 * Look after the child. 照顾好孩子.",
                            "usage": "",
                        }
                    ],
                },
            }
        ],
        "h": [
            {
                "id": "en:hallo",
                "word": "hallo",
                "rank": 900,
                "phonetic": "/hə'ləu/",
                "english": {
                    "set": "[hə'ləu], int., 喂, 你好",
                    "senses": [
                        {
                            "desc": "interj used in greeting 用作打招呼: Hello, how are you? 嘿, 你好吗?",
                            "usage": "",
                        }
                    ],
                },
            },
            {
                "id": "en:hello",
                "word": "hello",
                "rank": 150,
                "phonetic": "/he'ləu/",
                "english": {
                    "set": "[he'ləu], int., 喂, 哈罗",
                    "senses": [{"desc": "= hallo.", "usage": ""}],
                },
            },
        ],
        "k": [
            {
                "id": "en:keep",
                "word": "keep",
                "rank": 175,
                "phonetic": "/ki:p/",
                "english": {
                    "set": "[ki:p], n., 保持, 生计, vt., 保持, 保存, vi., 保持, 继续不断",
                    "senses": [
                        {
                            "desc": (
                                "v (pt, pp kept / kept/) 1 (a) [La, Ipr] continue to be in a condition "
                                "继续处于某状态: She has the ability to keep calm in an emergency. "
                                "她有处变不惊的本事. * Please keep quiet. 请安静. "
                                "(b) [Ip] continue doing sth 继续做某事: Keep going. 继续走."
                            ),
                            "usage": "",
                        }
                    ],
                },
            },
            {
                "id": "en:kept",
                "word": "kept",
                "rank": 826,
                "phonetic": "/kept/",
                "english": {
                    "set": "[kept], vbl., keep的过去式和过去分词",
                    "senses": [{"desc": "pt, pp of keep1.", "usage": ""}],
                },
            },
        ],
    }

    for ch in string.ascii_lowercase:
        _write_gzip_json(shards_dir / f"{ch}.json.gz", sample_shards.get(ch, []))
        _write_gzip_json(
            pron_dir / f"{ch}.json.gz",
            {"keep": {"BrE": ["/kˈiːp/"], "AmE": ["/ˈkip/"]}} if ch == "k" else {},
        )
        _write_gzip_json(
            forms_dir / f"{ch}.json.gz",
            {"children": "child"} if ch == "c" else {},
        )

    (shards_dir / "manifest.json").write_text(
        json.dumps({"schema": 1, "version": "fixture", "entries": 5, "shards": {}}),
        encoding="utf-8",
    )


def _install_mock_aqt():
    class HookList(list):
        pass

    gui_hooks_mod = types.ModuleType("aqt.gui_hooks")
    gui_hooks_mod.webview_will_set_content = HookList()
    gui_hooks_mod.webview_did_receive_js_message = HookList()
    gui_hooks_mod.reviewer_did_show_question = HookList()
    gui_hooks_mod.reviewer_did_show_answer = HookList()

    stored_cfg = json.loads((ADDON_DIR / "config.json").read_text(encoding="utf-8"))
    web_exports = []

    class MockAddonManager:
        def addonFromModule(self, name):
            return "english_word_hint"

        def setWebExports(self, mod, pat):
            web_exports.append((mod, pat))

        def setConfigAction(self, mod, fn):
            pass

        def getConfig(self, mod):
            return dict(stored_cfg)

        def writeConfig(self, mod, cfg):
            stored_cfg.clear()
            stored_cfg.update(cfg)

    class MockMenu:
        def __init__(self, *a, **kw):
            self.actions = []

        def addAction(self, act):
            self.actions.append(act)

        def addMenu(self, sub):
            self.actions.append(sub)

    class MockSignal:
        def connect(self, fn):
            pass

    class MockAction:
        def __init__(self, *a, **kw):
            self.toggled = MockSignal()
            self.triggered = MockSignal()

        def setCheckable(self, v):
            pass

        def setChecked(self, v):
            pass

        def setShortcut(self, s):
            pass

    class MockWeb:
        def __init__(self):
            self.evals = []

        def eval(self, js):
            self.evals.append(js)

    class MockFuture:
        def __init__(self, value=None, error=None):
            self._value = value
            self._error = error

        def result(self):
            if self._error is not None:
                raise self._error
            return self._value

    class MockTaskman:
        def run_on_main(self, fn):
            fn()

        def run_in_background(self, task_fn, on_done):
            try:
                val = task_fn()
                on_done(MockFuture(value=val))
            except Exception as exc:
                on_done(MockFuture(error=exc))

    class MockMW:
        addonManager = MockAddonManager()
        reviewer = types.SimpleNamespace(web=MockWeb())
        form = types.SimpleNamespace(menuTools=MockMenu())
        taskman = MockTaskman()

    aqt_mod = types.ModuleType("aqt")
    aqt_mod.gui_hooks = gui_hooks_mod
    aqt_mod.mw = MockMW()

    qt_mod = types.ModuleType("aqt.qt")
    for cls_name in [
        "QCheckBox", "QComboBox", "QDialog", "QDialogButtonBox", "QFormLayout",
        "QGroupBox", "QHBoxLayout", "QLabel", "QMessageBox", "QPushButton",
        "QSpinBox", "QVBoxLayout",
    ]:
        setattr(qt_mod, cls_name, type(cls_name, (), {}))
    qt_mod.QAction = MockAction
    qt_mod.QMenu = MockMenu

    sound_mod = types.ModuleType("aqt.sound")
    sound_mod.av_player = types.SimpleNamespace(
        stop_and_clear_queue_if_caller=lambda c: None,
        play_file_with_caller=lambda f, c: None,
        play_file=lambda f: None,
    )

    utils_mod = types.ModuleType("aqt.utils")
    utils_mod.tooltip = lambda *a, **kw: None

    sys.modules["aqt"] = aqt_mod
    sys.modules["aqt.gui_hooks"] = gui_hooks_mod
    sys.modules["aqt.qt"] = qt_mod
    sys.modules["aqt.sound"] = sound_mod
    sys.modules["aqt.utils"] = utils_mod

    return aqt_mod, gui_hooks_mod, web_exports


AQT_MOD, GUI_HOOKS_MOD, WEB_EXPORTS = _install_mock_aqt()
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

addon_pkg = importlib.import_module("addon")
from addon.audio import AudioManager  # noqa: E402
from addon.dictionary import EnglishDictionary  # noqa: E402
from addon.etymology import (  # noqa: E402
    EtymologyManager,
    _extract_wiktionary_paragraphs,
    analyze_morphemes_offline,
)


class TestDictionaryAndFormatter(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = pathlib.Path(self.tmp.name)
        _create_fixture_dictionary(self.base)
        self.dict = EnglishDictionary(self.base)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_exact_lookup_with_ipa_and_examples(self) -> None:
        res = self.dict.lookup("keep")
        self.assertTrue(res["found"])
        self.assertEqual(res["word"], "keep")
        self.assertEqual(res["phonetics"]["AmE"], ["/ˈkip/"])
        self.assertEqual(res["phonetics"]["BrE"], ["/kˈiːp/"])
        self.assertEqual(len(res["summary"]), 3)
        self.assertGreaterEqual(len(res["senses"]), 2)
        self.assertEqual(
            res["senses"][0]["examples"][0]["en"],
            "She has the ability to keep calm in an emergency.",
        )

    def test_inflected_forms_index(self) -> None:
        res = self.dict.lookup("children")
        self.assertTrue(res["found"])
        self.assertEqual(res["word"], "child")
        self.assertEqual(res["inflectedFrom"], "children")

    def test_cross_ref_promotion(self) -> None:
        for word, target in (("kept", "keep"), ("hello", "hallo")):
            res = self.dict.lookup(word)
            self.assertTrue(res["found"])
            self.assertIsNotNone(res["crossRef"])
            self.assertEqual(res["crossRef"]["word"], target)
            self.assertGreaterEqual(sum(len(s["examples"]) for s in res["senses"]), 1)

    def test_rule_based_lemmatization_and_hyphen_fallback(self) -> None:
        res = self.dict.lookup("keeps")
        self.assertTrue(res["found"])
        self.assertEqual(res["word"], "keep")

        res_hyph = self.dict.lookup("super-keep", fallback_word="keep")
        self.assertTrue(res_hyph["found"])
        self.assertEqual(res_hyph["word"], "keep")

    def test_missing_dictionary_returns_download_reason(self) -> None:
        with tempfile.TemporaryDirectory() as empty_tmp:
            empty_dict = EnglishDictionary(pathlib.Path(empty_tmp))
            res = empty_dict.lookup("keep")
            self.assertFalse(res["found"])
            self.assertEqual(res["reason"], "dictionary_missing")


class TestAudioManagerOffline(unittest.TestCase):
    def test_fetch_cache_and_clear(self) -> None:
        fake_mp3 = b"ID3" + (b"\x00" * 1024)
        with tempfile.TemporaryDirectory() as tmp:
            am = AudioManager(pathlib.Path(tmp))
            with mock.patch("addon.audio._fetch_youdao", return_value=fake_mp3) as mocked_yd:
                path1 = am.resolve_audio_file("keep", accent="AmE", kind="word")
                self.assertIsNotNone(path1)
                self.assertTrue(path1.exists())
                self.assertEqual(mocked_yd.call_count, 1)

                # Second call hits local cache even in offline_only mode
                path2 = am.resolve_audio_file(
                    "keep", accent="AmE", kind="word", audio_source="offline_only"
                )
                self.assertEqual(path1, path2)
                self.assertEqual(mocked_yd.call_count, 1)

            count, total_bytes = am.cache_stats()
            self.assertEqual(count, 1)
            self.assertGreater(total_bytes, 1000)
            self.assertEqual(am.clear_cache(), 1)
            self.assertEqual(am.cache_stats(), (0, 0))


class TestEtymologyAndMorphemes(unittest.TestCase):
    def test_offline_morpheme_breakdown(self) -> None:
        parts = analyze_morphemes_offline("transportation")
        self.assertEqual([p["part"] for p in parts], ["trans-", "port", "-ation"])
        self.assertEqual([p["kind"] for p in parts], ["prefix", "root", "suffix"])

        parts_phil = analyze_morphemes_offline("philosophy")
        self.assertEqual([p["part"] for p in parts_phil], ["philo-", "soph", "-y"])

        parts_sub = analyze_morphemes_offline("submarine")
        self.assertEqual([p["part"] for p in parts_sub], ["sub-", "mar", "-ine"])

        # Short native words should not produce noisy splits
        self.assertEqual(analyze_morphemes_offline("keep"), [])
        self.assertEqual(analyze_morphemes_offline("apple"), [])

    def test_wiktionary_html_cleaner(self) -> None:
        raw_html = (
            '<div class="etymon-warning"><p>Etymology link to -ity is ambiguous</p></div>'
            "<p>From <i>Serendip</i> +&#8206; <i>-ity</i>.<sup class=\"reference\">[1]</sup></p>"
            "<p>Coined by Horace Walpole in 1754.</p>"
        )
        cleaned = _extract_wiktionary_paragraphs(raw_html)
        self.assertNotIn("ambiguous", cleaned)
        self.assertNotIn("[1]", cleaned)
        self.assertIn("From Serendip + -ity.", cleaned)
        self.assertIn("Horace Walpole", cleaned)

    def test_sqlite_cache_and_fallback(self) -> None:
        fake_youdao = {
            "zh": [{"text": "源自古法语 transporter。", "source": "有道"}],
            "en": [{"text": "From Latin transporto.", "source": "Wiktionary"}],
            "relWords": [
                {"pos": "n.", "words": [{"word": "transportation", "meaning": "运输"}]}
            ],
            "stem": "transport",
        }
        with tempfile.TemporaryDirectory() as tmp:
            em = EtymologyManager(pathlib.Path(tmp))
            # Lazy DB: should not exist until first write
            self.assertFalse(em.db_path.exists())
            offline, needs_fetch = em.get_cached_or_offline("transport")
            self.assertTrue(needs_fetch)
            self.assertEqual([p["part"] for p in offline["morphemes"]], ["trans-", "port"])

            with mock.patch("addon.etymology._fetch_youdao_etymology", return_value=fake_youdao) as m_yd:
                res1 = em.fetch_and_cache("transport")
                self.assertEqual(m_yd.call_count, 1)
                self.assertEqual(res1["zh"][0]["text"], "源自古法语 transporter。")
                self.assertEqual(res1["relWords"][0]["words"][0]["word"], "transportation")

                # Second lookup hits SQLite cache immediately with zero network
                cached, needs_fetch2 = em.get_cached_or_offline("transport")
                self.assertFalse(needs_fetch2)
                self.assertTrue(cached["cached"])
                self.assertEqual(cached["zh"][0]["text"], "源自古法语 transporter。")

                res2 = em.fetch_and_cache("transport", source_mode="offline_only")
                self.assertEqual(res2["zh"][0]["text"], "源自古法语 transporter。")
                self.assertEqual(m_yd.call_count, 1)

            count, size = em.cache_stats()
            self.assertEqual(count, 1)
            self.assertGreater(size, 0)
            self.assertEqual(em.clear_cache(), 1)
            self.assertEqual(em.cache_stats()[0], 0)

    def test_wiktionary_fallback_when_youdao_misses(self) -> None:
        fake_wikt = {
            "zh": [],
            "en": [{"text": "Coined by Horace Walpole in 1754.", "source": "Wiktionary"}],
            "relWords": [],
            "stem": "",
        }
        with tempfile.TemporaryDirectory() as tmp:
            em = EtymologyManager(pathlib.Path(tmp))
            with (
                mock.patch("addon.etymology._fetch_youdao_etymology", return_value=None),
                mock.patch("addon.etymology._fetch_wiktionary_etymology", return_value=fake_wikt) as m_wk,
            ):
                res = em.fetch_and_cache("serendipity")
                self.assertEqual(m_wk.call_count, 1)
                self.assertIn("Horace Walpole", res["en"][0]["text"])


class TestAnkiHooksAndPopupDownload(unittest.TestCase):
    def test_context_injection_and_js_bridge(self) -> None:
        self.assertEqual(len(WEB_EXPORTS), 1)
        self.assertEqual(WEB_EXPORTS[0][1], r"web/.*")

        class Reviewer:
            def __init__(self):
                self.web = AQT_MOD.mw.reviewer.web

        class BrowserPreviewer:
            pass

        class DeckBrowser:
            pass

        wc_rev = types.SimpleNamespace(css=[], js=[], head="")
        addon_pkg._on_webview_will_set_content(wc_rev, Reviewer())
        self.assertIn("/_addons/english_word_hint/web/popup.js", wc_rev.js)
        self.assertIn("__EWH_CONFIG__", wc_rev.head)
        self.assertIn("__EWH_CSS_URL__", wc_rev.head)

        wc_prev = types.SimpleNamespace(css=[], js=[], head="")
        addon_pkg._on_webview_will_set_content(wc_prev, BrowserPreviewer())
        self.assertIn("/_addons/english_word_hint/web/popup.js", wc_prev.js)

        wc_deck = types.SimpleNamespace(css=[], js=[], head="")
        addon_pkg._on_webview_will_set_content(wc_deck, DeckBrowser())
        self.assertEqual(wc_deck.js, [])

        # Unrelated bridge command passes through untouched
        handled, val = addon_pkg._on_js_message((False, None), "ans", Reviewer())
        self.assertFalse(handled)
        self.assertIsNone(val)

    def test_one_click_download_broadcasts_progress_and_complete(self) -> None:
        class Reviewer:
            def __init__(self):
                self.web = AQT_MOD.mw.reviewer.web

        rev = Reviewer()
        rev.web.evals.clear()

        def fake_download(_addon_dir, progress_cb=None, force=False):
            if progress_cb:
                progress_cb(1, 3, "shard:a")
                progress_cb(3, 3, "shard:c")
            return {"version": "test", "entries": 37903}

        with mock.patch.object(addon_pkg, "download_dictionary", side_effect=fake_download):
            handled, res = addon_pkg._on_js_message((False, None), "ewh:download_dictionary", rev)

        self.assertTrue(handled)
        self.assertEqual(res, {"ok": True, "status": "started"})
        joined = "\n".join(rev.web.evals)
        self.assertIn("onDownloadProgress", joined)
        self.assertIn("onDownloadComplete", joined)
        self.assertIn("37903", joined)

    def test_etymology_bridge_command_pushes_result(self) -> None:
        class Reviewer:
            def __init__(self):
                self.web = AQT_MOD.mw.reviewer.web

        rev = Reviewer()
        rev.web.evals.clear()
        fake_etym = {
            "word": "transport",
            "zh": [{"text": "来自拉丁语 transporto。", "source": "有道"}],
            "en": [],
            "relWords": [],
            "morphemes": [{"part": "trans-", "kind": "prefix", "meaning": "跨越/转移"}],
            "hasContent": True,
        }

        def fake_fetch_async(word, source_mode="online_with_offline_fallback", on_done=None):
            if on_done:
                on_done(fake_etym)

        with mock.patch.object(addon_pkg._etymology, "fetch_async", side_effect=fake_fetch_async):
            handled, res = addon_pkg._on_js_message(
                (False, None), 'ewh:etymology:{"word":"transport"}', rev
            )

        self.assertTrue(handled)
        self.assertEqual(res, {"ok": True})
        joined = "\n".join(rev.web.evals)
        self.assertIn("onEtymologyLoaded", joined)
        self.assertIn("transporto", joined)


class TestLocalInstalledDictionaryIfPresent(unittest.TestCase):
    def test_full_local_dictionary(self) -> None:
        appdata = os.environ.get("APPDATA", "")
        local_addon = pathlib.Path(appdata) / "Anki2" / "addons21" / "english_word_hint"
        if not (local_addon / "user_files" / "dictionary" / "shards" / "manifest.json").exists():
            self.skipTest("Full local dictionary not present in this environment")

        d = EnglishDictionary(local_addon)
        self.assertTrue(d.is_ready())
        self.assertEqual(d.status()["entries"], 37903)
        for word in ("keep", "kept", "children", "hello", "abandon", "went"):
            res = d.lookup(word)
            self.assertTrue(res["found"], f"Expected to find {word}")
            self.assertGreaterEqual(len(res["senses"]), 1)


if __name__ == "__main__":
    unittest.main()
