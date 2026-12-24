const navbar = document.getElementById("navbar");
const mainContainer = document.querySelector("main.container");
const hero = document.getElementById("hero");
const landingBlocks = document.getElementById("landing-blocks");
const chatThread = document.getElementById("chat-thread");
const form = document.getElementById("ask-form");
const input = document.getElementById("question-input");
const sendBtn = document.getElementById("send-btn");
const clearBtn = document.getElementById("clear-btn");
const newChatBtn = document.getElementById("new-chat-btn");
const themeToggle = document.getElementById("theme-toggle");

const pdfUploadBtn = document.getElementById("pdf-upload-btn");
const pdfUploadInput = document.getElementById("pdf-upload-input");
const pdfUploadStatus = document.getElementById("pdf-upload-status");
const pdfChipBar = document.getElementById("pdf-chip-bar");
const pdfChipName = document.getElementById("pdf-chip-name");
const pdfChipMeta = document.getElementById("pdf-chip-meta");
const pdfRemoveBtn = document.getElementById("pdf-remove-btn");
const pdfSummarizeBtn = document.getElementById("pdf-summarize-btn");
const pdfCompareBtn = document.getElementById("pdf-compare-btn");
const scopeSelect = document.getElementById("scope-select");
const styleSelect = document.getElementById("style-select");

const historyBtn = document.getElementById("history-btn");
const historyCount = document.getElementById("history-count");
const historyBackdrop = document.getElementById("history-backdrop");
const historyDrawer = document.getElementById("history-drawer");
const historyList = document.getElementById("history-list");
const closeDrawerBtn = document.getElementById("close-drawer-btn");
const clearHistoryBtn = document.getElementById("clear-history-btn");

const teamModal = document.getElementById("team-modal");
const teamBackdrop = document.getElementById("team-backdrop");
const closeTeamBtn = document.getElementById("close-team-btn");

const excerptModal = document.getElementById("excerpt-modal");
const excerptBackdrop = document.getElementById("excerpt-backdrop");
const closeExcerptBtn = document.getElementById("close-excerpt-btn");
const excerptTitleEl = document.getElementById("excerpt-modal-title");
const excerptSubEl = document.getElementById("excerpt-page-sub");
const excerptBodyEl = document.getElementById("excerpt-body");

let lastFocusedEl = null;
let activePdf = null;
let activeSpeakBtn = null;

window.addEventListener("scroll", () => {
  navbar.classList.toggle("scrolled", window.scrollY > 8);
}, { passive: true });

themeToggle.addEventListener("click", () => {
  const isDark = document.documentElement.classList.toggle("dark");
  localStorage.setItem("torque-theme", isDark ? "dark" : "light");
});

function stopSpeaking() {
  if (window.__tqTtsAbort) {
    try { window.__tqTtsAbort.abort(); } catch {}
    window.__tqTtsAbort = null;
  }
  if (window.__tqAudio) {
    try { window.__tqAudio.pause(); window.__tqAudio.currentTime = 0; } catch {}
    window.__tqAudio = null;
  }
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  if (activeSpeakBtn) {
    activeSpeakBtn.textContent = "Listen";
    activeSpeakBtn.classList.remove("speaking", "loading");
    activeSpeakBtn = null;
  }
}

function cleanTextForSpeech(rawText) {
  return String(rawText || "")
    .replace(/\[\d+(?:\s*,\s*\d+)*\]/g, "")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/\*([^*]+)\*/g, "$1")
    .replace(/^\s*[-*]\s+/gm, "")
    .replace(/\s+/g, " ")
    .trim();
}

async function toggleSpeak(text, language, btn) {
  if (activeSpeakBtn === btn) {
    stopSpeaking();
    return;
  }
  stopSpeaking();
  const cleaned = cleanTextForSpeech(text).slice(0, 1400);
  if (!cleaned) return;
  const lang = language || "en";
  const cacheKey = `${lang}::${cleaned}`;
  activeSpeakBtn = btn;
  btn.textContent = "Loading...";
  btn.classList.add("loading");
  let timer = null;
  try {
    window.__tqTtsCache = window.__tqTtsCache || new Map();
    let audioUrl = window.__tqTtsCache.get(cacheKey);
    if (!audioUrl) {
      const ctrl = new AbortController();
      window.__tqTtsAbort = ctrl;
      timer = setTimeout(() => ctrl.abort(new Error("Voice request timed out")), 25000);
      const res = await fetch("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: cleaned, language: lang }),
        signal: ctrl.signal,
      });
      clearTimeout(timer);
      timer = null;
      if (!res.ok) {
        let msg = `HTTP ${res.status}`;
        try {
          const d = await res.json();
          if (d && d.error) msg = d.error;
        } catch {}
        throw new Error(msg);
      }
      const blob = await res.blob();
      audioUrl = URL.createObjectURL(blob);
      if (window.__tqTtsCache.size > 20) {
        const oldK = window.__tqTtsCache.keys().next().value;
        URL.revokeObjectURL(window.__tqTtsCache.get(oldK));
        window.__tqTtsCache.delete(oldK);
      }
      window.__tqTtsCache.set(cacheKey, audioUrl);
    }
    if (activeSpeakBtn !== btn) return;
    window.__tqTtsAbort = null;
    const audio = new Audio(audioUrl);
    window.__tqAudio = audio;
    btn.classList.remove("loading");
    btn.classList.add("speaking");
    btn.textContent = "Stop";
    audio.onended = () => { if (activeSpeakBtn === btn) stopSpeaking(); };
    audio.onerror = () => { if (activeSpeakBtn === btn) stopSpeaking(); };
    await audio.play();
  } catch (err) {
    if (timer) clearTimeout(timer);
    console.warn("Torque TTS error:", err);
    if (err && err.name === "AbortError" && !String(err.message || "").includes("timed out")) return;
    if (activeSpeakBtn === btn) {
      stopSpeaking();
      const shortMsg = String((err && err.message) || "Audio failed").slice(0, 120);
      btn.title = shortMsg;
      btn.textContent = "Audio failed";
      btn.classList.add("audio-err");
      setTimeout(() => {
        if (btn.textContent === "Audio failed") {
          btn.textContent = "Listen";
          btn.classList.remove("audio-err");
          btn.title = "";
        }
      }, 4000);
    }
  }
}

window.addEventListener("beforeunload", stopSpeaking);

function getSelectedStyle() {
  const [mode, language] = (styleSelect ? styleSelect.value : "simple:en").split(":");
  return { mode: mode || "simple", language: language || "en" };
}

function getSelectedScope() {
  return scopeSelect ? scopeSelect.value : "all";
}

function setPdfStatus(msg, isError = false) {
  if (!pdfUploadStatus) return;
  if (!msg) {
    pdfUploadStatus.hidden = true;
    pdfUploadStatus.textContent = "";
    pdfUploadStatus.className = "pdf-upload-status";
    return;
  }
  pdfUploadStatus.hidden = false;
  pdfUploadStatus.textContent = msg;
  pdfUploadStatus.className = isError ? "pdf-upload-status error" : "pdf-upload-status";
}

function renderActivePdfChip() {
  if (!pdfChipBar) return;
  if (!activePdf) {
    pdfChipBar.hidden = true;
    input.placeholder = "Ask a question or upload a PDF notice (e.g. What are the daily working hour limits above and below ground?)";
    return;
  }
  pdfChipName.textContent = activePdf.filename;
  pdfChipMeta.textContent = `${activePdf.pageCount} page${activePdf.pageCount === 1 ? "" : "s"}`;
  pdfChipBar.hidden = false;
  input.placeholder = `Ask a doubt about ${activePdf.filename}, or click Summarize simply...`;
}

async function clearActivePdf(notifyServer = true) {
  const prevId = activePdf?.docId;
  activePdf = null;
  if (pdfUploadInput) pdfUploadInput.value = "";
  renderActivePdfChip();
  setPdfStatus("");
  if (notifyServer && prevId) {
    fetch(`/api/upload-pdf/${encodeURIComponent(prevId)}`, { method: "DELETE" }).catch(() => {});
  }
}

if (pdfUploadBtn && pdfUploadInput) {
  pdfUploadBtn.addEventListener("click", () => pdfUploadInput.click());
  pdfUploadInput.addEventListener("change", async () => {
    const file = pdfUploadInput.files && pdfUploadInput.files[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setPdfStatus("Please choose a valid .pdf file.", true);
      return;
    }
    pdfUploadBtn.disabled = true;
    setPdfStatus(`Reading ${file.name}...`);
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch("/api/upload-pdf", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) {
        setPdfStatus(data.error || "Could not read this PDF.", true);
      } else {
        if (activePdf?.docId) {
          fetch(`/api/upload-pdf/${encodeURIComponent(activePdf.docId)}`, { method: "DELETE" }).catch(() => {});
        }
        activePdf = { docId: data.docId, filename: data.filename, pageCount: data.pageCount };
        renderActivePdfChip();
        setPdfStatus("");
        input.focus();
      }
    } catch {
      setPdfStatus("Upload failed. Please try again.", true);
    } finally {
      pdfUploadBtn.disabled = false;
      pdfUploadInput.value = "";
    }
  });
}

if (pdfRemoveBtn) pdfRemoveBtn.addEventListener("click", () => clearActivePdf(true));
if (pdfSummarizeBtn) pdfSummarizeBtn.addEventListener("click", () => {
  if (activePdf) submitQuestion(`Summarize ${activePdf.filename} in simple terms`, "summarize");
});
if (pdfCompareBtn) pdfCompareBtn.addEventListener("click", () => {
  if (activePdf) submitQuestion(`Compare ${activePdf.filename} with official Indian mining laws`, "compare");
});

function openOverlay(panel, backdrop, focusTarget) {
  if (!panel || !backdrop) return;
  lastFocusedEl = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  backdrop.hidden = false;
  panel.hidden = false;
  requestAnimationFrame(() => requestAnimationFrame(() => {
    backdrop.classList.add("is-open");
    panel.classList.add("is-open");
    if (focusTarget) focusTarget.focus();
  }));
}

function closeOverlay(panel, backdrop) {
  if (!panel || !backdrop || panel.hidden) return;
  backdrop.classList.remove("is-open");
  panel.classList.remove("is-open");
  setTimeout(() => {
    panel.hidden = true;
    backdrop.hidden = true;
    if (lastFocusedEl && typeof lastFocusedEl.focus === "function") {
      lastFocusedEl.focus();
      lastFocusedEl = null;
    }
  }, 220);
}

document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (excerptModal && !excerptModal.hidden) closeOverlay(excerptModal, excerptBackdrop);
  else if (teamModal && !teamModal.hidden) closeOverlay(teamModal, teamBackdrop);
  else if (historyDrawer && !historyDrawer.hidden) closeOverlay(historyDrawer, historyBackdrop);
});

function resetChat() {
  stopSpeaking();
  chatThread.innerHTML = "";
  chatThread.hidden = true;
  landingBlocks.hidden = false;
  hero.classList.remove("compact");
  if (mainContainer) mainContainer.classList.remove("chat-mode");
  clearBtn.hidden = true;
  input.value = "";
  input.style.height = "auto";
  clearActivePdf(true);
  input.focus();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

newChatBtn.addEventListener("click", resetChat);
clearBtn.addEventListener("click", resetChat);

function enterChatMode() {
  landingBlocks.hidden = true;
  chatThread.hidden = false;
  hero.classList.add("compact");
  if (mainContainer) mainContainer.classList.add("chat-mode");
  clearBtn.hidden = false;
}

document.querySelectorAll(".starter-card").forEach((card) => {
  card.addEventListener("click", () => {
    const q = card.getAttribute("data-q");
    if (q) submitQuestion(q);
  });
});

input.addEventListener("input", () => {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 160) + "px";
});

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    form.requestSubmit();
  }
});

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const q = input.value.trim();
  if (q) submitQuestion(q, activePdf ? "qa" : "");
});

function appendInlineFormatted(parent, text, sourceMap, cardEl) {
  const pattern = /(\*\*[^*]+\*\*|\*[^*]+\*|\[\d+(?:\s*,\s*\d+)*\])/g;
  let lastIndex = 0;
  let match;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) parent.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      const strong = document.createElement("strong");
      strong.textContent = token.slice(2, -2);
      parent.appendChild(strong);
    } else if (token.startsWith("*") && token.endsWith("*")) {
      const em = document.createElement("em");
      em.textContent = token.slice(1, -1);
      parent.appendChild(em);
    } else if (token.startsWith("[") && token.endsWith("]")) {
      const nums = token.slice(1, -1).split(",").map((s) => Number.parseInt(s.trim(), 10)).filter((n) => !Number.isNaN(n));
      if (!nums.some((n) => sourceMap.has(n))) {
        parent.appendChild(document.createTextNode(token));
      } else {
        nums.forEach((n) => {
          const src = sourceMap.get(n);
          if (!src) { parent.appendChild(document.createTextNode(`[${n}]`)); return; }
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "inline-cite";
          btn.textContent = `[${n}]`;
          btn.title = `View source [${n}]: ${src.title}`;
          btn.addEventListener("click", () => {
            const pill = cardEl.querySelector(`.source-pill[data-source-index="${n}"]`);
            if (pill) {
              pill.scrollIntoView({ behavior: "smooth", block: "nearest" });
              pill.classList.add("source-highlight");
              setTimeout(() => pill.classList.remove("source-highlight"), 1400);
            }
            if (src.version && /^https?:\/\//i.test(src.version)) {
              const link = pill?.querySelector("a");
              if (link) link.focus();
            } else if (!src.isPdf && (src.doc || src.title)) {
              openExcerptModal(src.doc || src.title, src.page || "1", src.title);
            }
          });
          parent.appendChild(btn);
        });
      }
    }
    lastIndex = pattern.lastIndex;
  }
  if (lastIndex < text.length) parent.appendChild(document.createTextNode(text.slice(lastIndex)));
}

function renderFormattedBody(container, rawText, sources, cardEl) {
  const sourceMap = new Map();
  if (Array.isArray(sources)) sources.forEach((s) => sourceMap.set(Number(s.index), s));
  let listEl = null;
  String(rawText || "").split(/\r?\n/).forEach((line) => {
    const trimmed = line.trim();
    if (!trimmed) { listEl = null; return; }
    if (/^\*Note:.*\*$/i.test(trimmed)) {
      listEl = null;
      const note = document.createElement("div");
      note.className = "online-note";
      note.textContent = trimmed.slice(1, -1);
      container.appendChild(note);
      return;
    }
    const headingMatch = trimmed.match(/^(?:#{1,3}\s+(.+)|\*\*([^*]+)\*\*:?)$/);
    if (headingMatch) {
      listEl = null;
      const h = document.createElement("div");
      h.className = "msg-section-heading";
      h.textContent = (headingMatch[1] || headingMatch[2]).trim();
      container.appendChild(h);
      return;
    }
    const bulletMatch = trimmed.match(/^[-*]\s+(.+)$/);
    if (bulletMatch) {
      if (!listEl) {
        listEl = document.createElement("ul");
        listEl.className = "msg-list";
        container.appendChild(listEl);
      }
      const li = document.createElement("li");
      appendInlineFormatted(li, bulletMatch[1], sourceMap, cardEl);
      listEl.appendChild(li);
      return;
    }
    listEl = null;
    const p = document.createElement("p");
    appendInlineFormatted(p, trimmed, sourceMap, cardEl);
    container.appendChild(p);
  });
}

function appendUserCard(text) {
  const card = document.createElement("article");
  card.className = "card-chai msg-card user";
  const head = document.createElement("div");
  head.className = "msg-head";
  const role = document.createElement("span");
  role.className = "msg-role";
  role.textContent = "Your Question";
  head.appendChild(role);
  const body = document.createElement("div");
  body.className = "msg-body";
  const p = document.createElement("p");
  p.textContent = text;
  body.appendChild(p);
  card.append(head, body);
  chatThread.appendChild(card);
  card.scrollIntoView({ behavior: "smooth", block: "end" });
}

function appendThinkingCard(statusText) {
  const card = document.createElement("article");
  card.className = "card-chai msg-card";
  const head = document.createElement("div");
  head.className = "msg-head";
  const role = document.createElement("span");
  role.className = "msg-role torque";
  role.textContent = "Torque";
  head.appendChild(role);
  const wrap = document.createElement("div");
  wrap.className = "thinking-wrap";
  const row = document.createElement("div");
  row.className = "thinking-row";
  const spinner = document.createElement("span");
  spinner.className = "spinner";
  const label = document.createElement("span");
  label.textContent = statusText || "Searching 4,706 indexed Indian mining law excerpts...";
  row.append(spinner, label);
  const skeleton = document.createElement("div");
  skeleton.className = "skeleton-lines";
  ["w-92", "w-78", "w-54"].forEach((w) => {
    const bar = document.createElement("span");
    bar.className = `skeleton-bar ${w}`;
    skeleton.appendChild(bar);
  });
  wrap.append(row, skeleton);
  card.append(head, wrap);
  chatThread.appendChild(card);
  card.scrollIntoView({ behavior: "smooth", block: "end" });
  return card;
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { return false; }
}

function fillBotCard(card, answerText, sources, isError = false, retryQuestion = "", language = "en", retryAction = "") {
  card.innerHTML = "";
  const head = document.createElement("div");
  head.className = "msg-head";
  const role = document.createElement("span");
  role.className = "msg-role torque";
  role.textContent = "Torque";
  const actions = document.createElement("div");
  actions.className = "msg-actions";

  if (!isError && answerText) {
    const listenBtn = document.createElement("button");
      listenBtn.type = "button";
      listenBtn.className = "msg-action-btn";
      listenBtn.textContent = "Listen";
      listenBtn.addEventListener("click", () => toggleSpeak(answerText, language, listenBtn));
      actions.appendChild(listenBtn);
    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "msg-action-btn";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", async () => {
      const ok = await copyText(answerText);
      copyBtn.textContent = ok ? "Copied" : "Copy failed";
      copyBtn.classList.toggle("copied", ok);
      setTimeout(() => { copyBtn.textContent = "Copy"; copyBtn.classList.remove("copied"); }, 1800);
    });
    actions.appendChild(copyBtn);
  }

  if (isError && retryQuestion) {
    const retryBtn = document.createElement("button");
    retryBtn.type = "button";
    retryBtn.className = "msg-action-btn";
    retryBtn.textContent = "Retry";
    retryBtn.addEventListener("click", () => submitQuestion(retryQuestion, retryAction));
    actions.appendChild(retryBtn);
  }

  head.append(role, actions);
  const body = document.createElement("div");
  body.className = isError ? "msg-body error" : "msg-body";
  if (isError) {
    const p = document.createElement("p");
    p.textContent = answerText;
    body.appendChild(p);
  } else {
    renderFormattedBody(body, answerText, sources, card);
  }
  card.append(head, body);

  if (!isError && Array.isArray(sources) && sources.length > 0) {
    const box = document.createElement("div");
    box.className = "sources-box";
    const title = document.createElement("div");
    title.className = "sources-title";
    title.textContent = "Sources cited";
    const list = document.createElement("ul");
    list.className = "source-list";
    sources.forEach((s) => {
      const li = document.createElement("li");
      li.dataset.sourceIndex = String(s.index);
      const isWebUrl = Boolean(s.version && /^https?:\/\//i.test(s.version));
      const isWeb = isWebUrl || s.page === "Web";
      const isPdf = Boolean(s.isPdf || s.version === "Uploaded PDF");
      li.className = isPdf ? "source-pill pdf-source" : isWeb ? "source-pill" : "source-pill clickable-source";
      const num = document.createElement("span");
      num.className = "source-num";
      num.textContent = `[${s.index}]`;
      const name = document.createElement(isWebUrl ? "a" : "span");
      name.className = "source-name";
      name.textContent = s.title;
      if (isWebUrl) {
        name.href = s.version;
        name.target = "_blank";
        name.rel = "noopener noreferrer";
        name.style.color = "inherit";
        name.style.textDecoration = "underline";
        name.style.textUnderlineOffset = "2px";
      }
      const meta = document.createElement("span");
      meta.className = "source-meta";
      const parts = [];
      if (isWebUrl) {
        try { parts.push(new URL(s.version).hostname.replace(/^www\./, "")); } catch { parts.push("Online link"); }
        parts.push("Online source");
      } else if (isWeb) {
        parts.push("Online source");
      } else {
        if (s.version) parts.push(s.version);
        if (s.page) parts.push(`p. ${s.page}`);
      }
      meta.textContent = parts.join(" · ");
      li.append(num, name, meta);
      if (!isWeb && !isPdf) {
        li.setAttribute("role", "button");
        li.setAttribute("tabindex", "0");
        li.dataset.doc = s.doc || "";
        li.dataset.page = String(s.page || "1");
        const cue = document.createElement("span");
        cue.className = "source-view-cue";
        cue.textContent = "View text →";
        li.appendChild(cue);
        const open = () => openExcerptModal(s.doc || s.title, s.page || "1", s.title);
        li.addEventListener("click", open);
        li.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); }
        });
      }
      list.appendChild(li);
    });
    box.append(title, list);
    card.appendChild(box);
  }
  card.scrollIntoView({ behavior: "smooth", block: "end" });
}

async function submitQuestion(question, pdfAction = "") {
  stopSpeaking();
  enterChatMode();
  input.value = "";
  input.style.height = "auto";
  sendBtn.disabled = true;
  const { mode, language } = getSelectedStyle();
  const scope = getSelectedScope();
  const statusText = activePdf
    ? pdfAction === "summarize"
      ? `Simplifying ${activePdf.filename}...`
      : pdfAction === "compare"
        ? `Comparing ${activePdf.filename} against official mining laws...`
        : `Reading ${activePdf.filename} and official mining laws...`
    : scope !== "all"
      ? "Searching selected mining law scope..."
      : "Searching 4,706 indexed Indian mining law excerpts...";
  appendUserCard(question);
  const botCard = appendThinkingCard(statusText);
  try {
    const res = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        mode,
        language,
        scope,
        ...(activePdf ? { pdfId: activePdf.docId, pdfAction: pdfAction || "qa" } : {}),
      }),
    });
    const data = await res.json();
    if (!res.ok) fillBotCard(botCard, data.error || "Request failed.", [], true, question, language, pdfAction);
    else { fillBotCard(botCard, data.answer, data.sources || [], false, "", data.language || language); loadHistory(); }
  } catch {
    fillBotCard(botCard, "Torque is temporarily unavailable — please wait a moment and try again.", [], true, question, language, pdfAction);
  } finally {
    sendBtn.disabled = false;
    input.focus();
  }
}

function openDrawer() { openOverlay(historyDrawer, historyBackdrop, closeDrawerBtn); loadHistory(); }
function closeDrawer() { closeOverlay(historyDrawer, historyBackdrop); }
historyBtn.addEventListener("click", openDrawer);
closeDrawerBtn.addEventListener("click", closeDrawer);
historyBackdrop.addEventListener("click", closeDrawer);
clearHistoryBtn.addEventListener("click", async () => { await fetch("/history", { method: "DELETE" }); loadHistory(); });

function formatTimestamp(iso) {
  try { return new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }); }
  catch { return iso; }
}

function openHistoryEntry(item) {
  stopSpeaking();
  enterChatMode();
  chatThread.innerHTML = "";
  appendUserCard(item.question);
  const botCard = document.createElement("article");
  botCard.className = "card-chai msg-card";
  chatThread.appendChild(botCard);
  fillBotCard(botCard, item.answer, item.sources || [], false, "", item.language || "en");
  closeDrawer();
}

async function loadHistory() {
  try {
    const res = await fetch("/history");
    const data = await res.json();
    const items = data.items || [];
    historyCount.textContent = String(items.length);
    historyCount.hidden = items.length === 0;
    clearHistoryBtn.hidden = items.length === 0;
    historyList.innerHTML = "";
    if (items.length === 0) {
      const empty = document.createElement("p");
      empty.className = "history-empty";
      empty.textContent = "No saved questions yet. Ask Torque anything to start building history.";
      historyList.appendChild(empty);
      return;
    }
    items.forEach((item) => {
      const row = document.createElement("div");
      row.className = "card-chai history-item";
      const openBtn = document.createElement("button");
      openBtn.type = "button";
      openBtn.className = "history-open";
      openBtn.addEventListener("click", () => openHistoryEntry(item));
      const q = document.createElement("span");
      q.className = "history-q";
      q.textContent = item.question;
      const meta = document.createElement("span");
      meta.className = "history-meta";
      const srcCount = (item.sources || []).length;
      meta.textContent = `${formatTimestamp(item.created_at)} · ${srcCount} source${srcCount === 1 ? "" : "s"}`;
      openBtn.append(q, meta);
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "history-del";
      delBtn.title = "Delete entry";
      delBtn.setAttribute("aria-label", "Delete history entry");
      delBtn.textContent = "×";
      delBtn.addEventListener("click", async () => { await fetch(`/history/${item.id}`, { method: "DELETE" }); loadHistory(); });
      row.append(openBtn, delBtn);
      historyList.appendChild(row);
    });
  } catch (err) {
    console.error("Failed to load history:", err);
  }
}

loadHistory();

(function () {
  const triggers = [document.getElementById("team-btn"), ...document.querySelectorAll(".team-trigger")].filter(Boolean);
  if (!teamModal || !teamBackdrop) return;
  triggers.forEach((el) => el.addEventListener("click", () => openOverlay(teamModal, teamBackdrop, closeTeamBtn)));
  if (closeTeamBtn) closeTeamBtn.addEventListener("click", () => closeOverlay(teamModal, teamBackdrop));
  teamBackdrop.addEventListener("click", () => closeOverlay(teamModal, teamBackdrop));
})();

async function openExcerptModal(doc, page, fallbackTitle) {
  if (!excerptModal || !excerptBackdrop) return;
  excerptTitleEl.textContent = fallbackTitle || "Statutory Text Preview";
  excerptSubEl.textContent = `Loading official excerpt · Page ${page}...`;
  excerptBodyEl.textContent = "Loading official statutory excerpt...";
  openOverlay(excerptModal, excerptBackdrop, closeExcerptBtn);
  try {
    const res = await fetch(`/api/chunk?doc=${encodeURIComponent(doc)}&page=${encodeURIComponent(page)}`);
    if (!res.ok) throw new Error("Failed to load chunk");
    const data = await res.json();
    excerptTitleEl.textContent = data.title;
    excerptSubEl.textContent = `Official Government Excerpt · Page ${data.page}`;
    excerptBodyEl.textContent = data.text;
  } catch {
    excerptSubEl.textContent = "Could not load excerpt";
    excerptBodyEl.textContent = "Could not load official excerpt from database.";
  }
}

if (closeExcerptBtn) closeExcerptBtn.addEventListener("click", () => closeOverlay(excerptModal, excerptBackdrop));
if (excerptBackdrop) excerptBackdrop.addEventListener("click", () => closeOverlay(excerptModal, excerptBackdrop));

// === Torque v2: Laws Library Drawer, Follow-Ups & vs. OSH Code ===
(function () {
  const lawsBtn = document.getElementById("laws-btn");
  const lawsBackdrop = document.getElementById("laws-backdrop");
  const lawsDrawer = document.getElementById("laws-drawer");
  const closeLawsBtn = document.getElementById("close-laws-btn");
  const lawsSearchInput = document.getElementById("laws-search-input");
  const lawsFilterChip = document.getElementById("laws-filter-chip");
  const lawsFilterLabel = document.getElementById("laws-filter-label");
  const lawsFilterClear = document.getElementById("laws-filter-clear");
  const lawsDrawerBody = document.getElementById("laws-drawer-body");
  let cachedLaws = null;
  let activeLawFilter = null;
  let searchTimer = null;

  function renderFilterChip() {
    if (!lawsFilterChip || !lawsFilterLabel) return;
    if (!activeLawFilter) {
      lawsFilterChip.hidden = true;
      lawsFilterLabel.textContent = "";
      return;
    }
    lawsFilterLabel.textContent = `Filtered: ${activeLawFilter.title}`;
    lawsFilterChip.hidden = false;
  }

  function renderLawsList(laws) {
    if (!lawsDrawerBody) return;
    lawsDrawerBody.innerHTML = "";
    const metaLine = document.createElement("div");
    metaLine.className = "laws-section-meta";
    metaLine.textContent = `${laws.length} indexed laws · tap any law to search inside it`;
    lawsDrawerBody.appendChild(metaLine);
    laws.forEach((law) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "card-chai law-lib-card";
      const top = document.createElement("div");
      top.className = "law-lib-top";
      const t = document.createElement("span");
      t.className = "law-lib-title";
      t.textContent = law.title;
      const cue = document.createElement("span");
      cue.className = "law-lib-cue";
      cue.textContent = "Search →";
      top.append(t, cue);
      const meta = document.createElement("span");
      meta.className = "law-lib-meta";
      meta.textContent = `${law.version} · ${law.chunks} excerpts · ${law.size_kb} KB`;
      btn.append(top, meta);
      btn.addEventListener("click", () => {
        activeLawFilter = { doc: law.doc, title: law.title };
        renderFilterChip();
        if (lawsSearchInput) {
          lawsSearchInput.placeholder = `Search inside ${law.title}...`;
          lawsSearchInput.focus();
          if (lawsSearchInput.value.trim()) runSearch(lawsSearchInput.value.trim());
          else {
            lawsDrawerBody.innerHTML = "";
            const hint = document.createElement("p");
            hint.className = "history-empty";
            hint.textContent = `Type a keyword above to search inside ${law.title}.`;
            lawsDrawerBody.appendChild(hint);
          }
        }
      });
      lawsDrawerBody.appendChild(btn);
    });
  }

  function renderResults(results, q) {
    if (!lawsDrawerBody) return;
    lawsDrawerBody.innerHTML = "";
    if (!results.length) {
      const empty = document.createElement("p");
      empty.className = "history-empty";
      empty.textContent = `No exact matches for "${q}".`;
      lawsDrawerBody.appendChild(empty);
      return;
    }
    const metaLine = document.createElement("div");
    metaLine.className = "laws-section-meta";
    metaLine.textContent = `${results.length} matching excerpt${results.length === 1 ? "" : "s"} · tap to read full text`;
    lawsDrawerBody.appendChild(metaLine);
    results.forEach((hit) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "card-chai search-hit-card";
      const top = document.createElement("div");
      top.className = "search-hit-top";
      const t = document.createElement("span");
      t.className = "search-hit-title";
      t.textContent = hit.title;
      const cue = document.createElement("span");
      cue.className = "law-lib-cue";
      cue.textContent = `p. ${hit.page} →`;
      top.append(t, cue);
      const meta = document.createElement("span");
      meta.className = "search-hit-meta";
      meta.textContent = hit.version || "";
      const sn = document.createElement("p");
      sn.className = "search-hit-snippet";
      sn.textContent = hit.snippet || "";
      btn.append(top, meta, sn);
      btn.addEventListener("click", () => openExcerptModal(hit.doc, hit.page, hit.title));
      lawsDrawerBody.appendChild(btn);
    });
  }

  async function ensureLaws() {
    if (cachedLaws) { renderLawsList(cachedLaws); return; }
    if (!lawsDrawerBody) return;
    lawsDrawerBody.innerHTML = '<p class="history-empty">Loading indexed laws...</p>';
    try {
      const res = await fetch("/api/laws");
      const data = await res.json();
      cachedLaws = data.laws || [];
      renderLawsList(cachedLaws);
    } catch {
      lawsDrawerBody.innerHTML = '<p class="history-empty">Could not load Laws Library.</p>';
    }
  }

  async function runSearch(q) {
    if (!q) { renderFilterChip(); ensureLaws(); return; }
    lawsDrawerBody.innerHTML = `<p class="history-empty">Searching "${q}"...</p>`;
    try {
      const p = new URLSearchParams({ q });
      if (activeLawFilter?.doc) p.set("doc", activeLawFilter.doc);
      const res = await fetch(`/api/search?${p.toString()}`);
      const data = await res.json();
      if (lawsSearchInput && lawsSearchInput.value.trim() !== q) return;
      renderResults(data.results || [], q);
    } catch {
      lawsDrawerBody.innerHTML = '<p class="history-empty">Search failed. Please try again.</p>';
    }
  }

  if (lawsBtn && lawsDrawer && lawsBackdrop) {
    lawsBtn.addEventListener("click", () => {
      openOverlay(lawsDrawer, lawsBackdrop, lawsSearchInput || closeLawsBtn);
      renderFilterChip();
      const q = lawsSearchInput ? lawsSearchInput.value.trim() : "";
      if (q) runSearch(q); else ensureLaws();
    });
    if (closeLawsBtn) closeLawsBtn.addEventListener("click", () => closeOverlay(lawsDrawer, lawsBackdrop));
    lawsBackdrop.addEventListener("click", () => closeOverlay(lawsDrawer, lawsBackdrop));
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !lawsDrawer.hidden && (!excerptModal || excerptModal.hidden) && (!teamModal || teamModal.hidden)) {
        closeOverlay(lawsDrawer, lawsBackdrop);
      }
    });
  }
  if (lawsFilterClear) {
    lawsFilterClear.addEventListener("click", () => {
      activeLawFilter = null;
      renderFilterChip();
      if (lawsSearchInput) {
        lawsSearchInput.placeholder = "Search exact statute text (e.g. creche, overtime, 18 years)...";
        const q = lawsSearchInput.value.trim();
        if (q) runSearch(q); else ensureLaws();
        lawsSearchInput.focus();
      }
    });
  }
  if (lawsSearchInput) {
    lawsSearchInput.addEventListener("input", () => {
      clearTimeout(searchTimer);
      const q = lawsSearchInput.value.trim();
      searchTimer = setTimeout(() => runSearch(q), 200);
    });
  }

  // Wrap fetch("/ask") transparently to add follow-up chips + vs. OSH Code button
  const origFetch = window.fetch.bind(window);
  let lastQuestion = "";

  window.fetch = async function (url, opts) {
    if (url === "/ask" && opts && typeof opts.body === "string") {
      try {
        const body = JSON.parse(opts.body);
        lastQuestion = body.question || "";
      } catch {}
      const res = await origFetch(url, opts);
      try {
        const clone = res.clone();
        const data = await clone.json();
        if (res.ok && data && !data.error) {
          const capturedQ = lastQuestion;
          setTimeout(() => {
            const cards = document.querySelectorAll("#chat-thread .msg-card:not(.user)");
            const card = cards[cards.length - 1];
            if (!card || card.dataset.tqEnhanced === "1") return;
            card.dataset.tqEnhanced = "1";
            const actions = card.querySelector(".msg-actions");

            if (Array.isArray(data.followups) && data.followups.length > 0) {
              const bar = document.createElement("div");
              bar.className = "followup-bar";
              const label = document.createElement("div");
              label.className = "followup-label";
              label.textContent = "Suggested follow-ups";
              const chips = document.createElement("div");
              chips.className = "followup-chips";
              data.followups.forEach((fq) => {
                const chip = document.createElement("button");
                chip.type = "button";
                chip.className = "followup-chip";
                chip.textContent = fq;
                chip.addEventListener("click", () => submitQuestion(fq));
                chips.appendChild(chip);
              });
              bar.append(label, chips);
              card.appendChild(bar);
              card.scrollIntoView({ behavior: "smooth", block: "end" });
            }
          }, 60);
        }
      } catch {}
      return res;
    }
    return origFetch(url, opts);
  };
})();

// === Torque Scenario Advisor (Auto-Detected) ===
(function () {
  const SCENARIO_RX = /\b(?:what\s+(?:should|must)\s+(?:i|we|they|he|she|the\s+manager|the\s+owner|the\s+supervisor|someone)\s+do|what\s+steps\s+(?:should|must)|how\s+to\s+handle|in\s+case\s+of|suppose\s+|imagine\s+|if\s+a\s+(?:worker|miner|person|contractor|shot|fire|gas|roof|mine|machine)|a\s+(?:worker|miner|contractor|person|supervisor|shift)\s+(?:was|is|got|has|suffered|fell|died|injured|trapped|forced|asked|refused)|(?:accident|injury|fatality|collapse|roof\s+fall|misfire|gas\s+leak|methane\s+(?:is\s+)?detected|fire\s+broke|flood(?:ed|ing)|explosion|emergency)\b|who\s+(?:should|must)\s+be\s+notified\s+(?:immediately|now|first)|asking\s+workers\s+to\s+work|forced\s+overtime|forcing\s+(?:us|workers|miners))\b/i;
  const qInput = document.getElementById("question-input");
  if (qInput) {
    qInput.placeholder = "Ask a question, describe an incident, or upload a mining PDF notice...";
  }
  const prevFetch = window.fetch.bind(window);
  window.fetch = async function (url, opts) {
    if (url === "/ask" && opts && typeof opts.body === "string") {
      try {
        const body = JSON.parse(opts.body);
        const q = String(body.question || "");
        if (!body.pdfId && SCENARIO_RX.test(q)) {
          const res = await prevFetch("/api/scenario", opts);
          if (res.ok) {
            setTimeout(() => {
              const cards = document.querySelectorAll("#chat-thread .msg-card:not(.user)");
              const card = cards[cards.length - 1];
              const role = card && card.querySelector(".msg-role");
              if (role && !card.querySelector(".msg-mode-tag")) {
                const tag = document.createElement("span");
                tag.className = "msg-mode-tag";
                tag.textContent = "Scenario Advisor";
                role.after(tag);
              }
            }, 80);
          }
          return res;
        }
      } catch {}
    }
    return prevFetch(url, opts);
  };
})();

// === Animated Movable Mine Worker Mascot ===
(function () {
  function initMinerMascot() {
    const widget = document.getElementById("miner-widget");
    const avatar = document.getElementById("miner-avatar");
    const bubble = document.getElementById("miner-bubble");
    const bubbleText = document.getElementById("miner-bubble-text");
    const pupils = document.getElementById("miner-pupils");
    const hideBtn = document.getElementById("miner-hide-btn");
    const restoreBtn = document.getElementById("miner-restore-btn");
    if (!widget || !avatar || widget.dataset.minerReady === "1") return;
    widget.dataset.minerReady = "1";

    const TIPS = [
      "Hi! I'm Torque Miner — ask me any Indian mining law!",
      "Upload a mining PDF circular and I'll explain it simply!",
      "Describe an incident — I'll auto-build an action playbook!",
      "Need Hindi or Kannada? Switch the language dropdown!",
      "Tap Laws in the top bar to search all 14 statutes instantly!",
      "Drag me anywhere on the screen!",
    ];
    let tipIdx = 0;
    let bubbleTimer = null;

    function showBubble(text, ms = 4200) {
      if (!bubble || !bubbleText) return;
      bubbleText.textContent = text;
      bubble.classList.add("is-visible");
      clearTimeout(bubbleTimer);
      bubbleTimer = setTimeout(() => bubble.classList.remove("is-visible"), ms);
    }

    setTimeout(() => showBubble(TIPS[0], 5000), 650);

    if (pupils) {
      window.addEventListener("pointermove", (e) => {
        const rect = avatar.getBoundingClientRect();
        const dx = e.clientX - (rect.left + rect.width / 2);
        const dy = e.clientY - (rect.top + rect.height / 2);
        const dist = Math.hypot(dx, dy) || 1;
        const maxMove = 2.4;
        const tx = (dx / dist) * Math.min(maxMove, dist / 60);
        const ty = (dy / dist) * Math.min(maxMove, dist / 60);
        pupils.setAttribute("transform", `translate(${tx.toFixed(2)}, ${ty.toFixed(2)})`);
      }, { passive: true });
    }

    let dragging = false, moved = false, startX = 0, startY = 0, origLeft = 0, origTop = 0;

    avatar.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 && e.pointerType === "mouse") return;
      e.preventDefault();
      dragging = true;
      moved = false;
      const rect = widget.getBoundingClientRect();
      startX = e.clientX;
      startY = e.clientY;
      origLeft = rect.left;
      origTop = rect.top;
      widget.style.left = `${origLeft}px`;
      widget.style.top = `${origTop}px`;
      widget.style.bottom = "auto";
      widget.style.right = "auto";
      widget.classList.add("is-dragging");
      try { avatar.setPointerCapture(e.pointerId); } catch {}
    });

    window.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      const dx = e.clientX - startX;
      const dy = e.clientY - startY;
      if (Math.hypot(dx, dy) > 4) moved = true;
      const maxL = Math.max(8, window.innerWidth - widget.offsetWidth - 8);
      const maxT = Math.max(8, window.innerHeight - widget.offsetHeight - 8);
      widget.style.left = `${Math.min(maxL, Math.max(8, origLeft + dx))}px`;
      widget.style.top = `${Math.min(maxT, Math.max(8, origTop + dy))}px`;
    });

    function endDrag() {
      if (!dragging) return;
      dragging = false;
      widget.classList.remove("is-dragging");
      if (!moved) {
        tipIdx = (tipIdx + 1) % TIPS.length;
        showBubble(TIPS[tipIdx], 4200);
      }
    }

    window.addEventListener("pointerup", endDrag);
    window.addEventListener("pointercancel", endDrag);

    if (hideBtn && restoreBtn) {
      hideBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        widget.hidden = true;
        restoreBtn.hidden = false;
      });
      restoreBtn.addEventListener("click", () => {
        widget.hidden = false;
        restoreBtn.hidden = true;
        showBubble("I'm back! Need help with a law?", 3200);
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initMinerMascot, { once: true });
  } else {
    initMinerMascot();
  }
})();
