const navbar = document.getElementById("navbar");
const themeToggle = document.getElementById("theme-toggle");
const logoutBtn = document.getElementById("logout-btn");
const authGate = document.getElementById("auth-gate");
const authForm = document.getElementById("auth-form");
const authKeyInput = document.getElementById("admin-key-input");
const authError = document.getElementById("auth-error");
const adminPanel = document.getElementById("admin-panel");

const statPdfs = document.getElementById("stat-pdfs");
const statChunks = document.getElementById("stat-chunks");
const statRebuild = document.getElementById("stat-rebuild");

const uploadForm = document.getElementById("upload-form");
const pdfFile = document.getElementById("pdf-file");
const pdfTitle = document.getElementById("pdf-title");
const pdfVersion = document.getElementById("pdf-version");
const uploadBtn = document.getElementById("upload-btn");
const uploadMsg = document.getElementById("upload-msg");

const rebuildBtn = document.getElementById("rebuild-btn");
const rebuildMsg = document.getElementById("rebuild-msg");
const rebuildLog = document.getElementById("rebuild-log");
const lawsList = document.getElementById("laws-list");

let adminKey = sessionStorage.getItem("torque-admin-key") || "";
let pollTimer = null;

window.addEventListener("scroll", () => {
  navbar.classList.toggle("scrolled", window.scrollY > 8);
}, { passive: true });

themeToggle.addEventListener("click", () => {
  const isDark = document.documentElement.classList.toggle("dark");
  localStorage.setItem("torque-theme", isDark ? "dark" : "light");
});

function authHeaders() {
  return { "X-Admin-Key": adminKey };
}

function lockAdmin() {
  adminKey = "";
  sessionStorage.removeItem("torque-admin-key");
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = null;
  adminPanel.hidden = true;
  logoutBtn.hidden = true;
  authGate.hidden = false;
  authKeyInput.value = "";
}

logoutBtn.addEventListener("click", lockAdmin);

authForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  authError.hidden = true;
  adminKey = authKeyInput.value.trim();
  const ok = await loadDashboard();
  if (ok) {
    sessionStorage.setItem("torque-admin-key", adminKey);
  } else {
    adminKey = "";
    authError.textContent = "Invalid admin key.";
    authError.hidden = false;
  }
});

function renderRebuildState(rebuild) {
  if (!rebuild) return;
  statRebuild.textContent = rebuild.running ? "Running" : (rebuild.step || "Idle");
  rebuildBtn.disabled = Boolean(rebuild.running);

  if (rebuild.last_error) {
    rebuildMsg.textContent = `Error: ${rebuild.last_error}`;
    rebuildMsg.className = "admin-msg error";
  } else if (rebuild.running) {
    rebuildMsg.textContent = rebuild.step;
    rebuildMsg.className = "admin-msg";
  } else if (rebuild.last_finished) {
    rebuildMsg.textContent = `Last rebuilt: ${new Date(rebuild.last_finished).toLocaleString()}`;
    rebuildMsg.className = "admin-msg";
  } else {
    rebuildMsg.textContent = `Status: ${rebuild.step || "idle"}`;
    rebuildMsg.className = "admin-msg";
  }

  if (rebuild.log) {
    rebuildLog.textContent = rebuild.log;
    rebuildLog.hidden = false;
  }

  if (rebuild.running && !pollTimer) {
    pollTimer = setInterval(pollStatus, 3000);
  } else if (!rebuild.running && pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

async function pollStatus() {
  try {
    const res = await fetch("/api/admin/rebuild/status", { headers: authHeaders() });
    if (!res.ok) return;
    const data = await res.json();
    statChunks.textContent = Number(data.chunks || 0).toLocaleString();
    renderRebuildState(data.rebuild);
  } catch (err) {
    console.error(err);
  }
}

function renderLaws(laws) {
  statPdfs.textContent = String(laws.length);
  lawsList.innerHTML = "";

  if (!laws.length) {
    lawsList.innerHTML = '<p class="history-empty">No PDF files found in data/.</p>';
    return;
  }

  laws.forEach((law) => {
    const row = document.createElement("div");
    row.className = "law-row";

    const info = document.createElement("div");
    info.className = "law-info";

    const title = document.createElement("div");
    title.className = "law-title";
    title.textContent = law.title;

    const meta = document.createElement("div");
    meta.className = "law-meta";
    meta.textContent = `${law.filename} · ${law.version} · ${law.size_kb} KB`;

    info.append(title, meta);

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn btn-ghost btn-sm btn-danger-text";
    delBtn.textContent = "Delete";
    let delTimer = null;
    delBtn.addEventListener("click", async () => {
      if (delBtn.dataset.armed !== "true") {
        delBtn.dataset.armed = "true";
        delBtn.textContent = "Confirm delete?";
        if (delTimer) clearTimeout(delTimer);
        delTimer = setTimeout(() => {
          delBtn.dataset.armed = "";
          delBtn.textContent = "Delete";
        }, 4000);
        return;
      }
      if (delTimer) clearTimeout(delTimer);
      delBtn.disabled = true;
      delBtn.textContent = "Deleting...";
      const res = await fetch(`/api/admin/laws/${encodeURIComponent(law.doc)}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
      if (res.ok) {
        const data = await res.json();
        renderLaws(data.laws || []);
      } else {
        delBtn.disabled = false;
        delBtn.dataset.armed = "";
        delBtn.textContent = "Delete";
      }
    });

    row.append(info, delBtn);
    lawsList.appendChild(row);
  });
}

async function loadDashboard() {
  try {
    const res = await fetch("/api/admin/laws", { headers: authHeaders() });
    if (!res.ok) return false;
    const data = await res.json();
    authGate.hidden = true;
    adminPanel.hidden = false;
    logoutBtn.hidden = false;
    statChunks.textContent = Number(data.chunks || 0).toLocaleString();
    renderLaws(data.laws || []);
    renderRebuildState(data.rebuild);
    return true;
  } catch {
    return false;
  }
}

uploadForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!pdfFile.files.length) return;
  uploadBtn.disabled = true;
  uploadMsg.hidden = false;
  uploadMsg.className = "admin-msg";
  uploadMsg.textContent = "Uploading PDF...";

  const fd = new FormData();
  fd.append("file", pdfFile.files[0]);
  fd.append("title", pdfTitle.value.trim());
  fd.append("version", pdfVersion.value.trim());

  try {
    const res = await fetch("/api/admin/upload", {
      method: "POST",
      headers: authHeaders(),
      body: fd,
    });
    const data = await res.json();
    if (!res.ok) {
      uploadMsg.className = "admin-msg error";
      uploadMsg.textContent = data.error || "Upload failed.";
    } else {
      uploadMsg.textContent = `Saved ${data.uploaded}.pdf — click "Rebuild Index Now" to index it.`;
      pdfFile.value = "";
      pdfTitle.value = "";
      pdfVersion.value = "";
      renderLaws(data.laws || []);
    }
  } catch {
    uploadMsg.className = "admin-msg error";
    uploadMsg.textContent = "Upload request failed.";
  } finally {
    uploadBtn.disabled = false;
  }
});

let rebuildArmTimer = null;
rebuildBtn.addEventListener("click", async () => {
  if (rebuildBtn.dataset.armed !== "true") {
    rebuildBtn.dataset.armed = "true";
    rebuildBtn.textContent = "Confirm rebuild?";
    if (rebuildArmTimer) clearTimeout(rebuildArmTimer);
    rebuildArmTimer = setTimeout(() => {
      rebuildBtn.dataset.armed = "";
      rebuildBtn.textContent = "Rebuild Index Now";
    }, 4000);
    return;
  }
  if (rebuildArmTimer) clearTimeout(rebuildArmTimer);
  rebuildBtn.dataset.armed = "";
  rebuildBtn.textContent = "Rebuild Index Now";
  rebuildBtn.disabled = true;
  const res = await fetch("/api/admin/rebuild", {
    method: "POST",
    headers: authHeaders(),
  });
  const data = await res.json();
  if (!res.ok && data.error) {
    rebuildMsg.textContent = data.error;
    rebuildMsg.className = "admin-msg error";
  }
  renderRebuildState(data.rebuild);
});

if (adminKey) {
  loadDashboard().then((ok) => {
    if (!ok) lockAdmin();
  });
}
