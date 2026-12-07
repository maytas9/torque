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

      const name = document.createElement("span");
      name.className = "source-name";
      name.textContent = s.title;

      const meta = document.createElement("span");
      meta.className = "source-meta";
      const parts = [];
      if (s.version) parts.push(s.version);
      if (s.page) parts.push(`p. ${s.page}`);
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
    }
  } catch (err) {
    fillBotCard(botCard, "Could not reach the Torque server. Make sure Flask is running.", [], true);
  } finally {
    sendBtn.disabled = false;
    input.focus();
  }
}
