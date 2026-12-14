// Eko Growth Worker: the Vercel front end. Plain JavaScript, no build step.
// The whole check-in lives in the browser as {eid, answers}; every click sends it to /api/checkin,
// which replays it on the server and returns what to show next.
"use strict";

const $main = document.getElementById("main");
const KEY = "eko-game-v2";

// ------------------------------------------------------------------ tiny markdown renderer
function esc(s) {
  return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
function inline(s) {
  const codes = [];
  let t = esc(s).replace(/`([^`]+)`/g, (_, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
  t = t.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, label, url) =>
    /^(https?:|#|mailto:)/.test(url) ? `<a href="${url}" target="_blank" rel="noopener">${label}</a>` : label);
  t = t.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  t = t.replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?!\w)/g, "$1<em>$2</em>");
  t = t.replace(/(^|\W)_([^_\s][^_]*?)_(?!\w)/g, "$1<em>$2</em>");
  return t.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codes[+i]}</code>`);
}
function cells(line) {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
}
function md(src) {
  const lines = String(src ?? "").replace(/\r/g, "").split("\n");
  const out = [];
  let para = [];
  let lists = []; // stack of {indent, tag}
  const flushPara = () => {
    if (para.length) out.push("<p>" + para.map((l, i) => inline(l.trim()) + (i < para.length - 1 && /\s{2}$/.test(l) ? "<br>" : " ")).join("") + "</p>");
    para = [];
  };
  const closeLists = (toIndent = -1) => {
    while (lists.length && lists[lists.length - 1].indent > toIndent) out.push(`</li></${lists.pop().tag}>`);
  };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (/^\s*```/.test(line)) {
      flushPara(); closeLists();
      const buf = [];
      for (i++; i < lines.length && !/^\s*```/.test(lines[i]); i++) buf.push(lines[i]);
      out.push(`<pre><code>${esc(buf.join("\n"))}</code></pre>`);
      continue;
    }
    if (/^\s*\|/.test(line) && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
      flushPara(); closeLists();
      const head = cells(line);
      let html = "<div class='tbl'><table><thead><tr>" + head.map((c) => `<th>${inline(c)}</th>`).join("") + "</tr></thead><tbody>";
      for (i += 2; i < lines.length && /^\s*\|/.test(lines[i]); i++) html += "<tr>" + cells(lines[i]).map((c) => `<td>${inline(c)}</td>`).join("") + "</tr>";
      i--;
      out.push(html + "</tbody></table></div>");
      continue;
    }
    const h = line.match(/^(#{1,6})\s+(.*)$/);
    if (h) { flushPara(); closeLists(); const n = Math.min(h[1].length + 1, 6); out.push(`<h${n}>${inline(h[2])}</h${n}>`); continue; }
    if (!line.trim()) { flushPara(); continue; }
    const li = line.match(/^(\s*)([-*]|\d+\.)\s+(.*)$/);
    if (li) {
      flushPara();
      const indent = li[1].length, tag = /\d/.test(li[2]) ? "ol" : "ul";
      const val = tag === "ol" ? ` value="${parseInt(li[2], 10)}"` : "";   // keep the numbers as written (0 = none of these)
      closeLists(indent);
      const top = lists[lists.length - 1];
      if (top && top.indent === indent) out.push(`</li><li${val}>`);
      else { lists.push({ indent, tag }); out.push(`<${tag}><li${val}>`); }
      out.push(inline(li[3]));
      if (/\s{2}$/.test(li[3])) out.push("<br>");
      continue;
    }
    if (lists.length && /^\s+\S/.test(line)) { out.push(" " + inline(line.trim())); continue; }
    closeLists();
    const bq = line.match(/^>\s?(.*)$/);
    if (bq) { flushPara(); out.push(`<blockquote>${inline(bq[1])}</blockquote>`); continue; }
    para.push(line);
  }
  flushPara(); closeLists();
  return out.join("");
}

// ------------------------------------------------------------------ helpers
function hero(title, text, chip = "Synthetic data · nothing real is contacted") {
  return `<div class="hero"><span class="chip"><span class="dot"></span>${esc(chip)}</span><h1>${esc(title)}</h1><p>${text}</p></div>`;
}
async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  let data;
  try { data = await r.json(); } catch { data = { error: `The server answered ${r.status}.` }; }
  if (!r.ok) { const e = new Error(data.error || `Error ${r.status}`); e.restart = !!data.restart; throw e; }
  return data;
}
const loadGame = () => { try { return JSON.parse(sessionStorage.getItem(KEY)); } catch { return null; } };
const saveGame = (g) => g ? sessionStorage.setItem(KEY, JSON.stringify(g)) : sessionStorage.removeItem(KEY);
const AV = { worker: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.7a2 2 0 0 1-.5 2.1L8 9.8a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.7.7a2 2 0 0 1 1.7 2z"/></svg>', plan: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6h11M9 12h11M9 18h11"/><path d="M3 6l1.5 1.5L7 5M3 12l1.5 1.5L7 11M3 18l1.5 1.5L7 17"/></svg>', you: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.6-7 8-7s8 3 8 7"/></svg>' };
function bubble(who, html) {
  return `<div class="msg ${who === "you" ? "you" : ""}"><div class="av">${AV[who] || AV.worker}</div><div class="bubble">${html}</div></div>`;
}

// ------------------------------------------------------------------ page: try a check-in
let people = null;
let gemini = { on: false, model: "" };
let view = null;     // last answer from /api/checkin
let busy = false;

async function pagePlay() {
  const head = hero("Try a check-in", `You play one <strong>synthetic</strong> micro-entrepreneur. The AI worker noticed something in your
    records and calls you. Answer in your own words. It codes your reasons with COM-B, picks help that fits, asks your OK before anything
    reaches your customers, and runs 8 simulated weeks. Simulated people answer for the other 29 entrepreneurs and the Eko team.`);
  const game = loadGame();
  if (!game) {
    $main.innerHTML = head + `<div class="spinner">Loading the people you can play...</div>`;
    try {
      if (!people) { const d = await api("/api/people"); people = d.people; gemini = { on: !!d.gemini, model: d.model || "" }; }
    }
    catch (e) { $main.innerHTML = head + `<div class="alert warn">${esc(e.message)}</div>`; return; }
    const opts = people.map((p) => `<option value="${esc(p.id)}" ${p.id === "P09" ? "selected" : ""}>${esc(p.id)}  ${esc(p.name)}: ${esc(p.business)} (${esc(p.path)})</option>`).join("");
    const modeHtml = gemini.on
      ? `<div class="radios"><label><input type="checkbox" id="usegem" checked> Let Gemini (${esc(gemini.model)}) run the conversation and read your answers</label></div>
         <p class="caption">Gemini decides what to ask next, codes your reasons and words the help, using everything you said earlier. The rules still decide what is allowed. Each turn takes a few seconds. Untick it for the offline mode.</p>`
      : `<div class="alert warn">Offline mode: Gemini is not switched on for this site yet (the owner has not added GEMINI_API_KEY in the Vercel settings). The built-in stand-in reads your answers, not a real language model, so expect a multiple-choice question when it is not sure.</div>`;
    $main.innerHTML = head + `<label class="lbl" for="who">Who do you want to play?</label><select id="who">${opts}</select>
      ${modeHtml}
      <button class="primary" id="start">Start the check-in</button>`;
    document.getElementById("start").onclick = () => {
      const g = document.getElementById("usegem");
      saveGame({ eid: document.getElementById("who").value, answers: [], mode: g && g.checked ? "gemini" : "offline", tape: [] });
      view = null; pagePlay();
    };
    return;
  }
  if (!view || view.eid !== game.eid || view._n !== game.answers.length) {
    $main.innerHTML = head + `<div class="spinner">${game.mode === "gemini" ? "Gemini is reading the records and starting the call..." : "The worker is reading everyone's records..."}</div>`;
    try { view = await api("/api/checkin", game); view._n = game.answers.length; keepTape(game, view); }
    catch (e) { return showError(head, e); }
  }
  renderGame(head, view);
}

function showError(head, e) {
  $main.innerHTML = head + `<div class="alert warn">${esc(e.message)}${e.restart ? "<br>This saved game no longer fits, so please start again." : ""}</div>
    <button class="primary" id="again">Start over</button>`;
  document.getElementById("again").onclick = restart;
}
function restart() { saveGame(null); view = null; pagePlay(); }
function keepTape(game, v) { if (v.tape) { game.tape = v.tape; saveGame(game); } }

function renderGame(head, v) {
  const intro = v.intro;
  let html = head + `<div class="card">${md(intro.who)}
      <p><strong>What the worker saw in your last 12 weeks:</strong> ${inline(intro.saw)}<br><strong>So it put you on:</strong> ${inline(intro.path)}</p>
      <div class="caption">The worker's goal: ${inline(intro.goal)}</div>
      ${v.model_on ? `<div class="caption">Gemini mode on (${esc(v.model)}). The rules still decide what is allowed.</div>` : ""}
      <div class="caption">Your answers are read by ${esc(v.reader || "the offline stand-in")}.</div></div>
    ${v.note ? `<div class="alert warn">${esc(v.note)}</div>` : ""}
    <button id="over">Start over with someone else</button>`;
  html += `<div class="play"><div class="chat">`;
  for (const e of v.events) html += e.who === "note" ? `<div class="note">${md(e.text)}</div>` : bubble(e.who, md(e.text));
  html += v.finished ? resultHtml(v) : questionHtml(v.question, v.me);
  html += `</div>` + (v.activity ? activityHtml(v.activity) : "") + `</div>`;
  $main.innerHTML = html;
  document.getElementById("over").onclick = restart;
  wireTabs();
  if (v.finished) wireResult(v); else wireQuestion(v.question);
}

function questionHtml(q, me) {
  let h = `<div class="ask">`;
  if (q.title) h += `<h3>${esc(q.title)}</h3>`;
  if (q.info) h += `<div class="alert">${inline(q.info)}</div>`;
  if (q.kind === "chat") {
    for (const c of q.chat) h += bubble(c.who, md(c.text));
    if (q.reasoning) h += `<p class="caption">Worker's reasoning: ${esc(q.reasoning)}</p>`;
    if (q.finish) h += bubble("worker", md(q.say)) + `<div class="row"><div><button class="primary" id="cont">Continue</button></div></div>`;
    else h += `<label class="lbl" for="t">${esc(q.label)}</label><textarea id="t"></textarea><div class="row"><div><button class="primary" id="send">Send</button></div></div>`;
    return h + `<div id="err"></div></div>`;
  }
  if (q.hint && q.kind === "live_checkin") h += `<p class="caption">${inline(q.hint)}</p>`;
  if (q.hint && q.kind === "approval") h += `<p class="caption">${inline(q.hint)}</p>`;
  h += bubble("worker", md(q.say));
  if (q.kind === "live_checkin") {
    h += `<label class="lbl" for="t">${esc(q.label)}</label><textarea id="t"></textarea><div class="row"><div><button class="primary" id="send">Send</button></div></div>`;
  } else if (q.kind === "live_confirm") {
    h += `<div class="row"><button class="primary" id="yes">Yes, that's right</button><button id="no">No, that's wrong</button></div>`;
  } else if (q.kind === "clarify") {
    h += `<label class="lbl">Pick one or two</label><div class="choices">` +
      Object.entries(q.options).sort(([a], [b]) => (a === "0") - (b === "0") || a.localeCompare(b, undefined, { numeric: true })).map(([k, t]) => `<label><input type="checkbox" value="${esc(k)}"> ${esc(k)}. ${esc(t)}</label>`).join("") +
      `</div><div class="row"><div><button class="primary" id="send">Send</button></div></div>`;
  } else if (q.kind === "approval") {
    h += `<label class="lbl">Your answer</label><div class="radios">
      <label><input type="radio" name="ch" value="reply" checked> Answer in my own words</label>
      <label><input type="radio" name="ch" value="approve"> Approve</label>
      <label><input type="radio" name="ch" value="edit"> Approve with my own wording</label>
      <label><input type="radio" name="ch" value="decline"> Decline</label></div>
      <div id="extra"></div><div class="row"><div><button class="primary" id="send">Send answer</button></div></div>`;
  } else if (q.kind === "live_midpoint") {
    h += `<label class="lbl" for="t">${esc(q.label)}</label><textarea id="t"></textarea>
      <label class="lbl">Is it helping so far?</label><div class="radios">
      <label><input type="radio" name="w" value="yes" checked> Yes</label><label><input type="radio" name="w" value="no"> No</label></div>
      <div id="menu"></div>
      <div class="row"><div><button class="primary" id="send">Send</button></div></div>`;
  }
  return h + `<div id="err"></div></div>`;
}

function warn(text) { document.getElementById("err").innerHTML = `<div class="alert warn">${esc(text)}</div>`; }

async function send(answer) {
  if (busy) return;
  busy = true;
  document.querySelectorAll(".ask button").forEach((b) => (b.disabled = true));
  const game = loadGame();
  document.getElementById("err").innerHTML = `<div class="spinner">${game.mode === "gemini" ? "Gemini is thinking..." : "The worker is carrying on..."}</div>`;
  const next = { eid: game.eid, answers: [...game.answers, answer], mode: game.mode || "offline", tape: game.tape || [] };
  try {
    view = await api("/api/checkin", next);
    view._n = next.answers.length;
    if (view.tape) next.tape = view.tape;
    saveGame(next);
    busy = false;
    pagePlay();
    window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
  } catch (e) {
    busy = false;
    document.querySelectorAll(".ask button").forEach((b) => (b.disabled = false));
    if (e.restart) return showError(hero("Try a check-in", ""), e);
    warn(e.message + " Please try again.");
  }
}

function wireQuestion(q) {
  const val = (id) => (document.getElementById(id)?.value || "").trim();
  const btn = (id, fn) => { const b = document.getElementById(id); if (b) b.onclick = fn; };
  if (q.kind === "live_checkin") {
    btn("send", () => val("t") ? send({ kind: q.kind, text: val("t") }) : warn("Please type an answer, even a short one."));
  } else if (q.kind === "live_confirm") {
    btn("yes", () => send({ kind: q.kind, correct: true }));
    btn("no", () => send({ kind: q.kind, correct: false }));
  } else if (q.kind === "clarify") {
    const boxes = [...document.querySelectorAll(".choices input")];
    boxes.forEach((b) => (b.onchange = () => {
      const n = boxes.filter((x) => x.checked).length;
      boxes.forEach((x) => (x.disabled = !x.checked && n >= 2));
    }));
    btn("send", () => {
      const picks = boxes.filter((b) => b.checked).map((b) => b.value);
      picks.length ? send({ kind: q.kind, choices: picks }) : warn("Please pick at least one.");
    });
  } else if (q.kind === "approval") {
    const extra = document.getElementById("extra");
    const choice = () => document.querySelector("input[name=ch]:checked").value;
    const draw = () => {
      const c = choice();
      extra.innerHTML = c === "reply" ? `<label class="lbl" for="t">Your reply (for example: yes / no, because ... / send it, but say ...)</label><input type="text" id="t"><p class="caption">Read by ${esc(view && view.reader || "the offline stand-in")}. Only a clear yes lets anything go out.</p>`
        : c === "edit" ? `<label class="lbl" for="t">Type the message you want to send instead</label><textarea id="t"></textarea>`
        : c === "decline" ? `<label class="lbl" for="t">Why not? (one line)</label><input type="text" id="t">` : "";
    };
    document.querySelectorAll("input[name=ch]").forEach((r) => (r.onchange = draw));
    draw();
    btn("send", () => (choice() === "reply" && !val("t")) ? warn("Please type a reply, even a short one.")
      : send({ kind: q.kind, choice: choice(), text: val("t") }));
  } else if (q.kind === "chat") {
    btn("cont", () => send({ kind: "chat_continue" }));
    btn("send", () => val("t") ? send({ kind: "chat", text: val("t") }) : warn("Please type an answer, even a short one."));
  } else if (q.kind === "live_midpoint") {
    const working = () => document.querySelector("input[name=w]:checked").value === "yes";
    const menu = document.getElementById("menu");
    const opts = Object.entries(q.options || {});
    const draw = () => {
      // Not helping: the worker reads out 2-3 numbered options that fit this person, and 0 = none of these.
      menu.innerHTML = !working() && opts.length ? bubble("worker", md("Thank you for telling me. Would one of these suit you better?")) +
        `<div class="radios">` + opts.map(([k, t]) => `<label><input type="radio" name="pick" value="${esc(k)}"> ${esc(k)}. ${esc(t)}</label>`).join("") +
        `<label><input type="radio" name="pick" value="0"> 0. None of these</label></div>
        <p class="caption">On a real call you would say or press the number. Leave it empty and the worker chooses for you.</p>` : "";
    };
    document.querySelectorAll("input[name=w]").forEach((r) => (r.onchange = draw));
    draw();
    btn("send", () => {
      const p = document.querySelector("input[name=pick]:checked");
      send({ kind: q.kind, text: val("t"), working: working(), ...(p && !working() ? { pick: p.value } : {}) });
    });
  }
}

// ------------------------------------------------------------------ the worker activity panel (all simulated)
const words = (s) => String(s || "").replace(/_/g, " ");
function section(title, n, body, open = true) {
  return `<details ${open ? "open" : ""}><summary>${esc(title)} (${n})</summary>${body}</details>`;
}
const none = `<p class="caption">None yet.</p>`;
// 14 Dec 2026: four tabs, the same as the Streamlit page. The HTML for Why, What it did and Memory is made on
// the server by webapp/render.py, which the Streamlit app uses too.
let panelTab = "why";
function activityHtml(a) {
  const H = a.html || {};
  const tabs = [["why", "Why"], ["did", `Actions (${a.actions ? a.actions.length : 0})`], ["memory", "Memory"], ["safe", `Checks (${a.checks.length})`]];
  let h = `<aside class="activity"><span class="chip"><span class="dot"></span>Live · simulated</span><h3>The worker's side</h3>
    <p class="caption">Simulated week ${a.week} of 8. Nothing real is sent: every 'sent' action is written to a local outbox file,
    and the Eko team's answers come from simulated people.</p>
    <div class="tabs" role="tablist">` + tabs.map(([k, t]) => `<button type="button" role="tab" id="tab-${k}" data-tab="${k}" aria-selected="${k === panelTab}">${esc(t)}</button>`).join("") + `</div>`;
  h += `<section class="tabpane" data-pane="why" ${panelTab === "why" ? "" : "hidden"}><p class="caption">How the worker got from your numbers to its plan:
    what it saw, why it thinks it is happening (COM-B), what it chose and why that targets the barrier, and what it checked later.</p>${H.why || ""}</section>`;
  h += `<section class="tabpane" data-pane="did" ${panelTab === "did" ? "" : "hidden"}>${H.legend || ""}${H.did || ""}` +
    (a.plan_note ? `<p class="caption">Note: ${esc(a.plan_note)}</p>` : "") + `</section>`;
  h += `<section class="tabpane" data-pane="memory" ${panelTab === "memory" ? "" : "hidden"}>${H.memory || ""}</section>`;
  let safe = `<p class="caption">Every action goes through the permission guard first. Low-risk tools run on their own, anything that reaches customers
      needs your OK, and forbidden tools (credit, prices, rewards, exporting contacts) are always blocked.</p>` +
    (a.checks.length ? a.checks.map((c) => `<div class="arow"><span class="badge b-${esc(c.outcome)}">${esc(c.outcome)}</span>
      <div>${esc(c.tool)}<div class="caption">${esc(c.reason)} · permission level ${esc(words(c.tier).toLowerCase())}</div></div></div>`).join("") : none);
  safe += `<h4>Approval requests</h4>` + (a.approvals.length ? "<ul>" + a.approvals.map((x) =>
    `<li>${esc(x.question)}<br><em>asked: ${esc(x.who)} · answer: ${esc(x.status === "answered" ? x.answer : "waiting for an answer")}</em></li>`).join("") + "</ul>" : none);
  safe += `<h4>Handoffs to the Eko team</h4>` + (a.eko.length ? "<ul>" + a.eko.map((x) => `<li>${esc(x.question)}<br><em>${esc(words(x.kind))} · ${esc(x.status === "answered" ? x.answer : "waiting")}</em></li>`).join("") + "</ul>" : none);
  h += `<section class="tabpane" data-pane="safe" ${panelTab === "safe" ? "" : "hidden"}>${safe}</section>`;
  return h + `</aside>`;
}
function wireTabs(root = document) {
  root.querySelectorAll(".tabs button").forEach((b) => (b.onclick = () => {
    panelTab = b.dataset.tab;
    root.querySelectorAll(".tabs button").forEach((x) => x.setAttribute("aria-selected", x === b));
    root.querySelectorAll(".tabpane").forEach((p) => (p.hidden = p.dataset.pane !== panelTab));
  }));
}

// ------------------------------------------------------------------ the result
function chartSvg(series, unit) {
  const W = 640, H = 260, L = 48, R = 12, T = 12, B = 34;
  const ys = [...series.You, ...series["Holdout average"]];
  let lo = Math.min(...ys), hi = Math.max(...ys);
  const pad = (hi - lo) * 0.1 || 1; lo -= pad; hi += pad;
  const x = (i) => L + (i * (W - L - R)) / (series.week.length - 1);
  const y = (v) => T + ((hi - v) * (H - T - B)) / (hi - lo);
  const line = (vals, color) => `<polyline fill="none" stroke="${color}" stroke-width="2.5" points="${vals.map((v, i) => `${x(i)},${y(v)}`).join(" ")}"/>` +
    vals.map((v, i) => `<circle cx="${x(i)}" cy="${y(v)}" r="3.5" fill="${color}"><title>Week ${series.week[i]}: ${v}</title></circle>`).join("");
  let grid = "";
  for (let k = 0; k <= 4; k++) {
    const v = lo + ((hi - lo) * k) / 4;
    grid += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="#E3E7EA"/><text x="${L - 6}" y="${y(v) + 4}" font-size="11" text-anchor="end" fill="#555B63">${Math.round(v * 10) / 10}</text>`;
  }
  series.week.forEach((w, i) => (grid += `<text x="${x(i)}" y="${H - 14}" font-size="11" text-anchor="middle" fill="#555B63">${w}</text>`));
  grid += `<text x="${(L + W - R) / 2}" y="${H - 1}" font-size="11" text-anchor="middle" fill="#555B63">week</text>`;
  return `<div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(unit)} each week">${grid}${line(series["Holdout average"], "#9AA3AB")}${line(series.You, "#0B5D63")}</svg>
    <div class="legend"><span><i style="background:#0B5D63"></i>You</span><span><i style="background:#9AA3AB"></i>Holdout average</span></div></div>`;
}

function resultHtml(v) {
  const r = v.result;
  let h = `<div class="ask"><div class="done"><span class="dot"></span><div>The worker ran all ${r.weeks} simulated weeks, checked progress at week 4, and answered the Eko team and the other 29 entrepreneurs along the way.</div></div>
    <h2>Your result (simulated)</h2>`;
  if (r.series) h += `<p class="caption">${esc(r.unit)} each week: you vs the average of people on your path in the holdout group (who got no help).</p>` + chartSvg(r.series, r.unit);
  if (r.lines.length) h += "<ul>" + r.lines.map((l) => `<li>${inline(l)}</li>`).join("") + "</ul>";
  if (r.group) h += `<p><strong>${inline(r.group)}</strong></p>`;
  if (r.outbox) {
    const rows = r.outbox_mine.map((l) => { try { return JSON.parse(l); } catch { return l; } });
    h += `<details><summary>Everything the worker 'sent' (nothing real was contacted)</summary>
      <p><button id="dl">Download outbox.jsonl</button></p><pre>${esc(JSON.stringify(rows, null, 2))}</pre></details>`;
  }
  return h + `</div>`;
}

function wireResult(v) {
  const b = document.getElementById("dl");
  if (!b) return;
  b.onclick = () => {
    const url = URL.createObjectURL(new Blob([v.result.outbox], { type: "application/json" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: "outbox.jsonl" });
    document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
  };
}

// ------------------------------------------------------------------ page: results and about
let saved = null;
async function getSaved() { return saved || (saved = await api("/api/results")); }
const pct = (x) => `${Math.round(x * 100)}%`;
const stripTitle = (s) => (s.startsWith("#") ? s.split("\n").slice(1).join("\n") : s);

function table(rows, cols, firstHeader) {
  return "<div class='tbl'><table><thead><tr>" + [firstHeader, ...cols.map((c) => c[1])].map((c) => `<th>${esc(c)}</th>`).join("") +
    "</tr></thead><tbody>" + rows.map(([name, row]) => "<tr><td>" + esc(name) + "</td>" + cols.map(([k]) => `<td>${esc(row[k])}</td>`).join("") + "</tr>").join("") + "</tbody></table></div>";
}

async function pageResults() {
  const top = hero("Results of the automatic runs", `Saved results produced by <code>run_all.sh</code> on synthetic data. The worker runs on its own,
    simulated people answer its questions, and its effect is measured against a holdout group of 6 people picked at random.`, "Reproducible · synthetic data");
  $main.innerHTML = top + `<div class="spinner">Loading...</div>`;
  let d;
  try { d = await getSaved(); } catch (e) { $main.innerHTML += `<div class="alert warn">${esc(e.message)}</div>`; return; }
  let h = top;
  const mw = d["many_worlds.json"];
  if (mw) {
    const b = mw.base;
    const m = (v, k, help) => `<div class="metric"><div class="v">${v}</div><div class="k">${k}</div><div class="h">${esc(help)}</div></div>`;
    h += `<h2>Across ${b.worlds} simulated worlds</h2><p class="caption">Same people and same worker; only the chance in the simulated world changes.</p><div class="metrics">` +
      m(pct(b.share_goal_sales), "Sales target met", `Mean lift ${b.sales_did_mean_pct}% (target 5%)`) +
      m(pct(b.share_goal_repeat), "Repeat target met", `Mean lift ${b.repeat_did_mean_pp} points (target 5)`) +
      m(pct(b.share_goal_readoption), "Re-adoption target met", `Mean ${pct(b.readoption_treated_mean)} treated vs ${pct(b.readoption_holdout_mean)} holdout (target 35%)`) +
      m(pct(b.share_pooled_significant), "Pooled test significant", "") +
      `</div><p class="caption">Share of worlds in which each target was met.</p>`;
  }
  if (d["many_worlds.md"]) h += `<details><summary>Sensitivity sweeps (how the results change with the assumed effect sizes)</summary>${md(stripTitle(d["many_worlds.md"]))}</details>`;
  if (d["scenario_results.md"]) h += `<h2>One normal run and three adverse scenarios</h2>${md(stripTitle(d["scenario_results.md"]))}`;
  const ab = d["ablation.json"];
  if (ab) {
    h += `<h2>Ablation: which parts of the worker matter</h2><p class="caption">Five versions of the worker, 30 simulated worlds each.</p>` +
      table(Object.entries(ab), [["repeat_lift_pp", "Repeat lift (points)"], ["sales_lift_pct", "Sales lift (%)"], ["readoption_treated", "Re-adoption (treated)"],
        ["worlds_meeting_all_three", "Worlds meeting all 3"], ["pooled_significant", "Pooled test significant"], ["match_rate_mean", "Help matching a true reason"]], "");
  }
  const mc = d["model_comparison.json"];
  if (mc && mc.length) {
    const keys = Object.keys(mc[0]).filter((k) => k !== "errors" && k !== "approach");
    h += `<h2>Reading reasons from interview text: methods compared</h2>` + table(mc.map((m) => [m.approach, m]), keys.map((k) => [k, k]), "approach");
  }
  $main.innerHTML = h;
}

// ------------------------------------------------------------------ page: all 30 (14 Dec 2026)
let groupData = null;
async function pageGroup() {
  const top = hero("How the worker handled all 30", `One normal run of the worker over the 30 synthetic entrepreneurs (the same run as the
    scenario results). Each card shows the path the data put the person on, the main barrier the worker found and its COM-B component,
    the help it chose, who acted, and the person's own result after 8 weeks. Click anyone to see the full decision trail and the worker's memory.`,
    "Whole group · simulated run");
  $main.innerHTML = top + `<div class="spinner">Loading the group...</div>`;
  try { groupData = groupData || await api("/api/group"); } catch (e) { $main.innerHTML = top + `<div class="alert warn">${esc(e.message)}</div>`; return; }
  const g = groupData;
  const filters = [["all", "All paths"], ...Object.entries(g.paths)].map(([k, t], i) =>
    `<label><input type="radio" name="gp" value="${esc(k)}" ${i ? "" : "checked"}> ${esc(t)}</label>`).join("");
  $main.innerHTML = top + g.summary + g.legend + `<div class="radios" id="gpf">${filters}</div>` + g.tiles +
    `<details><summary>Table view of all 30</summary>${g.table}</details>
     <h2 id="who-h">One person's decision trail</h2><p class="caption" id="who-c">Click a card above, or pick someone here.</p>
     <select id="who-s">${g.people.map((p) => `<option value="${esc(p.id)}" ${p.id === "P19" ? "selected" : ""}>${esc(p.id)}  ${esc(p.name)}</option>`).join("")}</select>
     <div class="person" id="person"></div>`;
  document.querySelectorAll("#gpf input").forEach((r) => (r.onchange = () => {
    document.querySelectorAll(".k-tile").forEach((t) => (t.hidden = r.value !== "all" && t.dataset.path !== r.value));
    document.querySelectorAll(".k-col").forEach((c) => (c.hidden = ![...c.querySelectorAll(".k-tile")].some((t) => !t.hidden)));
  }));
  const show = async (eid, scroll) => {
    document.getElementById("who-s").value = eid;
    document.querySelectorAll("button.k-tile").forEach((t) => t.classList.toggle("k-on", t.dataset.eid === eid));
    const box = document.getElementById("person");
    box.innerHTML = `<div class="spinner">Loading...</div>`;
    try {
      const p = await api(`/api/group?eid=${encodeURIComponent(eid)}`);
      box.innerHTML = `<div class="ptrail"><h3>${esc(p.eid)} ${esc(p.name)}: ${esc(p.business)}</h3>${p.trail}</div><div class="pmem card"><h3>Memory</h3>${p.memory}</div>`;
      if (scroll) document.getElementById("who-h").scrollIntoView({ behavior: "smooth" });
    } catch (e) { box.innerHTML = `<div class="alert warn">${esc(e.message)}</div>`; }
  };
  document.querySelectorAll("button.k-tile").forEach((t) => (t.onclick = () => show(t.dataset.eid, true)));
  document.getElementById("who-s").onchange = (ev) => show(ev.target.value, false);
  show("P19", false);
}

async function pageAbout() {
  $main.innerHTML = `<div class="spinner">Loading...</div>`;
  const top = hero("About the prototype", "How the Eko Growth Worker is built, how to run it, and what it found.", "Prototype · version 2");
  try {
    const text = (await getSaved()).readme || "README not found.";
    $main.innerHTML = top + md(text.startsWith("# ") ? text.split("\n").slice(1).join("\n") : text);
  }
  catch (e) { $main.innerHTML = `<div class="alert warn">${esc(e.message)}</div>`; }
}

// ------------------------------------------------------------------ router
const pages = { play: pagePlay, group: pageGroup, results: pageResults, about: pageAbout };
function route() {
  const p = (location.hash || "#play").slice(1);
  const page = pages[p] ? p : "play";
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("on", a.dataset.page === page));
  $main.classList.toggle("wide", page === "play" || page === "group");
  window.scrollTo(0, 0);
  pages[page]();
}
window.addEventListener("hashchange", route);
route();
