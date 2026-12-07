const chatArea = document.getElementById("chat-area");
const welcome = document.getElementById("welcome");
const messagesEl = document.getElementById("messages");
const form = document.getElementById("ask-form");
const input = document.getElementById("question-input");
const sendBtn = document.getElementById("send-btn");
const newChatBtn = document.getElementById("new-chat-btn");
const themeToggle = document.getElementById("theme-toggle");

themeToggle.addEventListener("click", () => {
  const isDark = document.documentElement.classList.toggle("dark");
  localStorage.setItem("torque-theme", isDark ? "dark" : "light");
});

newChatBtn.addEventListener("click", () => {
  messagesEl.innerHTML = "";
  welcome.style.display = "block";
  input.focus();
});

document.querySelectorAll(".starter-chip").forEach((btn) => {
  btn.addEventListener("click", () => {
    const q = btn.getAttribute("data-q");
    if (q) submitQuestion(q);
  });
});

input.addEventListener("input", () => {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 140) + "px";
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

function scrollToBottom() {
  chatArea.scrollTop = chatArea.scrollHeight;
}

function appendUserMessage(text) {
  const wrap = document.createElement("article");
  wrap.className = "msg user";

  const role = document.createElement("div");
  role.className = "msg-role";
  role.textContent = "You";

  const body = document.createElement("div");
  body.className = "msg-body";
  body.textContent = text;

  wrap.append(role, body);
  messagesEl.appendChild(wrap);
  scrollToBottom();
}

function appendThinking() {
  const wrap = document.createElement("article");
  wrap.className = "msg bot";

  const role = document.createElement("div");
  role.className = "msg-role";
  role.textContent = "Torque";

  const body = document.createElement("div");
  body.className = "status-thinking";
  body.textContent = "Searching mining laws...";

  wrap.append(role, body);
  messagesEl.appendChild(wrap);
  scrollToBottom();
  return wrap;
}

function fillBotMessage(wrap, answerText, sources, isError = false) {
  wrap.innerHTML = "";

  const role = document.createElement("div");
  role.className = "msg-role";
  role.textContent = "Torque";

  const body = document.createElement("div");
  body.className = isError ? "msg-body error" : "msg-body";
  body.textContent = answerText;

  wrap.append(role, body);

  if (!isError && Array.isArray(sources) && sources.length > 0) {
    const srcWrap = document.createElement("div");
    srcWrap.className = "sources";

    const label = document.createElement("div");
    label.className = "sources-label";
    label.textContent = "Sources used";

    const list = document.createElement("ul");
    list.className = "source-list";

    sources.forEach((s) => {
      const li = document.createElement("li");
      li.className = "source-item";

      const idx = document.createElement("span");
      idx.className = "source-idx";
      idx.textContent = `[${s.index}]`;

      const title = document.createElement("span");
      title.textContent = s.title;

      const meta = document.createElement("span");
      meta.className = "source-meta";
      const parts = [];
      if (s.version) parts.push(s.version);
      if (s.page) parts.push(`page ${s.page}`);
      meta.textContent = parts.length ? `(${parts.join(", ")})` : "";

      li.append(idx, title, meta);
      list.appendChild(li);
    });

    srcWrap.append(label, list);
    wrap.appendChild(srcWrap);
  }

  scrollToBottom();
}

async function submitQuestion(question) {
  welcome.style.display = "none";
  input.value = "";
  input.style.height = "auto";
  sendBtn.disabled = true;

  appendUserMessage(question);
  const botWrap = appendThinking();

  try {
    const res = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const data = await res.json();
    if (!res.ok) {
      fillBotMessage(botWrap, data.error || "Request failed.", [], true);
    } else {
      fillBotMessage(botWrap, data.answer, data.sources || []);
    }
  } catch (err) {
    fillBotMessage(botWrap, "Could not reach the Torque server. Make sure Flask is running.", [], true);
  } finally {
    sendBtn.disabled = false;
    input.focus();
  }
}
