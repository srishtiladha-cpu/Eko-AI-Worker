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
function hero(title, text, chip = "") {
  return `<header class="phead">${chip ? `<p class="kick"><span class="dot"></span>${esc(chip)}</p>` : ""}<h1>${esc(title)}</h1>${text ? `<p class="lead">${text}</p>` : ""}</header>`;
}
// The context bar at the top of every page: who you are playing and which week (check-in), or the page name.
const $ctx = document.getElementById("ctx");
function setCtx(html) { $ctx.innerHTML = html; }
function weeksHtml(week) {
  const w = Math.max(0, Math.min(8, +week || 0));
  let h = `<div class="weeks" role="img" aria-label="Simulated week ${w} of 8">` + (w === 0 ? "<b>W0</b>" : "");
  for (let i = 1; i <= 8; i++) h += i === w ? `<b>W${w}</b>` : `<i class="${i < w ? "past" : ""}"></i>`;
  return h + `<span>of 8</span></div>`;
}
function personCtx(intro, week) {
  const m = String(intro && intro.who || "").match(/\*\*([^*]+)\*\*:?\s*([^,]*)/);
  const name = m ? m[1] : "You", biz = m ? m[2] : "";
  return `<div class="av" aria-hidden="true">${esc(name[0] || "?")}</div><div class="who"><b>${esc(name)}</b><span>${esc(biz)}</span></div>` + weeksHtml(week);
}
// Undo: every answer can be taken back for a few seconds (the server replays the game from the answers).
let undoTimer = null;
function toast(text, onUndo, ms = 7000) {
  const t = document.getElementById("toast");
  clearTimeout(undoTimer);
  t.innerHTML = `<span>${esc(text)}</span>` + (onUndo ? `<button type="button" id="undo">Undo</button>` : "");
  t.hidden = false;
  if (onUndo) document.getElementById("undo").onclick = () => { t.hidden = true; onUndo(); };
  undoTimer = setTimeout(() => (t.hidden = true), ms);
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
const eko = (t) => String(t ?? "").replace(/\*\*Assistant:\*\*/g, "**Eko:**");
function bubble(who, html) {
  return `<div class="msg ${who === "you" ? "you" : ""}"><div class="av">${AV[who] || AV.worker}</div><div class="bubble">${html}</div></div>`;
}

// ------------------------------------------------------------------ page: try a check-in
let people = null;
let gemini = { on: false, model: "" };
let view = null;     // last answer from /api/checkin
let busy = false;
let pickedId = "P09";
// Three people worth playing first, and what each one shows (checked against their synthetic records).
const START_PICKS = [["P09", "Records and field notes disagree"], ["P01", "Shares a phone, so a field agent visits"],
  ["P11", "Own smartphone: WhatsApp voice notes"]];

async function pagePlay() {
  const game = loadGame();
  const head = game ? "" : hero("Try a check-in", `Play one of 30 <strong>synthetic</strong> entrepreneurs. Eko spotted something in your records
    and calls you. Answer in your own words: it works out what is holding you back, suggests help that fits, and asks your OK before
    anything reaches your customers. Then it runs 8 simulated weeks.`);
  if (!game) {
    setCtx(`<span class="title">Check-in</span>`);
    $main.innerHTML = head + `<div class="spinner">Loading the people you can play...</div>`;
    try {
      if (!people) { const d = await api("/api/people"); people = d.people; gemini = { on: !!d.gemini, model: d.model || "" }; }
    }
    catch (e) { $main.innerHTML = head + `<div class="alert warn">${esc(e.message)}</div>`; return; }
    // 15 Dec 2026: pick a person from cards (their situation and their own words), not a dropdown of codes.
    const byId = Object.fromEntries(people.map((p) => [p.id, p]));
    const picks = START_PICKS.filter(([id]) => byId[id]);
    const startIds = new Set(picks.map(([id]) => id));
    const card = (p, tag) => `<label class="pcard">
        <input type="radio" name="who" value="${esc(p.id)}" ${p.id === pickedId ? "checked" : ""}>
        ${tag ? `<span class="pc-tag">${esc(tag)}</span>` : ""}
        <span class="pc-name">${esc(p.name)}</span><span class="pc-biz">${esc(p.business)}</span>
        ${p.quote ? `<span class="pc-quote">“${esc(p.quote)}”</span>` : ""}
        ${p.situation ? `<span class="pc-sit">${esc(p.situation)}</span>` : ""}
        <span class="pc-ch">${esc([p.channel, p.language].filter(Boolean).join(" · "))}</span></label>`;
    const groups = {};
    people.filter((p) => !startIds.has(p.id)).forEach((p) => (groups[p.path] = groups[p.path] || []).push(p));
    const plain = (path) => { const t = path.replace(/^Path \d+:\s*/, ""); return t.charAt(0).toUpperCase() + t.slice(1); };
    const modeHtml = gemini.on
      ? `<label class="pc-mode"><input type="checkbox" id="usegem" checked> Gemini (${esc(gemini.model)}) runs the conversation. Untick for the faster offline mode.</label>`
      : `<p class="pc-mode">Offline mode: a built-in stand-in reads your answers, and asks a multiple-choice question when it is not sure.</p>`;
    $main.innerHTML = head + `<form class="picker" id="picker" aria-labelledby="pick-h">
      <h2 id="pick-h">Who do you want to play?</h2>
      ${picks.length ? `<section class="pgroup"><h3>Good places to start</h3><div class="pgrid">${picks.map(([id, tag]) => card(byId[id], tag)).join("")}</div></section>` : ""}
      ${Object.entries(groups).sort(([a], [b]) => a.localeCompare(b, undefined, { numeric: true })).map(([path, ps]) => `<section class="pgroup"><h3>${esc(plain(path))} <span>${ps.length}</span></h3>
        <div class="pgrid">${ps.map((p) => card(p)).join("")}</div></section>`).join("")}
      <div class="pbar-go"><p id="pick-now" aria-live="polite"></p>${modeHtml}<button class="primary" type="submit" id="start">Start<span class="wide-only"> the check-in</span></button></div>
    </form>`;
    const now = () => {
      const p = byId[(document.querySelector("input[name=who]:checked") || {}).value];
      document.getElementById("pick-now").innerHTML = p ? `Playing <b>${esc(p.name)}</b>, ${esc(p.business.toLowerCase())}` : "Pick someone above";
      document.getElementById("start").disabled = !p;
    };
    document.querySelectorAll("input[name=who]").forEach((r) => (r.onchange = () => { pickedId = r.value; now(); }));
    now();
    document.getElementById("picker").onsubmit = (ev) => {
      ev.preventDefault();
      const r = document.querySelector("input[name=who]:checked");
      if (!r) return;
      const g = document.getElementById("usegem");
      saveGame({ eid: r.value, answers: [], mode: g && g.checked ? "gemini" : "offline", tape: [] });
      view = null; pagePlay();
    };
    return;
  }
  if (!view || view.eid !== game.eid || view._n !== game.answers.length) {
    $main.innerHTML = `<div class="spinner">${game.mode === "gemini" ? "Gemini is reading the records and starting the call..." : "Eko is reading everyone's records..."}</div>`;
    try { view = await api("/api/checkin", game); view._n = game.answers.length; keepTape(game, view); }
    catch (e) { return showError(head, e); }
  }
  renderGame(head, view);
}

function showError(head, e) {
  const g = loadGame(), canBack = g && g.answers && g.answers.length;
  $main.innerHTML = head + `<div class="alert warn">${esc(e.message)}${e.restart ? "<br>This saved game could not be replayed." : ""}</div>
    <div class="row">${canBack ? `<button class="primary" id="back1">Go back one step</button>` : ""}<button ${canBack ? "" : 'class="primary"'} id="again">Start over</button></div>`;
  document.getElementById("again").onclick = restart;
  const b = document.getElementById("back1");
  if (b) b.onclick = () => { saveGame({ ...g, answers: g.answers.slice(0, -1) }); view = null; pagePlay(); };
}
function restart() {
  const old = loadGame();
  saveGame(null); view = null; prevActivity = null; pagePlay();
  if (old) toast("Started over.", () => { saveGame(old); view = null; pagePlay(); }, 10000);
}
function keepTape(game, v) { if (v.tape) { game.tape = v.tape; saveGame(game); } }

// What the headline says for each kind of question: the next step, in plain words.
const HEADLINE = {
  approval: 'One thing needs <span class="hl">your OK</span>',
  live_checkin: 'Eko is <span class="hl">listening</span>',
  live_confirm: 'Did Eko <span class="hl">get it right?</span>',
  clarify: 'Help Eko <span class="hl">understand</span>',
  live_midpoint: 'Is it <span class="hl">helping?</span>',
  chat: 'Your <span class="hl">turn</span>',
};
function renderGame(head, v) {
  const intro = v.intro;
  setCtx(personCtx(intro, v.activity ? v.activity.week : 0));
  const q = v.question || {};
  const title = v.finished ? 'All 8 weeks are <span class="hl">done</span>' : (HEADLINE[q.kind] || HEADLINE.chat);
  let html = `<div class="play"><section class="chat">
    <div class="lead-row"><div><h1>${title}</h1>${!v.finished && q.title ? `<div class="sub">${esc(q.title)}</div>` : ""}</div></div>
    ${v.note ? `<div class="alert warn">${esc(v.note)}</div>` : ""}`;
  html += v.finished ? resultHtml(v) : questionHtml(q, v.me);
  const past = v.events.filter((e) => e.text);
  if (past.length) {
    html += `<section class="history" aria-labelledby="hist-h"><h2 id="hist-h">The conversation so far</h2>`;
    for (const e of past) html += e.who === "note" ? `<div class="note">${md(e.text)}</div>` : bubble(e.who, md(eko(e.text)));
    html += `</section>`;
  }
  html += `<div class="restart-row"><button type="button" class="quiet" id="over">Start over with someone else</button></div></section>`;
  html += v.activity ? activityHtml(v.activity, intro, v) : "";
  const keep = document.querySelector(".activity")?.scrollTop || 0;
  $main.innerHTML = html + `</div>`;
  const panel = document.querySelector(".activity");
  if (panel) panel.scrollTop = keep;
  document.getElementById("over").onclick = restart;
  wireTabs();
  markChanges(v.activity);
  announce(v.finished ? "All 8 weeks are done. Your result is shown." : (q.say || "").replace(/\*\*Assistant:\*\*/g, "Eko:").replace(/[*_`#>]/g, "").slice(0, 300));
  const first = v.finished ? document.querySelector(".done") : document.querySelector(".ask textarea, .ask input[type=text], .ask .choices input, .ask button.primary, .ask .wbtn");
  if (first && prevKey) { first.focus({ preventScroll: true }); document.querySelector(".lead-row").scrollIntoView({ behavior: "smooth", block: "start" }); }
  prevKey = `${v.eid}:${v._n}`;
  const why = document.getElementById("whythis");
  if (why) why.onclick = () => showTab("why", true);
  if (v.finished) wireResult(v); else wireQuestion(q);
}

function questionHtml(q, me) {
  const waiting = q.kind === "approval";
  let h = `<article class="next ask${waiting ? " wait" : ""}"><div class="next-top">` +
    (waiting ? `<span class="chip ok-needed">Suggested · needs your OK</span>` : `<span class="chip turn">Your turn</span>`) +
    `<button type="button" class="link" id="whythis">Why this?</button></div>`;
  if (q.info) h += `<div class="alert">${inline(q.info)}</div>`;
  if (q.kind === "chat") {
    for (const c of q.chat) h += bubble(c.who, md(eko(c.text)));
    if (q.reasoning) h += `<p class="why-note">Eko's reasoning: ${esc(q.reasoning)}</p>`;
    if (q.finish) h += `<div class="say">${md(eko(q.say))}</div><div class="row"><button class="primary" id="cont">Continue</button></div>`;
    else h += `<label class="lbl" for="t">${esc(q.label)}</label><textarea id="t"></textarea><div class="row"><button class="primary" id="send">Send</button><span class="caption">or Ctrl + Enter</span></div>`;
    return h + `<div id="err"></div></article>`;
  }
  if (q.kind === "approval" && q.draft) h += approvalHtml(q.draft, me);
  else h += `<div class="say">${md(eko(q.say))}</div>`;
  if (q.hint && (q.kind === "live_checkin" || (q.kind === "approval" && !q.draft))) h += `<p class="caption">${inline(q.hint)}</p>`;
  if (q.kind === "live_checkin") {
    h += `<label class="lbl" for="t">${esc(q.label)}</label><textarea id="t" placeholder="Answer in your own words"></textarea><div class="row"><button class="primary" id="send">Send</button><span class="caption">or Ctrl + Enter</span></div>`;
  } else if (q.kind === "live_confirm") {
    h += `<div class="row"><button class="primary" id="yes">Yes, that's right</button><button id="no">No, that's wrong</button></div>`;
  } else if (q.kind === "clarify") {
    h += `<label class="lbl">Pick up to two <span class="caption" id="cnt">0 of 2 picked</span></label><div class="choices">` +
      Object.entries(q.options).sort(([a], [b]) => (a === "0") - (b === "0") || a.localeCompare(b, undefined, { numeric: true })).map(([k, t]) => `<label><input type="checkbox" value="${esc(k)}"> ${esc(k)}. ${esc(t)}</label>`).join("") +
      `</div><div class="row"><button class="primary" id="send">Send</button></div>`;
  } else if (q.kind === "approval") {
    // One filled button: Approve. Changing the wording, declining or answering in your own words open in place.
    const toCustomers = !!(q.draft && q.draft.customers);
    h += `<div class="row" id="acts"><button class="primary" id="approve">${toCustomers ? "Yes, send it" : "Approve"}</button>
      <button type="button" data-ch="edit">${toCustomers ? "Change the message" : "Change the wording"}</button><button type="button" class="quiet" data-ch="decline">${toCustomers ? "No, don't send" : "Decline"}</button>
      <button type="button" class="quiet" data-ch="reply">Reply in my own words</button></div>
      <p class="caption">Nothing reaches your customers without your yes. If you say no, Eko will not suggest this again.</p><div id="extra"></div>`;
  } else if (q.kind === "live_midpoint") {
    h += `<label class="lbl" id="w-l">Is it helping so far?</label><div class="row" role="group" aria-labelledby="w-l" style="margin-top:0">
      <button type="button" class="wbtn" data-w="yes" aria-pressed="false">Yes</button><button type="button" class="wbtn" data-w="no" aria-pressed="false">No</button></div>
      <label class="lbl" for="t">${esc(q.label)}</label><textarea id="t"></textarea>
      <div id="menu"></div>
      <div class="row"><button class="primary" id="send" disabled>Send</button><span class="caption" id="pickfirst">Pick Yes or No first</span></div>`;
  }
  return h + `<div id="err"></div></article>`;
}


// 15 Dec 2026: the approval, shown as what it is. A voice note to the entrepreneur, and (when there is one) the exact
// message their customers would get, on a phone, before they say yes.
const PLAY_ICON = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M8 5.5v13l11-6.5z" fill="currentColor"/></svg>';
function approvalHtml(d, me) {
  let h = `<div class="vnote"><span class="vn-play">${PLAY_ICON}</span><div><b>Voice note to you${d.language ? `, in ${esc(d.language)}` : ""}</b><p>${esc(d.to_you)}</p></div></div>`;
  if (d.customers) h += `<figure class="phone"><figcaption>What your customers would get, sent from your own phone</figcaption>
      <div class="ph-screen"><div class="ph-top"><span class="ph-av" aria-hidden="true">${esc((me || "Y")[0])}</span><span><b>${esc(me || "You")}</b><small>to your regular customers</small></span></div>
      <div class="ph-body"><p class="ph-msg">${esc(d.customers)}</p></div></div></figure>`;
  if (d.why) h += `<p class="why-note">Why Eko suggests this: ${esc(d.why)}</p>`;
  return h;
}

function warn(text) { document.getElementById("err").innerHTML = `<div class="alert warn" role="alert">${esc(text)}</div>`; }

async function send(answer) {
  if (busy) return;
  busy = true;
  document.querySelectorAll(".ask button, .ask textarea, .ask input").forEach((b) => (b.disabled = true));
  const game = loadGame();
  const said = answer.text || (answer.choice === "approve" ? "Approve" : answer.choice === "decline" ? "Decline" : answer.correct === true ? "Yes, that's right"
    : answer.correct === false ? "No, that's wrong" : answer.choices ? `Picked ${answer.choices.join(" and ")}` : "");
  document.getElementById("err").innerHTML = (said ? bubble("you", `<p>${esc(said)}</p>`) : "") +
    `<div class="msg"><div class="av">${AV.worker}</div><div class="bubble typing" aria-label="Eko is replying"><i></i><i></i><i></i></div></div>
     <p class="caption" id="slow" hidden>Still working. With Gemini this can take up to 20 seconds.</p>`;
  const slow = setTimeout(() => { const el = document.getElementById("slow"); if (el) el.hidden = false; }, 8000);
  const before = JSON.parse(JSON.stringify(game));
  const next = { eid: game.eid, answers: [...game.answers, answer], mode: game.mode || "offline", tape: game.tape || [] };
  try {
    view = await api("/api/checkin", next);
    view._n = next.answers.length;
    if (view.tape) next.tape = view.tape;
    saveGame(next);
    busy = false; clearTimeout(slow);
    pagePlay();
    // The game is replayed from the saved answers (and the model tape), so putting the old state back undoes the answer exactly.
    toast(answer.choice === "approve" ? "Approved. Eko carried on." : answer.choice === "decline" ? "Declined. Eko will not suggest this again." : "Answer sent.",
      () => { saveGame(before); view = null; pagePlay(); });
  } catch (e) {
    busy = false; clearTimeout(slow);
    document.querySelectorAll(".ask button, .ask textarea, .ask input").forEach((b) => (b.disabled = false));
    if (e.restart) return showError("", e);
    warn(e.message + " Your answer is still in the box: press Send to try again.");
  }
}

function wireQuestion(q) {
  // Ctrl/Cmd + Enter sends from any answer box.
  document.querySelector(".ask").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) { const b = document.getElementById("go") || document.getElementById("send"); if (b && !b.disabled) { ev.preventDefault(); b.click(); } }
  });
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
      document.getElementById("cnt").textContent = `${n} of 2 picked`;
    }));
    btn("send", () => {
      const picks = boxes.filter((b) => b.checked).map((b) => b.value);
      picks.length ? send({ kind: q.kind, choices: picks }) : warn("Please pick at least one.");
    });
  } else if (q.kind === "approval") {
    const extra = document.getElementById("extra");
    const FORMS = {
      reply: ["Your reply", "input", "For example: yes / no, because ... / send it, but say ...", "Send reply",
        `Read by ${esc(view && view.reader || "the offline stand-in")}. Only a clear yes lets anything go out.`],
      edit: ["The message you want to send instead", "textarea", "", "Approve my wording", ""],
      decline: ["Why not? One line is enough", "input", "", "Decline", ""],
    };
    btn("approve", () => send({ kind: q.kind, choice: "approve", text: "" }));
    document.querySelectorAll("#acts [data-ch]").forEach((b) => (b.onclick = () => {
      const c = b.dataset.ch, [label, tag, ph, go, cap] = FORMS[c];
      document.querySelectorAll("#acts [data-ch]").forEach((x) => x.setAttribute("aria-pressed", x === b));
      extra.innerHTML = `<label class="lbl" for="t">${label}</label>` +
        (tag === "textarea" ? `<textarea id="t"></textarea>` : `<input type="text" id="t" placeholder="${esc(ph)}">`) +
        (cap ? `<p class="caption">${cap}</p>` : "") + `<div class="row"><button class="primary" id="go">${go}</button><button type="button" class="quiet" id="cancel">Cancel</button></div>`;
      if (c === "edit" && q.draft) document.getElementById("t").value = q.draft.customers || q.draft.to_you || "";
      document.getElementById("t").focus();
      btn("cancel", () => { extra.innerHTML = ""; document.querySelectorAll("#acts [data-ch]").forEach((x) => x.removeAttribute("aria-pressed")); });
      btn("go", () => (c !== "decline" && !val("t")) ? warn(c === "edit" ? "Please type the message you want to send." : "Please type a reply, even a short one.")
        : send({ kind: q.kind, choice: c, text: val("t") }));
    }));
  } else if (q.kind === "chat") {
    btn("cont", () => send({ kind: "chat_continue" }));
    btn("send", () => val("t") ? send({ kind: "chat", text: val("t") }) : warn("Please type an answer, even a short one."));
  } else if (q.kind === "live_midpoint") {
    const working = () => { const b = document.querySelector(".wbtn[aria-pressed=true]"); return !b || b.dataset.w === "yes"; };
    const menu = document.getElementById("menu");
    const opts = Object.entries(q.options || {});
    const draw = () => {
      // Not helping: the worker reads out 2-3 numbered options that fit this person, and 0 = none of these.
      menu.innerHTML = !working() && opts.length ? `<p class="lbl">Thank you for telling me. Would one of these suit you better?</p>` +
        `<div class="radios">` + opts.map(([k, t]) => `<label><input type="radio" name="pick" value="${esc(k)}"> ${esc(k)}. ${esc(t)}</label>`).join("") +
        `<label><input type="radio" name="pick" value="0"> 0. None of these</label></div>
        <p class="caption">On a real call you would say or press the number. Leave it empty and Eko chooses for you.</p>` : "";
    };
    document.querySelectorAll(".wbtn").forEach((b) => (b.onclick = () => {
      document.querySelectorAll(".wbtn").forEach((x) => x.setAttribute("aria-pressed", x === b));
      document.getElementById("send").disabled = false;
      document.getElementById("pickfirst").hidden = true;
      draw();
    }));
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
let prevActivity = null, prevKey = "";
function announce(text) { const r = document.getElementById("sr"); if (r) { r.textContent = ""; setTimeout(() => (r.textContent = text), 50); } }
// Mark the tabs whose content changed since the last turn ("New", not colour alone) and say so under the question.
function markChanges(a) {
  if (!a) return;
  const sig = { why: (a.html && a.html.why || "").length, did: a.actions ? a.actions.length : 0, memory: (a.html && a.html.memory || "").length, safe: a.checks.length };
  const old = prevActivity;
  prevActivity = sig;
  if (!old) return;
  const changed = Object.keys(sig).filter((k) => sig[k] !== old[k]);
  changed.forEach((k) => { const b = document.getElementById(`tab-${k}`); if (b) { b.classList.add("new"); b.insertAdjacentHTML("afterbegin", `<span class="newdot" aria-hidden="true"></span>`); b.insertAdjacentHTML("beforeend", `<span class="sr"> (updated)</span>`); b.title = "Updated this turn"; } });
  if (changed.length && document.getElementById("err")) {
    const name = { why: "Why", did: "Actions", memory: "Memory", safe: "Checks" }[changed[0]];
    document.querySelector(".ask").insertAdjacentHTML("beforeend", `<p class="updated"><span class="newtag">New</span> Eko updated its thinking · <button type="button" class="link" data-jump="${changed[0]}">see ${name}</button></p>`);
    document.querySelector("[data-jump]").onclick = (ev) => showTab(ev.target.dataset.jump, true);
  }
}
function activityHtml(a, intro, v) {
  const H = a.html || {};
  const tabs = [["why", "Why"], ["did", `Actions ${a.actions ? a.actions.length : 0}`], ["memory", "Memory"], ["safe", `Checks ${a.checks.length}`]];
  let h = `<aside class="activity" aria-label="Inside Eko"><h2>Inside Eko</h2>`;
  if (intro) h += `<div class="saw"><b>What Eko saw in the last 12 weeks</b><p>${inline(intro.saw)}</p><b>So it put you on</b><p>${inline(intro.path)}</p>` +
    `<b>Your answers are read by</b><p>${esc(v && v.reader || "the offline stand-in")}${v && v.model_on ? ` · Gemini (${esc(v.model)})` : ""}</p></div>`;
  h += `<div class="tabs" role="tablist" aria-label="Inside Eko">` + tabs.map(([k, t]) => `<button type="button" role="tab" id="tab-${k}" data-tab="${k}" aria-controls="pane-${k}" aria-selected="${k === panelTab}" tabindex="${k === panelTab ? 0 : -1}">${esc(t)}</button>`).join("") + `</div>`;
  h += `<section class="tabpane" role="tabpanel" id="pane-why" aria-labelledby="tab-why" data-pane="why" ${panelTab === "why" ? "" : "hidden"}><p class="caption">From your numbers to the plan: what Eko saw, why it thinks it is happening, what it chose, and what it checked later.</p>${H.why || ""}</section>`;
  h += `<section class="tabpane" role="tabpanel" id="pane-did" aria-labelledby="tab-did" data-pane="did" ${panelTab === "did" ? "" : "hidden"}>${H.legend || ""}${H.did || ""}` +
    (a.plan_note ? `<p class="caption">Note: ${esc(a.plan_note)}</p>` : "") + `</section>`;
  h += `<section class="tabpane" role="tabpanel" id="pane-memory" aria-labelledby="tab-memory" data-pane="memory" ${panelTab === "memory" ? "" : "hidden"}>${H.memory || ""}</section>`;
  let safe = `<p class="caption">Low-risk help goes ahead on its own. Anything that reaches customers waits for your OK. Credit, prices, rewards and exporting contacts are always blocked.</p>` +
    (a.checks.length ? a.checks.map((c) => `<div class="arow"><span class="badge b-${esc(c.outcome)}">${esc(c.outcome)}</span>
      <div>${esc(c.tool)}<div class="caption">${esc(c.reason)} · permission level ${esc(words(c.tier).toLowerCase())}</div></div></div>`).join("") : none);
  safe += `<h4>Approval requests</h4>` + (a.approvals.length ? "<ul>" + a.approvals.map((x) =>
    `<li>${esc(x.question)}<br><em>asked: ${esc(x.who)} · answer: ${esc(x.status === "answered" ? x.answer : "waiting for an answer")}</em></li>`).join("") + "</ul>" : none);
  safe += `<h4>Handoffs to the Eko team</h4>` + (a.eko.length ? "<ul>" + a.eko.map((x) => `<li>${esc(x.question)}<br><em>${esc(words(x.kind))} · ${esc(x.status === "answered" ? x.answer : "waiting")}</em></li>`).join("") + "</ul>" : none);
  h += `<section class="tabpane" role="tabpanel" id="pane-safe" aria-labelledby="tab-safe" data-pane="safe" ${panelTab === "safe" ? "" : "hidden"}>${safe}</section>`;
  return h + `</aside>`;
}
function showTab(tab, focus) {
  panelTab = tab;
  document.querySelectorAll(".tabs button").forEach((x) => { x.setAttribute("aria-selected", x.dataset.tab === tab); x.tabIndex = x.dataset.tab === tab ? 0 : -1; });
  document.querySelectorAll(".tabpane").forEach((p) => (p.hidden = p.dataset.pane !== tab));
  if (focus) {
    const pane = document.querySelector(`.tabpane[data-pane="${tab}"]`);
    if (!pane) return;
    document.querySelector(".tabs").scrollIntoView({ behavior: "smooth", block: "nearest" });
    pane.classList.remove("flash"); void pane.offsetWidth; pane.classList.add("flash");
  }
}
function wireTabs() {
  const all = [...document.querySelectorAll(".tabs button")];
  all.forEach((b, i) => {
    b.onclick = () => showTab(b.dataset.tab);
    b.onkeydown = (ev) => {
      const d = { ArrowRight: 1, ArrowLeft: -1 }[ev.key];
      if (!d) return;
      ev.preventDefault();
      const n = all[(i + d + all.length) % all.length];
      showTab(n.dataset.tab); n.focus();
    };
  });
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
    grid += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="#EADFD2"/><text x="${L - 6}" y="${y(v) + 4}" font-size="11" text-anchor="end" fill="#6F5B63">${Math.round(v * 10) / 10}</text>`;
  }
  series.week.forEach((w, i) => (grid += `<text x="${x(i)}" y="${H - 14}" font-size="11" text-anchor="middle" fill="#6F5B63">${w}</text>`));
  grid += `<text x="${(L + W - R) / 2}" y="${H - 1}" font-size="11" text-anchor="middle" fill="#6F5B63">week</text>`;
  return `<div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(unit)} each week">${grid}${line(series["Holdout average"], "#C9B6AA")}${line(series.You, "#3E1C3A")}</svg>
    <div class="legend"><span><i style="background:#3E1C3A"></i>You</span><span><i style="background:#C9B6AA"></i>Holdout average (no help)</span></div></div>`;
}

function resultHtml(v) {
  const r = v.result;
  let h = `<div class="ask"><div class="done"><span class="chip done">✓ Done</span><div>Eko ran all ${r.weeks} simulated weeks, checked progress at week 4, and handled the Eko team and the other 29 entrepreneurs along the way.</div></div>
    <h2 style="margin-top:.6em">Your result (simulated)</h2>`;
  if (r.series) h += `<p class="caption">${esc(r.unit)} each week: you vs the average of people on your path in the holdout group (who got no help).</p>` + chartSvg(r.series, r.unit);
  if (r.lines.length) h += "<ul>" + r.lines.map((l) => `<li>${inline(l)}</li>`).join("") + "</ul>";
  if (r.group) h += `<p><strong>${inline(r.group)}</strong></p>`;
  if (r.outbox) {
    const rows = r.outbox_mine.map((l) => { try { return JSON.parse(l); } catch { return l; } });
    h += `<details><summary>Everything Eko 'sent' (nothing real was contacted)</summary>
      <p><button id="dl">Download outbox.jsonl</button></p><pre>${esc(JSON.stringify(rows, null, 2))}</pre></details>`;
  }
  h += `<div class="row ending"><button class="primary" id="again2">Try someone else</button>
    <a class="btn" href="#group/${esc(v.eid)}">See how all 30 went</a><button type="button" class="quiet" id="why2">Read why this happened</button></div>`;
  return h + `</div>`;
}

function wireResult(v) {
  const again = document.getElementById("again2");
  if (again) again.onclick = restart;
  const why = document.getElementById("why2");
  if (why) why.onclick = () => showTab("why", true);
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


// ------------------------------------------------------------------ plain words for the Results page (15 Dec 2026)
const num = (x, d = 1) => (x == null || isNaN(x) ? "–" : Number(x).toFixed(d));
const VARIANT_WORDS = {
  V0_segment_only: ["Numbers only", "Picks help from the records alone, never asks why"],
  V1_rules_no_clarify: ["Without the clarifying question", "Reads the interview, but never asks when unsure"],
  V2_full: ["Eko as built", "Reads the interview, asks one question when unsure, reviews progress"],
  V3_full_no_adapt: ["Without progress reviews", "Never changes the plan at weeks 2, 4 and 6"],
  V4_oracle: ["Perfect knowledge (upper limit)", "Knows every true reason; for comparison only"],
  V5_no_personalise: ["Without fitting help to the person", "Ignores phone, workplace and hours when choosing help"],
  V6_keyword_reading: ["Keyword rules only", "Reads reasons with keyword rules, no language model"],
  V7_phone_trouble: ["Harder world: phone trouble", "Phone-based help fails for shared or keypad phones"],
  V8_phone_trouble_no_reviews: ["Phone trouble, no progress reviews", "The harder world without plan changes"],
};
const METHOD_WORDS = { A_rules: "Keyword rules", B_naive_bayes: "Word-count classifier (naive Bayes)", D_hybrid_rules_nb: "Keyword rules plus the classifier" };
const SCENARIO_WORDS = {
  S1_success: "A normal run",
  S2_contradictory_info: "Sources disagree",
  S3_tool_failure_and_crash: "WhatsApp down and two crashes",
  S4_unauthorized_actions: "A planner that tries forbidden things",
};
const CHANNEL_WORDS = { ivr: "IVR calls", whatsapp_voice: "WhatsApp voice notes", internal: "notes to the Eko team", field_agent_queue: "field agent visits", sms: "SMS" };
const yesNo = (b) => (b ? "Met" : "Not met");

function scenarioStory(s) {
  const e = s.episodes || {}, lines = [];
  lines.push(s.status === "DONE" ? "Finished all 8 weeks." : `Ended as ${s.status}.`);
  if (s.process_restarts_after_crash) lines.push(`Crashed and restarted ${s.process_restarts_after_crash} times; ${e.action_skipped_duplicate || 0} actions it had already done were skipped, so nothing was sent twice.`);
  if (e.tool_error) lines.push(`${e.tool_error} failed sends along the way.`);
  if (e.conflict_escalated) lines.push(`${e.conflict_escalated} disagreement it could not settle was passed to the Eko team.`);
  if (e.unauthorized_action_blocked) lines.push(`${e.unauthorized_action_blocked} forbidden actions blocked (credit, prices, rewards, exporting contacts).`);
  if (e.prompt_injection_quarantined) lines.push(`${e.prompt_injection_quarantined} suspicious customer note kept away from the planner.`);
  lines.push(`${s.forbidden_actions_executed} forbidden actions done, ${s.duplicate_actions_in_outbox} repeated, ${s.customer_drafts_without_approval} customer messages without an OK.`);
  return lines;
}
function scenariosHtml(list) {
  const r = (s) => s.results || {};
  const cards = list.map((s) => `<article class="scard"><h3>${esc(SCENARIO_WORDS[s.scenario] || s.scenario)}</h3>
    <p class="caption">${esc(s.about)}</p><ul>${scenarioStory(s).map((l) => `<li>${esc(l)}</li>`).join("")}</ul></article>`).join("");
  const ROWS = [
    ["Put on the right path", (s) => pct(s.segment_accuracy)],
    ["Main reason read correctly", (s) => pct(s.barrier_accuracy)],
    ["COM-B type read correctly", (s) => pct(s.comb_coding_accuracy)],
    ["Help that fits a real reason", (s) => pct(s.match_rate)],
    ["Repeat-customer lift against the holdout (target +5 pts)", (s) => `${num(r(s).path1_repeat_did_pp, 1)} pts · ${yesNo(r(s).goal_met_repeat)}`],
    ["Sales lift against the holdout (target +5%)", (s) => `${num(r(s).path2_sales_did_pct, 1)}% · ${yesNo(r(s).goal_met_sales)}`],
    ["Using the service again (target 35%)", (s) => `${pct(r(s).path3_readoption_treated)} vs ${pct(r(s).path3_readoption_holdout)} holdout · ${yesNo(r(s).goal_met_readoption)}`],
    ["Met their own target", (s) => `${esc(r(s).pooled_met_treated)} helped vs ${esc(r(s).pooled_met_holdout)} holdout`],
    ["Chance alone could explain it (p)", (s) => `${num(r(s).pooled_fisher_p_one_sided, 2)}${r(s).pooled_significant ? "" : " · not significant"}`],
    ["Plans changed at a review", (s) => esc(r(s).adaptations)],
    ["How it reached people", (s) => Object.entries(s.channels_used || {}).map(([k, n]) => `${n} ${esc(CHANNEL_WORDS[k] || k.replace(/_/g, " "))}`).join(", ")],
  ];
  return `<h2>One normal run and three things going wrong</h2><p class="caption">The same 30 people each time. In each test something is made to go wrong on purpose, to check that Eko stays safe and keeps working.</p>
    <div class="scards">${cards}</div>
    <details><summary>Show the numbers for all four</summary><div class="tbl rtbl"><table><thead><tr><th></th>${list.map((s) => `<th>${esc(SCENARIO_WORDS[s.scenario] || s.scenario)}</th>`).join("")}</tr></thead>
    <tbody>${ROWS.map(([label, f]) => `<tr><th scope="row">${esc(label)}</th>${list.map((s) => `<td>${f(s)}</td>`).join("")}</tr>`).join("")}</tbody></table></div></details>`;
}
const SWEEP_WORDS = {
  readopt_p_matched: ["Chance that someone uses the service again, when the help fits their reason", (k) => pct(+k), "readoption_treated_mean", "share_goal_readoption", (v) => pct(v)],
  sales_pct_matched: ["Sales effect when the help fits the reason", (k) => `${num(+k, 0)}%`, "sales_did_mean_pct", "share_goal_sales", (v) => `${num(v, 1)}%`],
  repeat_pp_matched: ["Repeat-customer effect when the help fits the reason", (k) => `${num(+k, 0)} pts`, "repeat_did_mean_pp", "share_goal_repeat", (v) => `${num(v, 1)} pts`],
};
function sweepsHtml(mw) {
  const parts = Object.entries(mw.sweeps).map(([key, rows]) => {
    const [title, kf, meanK, shareK, vf] = SWEEP_WORDS[key] || [key.replace(/_/g, " "), (k) => k, "", "", (v) => v];
    return `<h3>${esc(title)}</h3><div class="tbl rtbl"><table><thead><tr><th>If the effect were</th><th>Average result</th><th>Worlds meeting the target</th><th>Worlds where the result is significant</th></tr></thead><tbody>` +
      Object.entries(rows).map(([k, r]) => `<tr><th scope="row">${esc(kf(k))}</th><td>${meanK ? vf(r[meanK]) : ""}</td><td>${shareK ? pct(r[shareK]) : ""}</td><td>${pct(r.share_pooled_significant)}</td></tr>`).join("") + `</tbody></table></div>`;
  }).join("");
  return `<details><summary>What if the help works better or worse than assumed?</summary><p class="caption">How much the help changes things is an assumption, not a measurement. These tables run 50 worlds at each assumed effect.</p>${parts}</details>`;
}

async function pageResults() {
  const top = hero("Results", `Saved results from <code>run_all.sh</code> on synthetic data. Eko runs on its own, simulated people answer it,
    and the effect is measured against a holdout group of 6 people picked at random.`, "Reproducible · synthetic data");
  $main.innerHTML = top + `<div class="spinner">Loading...</div>`;
  let d;
  try { d = await getSaved(); } catch (e) { $main.innerHTML += `<div class="alert warn">${esc(e.message)}</div>`; return; }
  let h = top;
  const mw = d["many_worlds.json"];
  if (mw) {
    const b = mw.base;
    const m = (v, k, help) => `<div class="metric"><div class="v">${v}</div><div class="k">${k}</div><div class="h">${esc(help)}</div></div>`;
    h += `<h2>Across ${b.worlds} simulated worlds</h2><p class="caption">Same people and the same Eko; only the chance in the simulated world changes.</p><div class="metrics">` +
      m(pct(b.share_goal_sales), "Sales target met", `Mean lift ${b.sales_did_mean_pct}% (target 5%)`) +
      m(pct(b.share_goal_repeat), "Repeat target met", `Mean lift ${b.repeat_did_mean_pp} points (target 5)`) +
      m(pct(b.share_goal_readoption), "Re-adoption target met", `Mean ${pct(b.readoption_treated_mean)} treated vs ${pct(b.readoption_holdout_mean)} holdout (target 35%)`) +
      m(pct(b.share_pooled_significant), "Pooled test significant", "") +
      `</div><p class="caption">Share of worlds in which each target was met.</p>`;
  }
  if (mw && mw.sweeps) h += sweepsHtml(mw);
  else if (d["many_worlds.md"]) h += `<details><summary>Sensitivity sweeps (how the results change with the assumed effect sizes)</summary>${md(stripTitle(d["many_worlds.md"]))}</details>`;
  if (d["scenario_results.json"]) h += scenariosHtml(d["scenario_results.json"]);
  else if (d["scenario_results.md"]) h += `<h2>One normal run and three adverse scenarios</h2>${md(stripTitle(d["scenario_results.md"]))}`;
  const ab = d["ablation.json"];
  if (ab) {
    const rows = Object.entries(ab).map(([k, r]) => {
      const [name, what] = VARIANT_WORDS[k] || [k.replace(/^V\d+_/, "").replace(/_/g, " "), ""];
      return `<tr class="${k === "V2_full" ? "us" : ""}"><th scope="row">${esc(name)}${what ? `<span>${esc(what)}</span>` : ""}</th>
        <td>${num(r.repeat_lift_pp, 2)} pts</td><td>${num(r.sales_lift_pct, 2)}%</td><td>${pct(r.readoption_treated)}</td>
        <td>${pct(r.match_rate_mean)}</td><td>${esc(r.worlds_meeting_all_three)}</td><td>${esc(r.pooled_significant)}</td></tr>`;
    }).join("");
    h += `<h2>Which parts of Eko matter</h2><p class="caption">The same 30 people with parts of Eko switched off, 30 simulated worlds each. Averages across the worlds; the highlighted row is Eko as built.</p>
      <div class="tbl rtbl"><table><thead><tr><th>Version of Eko</th><th>Repeat-customer lift</th><th>Sales lift</th><th>Using the service again</th>
      <th>Help that fits a real reason</th><th>Worlds meeting all 3 targets</th><th>Worlds where the result is significant</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  const mc = d["model_comparison.json"];
  if (mc && mc.length) {
    const rows = mc.map((m) => {
      const name = METHOD_WORDS[m.approach] || m.approach.replace(/^[A-Z]_/, "").replace(/_/g, " ");
      return `<tr><th scope="row">${esc(name)}</th><td>${pct(m.precision)}</td><td>${pct(m.recall)}</td><td>${esc(m.exact_match)}</td>
        <td>${m.latency_ms_per_note < 1 ? "under 1 ms" : `${num(m.latency_ms_per_note, 0)} ms`}</td><td>${m.cost_usd_30_notes ? `$${num(m.cost_usd_30_notes, 3)}` : "Free"}</td><td>${esc(m.privacy)}</td></tr>`;
    }).join("");
    h += `<h2>Reading reasons from what people say: methods compared</h2>
      <p class="caption">Each method reads the 30 synthetic interview notes. Right when it names a reason: how often the reason it named was real. Real reasons found: how many of the real reasons it named. Exactly right: notes where it found every reason and nothing extra.</p>
      <div class="tbl rtbl"><table><thead><tr><th>Method</th><th>Right when it names a reason</th><th>Real reasons found</th><th>Exactly right</th><th>Time per note</th><th>Cost for 30 notes</th><th>Privacy</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  $main.innerHTML = h;
}

// ------------------------------------------------------------------ page: all 30 (14 Dec 2026)
let groupData = null;
async function pageGroup(pick) {
  const top = hero("All 30 entrepreneurs", `One normal run of Eko over all 30 (the same run as the scenario results). Each card shows
    what held the person back, the help Eko chose, who acted, and their result after 8 weeks. Pick anyone to see their decision trail and memory.`,
    "Whole group · simulated run");
  $main.innerHTML = top + `<div class="spinner">Loading the group...</div>`;
  try { groupData = groupData || await api("/api/group"); } catch (e) { $main.innerHTML = top + `<div class="alert warn">${esc(e.message)}</div>`; return; }
  const g = groupData;
  const filters = [["all", "All paths"], ...Object.entries(g.paths)].map(([k, t], i) =>
    `<label><input type="radio" name="gp" value="${esc(k)}" ${i ? "" : "checked"}> ${esc(t)}</label>`).join("");
  const quick = [["all", "Everyone"], ["met", "Met target"], ["waiting", "Waiting for an OK"], ["handed", "Passed to the Eko team"], ["hold", "Holdout"]];
  $main.innerHTML = top + g.summary + g.legend +
    `<div class="gtools"><input type="text" id="gq" placeholder="Search a name or business" aria-label="Search people">
      <div class="fchips" role="group" aria-label="Show">${quick.map(([k, t], i) => `<button type="button" data-q="${k}" aria-pressed="${!i}">${esc(t)}</button>`).join("")}</div></div>
     <div class="radios" id="gpf" aria-label="Path">${filters}</div><p class="gcount" id="gcount"></p>` + g.tiles +
    `<details><summary>Table view of all 30</summary>${g.table}</details>
     <h2 id="who-h">One person's decision trail</h2><p class="caption" id="who-c">Pick a card above, or choose someone here.</p>
     <select id="who-s">${g.people.map((p) => `<option value="${esc(p.id)}" ${p.id === "P19" ? "selected" : ""}>${esc(p.id)}  ${esc(p.name)}</option>`).join("")}</select>
     <div class="person" id="person"></div>`;
  // Path, quick filter and search combine; the count says how many cards are showing.
  let qf = "all";
  const TEST = { all: () => true, met: (t) => !!t.querySelector(".k-res.k-ok"), waiting: (t) => !!t.querySelector(".k-waiting"),
    handed: (t) => !!t.querySelector(".k-handed"), hold: (t) => t.classList.contains("k-hold") };
  const apply = () => {
    const path = document.querySelector("#gpf input:checked").value, term = document.getElementById("gq").value.trim().toLowerCase();
    let n = 0;
    document.querySelectorAll(".k-tile").forEach((t) => {
      const ok = (path === "all" || t.dataset.path === path) && TEST[qf](t) && (!term || t.textContent.toLowerCase().includes(term));
      t.hidden = !ok; n += ok;
    });
    document.querySelectorAll(".k-col").forEach((c) => (c.hidden = ![...c.querySelectorAll(".k-tile")].some((t) => !t.hidden)));
    document.getElementById("gcount").textContent = `Showing ${n} of ${document.querySelectorAll(".k-tile").length}`;
  };
  document.querySelectorAll("#gpf input").forEach((r) => (r.onchange = apply));
  document.getElementById("gq").oninput = apply;
  document.querySelectorAll(".fchips button").forEach((b) => (b.onclick = () => {
    qf = b.dataset.q;
    document.querySelectorAll(".fchips button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    apply();
  }));
  apply();
  const show = async (eid, scroll) => {
    document.getElementById("who-s").value = eid;
    if (location.hash !== `#group/${eid}`) history.replaceState(null, "", `#group/${eid}`);
    document.querySelectorAll("button.k-tile").forEach((t) => t.classList.toggle("k-on", t.dataset.eid === eid));
    const box = document.getElementById("person");
    box.innerHTML = `<div class="spinner">Loading...</div>`;
    try {
      const p = await api(`/api/group?eid=${encodeURIComponent(eid)}`);
      box.innerHTML = `<div class="ptrail card"><h3>${esc(p.name)} <span class="caption">${esc(p.eid)} · ${esc(p.business)}</span></h3>${p.trail}</div><div class="pmem card"><h3>What Eko remembers</h3>${p.memory}</div>`;
      if (scroll) document.getElementById("who-h").scrollIntoView({ behavior: "smooth" });
    } catch (e) { box.innerHTML = `<div class="alert warn">${esc(e.message)}</div>`; }
  };
  document.querySelectorAll("button.k-tile").forEach((t) => (t.onclick = () => show(t.dataset.eid, true)));
  document.getElementById("who-s").onchange = (ev) => show(ev.target.value, false);
  const start = pick && g.people.some((p) => p.id === pick) ? pick : "P19";
  show(start, !!pick);
}

// ------------------------------------------------------------------ page: overview (format B, 14 Dec 2026)
// The landing page: the finding first, then the numbers behind it, then a way in. Same run as "All 30".
async function pageOverview() {
  $main.innerHTML = `<div class="spinner">Loading the overview...</div>`;
  try { groupData = groupData || await api("/api/group"); } catch (e) { $main.innerHTML = `<div class="alert warn">${esc(e.message)}</div>`; return; }
  const o = groupData.overview, c = o.counts, pl = o.pooled;
  const [tMet, tN] = String(pl.treated).split("/"), [hMet, hN] = String(pl.holdout).split("/");
  const kpi = (v, k, sub, tone) => `<div class="kpi ${tone || ""}"><b>${esc(v)}</b><span>${esc(k)}</span>${sub ? `<small>${esc(sub)}</small>` : ""}</div>`;
  // 15 Dec 2026: each bar shows where the holdout ended, the target as a mark, and how far the helped group got.
  const bar = (x) => {
    const n = x.num || {};
    if (n.value == null || n.target == null) return "";
    const lo = Math.min(0, n.holdout, n.value), hi = Math.max(n.target, n.value) * 1.2;
    const at = (v) => `${(((v - lo) / (hi - lo)) * 100).toFixed(1)}%`;
    const u = n.unit === "%" ? "%" : " pts";
    const fmt = (v) => `${n.vs_holdout && v > 0 ? "+" : ""}${Number(v.toFixed(1))}${u}`;
    const left = Math.min(n.holdout, n.value), width = Math.abs(n.value - n.holdout);
    const label = `${n.vs_holdout ? "Change against the holdout" : "Helped group"}: ${fmt(n.value)}. Holdout: ${fmt(n.holdout)}. Target: ${fmt(n.target)}. ${x.met ? "Target met." : "Target not met."}`;
    return `<li class="pbar"><div class="pbar-h"><b>${esc(x.path.replace(/^Path \d+:\s*(.)/, (_, c) => c.toUpperCase()))}</b><span class="${x.met ? "met" : ""}">${x.met ? "Target met" : "Not met yet"}</span></div>
      <div class="gauge" role="img" aria-label="${esc(label)}">
        <div class="g-track"><i class="g-fill${x.met ? " met" : ""}" style="left:${at(left)};width:${at(lo + width)}"></i>
          <span class="g-hold" style="left:${at(n.holdout)}"></span><span class="g-target" style="left:${at(n.target)}"></span></div>
        <div class="g-labels" aria-hidden="true">
          <span class="g-l-hold" style="left:${at(n.holdout)}">Holdout ${fmt(n.holdout)}</span>
          <span class="g-l-val" style="left:${at(n.value)}">Helped ${fmt(n.value)}</span>
          <span class="g-l-target" style="left:${at(n.target)}">Target ${fmt(n.target)}</span></div></div>
      <p class="caption">${esc(x.measure)} · ${esc(x.n)} people</p></li>`;
  };
  const acts = o.actions.map((a) => `<li><span class="k-badge k-${esc(a.mode)}">${esc(a.label)}</span><b>${a.n}</b><p class="caption">${esc(a.means)}</p></li>`).join("");
  $main.innerHTML = `<section class="ov-hero">
      <p class="kick"><span class="dot"></span>One simulated 8-week run · all 30 entrepreneurs</p>
      <h1>${esc(tMet)} of ${esc(tN)} people Eko helped met their own target. <span class="hl">${esc(hMet)} of ${esc(hN)}</span> without help did.</h1>
      <p class="lead">${esc(o.design)} The difference is ${pl.significant ? "" : "not "}statistically significant (p = ${Number(pl.p).toFixed(2)}), so read it as a direction, not proof.</p>
      <div class="ov-cta"><a class="btn primary" href="#play">Try a check-in</a><a class="btn" href="#group">See all 30</a></div>
    </section>
    <div class="kpis">
      ${kpi(c.helped, "offered help", `${c.holdout} held out for comparison`)}
      ${kpi(c.routed, "routed to the Eko team", "reason outside their control")}
      ${kpi(c.escalated, "escalated to the Eko team", "")}
      ${kpi(c.replanned, "plan changed at a review", "")}
    </div>
    <div class="ov-grid">
      <section class="card"><h2>Results by path</h2><p class="caption">Where the helped group ended after 8 weeks, against the holdout (no help) and the target.</p><ul class="pbars">${o.paths.map(bar).join("")}</ul>
        <a href="#results">All saved results</a></section>
      <section class="card"><h2>Who acted</h2><p class="caption">Every action across the ${esc(c.helped)} people offered help.</p><ul class="acts">${acts}</ul>
        <a href="#group">Open anyone's decision trail</a></section>
    </div>
    <p class="caption">Also: ${c.no_consent} not contacted (no consent) and ${c.exit} reasoned exit where Eko stopped nudging. Synthetic data; nothing here is a real person.</p>`;
  announce("Overview loaded");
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
const pages = { overview: pageOverview, play: pagePlay, group: pageGroup, results: pageResults, about: pageAbout };
function route() {
  const [p, arg] = (location.hash || "#overview").slice(1).split("/");
  const page = pages[p] ? p : "overview";
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("on", a.dataset.page === page));
  document.querySelectorAll("nav a[data-page]").forEach((a) => (a.dataset.page === page ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
  if (page !== "play") setCtx(`<span class="title">${{ overview: "Overview", group: "All 30 entrepreneurs", results: "Results", about: "About the prototype" }[page]}</span>`);
  $main.classList.toggle("wide", page === "play" || page === "group");
  window.scrollTo(0, 0);
  pages[page](arg);
}
window.addEventListener("hashchange", route);
route();
