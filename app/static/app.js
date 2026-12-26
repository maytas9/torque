const navbar = document.getElementById("navbar");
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

window.addEventListener("scroll", () => {
  navbar.classList.toggle("scrolled", window.scrollY > 8);
}, { passive: true });

themeToggle.addEventListener("click", () => {
  const isDark = document.documentElement.classList.toggle("dark");
  localStorage.setItem("torque-theme", isDark ? "dark" : "light");
});

function resetChat() {
  chatThread.innerHTML = "";
  chatThread.hidden = true;
  landingBlocks.hidden = false;
  hero.classList.remove("compact");
  clearBtn.hidden = true;
  input.value = "";
  input.style.height = "auto";
  input.focus();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

newChatBtn.addEventListener("click", resetChat);
clearBtn.addEventListener("click", resetChat);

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

function enterChatMode() {
  landingBlocks.hidden = true;
  chatThread.hidden = false;
  hero.classList.add("compact");
  clearBtn.hidden = false;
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
  body.textContent = text;

  card.append(head, body);
  chatThread.appendChild(card);
  card.scrollIntoView({ behavior: "smooth", block: "nearest" });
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

  const row = document.createElement("div");
  row.className = "thinking-row";
  const spinner = document.createElement("span");
  spinner.className = "spinner";
  const label = document.createElement("span");
  label.textContent = "Searching indexed Indian mining laws...";
  row.append(spinner, label);

  card.append(head, row);
  chatThread.appendChild(card);
  card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  return card;
}

function fillBotCard(card, answerText, sources, isError = false) {
  card.innerHTML = "";

  const head = document.createElement("div");
  head.className = "msg-head";
  const role = document.createElement("span");
  role.className = "msg-role torque";
  role.textContent = "Torque";
  head.appendChild(role);

  const body = document.createElement("div");
  body.className = isError ? "msg-body error" : "msg-body";
  body.textContent = answerText;

  card.append(head, body);

  if (!isError && Array.isArray(sources) && sources.length > 0) {
    const box = document.createElement("div");
    box.className = "sources-box";

    const title = document.createElement("div");
    title.className = "sources-title";
    title.textContent = "Sources cited from database";

    const list = document.createElement("ul");
    list.className = "source-list";

    sources.forEach((s) => {
      const li = document.createElement("li");
      li.className = "source-pill";

      const num = document.createElement("span");
      num.className = "source-num";
      num.textContent = `[${s.index}]`;

      const isWebUrl = Boolean(s.version && /^https?:\/\//i.test(s.version));
      const isWeb = isWebUrl || s.page === "Web";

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
        name.addEventListener("click", (e) => e.stopPropagation());
      }

      const meta = document.createElement("span");
      meta.className = "source-meta";
      const parts = [];
      if (isWebUrl) {
        try {
          parts.push(new URL(s.version).hostname.replace(/^www\./, ""));
        } catch (_err) {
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
      list.appendChild(li);
    });

    box.append(title, list);
    card.appendChild(box);
  }

  card.scrollIntoView({ behavior: "smooth", block: "nearest" });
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
      fillBotCard(botCard, data.error || "Request failed.", [], true);
    } else {
      fillBotCard(botCard, data.answer, data.sources || []);
      loadHistory();
    }
  } catch (err) {
    fillBotCard(botCard, "Torque is waking up or temporarily busy — please wait 30 seconds and try again.", [], true);
  } finally {
    sendBtn.disabled = false;
    input.focus();
  }
}

/* History Drawer Logic */
function openDrawer() {
  historyBackdrop.hidden = false;
  historyDrawer.hidden = false;
  loadHistory();
}

function closeDrawer() {
  historyBackdrop.hidden = true;
  historyDrawer.hidden = true;
}

historyBtn.addEventListener("click", openDrawer);
closeDrawerBtn.addEventListener("click", closeDrawer);
historyBackdrop.addEventListener("click", closeDrawer);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !historyDrawer.hidden) closeDrawer();
});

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


// === Meet Team LearnLoop Modal ===
(function () {
  const modal = document.getElementById("team-modal");
  const backdrop = document.getElementById("team-backdrop");
  const closeBtn = document.getElementById("close-team-btn");
  const triggers = [
    document.getElementById("team-btn"),
    ...document.querySelectorAll(".team-trigger"),
  ].filter(Boolean);

  if (!modal || !backdrop) return;

  const openModal = () => {
    modal.hidden = false;
    backdrop.hidden = false;
  };
  const closeModal = () => {
    modal.hidden = true;
    backdrop.hidden = true;
  };

  triggers.forEach((el) => el.addEventListener("click", openModal));
  if (closeBtn) closeBtn.addEventListener("click", closeModal);
  backdrop.addEventListener("click", closeModal);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !modal.hidden) closeModal();
  });
})();

// === Interactive Excerpt Modal Handler (Robust Fallback) ===
document.addEventListener("click", async (e) => {
  const sourceEl = e.target.closest(".source-item");
  if (!sourceEl) return;
  
  // Extract doc and page from dataset or fallback to parsing the source text/title
  let doc = sourceEl.dataset.doc;
  let page = sourceEl.dataset.page || "1";
  
  if (!doc) {
    const text = sourceEl.textContent || "";
    // Guess doc filename based on text content
    if (text.includes("Mines Act")) doc = "Mines Act 1952.pdf";
    else if (text.includes("Regulations")) doc = "Coal Mines Regulations 2017.pdf";
    else doc = text.split("·")[0].trim() + ".pdf";
  }

  const modal = document.getElementById("excerpt-modal");
  const backdrop = document.getElementById("excerpt-backdrop");
  const titleEl = document.getElementById("excerpt-modal-title");
  const subEl = document.getElementById("excerpt-page-sub");
  const bodyEl = document.getElementById("excerpt-body");
  if (!modal || !backdrop) return;

  modal.hidden = false;
  backdrop.hidden = false;
  bodyEl.innerHTML = "<p>Loading official statutory excerpt...</p>";

  try {
    const res = await fetch(`/api/chunk?doc=${encodeURIComponent(doc)}&page=${encodeURIComponent(page)}`);
    if (!res.ok) throw new Error("Failed to load chunk");
    const data = await res.json();
    titleEl.textContent = data.title;
    subEl.textContent = `Official Government Excerpt · Page ${data.page}`;
    bodyEl.textContent = data.text;
  } catch (err) {
    bodyEl.innerHTML = "<p style='color: #ef4444;'>Could not load official excerpt from database.</p>";
  }
});

document.addEventListener("click", (e) => {
  if (e.target.closest("#close-excerpt-btn") || e.target.id === "excerpt-backdrop") {
    const modal = document.getElementById("excerpt-modal");
    const backdrop = document.getElementById("excerpt-backdrop");
    if (modal) modal.hidden = true;
    if (backdrop) backdrop.hidden = true;
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    const modal = document.getElementById("excerpt-modal");
    const backdrop = document.getElementById("excerpt-backdrop");
    if (modal) modal.hidden = true;
    if (backdrop) backdrop.hidden = true;
  }
});
