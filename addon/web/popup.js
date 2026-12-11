(function () {
  "use strict";

  if (window.__EWH_INITIALIZED__) {
    if (window.__EWH__ && window.__EWH_CONFIG__) {
      window.__EWH__.updateConfig(window.__EWH_CONFIG__);
    }
    return;
  }
  window.__EWH_INITIALIZED__ = true;

  const SPEAKER_SVG =
    '<svg class="ewh-speaker-svg" viewBox="0 0 24 24" aria-hidden="true">' +
    '<path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3c0-1.77-1.02-3.29-2.5-4.03v8.05c1.48-.73 2.5-2.25 2.5-4.02zM14 3.23v2.06c2.89.86 5 3.54 5 6.71s-2.11 5.85-5 6.71v2.06c4.01-.91 7-4.49 7-8.77s-2.99-7.86-7-8.77z"/>' +
    "</svg>";

  const ETYM_SVG =
    '<svg class="ewh-etym-svg" viewBox="0 0 24 24" aria-hidden="true">' +
    '<path d="M17 8C8 10 5.9 16.17 3.82 21.34l1.89.66.95-2.3c.48.17.98.3 1.34.3C19 20 22 3 22 3c-1 2-8 2.25-13 3.25S2 11.5 2 13.5s1.75 3.75 1.75 3.75C7 8 17 8 17 8z"/>' +
    "</svg>";

  const INTERACTIVE_SELECTOR = [
    "a",
    "button",
    "input",
    "textarea",
    "select",
    "option",
    "label",
    "audio",
    "video",
    ".replay-button",
    ".soundLink",
    ".hint",
    "[onclick]",
    "[contenteditable='true']",
    "#ewh-popup-host",
  ].join(",");

  const WORD_CHAR_RE = /[A-Za-z'\u2019-]/;
  const SUBWORD_CHAR_RE = /[A-Za-z'\u2019]/;
  const HAS_LETTER_RE = /[A-Za-z]/;

  const state = {
    config: Object.assign(
      {
        enabled: true,
        triggerMode: "click",
        hoverDelayMs: 320,
        autoPlayOnClick: true,
        defaultAccent: "AmE",
        maxInitialSenses: 3,
        maxInitialExamplesPerSense: 3,
        showEnglishDefinitions: true,
        showGrammarTags: true,
        showExampleAudioButton: true,
        showEtymology: true,
        etymologyDefaultExpanded: true,
        etymologyLanguage: "zh_first",
        showRelatedWords: true,
        popupMaxWidth: 460,
        popupFontSize: 14,
      },
      window.__EWH_CONFIG__ || {}
    ),
    host: null,
    shadow: null,
    root: null,
    highlightsLayer: null,
    popup: null,
    visible: false,
    currentData: null,
    expanded: false,
    etymOpen: true,
    etymFull: false,
    etymShowEn: false,
    etymLoading: false,
    history: [],
    anchorRect: null,
    requestSeq: 0,
    mouseDownPos: null,
    hoverTimer: null,
    lastHoverKey: "",
    dragState: null,
    manualPositioned: false,
    download: {
      active: false,
      completed: 0,
      total: 82,
      percent: 0,
      error: "",
    },
  };

  function isDarkMode() {
    const b = document.body;
    const h = document.documentElement;
    if (b && (b.classList.contains("nightMode") || b.classList.contains("night_mode"))) {
      return true;
    }
    if (h && (h.classList.contains("nightMode") || h.classList.contains("night_mode") || h.classList.contains("night-mode"))) {
      return true;
    }
    if (b) {
      const bg = window.getComputedStyle(b).backgroundColor;
      const m = bg && bg.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
      if (m) {
        const lum = 0.299 * Number(m[1]) + 0.587 * Number(m[2]) + 0.114 * Number(m[3]);
        return lum < 110;
      }
    }
    return false;
  }

  function applyThemeAndVars() {
    if (!state.root) return;
    state.root.classList.toggle("ewh-dark", isDarkMode());
    state.root.style.setProperty("--ewh-max-width", `${state.config.popupMaxWidth || 460}px`);
    state.root.style.setProperty("--ewh-font-size", `${state.config.popupFontSize || 14}px`);
  }

  function ensureUI() {
    if (state.host && document.documentElement.contains(state.host)) {
      applyThemeAndVars();
      return;
    }

    const host = document.createElement("div");
    host.id = "ewh-popup-host";
    host.style.cssText =
      "position:fixed;inset:0;pointer-events:none;z-index:2147483647;margin:0;padding:0;border:0;";
    document.documentElement.appendChild(host);

    const shadow = host.attachShadow({ mode: "open" });

    if (window.__EWH_CSS_URL__) {
      const link = document.createElement("link");
      link.rel = "stylesheet";
      link.href = window.__EWH_CSS_URL__;
      link.addEventListener("load", () => {
        if (state.visible && !state.manualPositioned) {
          positionPopup(state.anchorRect);
        }
      });
      shadow.appendChild(link);
    }

    const root = document.createElement("div");
    root.className = "ewh-root";

    const highlightsLayer = document.createElement("div");
    highlightsLayer.className = "ewh-word-highlights";
    root.appendChild(highlightsLayer);

    const popup = document.createElement("div");
    popup.className = "ewh-popup";
    popup.style.display = "none";
    popup.setAttribute("role", "dialog");
    popup.setAttribute("aria-label", "English Word Hint");
    root.appendChild(popup);

    shadow.appendChild(root);

    // Double-clicking any English word inside the popup looks it up recursively
    popup.addEventListener("dblclick", function (evt) {
      const target = evt.target;
      if (target && target.closest && target.closest("button")) return;
      const sel = (window.getSelection && window.getSelection().toString()) || "";
      const cleaned = sel.trim().replace(/^[^A-Za-z]+|[^A-Za-z]+$/g, "");
      if (cleaned && /^[A-Za-z][A-Za-z'-]{0,40}$/.test(cleaned)) {
        if (state.currentData && state.currentData.word && state.currentData.word.toLowerCase() !== cleaned.toLowerCase()) {
          state.history.push(state.currentData.word);
        }
        lookupAndShow(cleaned, "", state.anchorRect, null, false);
      }
    });

    // Observe body/html class changes for live Anki night-mode switching
    const observer = new MutationObserver(applyThemeAndVars);
    if (document.body) {
      observer.observe(document.body, { attributes: true, attributeFilter: ["class"] });
    }
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });

    state.host = host;
    state.shadow = shadow;
    state.root = root;
    state.highlightsLayer = highlightsLayer;
    state.popup = popup;
    applyThemeAndVars();
  }

  function clearHighlights() {
    if (state.highlightsLayer) {
      state.highlightsLayer.innerHTML = "";
    }
  }

  function showWordHighlights(rects) {
    clearHighlights();
    if (!rects || !rects.length || !state.highlightsLayer) return;
    for (let i = 0; i < rects.length; i++) {
      const r = rects[i];
      if (r.width <= 0 || r.height <= 0) continue;
      const box = document.createElement("div");
      box.className = "ewh-word-rect";
      box.style.left = `${r.left - 1}px`;
      box.style.top = `${r.top}px`;
      box.style.width = `${r.width + 2}px`;
      box.style.height = `${r.height}px`;
      state.highlightsLayer.appendChild(box);
    }
  }

  function isInteractiveTarget(target) {
    if (!target || target.nodeType !== Node.ELEMENT_NODE) return false;
    return Boolean(target.closest && target.closest(INTERACTIVE_SELECTOR));
  }

  function extractWordAtPoint(clientX, clientY) {
    const el = document.elementFromPoint(clientX, clientY);
    if (!el || isInteractiveTarget(el)) return null;

    let range = null;
    if (document.caretRangeFromPoint) {
      range = document.caretRangeFromPoint(clientX, clientY);
    } else if (document.caretPositionFromPoint) {
      const pos = document.caretPositionFromPoint(clientX, clientY);
      if (pos && pos.offsetNode) {
        range = document.createRange();
        range.setStart(pos.offsetNode, pos.offset);
        range.collapse(true);
      }
    }
    if (!range || !range.startContainer || range.startContainer.nodeType !== Node.TEXT_NODE) {
      return null;
    }

    const node = range.startContainer;
    const text = node.textContent || "";
    if (!text) return null;

    let idx = range.startOffset;
    if (idx >= text.length) idx = text.length - 1;
    if (idx < 0) return null;

    if (!WORD_CHAR_RE.test(text[idx])) {
      if (idx > 0 && WORD_CHAR_RE.test(text[idx - 1])) {
        idx -= 1;
      } else {
        return null;
      }
    }

    let start = idx;
    let end = idx + 1;
    while (start > 0 && WORD_CHAR_RE.test(text[start - 1])) start--;
    while (end < text.length && WORD_CHAR_RE.test(text[end])) end++;

    while (start < end && !/[A-Za-z]/.test(text[start])) start++;
    while (end > start && !/[A-Za-z]/.test(text[end - 1])) end--;

    const word = text.slice(start, end);
    if (!word || word.length > 45 || !HAS_LETTER_RE.test(word)) return null;

    const wordRange = document.createRange();
    wordRange.setStart(node, start);
    wordRange.setEnd(node, end);
    const rects = Array.from(wordRange.getClientRects());
    if (!rects.length) return null;

    // Confirm click actually landed on the word (not empty margin on the same line)
    const hit = rects.some(
      (r) =>
        clientX >= r.left - 6 &&
        clientX <= r.right + 6 &&
        clientY >= r.top - 5 &&
        clientY <= r.bottom + 5
    );
    if (!hit) return null;

    // For hyphenated words like "well-known", also compute the clicked sub-word fallback
    let fallback = "";
    if (word.includes("-")) {
      let s2 = idx;
      let e2 = idx + 1;
      while (s2 > start && SUBWORD_CHAR_RE.test(text[s2 - 1])) s2--;
      while (e2 < end && SUBWORD_CHAR_RE.test(text[e2])) e2++;
      const sub = text.slice(s2, e2).replace(/^[^A-Za-z]+|[^A-Za-z]+$/g, "");
      if (sub && sub.toLowerCase() !== word.toLowerCase()) {
        fallback = sub;
      }
    }

    return {
      word,
      fallback,
      rect: wordRange.getBoundingClientRect(),
      rects,
    };
  }

  function callBridge(cmd, cb) {
    if (typeof window.pycmd === "function") {
      window.pycmd(cmd, cb);
      return true;
    }
    if (typeof window.bridgeCommand === "function") {
      window.bridgeCommand(cmd, cb);
      return true;
    }
    return false;
  }

  function speakText(text, accent, kind, btnEl) {
    if (!text) return;
    if (btnEl) {
      btnEl.classList.add("ewh-playing");
      setTimeout(() => btnEl.classList.remove("ewh-playing"), 650);
    }
    callBridge(
      "ewh:speak:" +
        JSON.stringify({
          text,
          accent: accent || state.config.defaultAccent || "AmE",
          kind: kind || "word",
        })
    );
  }

  function speakFallback(text, accent) {
    try {
      if (!window.speechSynthesis || !text) return;
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = accent === "BrE" ? "en-GB" : "en-US";
      window.speechSynthesis.speak(utter);
    } catch (_err) {
      // Ignore speechSynthesis unavailability
    }
  }

  function positionPopup(anchorRect) {
    if (!state.popup || state.manualPositioned) return;
    const popup = state.popup;
    const margin = 10;
    const gap = 8;
    const vw = window.innerWidth;
    const vh = window.innerHeight;

    const popupRect = popup.getBoundingClientRect();
    const pw = popupRect.width || Math.min(state.config.popupMaxWidth || 460, vw - margin * 2);
    const ph = popupRect.height || 260;

    let left = margin;
    let top = margin;

    if (anchorRect) {
      left = anchorRect.left;
      if (left + pw > vw - margin) {
        left = vw - pw - margin;
      }
      if (left < margin) left = margin;

      const spaceBelow = vh - anchorRect.bottom - margin;
      const spaceAbove = anchorRect.top - margin;

      if (spaceBelow >= ph + gap || spaceBelow >= spaceAbove) {
        top = anchorRect.bottom + gap;
      } else {
        top = anchorRect.top - ph - gap;
      }

      if (top + ph > vh - margin) {
        top = Math.max(margin, vh - ph - margin);
      }
      if (top < margin) top = margin;
    } else {
      left = Math.max(margin, Math.round((vw - pw) / 2));
      top = Math.max(margin, Math.round((vh - ph) / 3));
    }

    popup.style.left = `${Math.round(left)}px`;
    popup.style.top = `${Math.round(top)}px`;
  }

  function startDrag(evt) {
    if (evt.button !== 0) return;
    if (evt.target && evt.target.closest && evt.target.closest("button, .ewh-headword")) return;
    const rect = state.popup.getBoundingClientRect();
    state.dragState = {
      offsetX: evt.clientX - rect.left,
      offsetY: evt.clientY - rect.top,
    };
    state.manualPositioned = true;
    evt.preventDefault();
  }

  function onWindowMouseMove(evt) {
    if (!state.dragState || !state.popup) return;
    const margin = 6;
    const rect = state.popup.getBoundingClientRect();
    let left = evt.clientX - state.dragState.offsetX;
    let top = evt.clientY - state.dragState.offsetY;
    left = Math.max(margin, Math.min(window.innerWidth - rect.width - margin, left));
    top = Math.max(margin, Math.min(window.innerHeight - rect.height - margin, top));
    state.popup.style.left = `${Math.round(left)}px`;
    state.popup.style.top = `${Math.round(top)}px`;
  }

  function onWindowMouseUp() {
    state.dragState = null;
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function renderEtymologySlot(slotEl) {
    if (!slotEl) return;
    slotEl.innerHTML = "";
    if (!state.config.showEtymology || !state.currentData) return;

    const etym = state.currentData.etymology || null;
    const isLoading = Boolean(state.etymLoading);
    const zhList = (etym && Array.isArray(etym.zh) && etym.zh) || [];
    const enList = (etym && Array.isArray(etym.en) && etym.en) || [];
    const morphemes = (etym && Array.isArray(etym.morphemes) && etym.morphemes) || [];
    const relGroups =
      state.config.showRelatedWords && etym && Array.isArray(etym.relWords) ? etym.relWords : [];

    const hasAnyContent =
      zhList.length > 0 || enList.length > 0 || morphemes.length > 0 || relGroups.length > 0;

    if (!hasAnyContent && !isLoading) return;

    const card = el("div", "ewh-etym-card");

    // Card header (clickable to fold/unfold)
    const header = el("div", "ewh-etym-header");
    const titleRow = el("div", "ewh-etym-title-row");
    titleRow.innerHTML = ETYM_SVG;
    titleRow.appendChild(el("span", "ewh-etym-title", "词源与词根"));

    let sourceTag = "";
    if (isLoading && !zhList.length && !enList.length) {
      sourceTag = "加载中…";
    } else if (zhList.length > 0 && zhList[0].source) {
      sourceTag = zhList[0].source;
    } else if (enList.length > 0 && enList[0].source) {
      sourceTag = enList[0].source;
    } else if (morphemes.length > 0) {
      sourceTag = "离线词根";
    }
    if (sourceTag) {
      titleRow.appendChild(el("span", "ewh-etym-source", sourceTag));
    }
    header.appendChild(titleRow);

    const controls = el("div", "ewh-etym-controls");
    const langMode = state.config.etymologyLanguage || "zh_first";
    if (langMode === "zh_first" && zhList.length > 0 && enList.length > 0) {
      const langBtn = el(
        "button",
        "ewh-etym-lang-btn" + (state.etymShowEn ? " ewh-active" : ""),
        state.etymShowEn ? "隐英" : "EN"
      );
      langBtn.type = "button";
      langBtn.title = state.etymShowEn ? "隐藏英文词源" : "同时查看英文词源";
      langBtn.addEventListener("click", (evt) => {
        evt.stopPropagation();
        state.etymShowEn = !state.etymShowEn;
        if (!state.etymOpen) state.etymOpen = true;
        renderEtymologySlot(slotEl);
      });
      controls.appendChild(langBtn);
    }

    controls.appendChild(el("span", "ewh-etym-chevron", state.etymOpen ? "▾" : "▸"));
    header.appendChild(controls);

    header.addEventListener("click", () => {
      state.etymOpen = !state.etymOpen;
      renderEtymologySlot(slotEl);
    });
    card.appendChild(header);

    if (state.etymOpen) {
      const body = el("div", "ewh-etym-body");

      // 1. Offline morpheme breakdown chips
      if (morphemes.length > 0) {
        const mRow = el("div", "ewh-morphemes");
        morphemes.forEach((m, idx) => {
          if (idx > 0) mRow.appendChild(el("span", "ewh-morph-plus", "+"));
          const chip = el(
            "span",
            "ewh-morph-chip" + (m.kind === "root" ? " ewh-morph-root" : "")
          );
          chip.appendChild(el("span", "ewh-morph-part", m.part));
          if (m.meaning) {
            chip.appendChild(el("span", "ewh-morph-meaning", m.meaning));
          }
          mRow.appendChild(chip);
        });
        body.appendChild(mRow);
      }

      // 2. Etymology text (zh / en according to user language setting)
      const blocks = [];
      if (langMode === "en_only") {
        enList.forEach((it) => blocks.push({ text: it.text, isEn: true }));
      } else if (langMode === "both") {
        zhList.forEach((it) => blocks.push({ text: it.text, isEn: false }));
        enList.forEach((it) => blocks.push({ text: it.text, isEn: true }));
      } else {
        if (zhList.length > 0) {
          zhList.forEach((it) => blocks.push({ text: it.text, isEn: false }));
          if (state.etymShowEn) {
            enList.forEach((it) => blocks.push({ text: it.text, isEn: true }));
          }
        } else {
          enList.forEach((it) => blocks.push({ text: it.text, isEn: true }));
        }
      }

      if (blocks.length > 0) {
        const textWrap = el("div", "ewh-etym-text-wrap");
        const combinedLen = blocks.reduce((acc, b) => acc + b.text.length, 0);
        const combinedLines = blocks.reduce((acc, b) => acc + b.text.split("\n").length, 0);
        const needsClamp = combinedLen > 145 || combinedLines > 4;

        blocks.forEach((b, idx) => {
          const p = el(
            "div",
            "ewh-etym-text" +
              (b.isEn ? " ewh-etym-en" : "") +
              (needsClamp && !state.etymFull && idx === 0 ? " ewh-clamped" : "")
          );
          p.textContent = b.text;
          if (!needsClamp || state.etymFull || idx === 0) {
            textWrap.appendChild(p);
          }
        });

        if (needsClamp) {
          const moreBtn = el(
            "button",
            "ewh-etym-more-btn",
            state.etymFull ? "收起词源" : "展开完整词源"
          );
          moreBtn.type = "button";
          moreBtn.addEventListener("click", () => {
            state.etymFull = !state.etymFull;
            renderEtymologySlot(slotEl);
          });
          textWrap.appendChild(moreBtn);
        }
        body.appendChild(textWrap);
      } else if (isLoading) {
        body.appendChild(el("div", "ewh-etym-loading", "正在获取详细词源说明…"));
      }

      // 3. Related word family (clickable pills!)
      const flatRel = [];
      for (const group of relGroups) {
        for (const w of group.words || []) {
          if (w && w.word) {
            flatRel.push({ pos: group.pos || "", word: w.word, meaning: w.meaning || "" });
          }
          if (flatRel.length >= 8) break;
        }
        if (flatRel.length >= 8) break;
      }

      if (flatRel.length > 0) {
        const relWrap = el("div", "ewh-rel-wrap");
        relWrap.appendChild(el("div", "ewh-rel-label", "同根词 / 派生词（点击跳转）："));
        const relList = el("div", "ewh-rel-list");
        for (const item of flatRel) {
          const pill = el("button", "ewh-rel-pill");
          pill.type = "button";
          pill.title = `${item.word}${item.pos ? " (" + item.pos + ")" : ""} ${item.meaning}`.trim();
          pill.appendChild(el("span", "ewh-rel-word", item.word));
          if (item.meaning) {
            const shortMeaning = item.meaning.split(/[；;，,]/)[0].trim();
            if (shortMeaning) {
              pill.appendChild(el("span", "ewh-rel-meaning", shortMeaning));
            }
          }
          pill.addEventListener("click", () => {
            const curWord =
              (state.currentData && (state.currentData.word || state.currentData.queried)) || "";
            if (curWord && curWord.toLowerCase() !== item.word.toLowerCase()) {
              state.history.push(curWord);
            }
            lookupAndShow(item.word, "", state.anchorRect, null, false);
          });
          relList.appendChild(pill);
        }
        relWrap.appendChild(relList);
        body.appendChild(relWrap);
      }

      card.appendChild(body);
    }

    slotEl.appendChild(card);
  }

  function renderPopup(data) {
    ensureUI();
    state.currentData = data;
    const popup = state.popup;
    popup.innerHTML = "";

    // 1. Header
    const header = el("div", "ewh-header");
    header.addEventListener("mousedown", startDrag);

    const titleGroup = el("div", "ewh-title-group");
    if (state.history.length > 0) {
      const backBtn = el("button", "ewh-back-btn", "←");
      backBtn.type = "button";
      backBtn.title = "返回上一个词";
      backBtn.addEventListener("click", () => {
        const prev = state.history.pop();
        if (prev) lookupAndShow(prev, "", state.anchorRect, null, false);
      });
      titleGroup.appendChild(backBtn);
    }

    const displayWord = data.found ? data.word : data.queried || "";
    titleGroup.appendChild(el("span", "ewh-headword", displayWord));

    if (data.found && data.inflectedFrom && data.inflectedFrom.toLowerCase() !== data.word.toLowerCase()) {
      titleGroup.appendChild(el("span", "ewh-lemma-badge", `${data.inflectedFrom} → ${data.word}`));
    }

    if (data.found && data.crossRef && data.crossRef.word) {
      const refBtn = el("button", "ewh-ref-btn", `原形 / 参见: ${data.crossRef.word}`);
      refBtn.type = "button";
      refBtn.addEventListener("click", () => {
        state.history.push(data.word);
        lookupAndShow(data.crossRef.word, "", state.anchorRect, null, false);
      });
      titleGroup.appendChild(refBtn);
    }

    header.appendChild(titleGroup);

    const actions = el("div", "ewh-actions");

    const autoBtn = el(
      "button",
      "ewh-icon-btn" + (state.config.autoPlayOnClick ? " ewh-active" : ""),
      state.config.autoPlayOnClick ? "自动读" : "静音"
    );
    autoBtn.type = "button";
    autoBtn.title = state.config.autoPlayOnClick
      ? "点击查词时自动朗读：已开启（点击切换）"
      : "点击查词时自动朗读：已关闭（点击切换）";
    autoBtn.addEventListener("click", () => {
      callBridge("ewh:toggle_autoplay:{}", (res) => {
        if (res && typeof res.autoPlayOnClick === "boolean") {
          state.config.autoPlayOnClick = res.autoPlayOnClick;
          renderPopup(state.currentData);
        }
      });
    });
    actions.appendChild(autoBtn);

    const settingsBtn = el("button", "ewh-icon-btn", "⚙");
    settingsBtn.type = "button";
    settingsBtn.title = "打开插件设置";
    settingsBtn.addEventListener("click", () => {
      callBridge("ewh:open_settings");
    });
    actions.appendChild(settingsBtn);

    const closeBtn = el("button", "ewh-icon-btn", "×");
    closeBtn.type = "button";
    closeBtn.title = "关闭 (Esc)";
    closeBtn.style.fontSize = "16px";
    closeBtn.addEventListener("click", hidePopup);
    actions.appendChild(closeBtn);

    header.appendChild(actions);
    popup.appendChild(header);

    // 2. Phonetics & Pronunciation Audio Bar
    if (displayWord) {
      const phonBar = el("div", "ewh-phonetics-bar");
      const ph = (data.found && data.phonetics) || {};
      const amList = Array.isArray(ph.AmE) ? ph.AmE : [];
      const brList = Array.isArray(ph.BrE) ? ph.BrE : [];
      const fallbackIpa = ph.fallback || "";

      const makePill = (accent, label, ipaText) => {
        const btn = el("button", "ewh-audio-pill");
        btn.type = "button";
        btn.title = `点击播放${label}发音`;
        btn.innerHTML = SPEAKER_SVG;
        btn.appendChild(el("span", "ewh-audio-tag", label));
        if (ipaText) {
          btn.appendChild(el("span", "ewh-ipa", ipaText));
        }
        btn.addEventListener("click", () => speakText(displayWord, accent, "word", btn));
        return btn;
      };

      const amIpa = amList.slice(0, 2).join(", ") || (!brList.length ? fallbackIpa : "");
      const brIpa = brList.slice(0, 2).join(", ");

      if (state.config.defaultAccent === "BrE") {
        phonBar.appendChild(makePill("BrE", "英", brIpa));
        phonBar.appendChild(makePill("AmE", "美", amIpa));
      } else {
        phonBar.appendChild(makePill("AmE", "美", amIpa));
        phonBar.appendChild(makePill("BrE", "英", brIpa));
      }

      popup.appendChild(phonBar);
    }

    // 3. Body
    const body = el("div", "ewh-body");

    if (!data.found) {
      if (data.reason === "dictionary_missing") {
        if (data.downloadInProgress) {
          state.download.active = true;
        }
        const dlBox = el("div", "ewh-download-box");
        dlBox.appendChild(
          el(
            "div",
            "ewh-status-msg",
            data.message || "离线英文词库尚未下载（约 8.5 MB），下载完成后即可离线秒查释义与例句。"
          )
        );

        const dlBtn = el(
          "button",
          "ewh-download-btn",
          state.download.active
            ? "正在下载离线词库..."
            : state.download.error
            ? "↻ 重新下载离线词库"
            : "⬇ 一键下载离线词库（约 8.5 MB）"
        );
        dlBtn.type = "button";
        dlBtn.disabled = state.download.active;
        dlBtn.addEventListener("click", () => {
          state.download = {
            active: true,
            completed: 0,
            total: 82,
            percent: 0,
            error: "",
          };
          renderPopup(state.currentData);
          callBridge("ewh:download_dictionary", (res) => {
            if (!res || !res.ok) {
              state.download.active = false;
              state.download.error = "无法启动词库下载，请检查 Anki 设置。";
              if (state.visible && state.currentData) renderPopup(state.currentData);
            }
          });
        });
        dlBox.appendChild(dlBtn);

        if (state.download.active) {
          const progWrap = el("div", "ewh-progress-wrap");
          const bar = el("div", "ewh-progress-bar");
          const fill = el("div", "ewh-progress-fill");
          fill.style.width = `${Math.max(4, Math.min(100, state.download.percent || 0))}%`;
          bar.appendChild(fill);
          progWrap.appendChild(bar);
          const pctText =
            state.download.completed > 0
              ? `正在下载并校验词库分片：${state.download.completed} / ${state.download.total} (${state.download.percent}%)`
              : "正在连接 GitHub 获取词库清单...";
          progWrap.appendChild(el("div", "ewh-progress-text", pctText));
          dlBox.appendChild(progWrap);
        }

        if (state.download.error) {
          dlBox.appendChild(
            el(
              "div",
              "ewh-download-error",
              `下载失败：${state.download.error}（需要可访问 GitHub 的网络环境）`
            )
          );
        }

        dlBox.appendChild(
          el("div", "ewh-hint-footer", "下载完成后会自动重新查询当前单词，以后查词无需联网。")
        );
        body.appendChild(dlBox);
      } else {
        body.appendChild(el("div", "ewh-status-msg", data.message || `未收录 “${displayWord}”`));
        const etymSlot = el("div", "ewh-etym-slot");
        body.appendChild(etymSlot);
        renderEtymologySlot(etymSlot);
        if (data.reason === "not_found") {
          body.appendChild(
            el("div", "ewh-hint-footer", "提示：仍可点击上方「美 / 英」按钮试听该词读音。")
          );
        }
      }
      popup.appendChild(body);
    } else {
      // Summary meanings (concise Chinese by POS)
      if (Array.isArray(data.summary) && data.summary.length > 0) {
        const sumBox = el("div", "ewh-summary");
        for (const item of data.summary) {
          const row = el("div", "ewh-summary-row");
          if (item.pos) {
            row.appendChild(el("span", "ewh-pos-badge", item.pos));
          }
          row.appendChild(el("span", "ewh-summary-text", item.text));
          sumBox.appendChild(row);
        }
        body.appendChild(sumBox);
      }

      // Etymology & word family card
      const etymSlot = el("div", "ewh-etym-slot");
      body.appendChild(etymSlot);
      renderEtymologySlot(etymSlot);

      // Inflection / morphology notes
      if (Array.isArray(data.notes) && data.notes.length > 0) {
        const notesBox = el("div", "ewh-notes");
        for (const note of data.notes) {
          notesBox.appendChild(el("span", "ewh-note-chip", note));
        }
        body.appendChild(notesBox);
      }

      // Detailed senses & bilingual examples
      const allSenses = Array.isArray(data.senses) ? data.senses : [];
      const maxSenses = state.expanded
        ? allSenses.length
        : Math.max(1, Number(state.config.maxInitialSenses) || 3);
      const maxExamples = state.expanded
        ? 999
        : Math.max(1, Number(state.config.maxInitialExamplesPerSense) || 3);

      let hasHiddenContent = allSenses.length > maxSenses;

      if (allSenses.length > 0) {
        const sensesBox = el("div", "ewh-senses");
        const visibleSenses = allSenses.slice(0, maxSenses);

        for (const sense of visibleSenses) {
          const card = el("div", "ewh-sense");

          if (sense.topic) {
            card.appendChild(el("div", "ewh-topic", sense.topic));
          }

          if (sense.heading || (state.config.showGrammarTags && sense.grammar) || sense.pattern) {
            const headRow = el("div", "ewh-sense-head");
            if (sense.heading) {
              headRow.appendChild(el("span", "ewh-sense-heading", sense.heading));
            }
            if (state.config.showGrammarTags && sense.grammar) {
              headRow.appendChild(el("span", "ewh-grammar", sense.grammar));
            }
            if (sense.pattern) {
              headRow.appendChild(el("span", "ewh-pattern", sense.pattern));
            }
            card.appendChild(headRow);
          }

          if (state.config.showEnglishDefinitions && sense.definitionEn) {
            card.appendChild(el("div", "ewh-def-en", sense.definitionEn));
          }
          if (sense.definitionZh) {
            card.appendChild(el("div", "ewh-def-zh", sense.definitionZh));
          } else if (!state.config.showEnglishDefinitions && sense.definitionEn) {
            card.appendChild(el("div", "ewh-def-en", sense.definitionEn));
          }

          const examples = Array.isArray(sense.examples) ? sense.examples : [];
          if (examples.length > 0) {
            if (examples.length > maxExamples) hasHiddenContent = true;
            const exList = el("div", "ewh-examples");
            for (const ex of examples.slice(0, maxExamples)) {
              const exNode = el("div", "ewh-example");
              if (ex.en) {
                const enRow = el("div", "ewh-example-en-row");
                enRow.appendChild(el("span", "ewh-example-en", ex.en));
                if (state.config.showExampleAudioButton && (ex.tts || ex.en)) {
                  const spkBtn = el("button", "ewh-example-speak-btn");
                  spkBtn.type = "button";
                  spkBtn.title = "朗读例句";
                  spkBtn.innerHTML = SPEAKER_SVG;
                  spkBtn.addEventListener("click", () =>
                    speakText(ex.tts || ex.en, state.config.defaultAccent, "sentence", spkBtn)
                  );
                  enRow.appendChild(spkBtn);
                }
                exNode.appendChild(enRow);
              }
              if (ex.zh) {
                exNode.appendChild(el("div", "ewh-example-zh", ex.zh));
              }
              exList.appendChild(exNode);
            }
            card.appendChild(exList);
          }

          sensesBox.appendChild(card);
        }

        body.appendChild(sensesBox);
      }

      if (hasHiddenContent || state.expanded) {
        const expandWrap = el("div", "ewh-expand-wrap");
        const btnText = state.expanded
          ? "收起部分释义"
          : `展开全部释义与例句（共 ${allSenses.length} 条）`;
        const expandBtn = el("button", "ewh-expand-btn", btnText);
        expandBtn.type = "button";
        expandBtn.addEventListener("click", () => {
          state.expanded = !state.expanded;
          renderPopup(state.currentData);
          if (!state.manualPositioned) {
            positionPopup(state.anchorRect);
          }
        });
        expandWrap.appendChild(expandBtn);
        body.appendChild(expandWrap);
      }

      popup.appendChild(body);
    }

    popup.style.display = "flex";
    positionPopup(state.anchorRect);
    requestAnimationFrame(() => {
      if (state.popup) {
        positionPopup(state.anchorRect);
        state.popup.classList.add("ewh-visible");
      }
    });
    state.visible = true;
  }

  function hidePopup() {
    state.visible = false;
    state.currentData = null;
    state.expanded = false;
    state.etymLoading = false;
    state.etymFull = false;
    state.etymShowEn = false;
    state.history = [];
    state.manualPositioned = false;
    state.lastHoverKey = "";
    clearHighlights();
    if (state.popup) {
      state.popup.classList.remove("ewh-visible");
      state.popup.style.display = "none";
    }
  }

  function lookupAndShow(word, fallback, anchorRect, rects, resetSession, allowAutoPlay) {
    if (!word) return;
    if (resetSession) {
      state.history = [];
      state.expanded = false;
      state.manualPositioned = false;
      state.anchorRect = anchorRect || null;
      if (rects) showWordHighlights(rects);
    } else {
      state.expanded = false;
    }
    state.etymOpen = state.config.etymologyDefaultExpanded !== false;
    state.etymFull = false;
    state.etymShowEn = false;
    state.etymLoading = false;

    const shouldAutoPlay =
      allowAutoPlay !== undefined
        ? Boolean(allowAutoPlay)
        : Boolean(state.config.autoPlayOnClick);

    const seq = ++state.requestSeq;
    callBridge(
      "ewh:lookup:" + JSON.stringify({ word, fallback: fallback || "" }),
      (result) => {
        if (seq !== state.requestSeq || !result) return;
        const needEtymFetch = Boolean(
          state.config.showEtymology && result.etymologyNeedsFetch && result.etymologyWord
        );
        state.etymLoading = needEtymFetch;
        renderPopup(result);

        if (needEtymFetch) {
          callBridge(
            "ewh:etymology:" + JSON.stringify({ word: result.etymologyWord })
          );
        }

        if (shouldAutoPlay) {
          const speakWord = result.found ? result.word : result.queried;
          if (speakWord) {
            speakText(speakWord, state.config.defaultAccent, "word", null);
          }
        }
      }
    );
  }

  function isEventInsidePopup(evt) {
    if (!state.host) return false;
    const path = evt.composedPath ? evt.composedPath() : [];
    return path.includes(state.host) || path.includes(state.popup);
  }

  document.addEventListener(
    "mousedown",
    function (evt) {
      if (isEventInsidePopup(evt)) return;
      state.mouseDownPos = { x: evt.clientX, y: evt.clientY };
    },
    true
  );

  document.addEventListener(
    "click",
    function (evt) {
      if (isEventInsidePopup(evt)) return;
      if (!state.config.enabled) return;

      const mode = state.config.triggerMode || "click";

      // Ignore drag selections
      if (state.mouseDownPos) {
        const dx = evt.clientX - state.mouseDownPos.x;
        const dy = evt.clientY - state.mouseDownPos.y;
        if (Math.hypot(dx, dy) > 6) {
          if (state.visible) hidePopup();
          return;
        }
      }

      const selText = ((window.getSelection && window.getSelection().toString()) || "").trim();
      if (selText.length > 0 && /\s/.test(selText)) {
        if (state.visible) hidePopup();
        return;
      }

      if (mode === "click" || mode === "alt_click") {
        if (mode === "alt_click" && !evt.altKey) {
          if (state.visible) hidePopup();
          return;
        }
        if (mode === "click" && (evt.ctrlKey || evt.metaKey || evt.shiftKey)) {
          return;
        }

        const hit = extractWordAtPoint(evt.clientX, evt.clientY);
        if (hit) {
          if (mode === "alt_click") {
            evt.preventDefault();
          }
          lookupAndShow(hit.word, hit.fallback, hit.rect, hit.rects, true);
          return;
        }
      }

      if (state.visible) {
        hidePopup();
      }
    },
    false
  );

  document.addEventListener(
    "dblclick",
    function (evt) {
      if (isEventInsidePopup(evt)) return;
      if (!state.config.enabled || state.config.triggerMode !== "dblclick") return;
      const hit = extractWordAtPoint(evt.clientX, evt.clientY);
      if (hit) {
        lookupAndShow(hit.word, hit.fallback, hit.rect, hit.rects, true);
      }
    },
    false
  );

  document.addEventListener(
    "mousemove",
    function (evt) {
      if (state.dragState) {
        onWindowMouseMove(evt);
        return;
      }
      if (!state.config.enabled || state.config.triggerMode !== "hover") return;
      if (isEventInsidePopup(evt)) {
        if (state.hoverTimer) {
          clearTimeout(state.hoverTimer);
          state.hoverTimer = null;
        }
        return;
      }

      if (state.hoverTimer) {
        clearTimeout(state.hoverTimer);
      }
      const x = evt.clientX;
      const y = evt.clientY;
      const delay = Math.max(80, Number(state.config.hoverDelayMs) || 320);
      state.hoverTimer = setTimeout(() => {
        const hit = extractWordAtPoint(x, y);
        if (!hit) return;
        const key = `${hit.word.toLowerCase()}@${Math.round(hit.rect.left)}:${Math.round(hit.rect.top)}`;
        if (key === state.lastHoverKey && state.visible) return;
        state.lastHoverKey = key;
        lookupAndShow(hit.word, hit.fallback, hit.rect, hit.rects, true, false);
      }, delay);
    },
    false
  );

  window.addEventListener("mouseup", onWindowMouseUp, true);

  document.addEventListener(
    "keydown",
    function (evt) {
      if (evt.key === "Escape" && state.visible) {
        hidePopup();
        evt.preventDefault();
        evt.stopPropagation();
        evt.stopImmediatePropagation();
      }
    },
    true
  );

  function observeCardChanges() {
    const qa = document.getElementById("qa");
    if (!qa || qa.__ewhObserved) return;
    qa.__ewhObserved = true;
    const qaObserver = new MutationObserver(() => {
      if (state.visible) hidePopup();
    });
    qaObserver.observe(qa, { childList: true });
  }

  function bootstrap() {
    ensureUI();
    observeCardChanges();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootstrap, { once: true });
  } else {
    bootstrap();
  }

  window.addEventListener(
    "scroll",
    function () {
      if (state.visible) {
        clearHighlights();
      }
    },
    true
  );

  window.addEventListener("resize", function () {
    if (state.visible && !state.manualPositioned) {
      positionPopup(state.anchorRect);
    }
  });

  window.__EWH__ = {
    hide: hidePopup,
    speakFallback,
    onEtymologyLoaded(word, etymData) {
      if (!state.visible || !state.currentData || !word) return;
      const expected = String(state.currentData.etymologyWord || "").toLowerCase();
      if (expected !== String(word).toLowerCase()) return;
      state.etymLoading = false;
      state.currentData.etymology = etymData;
      state.currentData.etymologyNeedsFetch = false;
      const slot = state.popup && state.popup.querySelector(".ewh-etym-slot");
      if (slot) {
        renderEtymologySlot(slot);
        if (!state.manualPositioned) {
          positionPopup(state.anchorRect);
        }
      }
    },
    onDownloadProgress(info) {
      if (!info) return;
      state.download.active = true;
      state.download.completed = Number(info.completed) || 0;
      state.download.total = Number(info.total) || 82;
      state.download.percent = Number(info.percent) || 0;
      state.download.error = "";
      if (state.visible && state.currentData && state.currentData.reason === "dictionary_missing") {
        const fill = state.popup && state.popup.querySelector(".ewh-progress-fill");
        const txt = state.popup && state.popup.querySelector(".ewh-progress-text");
        if (fill && txt) {
          fill.style.width = `${Math.max(4, Math.min(100, state.download.percent))}%`;
          txt.textContent = `正在下载并校验词库分片：${state.download.completed} / ${state.download.total} (${state.download.percent}%)`;
        } else {
          renderPopup(state.currentData);
        }
      }
    },
    onDownloadComplete(info) {
      state.download.active = false;
      if (info && info.ok) {
        state.download.completed = state.download.total;
        state.download.percent = 100;
        state.download.error = "";
        if (state.visible && state.currentData && state.currentData.reason === "dictionary_missing") {
          const wordToRetry = state.currentData.queried;
          if (wordToRetry) {
            lookupAndShow(wordToRetry, "", state.anchorRect, null, false, false);
          }
        }
      } else {
        state.download.error = (info && info.error) || "网络连接失败，请稍后重试";
        if (state.visible && state.currentData && state.currentData.reason === "dictionary_missing") {
          renderPopup(state.currentData);
        }
      }
    },
    updateConfig(newCfg) {
      if (!newCfg) return;
      state.config = Object.assign({}, state.config, newCfg);
      applyThemeAndVars();
      if (!state.config.enabled && state.visible) {
        hidePopup();
      } else if (state.visible && state.currentData) {
        renderPopup(state.currentData);
      }
    },
  };
})();
