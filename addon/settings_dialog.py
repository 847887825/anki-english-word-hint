"""PyQt6 settings dialog for English Word Hint."""

from __future__ import annotations

import pathlib
from typing import Any, Callable

from aqt import mw
from aqt.qt import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)
from aqt.utils import tooltip

from .audio import AudioManager
from .dict_downloader import download_dictionary, get_dictionary_status

TRIGGER_OPTIONS = [
    ("click", "单击单词 (推荐)"),
    ("dblclick", "双击单词"),
    ("alt_click", "Alt + 单击单词"),
    ("hover", "鼠标悬停查词"),
]

ACCENT_OPTIONS = [
    ("AmE", "美音 (AmE)"),
    ("BrE", "英音 (BrE)"),
]

AUDIO_SOURCE_OPTIONS = [
    ("online_with_offline_fallback", "在线词典发音优先 (自动本地缓存，离线回退系统语音)"),
    ("offline_only", "仅本地缓存与系统离线语音"),
]


class SettingsDialog(QDialog):
    def __init__(
        self,
        parent,
        addon_dir: pathlib.Path,
        config: dict[str, Any],
        audio_manager: AudioManager,
        on_save: Callable[[dict[str, Any]], None],
        on_dictionary_updated: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self.addon_dir = addon_dir
        self.config = dict(config)
        self.audio_manager = audio_manager
        self.on_save = on_save
        self.on_dictionary_updated = on_dictionary_updated

        self.setWindowTitle("English Word Hint (点击查词与发音) — 设置")
        self.setMinimumWidth(520)
        self._build_ui()
        self._load_values()
        self._refresh_status_labels()

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setSpacing(12)

        # 1. Basic & Trigger
        basic_group = QGroupBox("查词与触发方式")
        basic_form = QFormLayout(basic_group)

        self.enabled_cb = QCheckBox("启用点击查词插件")
        basic_form.addRow(self.enabled_cb)

        self.trigger_combo = QComboBox()
        for value, label in TRIGGER_OPTIONS:
            self.trigger_combo.addItem(label, value)
        self.trigger_combo.currentIndexChanged.connect(self._sync_hover_enabled)
        basic_form.addRow("触发方式：", self.trigger_combo)

        self.hover_delay_spin = QSpinBox()
        self.hover_delay_spin.setRange(80, 1500)
        self.hover_delay_spin.setSingleStep(40)
        self.hover_delay_spin.setSuffix(" ms")
        basic_form.addRow("悬停延迟：", self.hover_delay_spin)

        scope_row = QHBoxLayout()
        self.in_reviewer_cb = QCheckBox("复习界面")
        self.in_previewer_cb = QCheckBox("浏览器卡片预览")
        self.in_clayout_cb = QCheckBox("卡片模板预览")
        scope_row.addWidget(self.in_reviewer_cb)
        scope_row.addWidget(self.in_previewer_cb)
        scope_row.addWidget(self.in_clayout_cb)
        scope_row.addStretch(1)
        basic_form.addRow("生效页面：", scope_row)

        root_layout.addWidget(basic_group)

        # 2. Pronunciation
        audio_group = QGroupBox("读音设置")
        audio_form = QFormLayout(audio_group)

        self.autoplay_cb = QCheckBox("点击查词时自动朗读单词发音")
        audio_form.addRow(self.autoplay_cb)

        self.accent_combo = QComboBox()
        for value, label in ACCENT_OPTIONS:
            self.accent_combo.addItem(label, value)
        audio_form.addRow("默认口音：", self.accent_combo)

        self.audio_source_combo = QComboBox()
        for value, label in AUDIO_SOURCE_OPTIONS:
            self.audio_source_combo.addItem(label, value)
        audio_form.addRow("发音来源：", self.audio_source_combo)

        self.example_audio_cb = QCheckBox("在每条英文例句旁显示朗读按钮")
        audio_form.addRow(self.example_audio_cb)

        root_layout.addWidget(audio_group)

        # 3. Display
        display_group = QGroupBox("浮窗内容与外观")
        display_form = QFormLayout(display_group)

        self.max_senses_spin = QSpinBox()
        self.max_senses_spin.setRange(1, 20)
        display_form.addRow("默认展示义项数：", self.max_senses_spin)

        self.max_examples_spin = QSpinBox()
        self.max_examples_spin.setRange(1, 10)
        display_form.addRow("每项默认例句数：", self.max_examples_spin)

        self.show_en_def_cb = QCheckBox("同时显示英文原版释义（牛津双解）")
        display_form.addRow(self.show_en_def_cb)

        self.show_grammar_cb = QCheckBox("显示语法标记（如 [Tn]、[C]、[U]）")
        display_form.addRow(self.show_grammar_cb)

        size_row = QHBoxLayout()
        self.popup_width_spin = QSpinBox()
        self.popup_width_spin.setRange(320, 720)
        self.popup_width_spin.setSingleStep(20)
        self.popup_width_spin.setSuffix(" px")
        self.popup_font_spin = QSpinBox()
        self.popup_font_spin.setRange(12, 22)
        self.popup_font_spin.setSuffix(" px")
        size_row.addWidget(QLabel("最大宽度："))
        size_row.addWidget(self.popup_width_spin)
        size_row.addSpacing(14)
        size_row.addWidget(QLabel("字号："))
        size_row.addWidget(self.popup_font_spin)
        size_row.addStretch(1)
        display_form.addRow("浮窗尺寸：", size_row)

        root_layout.addWidget(display_group)

        # 4. Data & Cache
        data_group = QGroupBox("离线词库与音频缓存")
        data_layout = QVBoxLayout(data_group)

        dict_row = QHBoxLayout()
        self.dict_status_label = QLabel()
        self.dict_status_label.setWordWrap(True)
        self.download_dict_btn = QPushButton("检查 / 下载词库")
        self.download_dict_btn.clicked.connect(self._on_download_dictionary)
        dict_row.addWidget(self.dict_status_label, 1)
        dict_row.addWidget(self.download_dict_btn)
        data_layout.addLayout(dict_row)

        cache_row = QHBoxLayout()
        self.cache_status_label = QLabel()
        self.clear_cache_btn = QPushButton("清空音频缓存")
        self.clear_cache_btn.clicked.connect(self._on_clear_cache)
        cache_row.addWidget(self.cache_status_label, 1)
        cache_row.addWidget(self.clear_cache_btn)
        data_layout.addLayout(cache_row)

        root_layout.addWidget(data_group)

        # Buttons
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_btn:
            ok_btn.setText("保存")
        if cancel_btn:
            cancel_btn.setText("取消")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root_layout.addWidget(buttons)

    def _set_combo_by_data(self, combo: QComboBox, target: str) -> None:
        idx = combo.findData(target)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _load_values(self) -> None:
        c = self.config
        self.enabled_cb.setChecked(bool(c.get("enabled", True)))
        self._set_combo_by_data(self.trigger_combo, str(c.get("triggerMode", "click")))
        self.hover_delay_spin.setValue(int(c.get("hoverDelayMs", 320)))
        self.in_reviewer_cb.setChecked(bool(c.get("enableInReviewer", True)))
        self.in_previewer_cb.setChecked(bool(c.get("enableInPreviewer", True)))
        self.in_clayout_cb.setChecked(bool(c.get("enableInCardLayout", False)))

        self.autoplay_cb.setChecked(bool(c.get("autoPlayOnClick", True)))
        self._set_combo_by_data(self.accent_combo, str(c.get("defaultAccent", "AmE")))
        self._set_combo_by_data(
            self.audio_source_combo,
            str(c.get("audioSource", "online_with_offline_fallback")),
        )
        self.example_audio_cb.setChecked(bool(c.get("showExampleAudioButton", True)))

        self.max_senses_spin.setValue(int(c.get("maxInitialSenses", 3)))
        self.max_examples_spin.setValue(int(c.get("maxInitialExamplesPerSense", 3)))
        self.show_en_def_cb.setChecked(bool(c.get("showEnglishDefinitions", True)))
        self.show_grammar_cb.setChecked(bool(c.get("showGrammarTags", True)))
        self.popup_width_spin.setValue(int(c.get("popupMaxWidth", 460)))
        self.popup_font_spin.setValue(int(c.get("popupFontSize", 14)))
        self._sync_hover_enabled()

    def _sync_hover_enabled(self) -> None:
        is_hover = self.trigger_combo.currentData() == "hover"
        self.hover_delay_spin.setEnabled(is_hover)

    def _refresh_status_labels(self) -> None:
        st = get_dictionary_status(self.addon_dir)
        if st["ready"]:
            self.dict_status_label.setText(
                f"离线词库已就绪：{st['entries']:,} 条词条（音标 {st['pronunciations']}/26，词形 {st['forms']}/26）"
            )
        else:
            self.dict_status_label.setText(
                f"离线词库不完整（分片 {st['shards']}/26），请点击右侧按钮下载。"
            )

        count, total_bytes = self.audio_manager.cache_stats()
        mb = total_bytes / (1024 * 1024)
        self.cache_status_label.setText(f"本地发音缓存：{count} 个音频文件（{mb:.2f} MB）")

    def _on_download_dictionary(self) -> None:
        self.download_dict_btn.setEnabled(False)
        self.download_dict_btn.setText("下载中...")

        def _task():
            return download_dictionary(self.addon_dir, force=False)

        def _on_done(fut) -> None:
            self.download_dict_btn.setEnabled(True)
            self.download_dict_btn.setText("检查 / 下载词库")
            try:
                res = fut.result()
                self.on_dictionary_updated()
                self._refresh_status_labels()
                tooltip(f"英文离线词库已更新（{res.get('entries', 0):,} 条词条）", parent=self)
            except Exception as err:
                QMessageBox.warning(
                    self,
                    "词库下载失败",
                    f"无法下载离线词库，请检查网络连接（需要访问 GitHub）：\n{err}",
                )

        mw.taskman.run_in_background(_task, _on_done)

    def _on_clear_cache(self) -> None:
        removed = self.audio_manager.clear_cache()
        self._refresh_status_labels()
        tooltip(f"已清空 {removed} 个本地发音缓存文件", parent=self)

    def _on_accept(self) -> None:
        updated = dict(self.config)
        updated.update(
            {
                "enabled": self.enabled_cb.isChecked(),
                "triggerMode": self.trigger_combo.currentData(),
                "hoverDelayMs": self.hover_delay_spin.value(),
                "enableInReviewer": self.in_reviewer_cb.isChecked(),
                "enableInPreviewer": self.in_previewer_cb.isChecked(),
                "enableInCardLayout": self.in_clayout_cb.isChecked(),
                "autoPlayOnClick": self.autoplay_cb.isChecked(),
                "defaultAccent": self.accent_combo.currentData(),
                "audioSource": self.audio_source_combo.currentData(),
                "showExampleAudioButton": self.example_audio_cb.isChecked(),
                "maxInitialSenses": self.max_senses_spin.value(),
                "maxInitialExamplesPerSense": self.max_examples_spin.value(),
                "showEnglishDefinitions": self.show_en_def_cb.isChecked(),
                "showGrammarTags": self.show_grammar_cb.isChecked(),
                "popupMaxWidth": self.popup_width_spin.value(),
                "popupFontSize": self.popup_font_spin.value(),
            }
        )
        self.on_save(updated)
        self.accept()
