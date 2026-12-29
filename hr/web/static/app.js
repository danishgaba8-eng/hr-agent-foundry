"use strict";
const $ = (id) => document.getElementById(id);
const messages = $("messages"), box = $("question");
const starters = $("starters");
let working = false;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// The agent's text is never used as HTML: every piece goes in as text, so nothing in an answer can run.
function inline(parent, text) {
  for (const part of text.split(/(\*\*[^*]+\*\*|`[^`]+`)/)) {
    if (/^\*\*[^*]+\*\*$/.test(part)) parent.append(el("strong", "", part.slice(2, -2)));
    else if (/^`[^`]+`$/.test(part)) parent.append(el("code", "", part.slice(1, -1)));
    else if (part) parent.append(part);
  }
  return parent;
}

function formatted(parent, text) {
  const lines = text.split("\n");
  const cells = (row) => row.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
  let list = null;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.trim().startsWith("|") && /^[\s|:-]+$/.test(lines[i + 1] || "") && lines[i + 1].includes("-")) {
      const table = el("table"), head = el("tr"), wrap = el("div", "table");
      cells(line).forEach((c) => head.append(inline(el("th"), c)));
      table.append(head);
      for (i += 2; i < lines.length && lines[i].trim().startsWith("|"); i++) {
        const row = el("tr");
        cells(lines[i]).forEach((c) => row.append(inline(el("td"), c)));
        table.append(row);
      }
      i--; wrap.append(table); parent.append(wrap); list = null;
      continue;
    }
    const bullet = line.match(/^\s*[-*•]\s+(.*)/), number = line.match(/^\s*(\d+)[.)]\s+(.*)/);
    if (bullet || number) {
      const kind = bullet ? "UL" : "OL";
      if (!list || list.tagName !== kind) {
        list = el(kind.toLowerCase());
        if (number) list.start = Number(number[1]);
        parent.append(list);
      }
      list.append(inline(el("li"), bullet ? bullet[1] : number[2]));
      continue;
    }
    if (!line.trim()) continue;
    list = null;
    const heading = line.match(/^#{1,6}\s+(.*)/);
    parent.append(inline(el(heading ? "h3" : "p"), heading ? heading[1] : line));
  }
}

function showAnswer(reply, data) {
  formatted(reply, data.text);
  for (const f of data.files) {
    if (f.image) {
      const img = el("img"); img.src = f.url; img.alt = "Chart made by the agent";
      img.onerror = () => img.replaceWith(el("p", "problem", "The chart couldn't be loaded. Ask for it again."));
      reply.append(img);
    } else {
      const link = el("a", "", `Download ${f.name}`); link.href = f.url; reply.append(link);
    }
  }
  if (data.procurement) {
    const card = el("details", "supplier"), facts = el("dl");
    card.append(el("summary", "", data.procurement.failed ? "The procurement agent didn't answer"
      : "Supplier figures come from the procurement agent"));
    for (const [title, value] of [["Sent to it", data.procurement.asked], ["Its answer", data.procurement.answer]]) {
      if (!value) continue;
      const dd = el("dd"); formatted(dd, value); facts.append(el("dt", "", title), dd);
    }
    card.append(facts); reply.append(card);
  }
  if (data.unconfirmed_procurement)
    reply.append(el("p", "problem", "The procurement agent wasn't called for this question, so treat its figures as unconfirmed."));
  if (data.cut_short) reply.append(el("p", "problem", "This answer was cut short."));
  if (data.policies.length) reply.append(el("p", "policies", "Policies cited: " + data.policies.join(", ")));
}

function showConsent(reply, data) {
  reply.append(el("p", "", "To read your HR record, the HR tools need your permission. You only do this once."));
  const open = el("a", "button", "Allow HR tools"), go = el("button", "quiet", "I've allowed it, continue");
  open.href = data.link; open.target = "_blank"; open.rel = "noopener noreferrer";
  go.type = "button";
  go.onclick = () => { if (!working) { reply.remove(); ask("/api/resume", {}); } };
  const row = el("p"); row.append(open, " ", go); reply.append(row);
}

async function post(url, body) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  return r.json();
}

async function ask(url, body) {
  working = true; $("send").disabled = true; $("new").disabled = true;
  const reply = el("div", "reply"), status = el("p", "policies", "Working on it…");
  reply.append(status); messages.append(reply); status.scrollIntoView({ block: "end" });
  const slow = setTimeout(() => { status.textContent = "Still working. The first question after a break can take up to two minutes."; }, 15000);
  let data;
  try { data = await post(url, body); }
  catch { data = { kind: "error", message: "I couldn't reach the app. Check that it's running and try again." }; }
  clearTimeout(slow); status.remove();
  if (data.kind === "answer") showAnswer(reply, data);
  else if (data.kind === "consent") showConsent(reply, data);
  else reply.append(el("p", "problem", data.message));
  working = false; $("send").disabled = false; $("new").disabled = false;
  reply.scrollIntoView({ block: "nearest" }); box.focus();
}

function send(text) {
  text = text.trim();
  if (!text || working) return;
  starters.hidden = true;
  messages.append(el("div", "mine", text));
  box.value = "";
  ask("/api/chat", { message: text });
}

$("ask").onsubmit = (e) => { e.preventDefault(); send(box.value); };
box.onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(box.value); } };
starters.querySelectorAll("button").forEach((b) => { b.onclick = () => send(b.textContent); });
$("new").onclick = async () => { await post("/api/new", {}); messages.replaceChildren(starters); starters.hidden = false; box.focus(); };
$("signout").onclick = async () => { await post("/logout", {}); location.href = "/"; };

fetch("/api/me").then((r) => r.json()).then((me) => {
  $(me.signed_in ? "chat" : "signin").hidden = false;
  if (me.signed_in) { $("person").hidden = false; $("who").textContent = me.name; $("who").title = me.email; box.focus(); }
  if (new URLSearchParams(location.search).get("signin") === "failed" && !me.signed_in) $("failed").hidden = false;
});
