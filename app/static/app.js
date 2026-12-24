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

window.addEventListener(
  "scroll",
  () => {
    navbar.classList.toggle("scrolled", window.scrollY > 8);
  },
  { passive: true }
);

themeToggle.addEventListener("click", () => {
  const isDark = document.documentElement.classList.toggle("dark");
  localStorage.setItem("torque-theme", isDark ? "dark" : "light");
});

function openOverlay(panel, backdrop, focusTarget) {
  if (!panel || !backdrop) return;
  lastFocusedEl = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  backdrop.hidden = false;
  panel.hidden = false;
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      backdrop.classList.add("is-open");
      panel.classList.add("is-open");
      if (focusTarget) focusTarget.focus();
    });
  });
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
  if (excerptModal && !excerptModal.hidden) {
    closeOverlay(excerptModal, excerptBackdrop);
  } else if (teamModal && !teamModal.hidden) {
    closeOverlay(teamModal, teamBackdrop);
  } else if (historyDrawer && !historyDrawer.hidden) {
    closeOverlay(historyDrawer, historyBackdrop);
  }
});

function resetChat() {
  chatThread.innerHTML = "";
  chatThread.hidden = true;
  landingBlocks.hidden = false;
  hero.classList.remove("compact");
  if (mainContainer) mainContainer.classList.remove("chat-mode");
  clearBtn.hidden = true;
  input.value = "";
  input.style.height = "auto";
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
  if (q) submitQuestion(q);
});

function appendInlineFormatted(parent, text, sourceMap, cardEl) {
  const pattern = /(\*\*[^*]+\*\*|\*[^*]+\*|\[\d+(?:\s*,\s*\d+)*\])/g;
  let lastIndex = 0;
  let match;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parent.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
    }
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
      const nums = token
        .slice(1, -1)
        .split(",")
        .map((s) => Number.parseInt(s.trim(), 10))
        .filter((n) => !Number.isNaN(n));

      const hasKnown = nums.some((n) => sourceMap.has(n));
      if (!hasKnown) {
        parent.appendChild(document.createTextNode(token));
      } else {
        nums.forEach((n) => {
          const src = sourceMap.get(n);
          if (!src) {
            parent.appendChild(document.createTextNode(`[${n}]`));
            return;
          }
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
            } else if (src.doc || src.title) {
              openExcerptModal(src.doc || src.title, src.page || "1", src.title);
            }
          });
          parent.appendChild(btn);
        });
      }
    }

    lastIndex = pattern.lastIndex;
  }

  if (lastIndex < text.length) {
    parent.appendChild(document.createTextNode(text.slice(lastIndex)));
  }
}

function renderFormattedBody(container, rawText, sources, cardEl) {
  const sourceMap = new Map();
  if (Array.isArray(sources)) {
    sources.forEach((s) => sourceMap.set(Number(s.index), s));
  }

  const lines = String(rawText || "").split(/\r?\n/);
  let listEl = null;

  lines.forEach((line) => {
    const trimmed = line.trim();
    if (!trimmed) {
      listEl = null;
      return;
    }

    if (/^\*Note:.*\*$/i.test(trimmed)) {
      listEl = null;
      const note = document.createElement("div");
      note.className = "online-note";
      note.textContent = trimmed.slice(1, -1);
      container.appendChild(note);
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

function appendThinkingCard() {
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
  label.textContent = "Searching 4,706 indexed Indian mining law excerpts...";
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
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

function fillBotCard(card, answerText, sources, isError = false, retryQuestion = "") {
  card.innerHTML = "";

  const head = document.createElement("div");
  head.className = "msg-head";

  const role = document.createElement("span");
  role.className = "msg-role torque";
  role.textContent = "Torque";

  const actions = document.createElement("div");
  actions.className = "msg-actions";

  if (!isError && answerText) {
    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "msg-action-btn";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", async () => {
      const ok = await copyText(answerText);
      copyBtn.textContent = ok ? "Copied" : "Copy failed";
      copyBtn.classList.toggle("copied", ok);
      setTimeout(() => {
        copyBtn.textContent = "Copy";
        copyBtn.classList.remove("copied");
      }, 1800);
    });
    actions.appendChild(copyBtn);
  }

  if (isError && retryQuestion) {
    const retryBtn = document.createElement("button");
    retryBtn.type = "button";
    retryBtn.className = "msg-action-btn";
    retryBtn.textContent = "Retry";
    retryBtn.addEventListener("click", () => {
      submitQuestion(retryQuestion);
    });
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

      li.className = isWeb ? "source-pill" : "source-pill clickable-source";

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
        try {
          parts.push(new URL(s.version).hostname.replace(/^www\./, ""));
        } catch {
          parts.push("Online link");
        }
        parts.push("Online source");
      } else if (isWeb) {
        parts.push("Online source");
      } else {
        if (s.version) parts.push(s.version);
        if (s.page) parts.push(`p. ${s.page}`);
      }
      meta.textContent = parts.join(" · ");

      li.append(num, name, meta);

      if (!isWeb) {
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
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            open();
          }
        });
      }

      list.appendChild(li);
    });

    box.append(title, list);
    card.appendChild(box);
  }

  card.scrollIntoView({ behavior: "smooth", block: "end" });
}

async function submitQuestion(question) {
  enterChatMode();
  input.value = "";
  input.style.height = "auto";
  sendBtn.disabled = true;

  appendUserCard(question);
  const botCard = appendThinkingCard();

  try {
    const res = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const data = await res.json();
    if (!res.ok) {
      fillBotCard(botCard, data.error || "Request failed.", [], true, question);
    } else {
      fillBotCard(botCard, data.answer, data.sources || []);
      loadHistory();
    }
  } catch {
    fillBotCard(
      botCard,
      "Torque is temporarily unavailable — please wait a moment and try again.",
      [],
      true,
      question
    );
  } finally {
    sendBtn.disabled = false;
    input.focus();
  }
}

function openDrawer() {
  openOverlay(historyDrawer, historyBackdrop, closeDrawerBtn);
  loadHistory();
}

function closeDrawer() {
  closeOverlay(historyDrawer, historyBackdrop);
}

historyBtn.addEventListener("click", openDrawer);
closeDrawerBtn.addEventListener("click", closeDrawer);
historyBackdrop.addEventListener("click", closeDrawer);

clearHistoryBtn.addEventListener("click", async () => {
  await fetch("/history", { method: "DELETE" });
  loadHistory();
});

function formatTimestamp(iso) {
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function openHistoryEntry(item) {
  enterChatMode();
  chatThread.innerHTML = "";
  appendUserCard(item.question);
  const botCard = document.createElement("article");
  botCard.className = "card-chai msg-card";
  chatThread.appendChild(botCard);
  fillBotCard(botCard, item.answer, item.sources || []);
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
      delBtn.addEventListener("click", async () => {
        await fetch(`/history/${item.id}`, { method: "DELETE" });
        loadHistory();
      });

      row.append(openBtn, delBtn);
      historyList.appendChild(row);
    });
  } catch (err) {
    console.error("Failed to load history:", err);
  }
}

loadHistory();

(function () {
  const triggers = [
    document.getElementById("team-btn"),
    ...document.querySelectorAll(".team-trigger"),
  ].filter(Boolean);

  if (!teamModal || !teamBackdrop) return;
  triggers.forEach((el) =>
    el.addEventListener("click", () => openOverlay(teamModal, teamBackdrop, closeTeamBtn))
  );
  if (closeTeamBtn) {
    closeTeamBtn.addEventListener("click", () => closeOverlay(teamModal, teamBackdrop));
  }
  teamBackdrop.addEventListener("click", () => closeOverlay(teamModal, teamBackdrop));
})();

async function openExcerptModal(doc, page, fallbackTitle) {
  if (!excerptModal || !excerptBackdrop) return;
  excerptTitleEl.textContent = fallbackTitle || "Statutory Text Preview";
  excerptSubEl.textContent = `Loading official excerpt · Page ${page}...`;
  excerptBodyEl.textContent = "Loading official statutory excerpt...";
  openOverlay(excerptModal, excerptBackdrop, closeExcerptBtn);

  try {
    const res = await fetch(
      `/api/chunk?doc=${encodeURIComponent(doc)}&page=${encodeURIComponent(page)}`
    );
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

if (closeExcerptBtn) {
  closeExcerptBtn.addEventListener("click", () => closeOverlay(excerptModal, excerptBackdrop));
}
if (excerptBackdrop) {
  excerptBackdrop.addEventListener("click", () => closeOverlay(excerptModal, excerptBackdrop));
}
