const COLORS = ["default", "amber", "teal", "violet", "rose", "emerald", "sky"];

let state = {
  notes: [],
  tags: [],
  filter: "all",
  activeTag: "",
  archived: false,
  q: "",
  composerColor: "default",
  editingNote: null,
  editColor: "default",
  gcalWebhookConfigured: false,
};

const $ = (id) => document.getElementById(id);

function showToast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => t.classList.add("hidden"), 2200);
}

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
}

function safeHttpUrl(raw) {
  if (!raw || typeof raw !== "string") return "";
  try {
    const u = new URL(raw);
    return u.protocol === "http:" || u.protocol === "https:" ? u.href : "";
  } catch {
    return "";
  }
}

function renderSwatches(containerId, activeColor, onPick) {
  const el = $(containerId);
  el.innerHTML = "";
  COLORS.forEach((c) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "swatch" + (c === activeColor ? " active" : "");
    b.dataset.color = c;
    b.title = c;
    b.onclick = () => {
      el.querySelectorAll(".swatch").forEach((s) => s.classList.toggle("active", s.dataset.color === c));
      onPick(c);
    };
    el.appendChild(b);
  });
}

function copyText(note) {
  const parts = [];
  if (note.title) parts.push(note.title);
  if (note.body) parts.push(note.body);
  if (note.url && !(note.body || "").includes(note.url)) parts.push(note.url);
  if (note.items && note.items.length) {
    parts.push(note.items.map((i) => `${i.done ? "[x]" : "[ ]"} ${i.text}`).join("\n"));
  }
  const text = parts.join("\n").trim();
  navigator.clipboard.writeText(text).then(
    () => showToast("Copied to clipboard"),
    () => showToast("Copy failed — select text manually")
  );
}

function fmtDate(iso) {
  if (!iso) return "";
  try {
    const d = new Date(iso);
    return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  } catch { return ""; }
}

async function loadNotes() {
  const params = new URLSearchParams();
  if (state.q) params.set("q", state.q);
  if (state.activeTag) params.set("tag", state.activeTag);
  if (state.archived) params.set("archived", "1");
  if (state.filter === "pinned") params.set("pinned_only", "1");
  if (state.filter === "link" || state.filter === "checklist") params.set("kind", state.filter);

  const data = await api(`/api/notes?${params.toString()}`);
  state.notes = data.notes || [];
  state.tags = data.tags || [];
  renderTags();
  renderGrid();
}

function renderTags() {
  const wrap = $("tagChips");
  wrap.innerHTML = "";
  state.tags.slice(0, 16).forEach(({ tag, count }) => {
    const b = document.createElement("button");
    b.className = "chip" + (state.activeTag === tag ? " active" : "");
    b.textContent = `#${tag} (${count})`;
    b.onclick = () => {
      state.activeTag = state.activeTag === tag ? "" : tag;
      loadNotes();
    };
    wrap.appendChild(b);
  });
}

function renderGrid() {
  const grid = $("notesGrid");
  grid.innerHTML = "";
  if (!state.notes.length) {
    grid.innerHTML = `<p class="hint" style="grid-column:1/-1;text-align:center;padding:32px">No notes match this view yet.</p>`;
    return;
  }

  state.notes.forEach((n) => {
    const card = document.createElement("article");
    card.className = "card";
    card.dataset.color = n.color || "default";

    const head = document.createElement("div");
    head.className = "card-head";
    const title = document.createElement("div");
    title.className = "card-title";
    title.textContent = n.title || (n.link_title ? n.link_title : "");
    const pinBtn = document.createElement("button");
    pinBtn.className = "btn ghost small";
    pinBtn.textContent = n.pinned ? "📌" : "📍";
    pinBtn.title = n.pinned ? "Unpin" : "Pin";
    pinBtn.style.opacity = n.pinned ? "1" : "0.45";
    pinBtn.onclick = async (e) => {
      e.stopPropagation();
      try {
        await api(`/api/notes/${n.id}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ pinned: !n.pinned }),
        });
        await loadNotes();
      } catch (err) {
        showToast(`Pin failed: ${err.message}`);
      }
    };
    head.append(title, pinBtn);
    if (title.textContent || n.pinned) card.appendChild(head);

    const safeLinkUrl = safeHttpUrl(n.url);
    if (safeLinkUrl) {
      const a = document.createElement("a");
      a.className = "link-box";
      a.href = safeLinkUrl;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      const safeImgUrl = safeHttpUrl(n.link_image);
      if (safeImgUrl) {
        const img = document.createElement("img");
        img.src = safeImgUrl;
        img.loading = "lazy";
        img.onerror = () => img.remove();
        a.appendChild(img);
      }
      const dom = document.createElement("div");
      dom.className = "link-domain";
      dom.textContent = `🔗 ${n.link_domain || n.url}`;
      a.appendChild(dom);
      if (n.link_title && n.link_title !== n.title) {
        const lt = document.createElement("div");
        lt.className = "link-title";
        lt.textContent = n.link_title;
        a.appendChild(lt);
      }
      if (n.link_description) {
        const ld = document.createElement("div");
        ld.className = "link-desc";
        ld.textContent = n.link_description;
        a.appendChild(ld);
      }
      card.appendChild(a);
    }

    if (n.ai_summary) {
      const ai = document.createElement("div");
      ai.className = "ai-summary";
      ai.textContent = `✦ ${n.ai_summary}`;
      card.appendChild(ai);
    }

    if (n.body) {
      const body = document.createElement("div");
      body.className = "card-body";
      body.textContent = n.body;
      card.appendChild(body);
    }

    if (n.items && n.items.length) {
      const list = document.createElement("div");
      list.className = "checklist";
      n.items.forEach((it, idx) => {
        const lbl = document.createElement("label");
        lbl.className = "check-row" + (it.done ? " done" : "");
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.checked = !!it.done;
        cb.onchange = async () => {
          const updated = n.items.map((x, i) => (i === idx ? { ...x, done: cb.checked } : x));
          try {
            await api(`/api/notes/${n.id}`, {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ items: updated }),
            });
            await loadNotes();
          } catch (err) {
            cb.checked = !cb.checked;
            showToast(`Update failed: ${err.message}`);
          }
        };
        const sp = document.createElement("span");
        sp.textContent = it.text;
        lbl.append(cb, sp);
        list.appendChild(lbl);
      });
      card.appendChild(list);
    }

    if (n.tags && n.tags.length) {
      const tags = document.createElement("div");
      tags.className = "card-tags";
      n.tags.forEach((t) => {
        const sp = document.createElement("span");
        sp.className = "tag" + (t === "sms" ? " sms" : "");
        sp.textContent = `#${t}`;
        tags.appendChild(sp);
      });
      card.appendChild(tags);
    }

    const foot = document.createElement("div");
    foot.className = "card-foot";
    const time = document.createElement("span");
    time.className = "card-time";
    time.textContent = `${n.source === "sms" ? "📱 " : ""}${fmtDate(n.updated_at)}`;

    const actions = document.createElement("div");
    actions.className = "card-actions";
    const copyBtn = document.createElement("button");
    copyBtn.className = "btn ghost small";
    copyBtn.textContent = "📋 Copy";
    copyBtn.onclick = () => copyText(n);

    const taskBtn = document.createElement("button");
    taskBtn.className = "btn ghost small";
    taskBtn.textContent = "📅 Remind";
    taskBtn.title = "Send Google Calendar reminder (Date + Time)";
    taskBtn.onclick = () => openTaskModal(n);

    const editBtn = document.createElement("button");
    editBtn.className = "btn ghost small";
    editBtn.textContent = "Edit";
    editBtn.onclick = () => openEdit(n);

    actions.append(copyBtn, taskBtn, editBtn);
    foot.append(time, actions);
    card.appendChild(foot);
    grid.appendChild(card);
  });
}

async function saveNewNote() {
  const title = $("newTitle").value.trim();
  const body = $("newBody").value.trim();
  if (!title && !body) return;
  try {
    await api("/api/notes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, body, color: state.composerColor, source: "web" }),
    });
    $("newTitle").value = "";
    $("newBody").value = "";
    showToast("Saved to ThoughtBox");
    await loadNotes();
    setTimeout(() => loadNotes().catch(() => {}), 2500); // pick up async URL unfurl / Gemini tags
  } catch (err) {
    showToast(`Save failed: ${err.message}`);
  }
}

function renderEditChecklist(items) {
  const wrap = $("editChecklistWrap");
  wrap.innerHTML = "";
  if (!items || !items.length) return;
  items.forEach((it, idx) => {
    const row = document.createElement("div");
    row.className = "edit-check-item";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = !!it.done;
    cb.onchange = () => { items[idx].done = cb.checked; };
    const inp = document.createElement("input");
    inp.type = "text";
    inp.value = it.text;
    inp.oninput = () => { items[idx].text = inp.value; };
    const del = document.createElement("button");
    del.className = "btn ghost small";
    del.textContent = "✕";
    del.onclick = () => { items.splice(idx, 1); renderEditChecklist(items); };
    row.append(cb, inp, del);
    wrap.appendChild(row);
  });
  const add = document.createElement("button");
  add.className = "btn ghost small";
  add.textContent = "+ Add item";
  add.onclick = () => { items.push({ text: "", done: false }); renderEditChecklist(items); };
  wrap.appendChild(add);
}

let deleteConfirmTimer = null;
function resetDeleteBtn() {
  clearTimeout(deleteConfirmTimer);
  const btn = $("editDeleteBtn");
  btn.dataset.armed = "0";
  btn.textContent = "Delete";
}

function openEdit(n) {
  state.editingNote = JSON.parse(JSON.stringify(n));
  state.editColor = n.color || "default";
  resetDeleteBtn();
  $("editTitle").value = n.title || "";
  $("editBody").value = n.body || "";
  $("editTags").value = (n.tags || []).join(", ");
  $("editArchiveBtn").textContent = n.archived ? "Unarchive" : "Archive";
  renderEditChecklist(state.editingNote.items || []);
  renderSwatches("editColors", state.editColor, (c) => {
    state.editColor = c;
  });
  $("editModal").classList.remove("hidden");
}

async function openSettings() {
  const s = await api("/api/settings");
  $("setGeminiEnabled").checked = !!s.gemini_enabled;
  $("setGeminiKey").value = "";
  $("setGeminiModel").value = s.gemini_model || "gemini-2.5-flash-lite";
  $("geminiStatus").textContent = s.gemini_configured ? "● Gemini API key saved" : "○ No Gemini API key configured yet";

  $("setGvEnabled").checked = !!s.gv_enabled;
  $("setGvEmail").value = s.gv_gmail_address || "";
  $("setGvPass").value = "";
  $("setGvSenders").value = s.gv_allowed_senders || "";
  $("setGvInterval").value = s.gv_poll_seconds || 30;
  $("gvStatus").textContent = s.gv_last_error
    ? `Error: ${s.gv_last_error}`
    : (s.gv_app_password_configured ? `● Ready (${s.gv_ingested_count} SMS imported)` : "○ Add Gmail App Password to enable");
  state.gcalWebhookConfigured = !!s.gcal_webhook_configured;
  if ($("setGcalWebhook")) $("setGcalWebhook").value = s.gcal_webhook_url || "";
  if ($("gcalStatus")) {
    $("gcalStatus").textContent = s.gcal_webhook_configured
      ? "● Auto-add enabled via Google Apps Script"
      : "○ Optional — without this, 📅 Remind opens Google Calendar pre-filled (1 tap Save)";
  }
  $("importStatus").textContent = "";
  $("settingsMsg").textContent = "";
  $("settingsModal").classList.remove("hidden");
}

async function refreshHealth() {
  try {
    const h = await api("/api/health");
    const pill = $("statusPill");
    pill.textContent = h.gv_enabled ? "● Synced + SMS" : "● Synced";
    pill.classList.remove("warn");
  } catch {
    const pill = $("statusPill");
    pill.textContent = "Offline";
    pill.classList.add("warn");
  }
}

// Wire events
renderSwatches("composerColors", state.composerColor, (c) => {
  state.composerColor = c;
});

$("saveNoteBtn").onclick = saveNewNote;
$("newBody").addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") saveNewNote();
});
$("checklistModeBtn").onclick = () => {
  const ta = $("newBody");
  const cur = ta.value.trim();
  if (!cur) ta.value = "- \n- ";
  else ta.value = cur.split("\n").map((l) => (l.trim().startsWith("-") ? l : `- ${l}`)).join("\n");
  ta.focus();
};

let searchTimer;
$("searchInput").oninput = (e) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { state.q = e.target.value; loadNotes(); }, 180);
};

$("archiveToggle").onclick = () => {
  state.archived = !state.archived;
  $("archiveToggle").classList.toggle("primary", state.archived);
  loadNotes();
};

document.querySelectorAll("#filterBar > .chip").forEach((btn) => {
  btn.onclick = () => {
    document.querySelectorAll("#filterBar > .chip").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.filter = btn.dataset.filter;
    loadNotes();
  };
});

$("closeEditBtn").onclick = () => {
  resetDeleteBtn();
  $("editModal").classList.add("hidden");
};
$("editCopyBtn").onclick = () => state.editingNote && copyText(state.editingNote);
$("editSaveBtn").onclick = async () => {
  if (!state.editingNote) return;
  const tags = $("editTags").value.split(",").map((s) => s.trim()).filter(Boolean);
  const items = (state.editingNote.items || []).filter((i) => i.text.trim());
  try {
    await api(`/api/notes/${state.editingNote.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: $("editTitle").value.trim(),
        body: $("editBody").value,
        tags,
        items,
        color: state.editColor,
      }),
    });
    resetDeleteBtn();
    $("editModal").classList.add("hidden");
    showToast("Updated");
    await loadNotes();
  } catch (err) {
    showToast(`Save failed: ${err.message}`);
  }
};
$("editArchiveBtn").onclick = async () => {
  if (!state.editingNote) return;
  try {
    await api(`/api/notes/${state.editingNote.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ archived: !state.editingNote.archived }),
    });
    resetDeleteBtn();
    $("editModal").classList.add("hidden");
    showToast(state.editingNote.archived ? "Restored" : "Archived");
    await loadNotes();
  } catch (err) {
    showToast(`Archive failed: ${err.message}`);
  }
};
$("editDeleteBtn").onclick = async () => {
  if (!state.editingNote) return;
  const btn = $("editDeleteBtn");
  if (btn.dataset.armed !== "1") {
    btn.dataset.armed = "1";
    btn.textContent = "Tap again to delete";
    clearTimeout(deleteConfirmTimer);
    deleteConfirmTimer = setTimeout(resetDeleteBtn, 3500);
    return;
  }
  try {
    await api(`/api/notes/${state.editingNote.id}`, { method: "DELETE" });
    resetDeleteBtn();
    $("editModal").classList.add("hidden");
    showToast("Deleted");
    await loadNotes();
  } catch (err) {
    showToast(`Delete failed: ${err.message}`);
  }
};
$("editEnrichBtn").onclick = async () => {
  if (!state.editingNote) return;
  showToast("Running AI tag / URL unfurl...");
  try {
    await api(`/api/notes/${state.editingNote.id}/enrich`, { method: "POST" });
    resetDeleteBtn();
    $("editModal").classList.add("hidden");
    showToast("Enriched!");
    await loadNotes();
  } catch (err) {
    showToast(`Enrich failed: ${err.message}`);
  }
};

$("settingsBtn").onclick = () => openSettings().catch((err) => showToast(`Settings error: ${err.message}`));
$("closeSettingsBtn").onclick = () => $("settingsModal").classList.add("hidden");
$("saveSettingsBtn").onclick = async () => {
  const body = {
    gemini_enabled: $("setGeminiEnabled").checked,
    gemini_model: $("setGeminiModel").value,
    gv_enabled: $("setGvEnabled").checked,
    gv_gmail_address: $("setGvEmail").value.trim(),
    gv_allowed_senders: $("setGvSenders").value.trim(),
    gv_poll_seconds: parseInt($("setGvInterval").value, 10) || 30,
  };
  if ($("setGeminiKey").value.trim()) body.gemini_api_key = $("setGeminiKey").value.trim();
  if ($("setGvPass").value.trim()) body.gv_app_password = $("setGvPass").value.trim();
  if ($("setGcalWebhook")) body.gcal_webhook_url = $("setGcalWebhook").value.trim();
  if ($("setWebPassword") && $("setWebPassword").value.trim()) body.web_password = $("setWebPassword").value.trim();
  try {
    const saved = await api("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (saved && saved.settings) {
      state.gcalWebhookConfigured = !!saved.settings.gcal_webhook_configured;
      if ($("gcalStatus")) {
        $("gcalStatus").textContent = state.gcalWebhookConfigured
          ? "● Auto-add enabled via Google Apps Script"
          : "○ Optional — without this, 📅 Remind opens Google Calendar pre-filled (1 tap Save)";
      }
    }
    $("settingsMsg").textContent = "✓ Settings saved";
    if ($("setWebPassword")) $("setWebPassword").value = "";
    refreshHealth();
    showToast("Settings saved");
  } catch (err) {
    $("settingsMsg").textContent = `Error: ${err.message}`;
  }
};

$("pollGvBtn").onclick = async () => {
  $("gvStatus").textContent = "Checking Gmail...";
  try {
    const res = await api("/api/gv/poll", { method: "POST" });
    $("gvStatus").textContent = res.ok
      ? `✓ Checked — imported ${res.ingested} new text(s)`
      : `Error: ${res.error}`;
    if (res.ingested > 0) loadNotes();
  } catch (e) {
    $("gvStatus").textContent = `Error: ${e.message}`;
  }
};

$("importKeepBtn").onclick = async () => {
  const fi = $("keepFileInput");
  if (!fi.files || !fi.files[0]) {
    $("importStatus").textContent = "Pick a Google Takeout .zip or Keep .json file first.";
    return;
  }
  $("importStatus").textContent = "Importing...";
  const fd = new FormData();
  fd.append("file", fi.files[0]);
  try {
    const res = await api("/api/import/google-keep", { method: "POST", body: fd });
    $("importStatus").textContent = `✓ Imported ${res.imported} notes (skipped ${res.duplicate} duplicates, ${res.trashed} trashed)`;
    loadNotes();
  } catch (e) {
    $("importStatus").textContent = `Error: ${e.message}`;
  }
};

// Google Calendar Reminder modal (Apps Script auto-add + 1-click Calendar link fallback)
let taskTargetNote = null;
async function openTaskModal(n) {
  taskTargetNote = n;
  const fallbackTitle = n.title || n.link_title || (n.body || "").split("\n")[0].slice(0, 80);
  $("taskTitle").value = fallbackTitle;
  const today = new Date();
  $("taskDate").value = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  $("taskTime").value = "";
  $("taskStatusMsg").textContent = "";
  try {
    const s = await api("/api/settings");
    state.gcalWebhookConfigured = !!s.gcal_webhook_configured;
  } catch {}
  if ($("taskHint")) {
    $("taskHint").textContent = state.gcalWebhookConfigured
      ? "Automatically adds this reminder directly to your Google Calendar with a notification."
      : "Opens Google Calendar pre-filled (1 tap Save). Add an Apps Script URL in ⚙ Settings for instant background add.";
  }
  $("sendTaskBtn").textContent = state.gcalWebhookConfigured
    ? "Add to Google Calendar"
    : "Open in Google Calendar";
  $("taskModal").classList.remove("hidden");
}

$("closeTaskBtn").onclick = () => $("taskModal").classList.add("hidden");
$("sendTaskBtn").onclick = async () => {
  if (!taskTargetNote) return;
  const useLinkFallback = !state.gcalWebhookConfigured;
  const pendingWin = useLinkFallback ? window.open("", "_blank") : null;
  $("taskStatusMsg").textContent = useLinkFallback
    ? "Preparing Google Calendar link..."
    : "Adding to Google Calendar...";
  try {
    const res = await api(`/api/notes/${taskTargetNote.id}/remind`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: $("taskTitle").value.trim(),
        due_date: $("taskDate").value,
        due_time: $("taskTime").value,
      }),
    });
    if (res.mode === "webhook") {
      if (pendingWin) pendingWin.close();
      $("taskModal").classList.add("hidden");
      showToast("✓ Added to Google Calendar!");
      loadNotes();
    } else if (res.calendar_url) {
      const safeCalUrl = safeHttpUrl(res.calendar_url);
      if (pendingWin && safeCalUrl) {
        pendingWin.location.href = safeCalUrl;
        $("taskModal").classList.add("hidden");
        showToast("Opened in Google Calendar — tap Save!");
      } else if (safeCalUrl) {
        const msgEl = $("taskStatusMsg");
        msgEl.textContent = "";
        const link = document.createElement("a");
        link.href = safeCalUrl;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.style.color = "#00d4ff";
        link.style.fontWeight = "600";
        link.textContent = "↗ Tap here to Save in Google Calendar";
        msgEl.appendChild(link);
      }
      loadNotes().catch(() => {});
    }
  } catch (e) {
    if (pendingWin) pendingWin.close();
    $("taskStatusMsg").textContent = `Error: ${e.message}`;
  }
};

loadNotes().catch(() => {});
refreshHealth();
setInterval(() => loadNotes().catch(() => {}), 30000);
