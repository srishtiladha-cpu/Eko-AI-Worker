// Renders caption bands (1920x173) and full-screen title cards (1920x1080) as PNGs for compose.sh.
const { chromium } = require('playwright'); const fs = require('fs');
const OUT = process.argv[2] || '/tmp/cut'; const caps = JSON.parse(fs.readFileSync(__dirname + '/captions.json'));
const COL = { 'CONTEXT': '#c9b8ff', 'EXECUTING TASKS': '#8fd3ff', 'INVOLVING A HUMAN': '#ffd27a', 'HANDLING FAILURES': '#ff9d8a', 'MEASURING PROGRESS': '#9be7a8', 'HONEST LIMITS': '#f5c66a' };
const BASE = `body{margin:0;background:#1c0e1b;color:#fbf3ea;font-family:system-ui,'DejaVu Sans',sans-serif}`;
const CARDS = {
  title: `<h1>A check-in with Sunita</h1>
    <p>Eko's AI worker owns one goal for 30 synthetic micro-entrepreneurs: win back repeat customers, lift flat sales, and bring people back to services they stopped using.</p>
    <p>Here a person plays <b>Sunita</b>, a home tailor in Uttar Pradesh, and types her answers in her own words. The video shows the worker <b>executing tasks</b>, <b>involving a human</b>, <b>measuring progress</b> and <b>handling failures</b>.</p>
    <p class="warn">Recorded on the live site, eko-ai-worker.vercel.app, with Gemini (gemini-3.5-flash-lite) reading the answers. Sunita and all numbers are synthetic. Nothing real is sent.</p>
    <p class="small">No voiceover: captions below explain each step.</p>`,
  fail: `<h1>When things go wrong</h1><p>Next: the Results page, saved runs of the whole worker in which failures are made to happen on purpose.</p>
    <p class="warn">This part was recorded from a local copy of the same app code, because the editing machine could not reach the live site. The page shows the same saved results.</p>`,
  end: `<h1>Thank you</h1><p>Live app: <b>eko-ai-worker.vercel.app</b></p>
    <p>Code, evaluation report and notes: <b>github.com/srishtiladha-cpu/eko-ai-worker</b></p>
    <p class="small">Check-in recorded on the live site with Gemini. Results page recorded from a local copy of the same code. All people and numbers are synthetic.</p>`,
};
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1920, height: 173 } });
  for (const seg of Object.keys(caps)) for (const [i, [, , tag, text]] of caps[seg].entries()) {
    await p.setContent(`<style>${BASE} .w{height:173px;box-sizing:border-box;padding:18px 120px;display:flex;flex-direction:column;justify-content:center}
      .tag{align-self:flex-start;font:700 17px/1 system-ui,sans-serif;letter-spacing:.08em;padding:7px 12px;border-radius:7px;color:#1c0e1b;margin-bottom:12px}
      .t{font:500 30px/1.35 system-ui,'DejaVu Sans',sans-serif}</style><div class="w"><span class="tag" style="background:${COL[tag]}">${tag}</span><div class="t">${text}</div></div>`);
    await p.screenshot({ path: `${OUT}/cap_${seg}_${String(i).padStart(2, '0')}.png` });
  }
  await p.setViewportSize({ width: 1920, height: 1080 });
  for (const [k, html] of Object.entries(CARDS)) {
    await p.setContent(`<style>${BASE} body{background:#2b1229} .c{height:1080px;box-sizing:border-box;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:80px 220px;font:400 34px/1.5 system-ui,sans-serif}
      h1{font:italic 600 92px/1.1 'EB Garamond',Georgia,'DejaVu Serif',serif;margin:0 0 36px} p{margin:12px 0;max-width:1400px} .small{font-size:26px;opacity:.8}
      .warn{background:#f5c66a;color:#2b1229;font-weight:700;padding:16px 26px;border-radius:12px;margin-top:30px;font-size:28px}</style><div class="c">${html}</div>`);
    await p.screenshot({ path: `${OUT}/card_${k}.png` });
  }
  await b.close();
})();
