# Anki English Word Hint（点击查词与发音）

简体中文 · [English](README.en.md)

一款专为 **Anki 桌面版** 设计的轻量英语查词插件，参考Itukas小南梁 [Itukas/japanese-word-hint](https://github.com/Itukas/japanese-word-hint) 的英文词典与悬停卡片设计。

在 Anki 复习卡片或预览卡片时，**点击任意英文单词**即可在词旁弹出离线词典浮窗，查看 **美音/英音双音标、简明中文释义、词源与词根词缀、同根词、牛津双解详细义项、中英双语例句**，并支持 **单词与例句实时朗读**。

---

## 核心特性

- **无侵入点击查词**：基于 `caretRangeFromPoint` 定位文本节点与 **Shadow DOM** 样式隔离，不修改卡片 DOM、不与自定义卡片模板 CSS 冲突，自动避开按钮、链接、音频播放键和拖选复制。
- **离线词典极速查询**：支持约 `37,903` 条常用英文词条、BrE/AmE 双音标与词形索引，首次一键下载并校验 SHA256 后完全离线使用，热查询 `< 1 ms`。
- **浮窗内一键下载词库**：新安装插件后首次点击单词，浮窗会直接显示 **「⬇ 一键下载离线词库」** 按钮与实时进度条，下载完成后自动刷新并展示当前单词释义。
- **词形还原与不规则动词原形联动**：
  - 点击变形词（如 `children`、`swimming`、`studies`）自动查回原形（`child`、`swim`、`study`）。
  - 点击不规则形式（如 `kept`、`went`、`knew`、`hello`）会自动关联原形（`keep`、`go`、`know`、`hallo`）并直接展示完整释义和例句。
- **词源、词根词缀与同根词（v1.1 新增）**：
  - 内置离线常见词根/词缀速拆（如 `transportation = trans-(跨越) + port(搬运) + -ation(名词)`），断网也能即时辅助记忆。
  - 支持拉取详细**中文词源与英文 Wiktionary 词源**并自动持久化缓存至本地 SQLite（`user_files/etymology_cache.sqlite`），二次查询离线秒出、零卡顿。
  - 展示**同根词 / 派生词**标签（如 `democracy` → `democratic`、`democrat`），点击任意同根词可在浮窗内直接跳转查词并用 `←` 返回。
- **美音 / 英音 + 例句朗读**：
  - 浮窗顶部提供 **美音 (`AmE`)** 与 **英音 (`BrE`)** 朗读按钮，支持点击查词时自动读音（浮窗右上角可一键切换「自动读 / 静音」）。
  - 每条英文例句旁都有独立小喇叭图标，点击即可朗读整句例句。
  - 所有音频通过 Anki 内置播放器播放并自动缓存到本地（`user_files/audio_cache/`）以支持二次离线秒播；断网未命中缓存时自动回退至 Windows SAPI / 浏览器离线语音。
- **流畅的交互细节**：
  - 自动适配 Anki 日间模式与夜间模式（Night Mode）。
  - 浮窗标题栏可拖动；浮窗内**双击**任意英文生词可嵌套查词并支持 `←` 返回历史记录。
  - 默认折叠展示前 3 条义项，可一键「展开全部释义与例句」；按 `Esc`、点击空白处或翻卡时自动关闭。

---

## 环境要求

- **Anki 桌面版**：Anki 23.10+（推荐 Anki 24 / 25 / 26，PyQt6）
- **操作系统**：Windows（已完整测试，支持离线 SAPI 回退）、macOS、Linux

---

## 安装方式

### 方式一：下载 `.ankiaddon` 安装包（推荐）

1. 前往本仓库的 **Releases** 页面下载最新的 `english_word_hint-x.y.z.ankiaddon`。
2. 双击该文件（或在 Anki 中点击 **`工具 → 插件 → 从文件安装`** 选择该文件）。
3. 重启 Anki。
4. 打开任意英语卡片，点击一个英文单词，在浮窗中点击 **「⬇ 一键下载离线词库（约 8.5 MB）」**，等待几秒钟自动完成校验即可离线使用。

### 方式二：从源码安装

```bash
git clone https://github.com/847887825/anki-english-word-hint.git
cd anki-english-word-hint
python scripts/install_local.py
```

脚本会自动查找本机的 `Anki2/addons21/` 目录并同步插件源码（不会覆盖已下载的 `user_files/` 与 `meta.json`）。完成后重启 Anki 即可。

---

## 使用与设置

在 Anki 顶部菜单栏打开 **`工具 → English Word Hint (点击查词)`**：

- **启用点击查词**（默认快捷键：`Ctrl+Shift+D`）：一键暂停或恢复查词。
- **设置与词库管理**：可视化配置界面（也可在 `工具 → 插件 → 配置` 中打开）：

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `triggerMode` | `"click"` | 触发方式：单击 (`click`) / 双击 (`dblclick`) / `Alt+单击` (`alt_click`) / 鼠标悬停 (`hover`) |
| `autoPlayOnClick` | `true` | 点击查词时是否自动朗读单词发音 |
| `defaultAccent` | `"AmE"` | 默认口音：美音 (`AmE`) 或英音 (`BrE`) |
| `audioSource` | `"online_with_offline_fallback"` | 在线词典发音优先（自动缓存 + 离线回退）或仅离线语音 |
| `maxInitialSenses` | `3` | 默认展示义项条数 |
| `maxInitialExamplesPerSense` | `3` | 每个义项默认展示例句条数 |
| `showEnglishDefinitions` | `true` | 是否同时显示英文原版释义（牛津双解） |
| `showExampleAudioButton` | `true` | 是否在每条例句旁显示朗读按钮 |
| `showEtymology` | `true` | 是否显示词源卡片与离线词根词缀拆解 |
| `etymologyLanguage` | `"zh_first"` | 词源语言：中文优先 (`zh_first`) / 中英双语 (`both`) / 仅英文 (`en_only`) |
| `etymologySource` | `"online_with_offline_fallback"` | 在线词源优先（本地 SQLite 自动缓存 + 离线词根）或仅离线 |
| `showRelatedWords` | `true` | 是否显示可点击跳转的同根词 / 派生词 |
| `enableInReviewer` / `enableInPreviewer` | `true` / `true` | 在复习界面与浏览器卡片预览窗口生效 |

---

## 开发、测试与打包

### 目录结构

```text
anki-english-word-hint/
├── addon/                  # Anki 插件源码（打包根目录）
│   ├── __init__.py         # Anki 钩子、JS Bridge、菜单与配置
│   ├── dictionary.py       # 离线词典查询、LRU 缓存与词形还原
│   ├── formatter.py        # 简明释义、详细义项与双语例句解析
│   ├── etymology.py        # 词源解析、离线词根词缀拆解与 SQLite 缓存
│   ├── audio.py            # 多口音朗读、磁盘缓存与离线回退
│   ├── dict_downloader.py  # 词库下载与 SHA256 校验
│   ├── settings_dialog.py  # PyQt6 中文设置界面
│   ├── manifest.json / config.json / config.md
│   └── web/
│       ├── popup.js        # Shadow DOM 浮窗与无侵入取词逻辑
│       └── popup.css       # 日间/夜间主题样式
├── scripts/
│   ├── build_ankiaddon.py  # 一键打包 dist/*.ankiaddon（用于 Releases / AnkiWeb）
│   └── install_local.py    # 同步源码到本地 Anki addons21 目录
├── tests/
│   └── test_addon.py       # 单元测试（支持离线 CI 与本地真实词库验证）
├── LICENSE                 # GPL-3.0
└── THIRD_PARTY_NOTICES.md  # 第三方词库与音标来源说明
```

### 运行测试

```bash
python -m unittest discover -s tests -v
```

### 打包 `.ankiaddon` 发布包

```bash
python scripts/build_ankiaddon.py
```

打包完成后会在 `dist/` 目录生成 `english_word_hint-<version>.ankiaddon`（自动排除 `user_files/`、`meta.json` 和 `__pycache__/`），可直接上传至 GitHub Releases 或 AnkiWeb。

---

## 致谢与开源协议

- 代码采用 **[GPL-3.0](LICENSE)** 协议开源。
- 词典数据结构、音标配对与英文释义格式化思路参考自 [Itukas/japanese-word-hint](https://github.com/Itukas/japanese-word-hint)。
- 本仓库仅包含插件源代码，不直接托管词库数据；离线词库与区域音标归属及许可说明请参阅 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
