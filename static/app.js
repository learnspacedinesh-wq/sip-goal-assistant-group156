// Front-end for the SIP Goal Planning Assistant (Member 4).
// Talks to the Flask JSON API and renders the dialogue state beside the chat.
let sessionId = sessionStorage.getItem("sip_session") || null;
const chat = document.getElementById("chat");
const input = document.getElementById("message");

function escapeHtml(s) {
  return s.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function addMessage(text, who) {
  const div = document.createElement("div");
  div.className = "msg " + who;
  // indented lines are tables / summaries -> monospace so columns line up
  div.innerHTML = text.split("\n").map(line =>
    line.startsWith("  ") ? `<span class="mono">${escapeHtml(line)}</span>` : escapeHtml(line)
  ).join("\n");
  chat.appendChild(div);
  chat.scrollTop = chat.scrollHeight;
}

function renderState(data) {
  const s = data.state || {};
  const slots = s.slots || {};
  const rows = Object.entries(slots).map(([k, v]) =>
    `<tr><td>${k}</td><td class="${v === null ? "" : "filled"}">${v === null ? "-" : escapeHtml(String(v))}</td></tr>`);
  rows.push(`<tr><td>task</td><td>${s.task ?? "-"}</td></tr>`);
  rows.push(`<tr><td>awaiting</td><td>${s.awaiting ?? "-"}</td></tr>`);
  rows.push(`<tr><td>pending action</td><td>${s.pending_action ? s.pending_action.type : "-"}</td></tr>`);
  rows.push(`<tr><td>active SIP</td><td>${s.active_sip_id ?? "-"}</td></tr>`);
  rows.push(`<tr><td>corrections</td><td>${(s.corrections || []).length}</td></tr>`);
  document.getElementById("slots").innerHTML = rows.join("");
  document.getElementById("debug").textContent =
    `intent     : ${data.intent} (${data.confidence})\nentities   : ${JSON.stringify(data.entities)}\n` +
    `action     : ${data.action}\nlatency    : ${data.latency_ms} ms\nsession    : ${data.session_id}`;
}

async function send(text) {
  addMessage(text, "user");
  try {
    const res = await fetch("/api/chat", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, message: text })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || res.statusText);
    sessionId = data.session_id;
    sessionStorage.setItem("sip_session", sessionId);
    addMessage(data.reply, "bot");
    renderState(data);
  } catch (err) {
    addMessage("Error talking to the server: " + err.message, "bot error");
  }
}

document.getElementById("composer").addEventListener("submit", e => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  send(text);
});

document.querySelectorAll("#suggestions button").forEach(b =>
  b.addEventListener("click", () => send(b.textContent)));

document.getElementById("reset").addEventListener("click", async () => {
  await fetch("/api/reset", { method: "POST", headers: { "Content-Type": "application/json" },
                              body: JSON.stringify({ session_id: sessionId }) });
  sessionStorage.removeItem("sip_session");
  sessionId = null;
  chat.innerHTML = "";
  addMessage(greeting, "bot");
  document.getElementById("slots").innerHTML = "";
  document.getElementById("debug").textContent = "-";
});

addMessage(greeting, "bot");
