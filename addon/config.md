# English Word Hint (点击查词与发音)

在 Anki 复习卡片和预览卡片时，点击（或悬停）任意英文单词，即时弹出离线词典浮窗，显示音标、中英释义、双语例句，并支持英音/美音朗读。

## 主要配置项

- `enabled`: 是否启用插件（可用快捷键 `Ctrl+Shift+D` 快速开关）。
- `triggerMode`: 查词触发方式，可选 `"click"`（单击）、`"dblclick"`（双击）、`"alt_click"`（Alt + 单击）、`"hover"`（鼠标悬停）。
- `hoverDelayMs`: 悬停查词延迟毫秒数（仅 `triggerMode` 为 `"hover"` 时生效）。
- `autoPlayOnClick`: 查词时是否自动播放单词发音。
- `defaultAccent`: 默认发音口音，`"AmE"`（美音）或 `"BrE"`（英音）。
- `audioSource`: 发音音源，`"online_with_offline_fallback"`（在线词典发音并自动本地缓存，离线回退系统语音）或 `"offline_only"`（仅本地缓存与系统离线语音）。
- `maxInitialSenses`: 浮窗默认展示的义项条数（点击“展开全部”可查看全部义项与例句）。
- `maxInitialExamplesPerSense`: 默认状态下每个义项最多显示的例句条数。
- `showEnglishDefinitions`: 是否在详细释义中同时展示英文原版释义。
- `showGrammarTags`: 是否显示 `[Tn]`、`[C]` 等语法标记。
- `showExampleAudioButton`: 是否在每条例句旁显示朗读按钮。
- `showEtymology`: 是否在浮窗中显示单词词源与词根词缀拆解。
- `etymologyDefaultExpanded`: 词源卡片是否默认展开。
- `etymologyLanguage`: 词源语言显示模式，可选 `"zh_first"`（中文优先，无中文时显示英文）、`"both"`（中英双语同时显示）、`"en_only"`（仅英文词源）。
- `etymologySource`: 词源获取方式，`"online_with_offline_fallback"`（在线拉取并自动本地缓存，离线自动回退词根拆解）或 `"offline_only"`（仅本地缓存与离线词根拆解）。
- `showRelatedWords`: 是否在词源卡片中显示同根词 / 派生词（支持点击直接跳转查词）。
- `enableInReviewer`: 在复习界面启用。
- `enableInPreviewer`: 在浏览器的卡片预览窗口启用。
- `enableInCardLayout`: 在卡片模板编辑预览窗口启用。
- `popupMaxWidth`: 浮窗最大宽度（像素）。
- `popupFontSize`: 浮窗基础字号（像素）。
- `toggleShortcut`: 启用/暂停查词快捷键。
