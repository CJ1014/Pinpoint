"use strict";
// PinPoint chat page. Model output is always inserted as text (never as HTML).

const TOKEN = document.querySelector('meta[name="pinpoint-token"]').content;
const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};

const state = {
  convId: null, busy: false, abort: null, status: null, pollTimer: null,
  speak: false, models: [],
};

// ── API ──────────────────────────────────────────────────────────────────
async function api(path, opts = {}) {
  const res = await fetch(path, {
    method: opts.method || "GET",
    headers: { "X-PinPoint-Token": TOKEN, "Content-Type": "application/json" },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
    signal: opts.signal,
  });
  if (!res.ok && !opts.raw) {
    let msg = `Error ${res.status}`;
    try { msg = (await res.json()).error || msg; } catch (_) {}
    throw new Error(msg);
  }
  return opts.raw ? res : res.json();
}

// ── status / models ──────────────────────────────────────────────────────
function fmtGB(bytes) { return (bytes / 1073741824).toFixed(1) + " GB"; }

function renderStatus(s) {
  state.status = s;
  const dot = $("statusDot"), text = $("statusText"), banner = $("banner"), sel = $("modelSelect");
  if (!s.ollama || !s.ollama.running) {
    dot.className = "dot bad"; text.textContent = "Ollama not running";
    banner.replaceChildren(el("span", null, "Ollama isn't running. Open the Ollama app from the Start menu, then click Retry."));
    const b = el("button", "btn", "Retry"); b.type = "button"; b.onclick = refreshStatus; banner.append(b);
    banner.classList.remove("hidden");
    sel.replaceChildren(el("option", null, "No models")); sel.disabled = true;
    return;
  }
  sel.disabled = state.busy;
  const usable = s.models.filter((m) => m.fit !== "too_big");
  if (!usable.length) {
    banner.replaceChildren(el("span", null,
      "No model that fits this computer is installed. In PowerShell run:  ollama pull llama3.1:8b"));
    banner.classList.remove("hidden");
  } else {
    banner.classList.add("hidden");
  }
  // model dropdown (rebuilt only when the list changes)
  const key = s.models.map((m) => m.name + m.fit).join("|") + "#" + s.selected;
  if (sel.dataset.key !== key) {
    sel.dataset.key = key;
    sel.replaceChildren();
    for (const m of s.models) {
      const o = el("option", null,
        `${m.name} · ${fmtGB(m.size)}${m.fit === "gpu" ? "" : m.fit === "partial" ? " · slower" : " · too big"}`);
      o.value = m.name; o.title = m.note; o.disabled = m.fit === "too_big";
      if (m.name === s.selected) o.selected = true;
      sel.append(o);
    }
  }
  const ms = s.model_state || {};
  const name = ms.model || s.selected || "no model";
  let gpu = s.gpu_found === false ? " · CPU only (no NVIDIA GPU found)" : "";
  if (ms.gpu_fraction != null) {
    gpu = ms.gpu_fraction >= 0.99 ? " · on GPU" : ` · ${Math.round(ms.gpu_fraction * 100)}% on GPU (slower)`;
  }
  if (ms.state === "ready") { dot.className = "dot ok"; text.textContent = `Ready${gpu}`; }
  else if (ms.state === "loading") { dot.className = "dot warn"; text.textContent = "Loading model…"; }
  else if (ms.state === "error") { dot.className = "dot bad"; text.textContent = "Model error"; text.title = ms.error || ""; }
  else { dot.className = "dot"; text.textContent = "Idle (loads on first message)"; }
  $("status").title = `${name}${ms.load_seconds ? ` · loaded in ${ms.load_seconds}s` : ""}`;
  $("hwInfo").textContent = (s.gpu_found === false
      ? `No NVIDIA GPU found, so models run on the CPU (slow). Sizes are judged for ${s.vram_gb} GB GPU memory and ${s.ram_gb} GB RAM. `
      : `This computer: ${s.vram_gb} GB GPU memory, ${s.ram_gb} GB RAM. `) +
    "Models marked 'slower' don't fit on the GPU; models that would make the computer lag aren't offered." +
    (s.version ? ` PinPoint version ${s.version}.` : "");
  schedulePoll(ms.state === "loading" ? 1500 : 10000);
}

async function refreshStatus() {
  try { renderStatus(await api("/api/status")); }
  catch (e) { renderStatus({ ollama: { running: false, error: String(e) }, models: [] }); }
}
function schedulePoll(ms) { clearTimeout(state.pollTimer); state.pollTimer = setTimeout(refreshStatus, ms); }

$("modelSelect").addEventListener("change", async (e) => {
  await api("/api/settings", { method: "POST", body: { model: e.target.value } });
  refreshStatus();
});

// ── conversations ────────────────────────────────────────────────────────
async function loadHistory() {
  const list = await api("/api/conversations");
  const nav = $("history");
  nav.replaceChildren();
  const now = Date.now() / 1000;
  let lastGroup = "";
  for (const c of list) {
    const age = now - c.updated;
    const group = age < 86400 ? "Today" : age < 7 * 86400 ? "This week" : "Older";
    if (group !== lastGroup) { nav.append(el("div", "group", group)); lastGroup = group; }
    const item = el("div", "item" + (c.id === state.convId ? " active" : ""));
    const open = el("button", "open", c.title || "New chat"); open.type = "button";
    open.onclick = () => openConversation(c.id);
    const del = el("button", "del", "✕"); del.type = "button"; del.title = "Delete this chat";
    del.setAttribute("aria-label", `Delete ${c.title}`);
    del.onclick = async (ev) => {
      ev.stopPropagation();
      if (!confirm(`Delete "${c.title}"?`)) return;
      await api(`/api/conversations/${c.id}`, { method: "DELETE" });
      if (c.id === state.convId) newChat(); else loadHistory();
    };
    item.append(open, del);
    nav.append(item);
  }
}

function clearMessages() {
  const box = $("messages");
  box.replaceChildren($("empty") || el("div"));
}

async function openConversation(id) {
  if (state.busy) return;
  const c = await api(`/api/conversations/${id}`);
  state.convId = c.id;
  $("chatTitle").textContent = c.title || "New chat";
  const box = $("messages");
  box.replaceChildren();
  for (const m of c.messages) addMessage(m.role, m.content, m.meta);
  if (!c.messages.length) box.append(emptyState());
  box.scrollTop = box.scrollHeight;
  loadHistory();
  $("sidebar").classList.remove("open");
  $("input").focus();
}

function emptyState() {
  const d = el("div", "empty"); d.id = "empty";
  d.append(el("div", "empty-logo"), el("h1", null, "Hey CJ."),
    el("p", null, "Ask anything, or ask PinPoint to build something you can play right here. It won't start anything on its own."));
  d.append(suggestions());
  return d;
}

const IDEAS = [
  "Make me a snake game",
  "Build a space shooter I can play with the arrow keys",
  "Make a drum machine I can click to play beats",
  "Make a particle fireworks show that follows my mouse",
  "Build a reaction-time tester",
  "Make a Minecraft trivia quiz",
];
function suggestions() {
  const box = el("div", "chips");
  const picks = [...IDEAS].sort(() => Math.random() - 0.5).slice(0, 4);
  for (const idea of picks) {
    const b = el("button", "chip", idea); b.type = "button";
    b.onclick = () => { if (!state.busy) sendMessage(idea); };
    box.append(b);
  }
  return box;
}

function newChat() {
  if (state.busy) return;
  state.convId = null;
  $("chatTitle").textContent = "New chat";
  $("messages").replaceChildren(emptyState());
  loadHistory();
  $("input").focus();
}
$("newChat").onclick = newChat;

// ── message rendering (safe, minimal markdown) ───────────────────────────
function renderInline(parent, text) {
  // `code` and **bold**; everything else is plain text
  const re = /(`[^`\n]+`|\*\*[^*\n]+\*\*)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) parent.append(document.createTextNode(text.slice(last, m.index)));
    const t = m[0];
    parent.append(t.startsWith("`") ? el("code", null, t.slice(1, -1)) : el("strong", null, t.slice(2, -2)));
    last = m.index + t.length;
  }
  if (last < text.length) parent.append(document.createTextNode(text.slice(last)));
}

function renderMarkdown(container, src) {
  container.replaceChildren();
  const parts = src.split(/```/);
  parts.forEach((part, i) => {
    if (i % 2 === 1) {                                // fenced code
      const nl = part.indexOf("\n");
      const first = nl >= 0 ? part.slice(0, nl).trim() : "";
      const hasLang = nl >= 0 && /^[\w+#.-]*$/.test(first);
      const code = hasLang ? part.slice(nl + 1) : part;
      const closed = i < parts.length - 1;            // still streaming if there's no closing fence
      const fileName = fileBefore(parts[i - 1] || "");
      const pre = el("pre"); const c = el("code", null, code.replace(/\n$/, ""));
      const bar = el("div", "codebar");
      if (fileName) bar.append(el("span", "fname", fileName));
      const copy = el("button", "btn copy", "Copy"); copy.type = "button";
      copy.onclick = () => { navigator.clipboard.writeText(c.textContent); copy.textContent = "Copied"; setTimeout(() => (copy.textContent = "Copy"), 1200); };
      const isHtml = /^html?$/i.test(first) || /^\s*(<!doctype html|<html)/i.test(code);
      const isPy = /^(python|py|python3)$/i.test(first) || /\.py$/i.test(fileName || "");
      if (closed && (isHtml || isPy)) {
        const run = el("button", "btn run", "▶ Run"); run.type = "button";
        run.onclick = () => isHtml ? openPreview(c.textContent) : runPython(c.textContent, fileName, pre, run);
        bar.append(run);
      }
      if (closed && fileName) {
        const save = el("button", "btn copy", `Save ${fileName.split("/").pop()}`); save.type = "button";
        save.onclick = () => saveToWorkspace(fileName, c.textContent, save);
        bar.append(save);
      } else if (closed && isHtml) {
        const save = el("button", "btn copy", "Save"); save.type = "button";
        save.onclick = async () => {
          try {
            const r = await api("/api/save", { method: "POST", body: { html: c.textContent, name: guessName(c.textContent) } });
            save.textContent = "Saved"; save.title = r.path;
          } catch (e) { save.textContent = "Save failed"; save.title = e.message; }
        };
        bar.append(save);
      }
      if (closed && isHtml) {
        const toggle = el("button", "btn copy", "Show code"); toggle.type = "button";
        pre.classList.add("collapsed");
        toggle.onclick = () => { const c2 = pre.classList.toggle("collapsed"); toggle.textContent = c2 ? "Show code" : "Hide code"; };
        bar.append(toggle);
      }
      bar.append(copy);
      pre.append(bar, c); container.append(pre);
      return;
    }
    for (const block of part.split(/\n{2,}/)) {
      if (!block.trim()) continue;
      const lines = block.split("\n");
      const bullet = lines.every((l) => /^\s*([-*•]|\d+[.)])\s+/.test(l) || !l.trim());
      if (bullet) {
        const ordered = /^\s*\d+[.)]/.test(lines[0]);
        const list = el(ordered ? "ol" : "ul");
        for (const l of lines) {
          if (!l.trim()) continue;
          const li = el("li"); renderInline(li, l.replace(/^\s*([-*•]|\d+[.)])\s+/, "")); list.append(li);
        }
        container.append(list);
      } else {
        const p = el("p");
        lines.forEach((l, j) => { if (j) p.append(el("br")); renderInline(p, l.replace(/^#{1,6}\s+/, "")); });
        container.append(p);
      }
    }
  });
}

// "File: name.ext" on the last line before a code block names the file it belongs to.
function fileBefore(text) {
  const lines = text.trimEnd().split("\n");
  const last = (lines[lines.length - 1] || "").trim();
  const m = /^(?:[#>*_\s]*)(?:file(?:name)?|path)\s*[:=]\s*[*_`]*([\w][\w ./-]{0,120}?\.[A-Za-z0-9]{1,8})[*_`]*\s*$/i.exec(last);
  return m ? m[1].trim() : "";
}

// ── workspace: save files, run Python (each only when CJ presses the button) ─
function lineDiff(a, b) {
  const A = a.split("\n"), B = b.split("\n");
  if (A.length * B.length > 4e6) return null;
  const n = A.length, m = B.length, L = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--)
    L[i][j] = A[i] === B[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const out = []; let i = 0, j = 0;
  while (i < n || j < m) {
    if (i < n && j < m && A[i] === B[j]) { out.push([" ", A[i]]); i++; j++; }
    else if (i < n && (j >= m || L[i + 1][j] >= L[i][j + 1])) { out.push(["-", A[i]]); i++; }
    else { out.push(["+", B[j]]); j++; }
  }
  return out;
}

function confirmDialog(title, summary, diff) {
  return new Promise((resolve) => {
    const d = $("confirmDlg");
    $("confirmTitle").textContent = title; $("confirmSummary").textContent = summary;
    const pre = $("confirmDiff"); pre.replaceChildren();
    if (diff) {
      // show changed lines with 2 lines of context
      const keep = diff.map((x, k) => x[0] !== " " || diff.slice(Math.max(0, k - 2), k + 3).some((y) => y[0] !== " "));
      let skipped = false;
      diff.forEach(([t, line], k) => {
        if (!keep[k]) { if (!skipped) { pre.append(el("div", "dl skip", "…")); skipped = true; } return; }
        skipped = false;
        pre.append(el("div", "dl " + (t === "+" ? "add" : t === "-" ? "del" : ""), `${t} ${line}`));
      });
    }
    pre.classList.toggle("hidden", !diff);
    d.returnValue = "";
    d.onclose = () => resolve(d.returnValue === "ok");
    d.showModal();
  });
}

async function saveToWorkspace(path, content, btn) {
  try {
    let old = null;
    try { old = (await api(`/api/workspace/file?path=${encodeURIComponent(path)}`)).content; } catch (_) {}
    if (old !== null) {
      if (old === content) { btn.textContent = "No changes"; return; }
      const diff = lineDiff(old, content);
      const add = diff ? diff.filter((x) => x[0] === "+").length : 0, del = diff ? diff.filter((x) => x[0] === "-").length : 0;
      const ok = await confirmDialog(`Change ${path}?`,
        diff ? `${add} line(s) added, ${del} removed. This replaces the file in the workspace.` : "This replaces the whole file in the workspace.", diff);
      if (!ok) return;
    }
    await api("/api/workspace/write", { method: "POST", body: { path, content } });
    btn.textContent = old === null ? "Saved ✓" : "Updated ✓";
    loadWorkspace();
  } catch (e) { btn.textContent = "Save failed"; btn.title = e.message; alert(e.message); }
}

async function runPython(code, fileName, anchor, btn) {
  const name = fileName || "main.py";
  btn.disabled = true; btn.textContent = "Running…";
  const card = el("div", "runcard");
  anchor.after(card);
  card.append(el("div", "muted small", `Running ${name} in the sandbox…`));
  try {
    const r = await api("/api/run", { method: "POST", body: { code, filename: name } });
    card.replaceChildren();
    card.classList.toggle("fail", !r.ok);
    const head = r.timed_out ? "stopped: took longer than 30 seconds" : r.ok ? "finished" : `failed (exit code ${r.exit_code})`;
    card.append(el("div", "runhead", `${name} ${head} · ${r.seconds}s · sandbox`));
    if (r.stdout) card.append(el("pre", "out", r.stdout));
    if (r.stderr) card.append(el("pre", "err", r.stderr));
    if (r.error) card.append(el("pre", "err", r.error));
    if (!r.stdout && !r.stderr && r.ok) card.append(el("div", "muted small", "(no output)"));
    if (r.files_changed && r.files_changed.length) {
      const f = el("div", "small"); f.append("Files written: ");
      for (const p of r.files_changed) { const b = el("button", "chip small", p); b.type = "button"; b.onclick = () => openFile(p); f.append(b, " "); }
      card.append(f);
      loadWorkspace();
    }
    const send = el("button", "btn copy", r.ok ? "Send output to PinPoint" : "Ask PinPoint to fix it"); send.type = "button";
    send.onclick = () => {
      if (state.busy) return;
      const out = (r.stdout || "").slice(-3000), err = (r.stderr || r.error || "").slice(-3000);
      const msg = r.ok ? `I ran ${name}. Output:\n\`\`\`\n${out || "(no output)"}\n\`\`\``
        : `I ran ${name} and it failed${r.timed_out ? " (timed out after 30 seconds)" : ""}:\n\`\`\`\n${err || out}\n\`\`\`\nPlease fix it and send the whole file again.`;
      sendMessage(msg);
    };
    card.append(send);
  } catch (e) {
    card.replaceChildren(el("div", "runhead", "Couldn't run it"), el("p", "small", e.message));
    card.classList.add("fail");
  } finally { btn.disabled = false; btn.textContent = "▶ Run again"; }
}

async function loadWorkspace() {
  try {
    const w = await api("/api/workspace");
    const list = $("files"); list.replaceChildren();
    $("filesHead").textContent = `Workspace (${w.files.length})`;
    for (const f of w.files.slice(0, 60)) {
      const b = el("button", "open", f.path); b.type = "button"; b.title = `${f.size} bytes`;
      b.onclick = () => openFile(f.path);
      const item = el("div", "item"); item.append(b); list.append(item);
    }
    if (!w.files.length) list.append(el("div", "muted small pad", "Files PinPoint makes appear here."));
    state.sandbox = w.sandbox;
  } catch (_) {}
}

async function openFile(path) {
  try {
    const f = await api(`/api/workspace/file?path=${encodeURIComponent(path)}`);
    $("fileTitle").textContent = path;
    $("fileBody").textContent = f.content;
    const acts = $("fileActions"); acts.replaceChildren();
    if (/\.py$/i.test(path)) {
      const run = el("button", "btn run", "▶ Run"); run.type = "button";
      run.onclick = () => { $("fileDlg").close(); const box = $("messages"); const anchor = el("div"); box.append(anchor);
        runPython(f.content, path, anchor, el("button")); box.scrollTop = box.scrollHeight; };
      acts.append(run);
    }
    if (/\.html?$/i.test(path)) {
      const pv = el("button", "btn run", "▶ Preview"); pv.type = "button";
      pv.onclick = () => { $("fileDlg").close(); openPreview(f.content); };
      acts.append(pv);
    }
    const ask = el("button", "btn", "Ask PinPoint about it"); ask.type = "button";
    ask.onclick = () => {
      $("fileDlg").close();
      const lang = (path.split(".").pop() || "").toLowerCase();
      $("input").value = `Here's ${path}:\n\`\`\`${lang}\n${f.content.slice(0, 12000)}\n\`\`\`\n`;
      autosize(); $("input").focus();
    };
    const del = el("button", "btn ghost", "Delete"); del.type = "button";
    del.onclick = async () => {
      if (!confirm(`Delete ${path} from the workspace?`)) return;
      await api("/api/workspace/delete", { method: "POST", body: { path } });
      $("fileDlg").close(); loadWorkspace();
    };
    acts.append(ask, el("span", "spacer"), del);
    $("fileDlg").showModal();
  } catch (e) { alert(e.message); }
}

function guessName(html) {
  const m = /<title>([^<]{1,60})<\/title>/i.exec(html);
  return m ? m[1].trim() : "Preview";
}

// ── live preview of things PinPoint builds (sandboxed, no network) ───────
async function openPreview(html) {
  const panel = $("preview");
  try {
    const r = await api("/api/preview", { method: "POST", body: { html } });
    const frame = el("iframe");
    frame.setAttribute("sandbox", "allow-scripts allow-pointer-lock");
    frame.setAttribute("title", "Preview");
    frame.src = r.url;
    $("previewFrame").replaceChildren(frame);
    $("previewTitle").textContent = guessName(html);
    panel.classList.remove("hidden");
    panel.dataset.html = html;
    setTimeout(() => frame.focus(), 100);
  } catch (e) { alert("Couldn't open the preview: " + e.message); }
}
$("previewClose").onclick = () => { $("preview").classList.add("hidden"); $("previewFrame").replaceChildren(); };
$("previewReload").onclick = () => { const h = $("preview").dataset.html; if (h) openPreview(h); };

function metaText(meta) {
  if (!meta) return "";
  const bits = [];
  if (meta.first_token_s != null) bits.push(`first word ${meta.first_token_s}s`);
  if (meta.tokens_per_s) bits.push(`${meta.tokens_per_s} tokens/s`);
  if (meta.model) bits.push(meta.model);
  if (meta.stopped) bits.push("stopped");
  return bits.join(" · ");
}

function addMessage(role, content, meta) {
  $("empty")?.remove();
  const box = $("messages");
  const m = el("div", `msg ${role}`);
  if (role === "assistant") {
    const body = el("div", "body"); renderMarkdown(body, content || "");
    m.append(body);
    const mt = metaText(meta); if (mt) m.append(el("div", "meta", mt));
  } else {
    m.textContent = content;
  }
  box.append(m);
  return m;
}

// ── sending / streaming ──────────────────────────────────────────────────
function setBusy(b) {
  state.busy = b;
  const send = $("send");
  send.textContent = b ? "Stop" : "Send";
  send.classList.toggle("stop", b);
  send.type = b ? "button" : "submit";
  $("modelSelect").disabled = b || !(state.status && state.status.ollama && state.status.ollama.running);
}

async function sendMessage(text) {
  if (!state.convId) {
    const c = await api("/api/conversations", { method: "POST", body: {} });
    state.convId = c.id;
  }
  addMessage("user", text);
  const box = $("messages");
  const bubble = el("div", "msg assistant");
  const body = el("div", "body"); const typing = el("span", "typing"); typing.append(el("i"), el("i"), el("i"));
  body.append(typing); bubble.append(body); box.append(bubble);
  box.scrollTop = box.scrollHeight;

  const ctrl = new AbortController(); state.abort = ctrl; setBusy(true);
  let reply = "", spokenUpTo = 0, failed = false;
  try {
    const res = await api("/api/chat", { method: "POST", raw: true, signal: ctrl.signal,
      body: { conversation_id: state.convId, message: text } });
    if (!res.ok) { let e = `Error ${res.status}`; try { e = (await res.json()).error || e; } catch (_) {} throw new Error(e); }
    const reader = res.body.getReader(); const dec = new TextDecoder(); let buf = "";
    let raf = 0;
    const paint = () => { raf = 0; renderMarkdown(body, reply); body.lastElementChild?.classList.add("cursor");
      const near = box.scrollHeight - box.scrollTop - box.clientHeight < 120; if (near) box.scrollTop = box.scrollHeight; };
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let nl;
      while ((nl = buf.indexOf("\n")) >= 0) {
        const line = buf.slice(0, nl); buf = buf.slice(nl + 1);
        if (!line.trim()) continue;
        const ev = JSON.parse(line);
        if (ev.type === "start") { $("chatTitle").textContent = ev.title || "New chat"; refreshStatus(); }
        else if (ev.type === "token") {
          reply += ev.text;
          if (!raf) raf = requestAnimationFrame(paint);
          if (state.speak) spokenUpTo = speakSentences(reply, spokenUpTo, false);
        } else if (ev.type === "done") {
          renderMarkdown(body, reply);
          const mt = metaText(ev.meta); if (mt) bubble.append(el("div", "meta", mt));
        } else if (ev.type === "error") {
          failed = true; bubble.classList.add("error");
          if (!reply) body.replaceChildren();
          body.append(el("p", null, "⚠ " + ev.message));
        }
      }
    }
    if (state.speak && !failed) speakSentences(reply, spokenUpTo, true);
  } catch (e) {
    if (e.name === "AbortError") {
      renderMarkdown(body, reply || "");
      bubble.append(el("div", "meta", "stopped"));
      if (!reply) bubble.remove();
    } else {
      bubble.classList.add("error"); body.replaceChildren(el("p", null, "⚠ " + e.message));
    }
  } finally {
    body.querySelectorAll(".cursor").forEach((n) => n.classList.remove("cursor"));
    state.abort = null; setBusy(false); loadHistory(); refreshStatus();
    $("input").focus();
  }
}

function stop() {
  if (state.abort) state.abort.abort();
  if ("speechSynthesis" in window) speechSynthesis.cancel();
}

$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  if (state.busy) return;
  const input = $("input"); const text = input.value.trim();
  if (!text) return;
  input.value = ""; autosize();
  sendMessage(text);
});
$("send").addEventListener("click", (e) => { if (state.busy) { e.preventDefault(); stop(); } });
$("input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("composer").requestSubmit(); }
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") stop(); });
function autosize() { const t = $("input"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 220) + "px"; }
$("input").addEventListener("input", autosize);
$("toggleSidebar").onclick = () => $("sidebar").classList.toggle("open");

// ── voice output (local Windows voices via the browser) ──────────────────
function pickVoice() {
  const vs = speechSynthesis.getVoices().filter((v) => v.lang && v.lang.startsWith("en"));
  return vs.find((v) => v.localService && /natural|aria|jenny|guy/i.test(v.name)) ||
         vs.find((v) => v.localService) || null;
}
function speakable(text) {
  return text.replace(/```[\s\S]*?(```|$)/g, " (code) ").replace(/[`*#>_]/g, "").replace(/\s+/g, " ");
}
function speakSentences(text, from, final) {
  // Speak each finished sentence as it arrives, so long replies start talking early.
  const rest = text.slice(from);
  const re = /[^.!?\n]+[.!?\n]+(\s|$)/g;
  let m, end = 0;
  while ((m = re.exec(rest))) end = m.index + m[0].length;
  if (final) end = rest.length;
  const chunk = speakable(rest.slice(0, end)).trim();
  if (chunk) {
    const u = new SpeechSynthesisUtterance(chunk);
    const v = pickVoice(); if (v) u.voice = v;
    u.rate = 1.05; speechSynthesis.speak(u);
  }
  return from + end;
}
$("speak").onclick = async () => {
  if (!("speechSynthesis" in window)) { alert("This browser can't read text aloud."); return; }
  state.speak = !state.speak;
  $("speak").setAttribute("aria-pressed", String(state.speak));
  $("speak").textContent = state.speak ? "🔊" : "🔈";
  if (!state.speak) speechSynthesis.cancel();
  await api("/api/settings", { method: "POST", body: { speak_replies: state.speak } });
};

// ── voice input (push to talk, opt-in) ───────────────────────────────────
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null;
function voiceAllowed() { try { return localStorage.getItem("pp-voice-consent") === "yes"; } catch (_) { return false; } }
$("mic").onclick = () => {
  if (!Recognition) { alert("Voice input needs Microsoft Edge or Chrome."); return; }
  if (!voiceAllowed()) { $("settings").showModal(); $("voiceConsent").focus(); return; }
  if (rec) { rec.stop(); return; }
  rec = new Recognition(); rec.lang = "en-US"; rec.interimResults = true; rec.continuous = false;
  const input = $("input"); const before = input.value;
  $("mic").classList.add("listening");
  rec.onresult = (e) => {
    let t = ""; for (const r of e.results) t += r[0].transcript;
    input.value = (before ? before + " " : "") + t; autosize();
    if (e.results[e.results.length - 1].isFinal && input.value.trim()) {
      rec.stop(); $("composer").requestSubmit();
    }
  };
  rec.onerror = (e) => { if (e.error !== "no-speech" && e.error !== "aborted") alert("Voice input error: " + e.error); };
  rec.onend = () => { $("mic").classList.remove("listening"); rec = null; };
  rec.start();
};

// ── settings / quit ──────────────────────────────────────────────────────
$("openSettings").onclick = async () => {
  const s = await api("/api/settings");
  $("aboutMe").value = s.about_me || "";
  $("unloadOnExit").checked = !!s.unload_on_exit;
  $("voiceConsent").checked = voiceAllowed();
  $("settings").showModal();
};
$("settings").addEventListener("close", async () => {
  try { localStorage.setItem("pp-voice-consent", $("voiceConsent").checked ? "yes" : "no"); } catch (_) {}
  await api("/api/settings", { method: "POST",
    body: { about_me: $("aboutMe").value, unload_on_exit: $("unloadOnExit").checked } });
});
$("unloadNow").onclick = async () => {
  await api("/api/unload", { method: "POST", body: {} });
  $("unloadNow").textContent = "Freed"; setTimeout(() => ($("unloadNow").textContent = "Free GPU memory now"), 1500);
  refreshStatus();
};
$("quit").onclick = async () => {
  if (state.busy) stop();
  try { await api("/api/quit", { method: "POST", body: {} }); } catch (_) {}
  document.body.replaceChildren(el("div", "empty", "PinPoint has closed. You can close this tab."));
};

// ── start ────────────────────────────────────────────────────────────────
(async function init() {
  try {
    const s = await api("/api/settings");
    state.speak = !!s.speak_replies;
    $("speak").setAttribute("aria-pressed", String(state.speak));
    $("speak").textContent = state.speak ? "🔊" : "🔈";
  } catch (_) {}
  if ("speechSynthesis" in window) speechSynthesis.getVoices();
  $("messages").replaceChildren(emptyState());
  await refreshStatus();
  await loadHistory();
  loadWorkspace();
  $("input").focus();
})();
