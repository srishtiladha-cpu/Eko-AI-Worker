// Renders caption bands (1920x173) and full-screen cards (1920x1080) in one of three website-matched themes.
// node render_theme.js THEME OUTDIR CAPTIONS.json [only-preview]
const { chromium } = require('playwright'); const fs = require('fs');
const [THEME, OUT, CAPS, PREVIEW] = process.argv.slice(2);
const caps = JSON.parse(fs.readFileSync(CAPS));
fs.mkdirSync(OUT, { recursive: true });

// Website tokens (public/style.css, "Porcelain Plum")
const C = { bg: '#FBF7F2', card: '#FFFFFF', sunk: '#F4ECE4', line: '#ECE2D8', line2: '#DCCDBF', ink: '#2A1A26', muted: '#6F5B63',
  plum: '#3E1C3A', railInk: '#F3E6EE', railOn: '#CDBEFF' };
// Each caption tag gets one of the app's pastel tints, with its matching ink
const TAG = {
  'CONTEXT':            { label: 'Context',            tint: '#F4ECE4', ink: '#3E1C3A', dot: '#8C7480' },
  'EXECUTING TASKS':    { label: 'Executing tasks',    tint: '#F1ECFF', ink: '#4A30A8', dot: '#6B4CC9' },
  'INVOLVING A HUMAN':  { label: 'Involving a human',  tint: '#FBE3D6', ink: '#7A3420', dot: '#B65A3E' },
  'MEASURING PROGRESS': { label: 'Measuring progress', tint: '#D4F0E2', ink: '#17603F', dot: '#2E9A68' },
  'HANDLING FAILURES':  { label: 'Handling failures',  tint: '#FBE0DD', ink: '#9A2B27', dot: '#C9483F' },
  'HONEST LIMITS':      { label: 'Honest limits',      tint: '#FBF0D2', ink: '#7A5A12', dot: '#E8B94A' },
};
const FOUR = ['EXECUTING TASKS', 'INVOLVING A HUMAN', 'MEASURING PROGRESS', 'HANDLING FAILURES'];
const BASE = `*{box-sizing:border-box}body{margin:0;background:${C.bg};color:${C.ink};font-family:'EB Garamond',Garamond,Georgia,serif;
  font-variant-numeric:lining-nums;-webkit-font-smoothing:antialiased}`;

const TEXT = {
  title: {
    kicker: 'Eko Growth Worker · demo',
    h: 'A check-in with Sunita',
    p: [`Eko's AI worker owns one goal for 30 synthetic micro-entrepreneurs: win back repeat customers, lift flat sales, and bring people back to services they stopped using.`,
        `Here a person plays <b>Sunita</b>, a home tailor in Uttar Pradesh, and types her answers in her own words. The video shows the worker:`],
    note: `Recorded on the live site, eko-ai-worker.vercel.app, with Gemini (gemini-3.5-flash-lite) reading the answers. Sunita and all numbers are synthetic. Nothing real is sent.`,
    active: null,
  },
  fail: {
    kicker: 'Part two · Results',
    h: 'When things go wrong',
    p: [`Next: the Results page, saved runs of the whole worker in which failures are made to happen on purpose.`],
    note: `This part was recorded from a local copy of the same app code, because the editing machine could not reach the live site. The page shows the same saved results.`,
    active: 'HANDLING FAILURES',
  },
};

// ---------- Theme A: Porcelain page ----------
const A = {
  pad: C.bg,
  cap: (t, text) => `<style>${BASE}
    .w{height:173px;background:${C.card};border-top:1px solid ${C.line};padding:0 120px;display:flex;align-items:center;gap:40px}
    .tag{flex:0 0 250px;font:500 24px/1.2 'EB Garamond';color:${t.ink};display:flex;align-items:center;gap:12px}
    .tag i{width:10px;height:10px;border-radius:50%;background:${t.dot};flex:none}
    .rule{width:1px;align-self:stretch;margin:34px 0;background:${C.line}}
    .t{font:400 33px/1.32 'EB Garamond';color:${C.ink}}</style>
    <div class="w"><div class="tag"><i></i>${t.label}</div><div class="rule"></div><div class="t">${text}</div></div>`,
  card: (k) => { const d = TEXT[k]; return `<style>${BASE}
    .c{height:1080px;padding:96px 200px 88px;display:flex;flex-direction:column}
    .top{display:flex;align-items:baseline;gap:16px;padding-bottom:22px;border-bottom:1px solid ${C.line}}
    .mark{font:italic 500 44px/1 'EB Garamond';color:${C.plum}} .sub{font:400 24px/1 'EB Garamond';color:${C.muted}}
    .badge{margin-left:auto;font:400 22px/1 'EB Garamond';color:${C.muted};display:flex;align-items:center;gap:10px}
    .badge i{width:9px;height:9px;border-radius:50%;background:#6B4CC9}
    .mid{flex:1;display:flex;flex-direction:column;justify-content:center}
    .kick{font:500 24px/1 'EB Garamond';letter-spacing:.14em;text-transform:uppercase;color:${C.muted};margin-bottom:26px}
    h1{font:500 118px/1.02 'EB Garamond';color:${C.plum};margin:0 0 40px;letter-spacing:-.01em}
    p{font:400 33px/1.5 'EB Garamond';color:${C.muted};margin:0 0 14px;max-width:1240px} b{color:${C.ink};font-weight:600}
    .chips{display:flex;gap:16px;margin-top:24px}
    .chip{font:500 27px/1 'EB Garamond';padding:14px 24px;border-radius:999px;border:1px solid}
    .chip.off{background:transparent!important;color:${C.muted}!important;border-color:${C.line2}!important}
    .note{display:flex;gap:18px;padding-top:24px;border-top:1px solid ${C.line};font:400 23px/1.45 'EB Garamond';color:${C.muted}}
    .note span{flex:none;font:500 18px/1.6 'EB Garamond';letter-spacing:.12em;text-transform:uppercase;color:${C.ink}}</style>
    <div class="c"><div class="top"><span class="mark">eko</span><span class="sub">Growth Worker</span><span class="badge"><i></i>Simulated · nothing real is sent</span></div>
    <div class="mid"><div class="kick">${d.kicker}</div><h1>${d.h}</h1>${d.p.map(x => `<p>${x}</p>`).join('')}
    <div class="chips">${FOUR.map(f => { const t = TAG[f]; const off = d.active && d.active !== f;
      return `<span class="chip${off ? ' off' : ''}" style="background:${t.tint};color:${t.ink};border-color:${t.tint}">${t.label}</span>`; }).join('')}</div></div>
    <div class="note"><span>Note</span><div>${d.note}</div></div></div>`; },
};

// ---------- Theme B: Plum rail (mirrors the app's side menu) ----------
const RAIL = 300;
const B = {
  pad: C.bg,
  cap: (t, text) => `<style>${BASE}
    .w{height:173px;display:flex;background:${C.bg};border-top:1px solid ${C.line}}
    .r{flex:0 0 ${RAIL}px;background:${C.plum};display:flex;align-items:center;justify-content:center}
    .pill{font:500 24px/1 'EB Garamond';color:${C.plum};background:${C.railOn};padding:13px 20px;border-radius:14px}
    .pill.k{background:${t.tint};color:${t.ink}}
    .t{flex:1;display:flex;align-items:center;padding:0 110px 0 60px;font:400 33px/1.32 'EB Garamond';color:${C.ink}}</style>
    <div class="w"><div class="r"><span class="pill k">${t.label}</span></div><div class="t">${text}</div></div>`,
  card: (k) => { const d = TEXT[k]; return `<style>${BASE}
    .c{height:1080px;display:flex}
    .r{flex:0 0 ${RAIL}px;background:${C.plum};color:${C.railInk};padding:70px 34px;display:flex;flex-direction:column;gap:10px}
    .mark{font:italic 500 64px/1 'EB Garamond';color:${C.cream || '#FBF3EA'};text-align:center;margin-bottom:70px}
    .nav{font:400 27px/1.2 'EB Garamond';padding:16px 26px;white-space:nowrap;border-radius:16px;color:${C.railInk};opacity:.82;display:flex;gap:12px;align-items:center}
    .nav i{width:9px;height:9px;border-radius:50%;flex:none}
    .nav.on{background:${C.railOn};color:${C.plum};opacity:1;font-weight:500}
    .main{flex:1;padding:110px 150px 90px 130px;display:flex;flex-direction:column}
    .mid{flex:1;display:flex;flex-direction:column;justify-content:center}
    .kick{font:500 24px/1 'EB Garamond';letter-spacing:.14em;text-transform:uppercase;color:${C.muted};margin-bottom:26px}
    h1{font:500 112px/1.02 'EB Garamond';color:${C.plum};margin:0 0 40px}
    p{font:400 33px/1.5 'EB Garamond';color:${C.muted};margin:0 0 14px;max-width:1220px} b{color:${C.ink};font-weight:600}
    .list{display:grid;grid-template-columns:1fr 1fr;gap:14px 40px;margin-top:22px;max-width:980px}
    .list div{font:500 28px/1.2 'EB Garamond';padding:16px 0;border-bottom:1px solid ${C.line};display:flex;gap:14px;align-items:center;color:${C.ink}}
    .list i{width:11px;height:11px;border-radius:50%}
    .note{background:${C.card};border:1px solid ${C.line};border-radius:18px;padding:22px 28px;font:400 23px/1.45 'EB Garamond';color:${C.muted}}</style>
    <div class="c"><div class="r"><div class="mark">eko</div>
      ${['Overview', 'Check-in', 'All 30', 'Results', 'About'].map(n => `<div class="nav${n === (k === 'title' ? 'Check-in' : 'Results') ? ' on' : ''}">${n}</div>`).join('')}</div>
    <div class="main"><div class="mid"><div class="kick">${d.kicker}</div><h1>${d.h}</h1>${d.p.map(x => `<p>${x}</p>`).join('')}
      <div class="list">${FOUR.map(f => `<div style="${d.active && d.active !== f ? 'opacity:.4' : ''}"><i style="background:${TAG[f].dot}"></i>${TAG[f].label}</div>`).join('')}</div></div>
    <div class="note">${d.note}</div></div></div>`; },
};

// ---------- Theme C: Pastel wash, centred card ----------
const WASH = `background:${C.bg};background-image:radial-gradient(900px 600px at 8% 12%, #F1ECFFcc, transparent 70%),
  radial-gradient(800px 560px at 94% 20%, #FBE3D6bb, transparent 70%),radial-gradient(900px 600px at 70% 104%, #D4F0E2aa, transparent 70%)`;
const Cc = {
  pad: C.bg,
  cap: (t, text) => `<style>${BASE}
    .w{height:173px;background:${C.bg};padding:16px 100px 18px;display:flex}
    .k{flex:1;background:${C.card};border:1px solid ${C.line};border-radius:22px;box-shadow:0 10px 26px rgba(75,35,70,.06);
       padding:0 44px;display:flex;align-items:center;gap:30px}
    .tag{flex:none;font:500 23px/1 'EB Garamond';color:${t.ink};background:${t.tint};padding:12px 18px;border-radius:999px}
    .t{font:400 31px/1.3 'EB Garamond';color:${C.ink}}</style>
    <div class="w"><div class="k"><span class="tag">${t.label}</span><div class="t">${text}</div></div></div>`,
  card: (k) => { const d = TEXT[k]; return `<style>${BASE}
    .c{height:1080px;${WASH};display:flex;align-items:center;justify-content:center;flex-direction:column}
    .k{width:1360px;background:rgba(255,255,255,.86);border:1px solid ${C.line};border-radius:32px;padding:78px 110px 64px;text-align:center;
       box-shadow:0 24px 60px rgba(75,35,70,.07)}
    .mark{font:italic 500 40px/1 'EB Garamond';color:${C.plum};margin-bottom:34px}
    h1{font:italic 500 104px/1.04 'EB Garamond';color:${C.plum};margin:0}
    .orn{display:flex;align-items:center;justify-content:center;gap:16px;margin:34px 0 30px}
    .orn b{width:110px;height:1px;background:${C.line2}} .orn i{width:8px;height:8px;border-radius:50%;background:#6B4CC9}
    p{font:400 31px/1.5 'EB Garamond';color:${C.muted};margin:0 auto 12px;max-width:1080px} p b{color:${C.ink};font-weight:600}
    .four{display:flex;justify-content:center;gap:34px;margin-top:20px;font:500 27px/1 'EB Garamond'}
    .four span{display:flex;align-items:center;gap:10px} .four i{width:10px;height:10px;border-radius:50%}
    .note{margin-top:44px;font:italic 400 23px/1.45 'EB Garamond';color:${C.muted};max-width:1100px;text-align:center}</style>
    <div class="c"><div class="k"><div class="mark">eko</div><h1>${d.h}</h1><div class="orn"><b></b><i></i><b></b></div>
      ${d.p.map(x => `<p>${x}</p>`).join('')}
      <div class="four">${FOUR.map(f => `<span style="color:${TAG[f].ink};${d.active && d.active !== f ? 'opacity:.35' : ''}"><i style="background:${TAG[f].dot}"></i>${TAG[f].label}</span>`).join('')}</div></div>
      <div class="note">${d.note}</div></div>`; },
};

const TH = { A, B, C: Cc }[THEME];
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1920, height: 173 } });
  for (const seg of Object.keys(caps)) for (const [i, [, , tag, text]] of caps[seg].entries()) {
    if (PREVIEW && !(seg === 'live' && i === 3) && !(seg === 'results' && i === 3) && !(seg === 'live' && i === 7)) continue;
    await p.setContent(TH.cap(TAG[tag], text)); await p.evaluate(() => document.fonts.ready);
    const ov = await p.evaluate(() => { const t = document.querySelector('.t'); const r = t.getBoundingClientRect(); return r.bottom > 165 || r.top < 8 ? r.top + '-' + r.bottom : ''; });
    if (ov) console.log('OVERFLOW', seg, i, ov);
    await p.screenshot({ path: `${OUT}/cap_${seg}_${String(i).padStart(2, '0')}.png` });
  }
  await p.setViewportSize({ width: 1920, height: 1080 });
  for (const k of Object.keys(TEXT)) {
    await p.setContent(TH.card(k)); await p.evaluate(() => document.fonts.ready);
    await p.screenshot({ path: `${OUT}/card_${k}.png` });
  }
  fs.writeFileSync(`${OUT}/pad.txt`, TH.pad);
  await b.close();
})();
