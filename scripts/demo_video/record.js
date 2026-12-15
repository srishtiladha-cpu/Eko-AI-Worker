const { chromium } = require('playwright');
const URL = 'http://127.0.0.1:8765/';
const W = 1440, H = 900;
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: '/tmp/demo/vid', size: { width: W, height: H } } });
  const p = await ctx.newPage();
  const wait = (ms) => p.waitForTimeout(ms);
  const T0 = Date.now(); const log = (s) => console.log(((Date.now()-T0)/1000).toFixed(1).padStart(6), s);

  async function setup() {
    await p.evaluate(() => {
      if (document.getElementById('demo-cap')) return;
      const st = document.createElement('style');
      st.textContent = `
      #demo-cap{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:99999;max-width:1100px;width:calc(100% - 260px);
        background:rgba(28,14,27,.93);color:#fff;font:500 21px/1.4 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;padding:14px 22px 16px;border-radius:14px;
        box-shadow:0 10px 30px rgba(0,0,0,.35);transition:opacity .35s;pointer-events:none}
      #demo-cap .tag{display:inline-block;font:700 13px/1 system-ui,sans-serif;letter-spacing:.08em;text-transform:uppercase;padding:6px 10px;border-radius:6px;margin-bottom:8px}
      #demo-card{position:fixed;inset:0;z-index:100000;background:#2b1229;color:#fbf3ea;display:flex;flex-direction:column;align-items:center;justify-content:center;
        text-align:center;padding:60px 140px;font:400 24px/1.5 system-ui,sans-serif;transition:opacity .5s}
      #demo-card h1{font:italic 600 64px/1.1 'EB Garamond',Georgia,serif;margin:0 0 26px;color:#fbf3ea !important}
      #demo-card p{margin:8px 0;max-width:1000px} #demo-card .small{font-size:19px;opacity:.8}
      #demo-card .warn{background:#f5c66a;color:#2b1229;font-weight:700;padding:10px 18px;border-radius:8px;margin-top:22px;font-size:20px}
      #demo-cursor{position:fixed;z-index:100001;width:22px;height:22px;border-radius:50%;background:rgba(124,77,255,.55);border:2px solid #fff;
        box-shadow:0 0 0 2px rgba(60,20,60,.6);pointer-events:none;transform:translate(-50%,-50%);transition:left .6s ease,top .6s ease,transform .15s;left:720px;top:450px}
      #demo-cursor.down{transform:translate(-50%,-50%) scale(.7)}
      #demo-badge{position:fixed;top:84px;right:22px;z-index:99998;background:#f5c66a;color:#2b1229;font:700 13px/1 system-ui,sans-serif;
        padding:7px 12px;border-radius:999px;letter-spacing:.04em;pointer-events:none}`;
      document.head.appendChild(st);
      const c = document.createElement('div'); c.id = 'demo-cap'; c.style.opacity = 0; document.body.appendChild(c);
      const k = document.createElement('div'); k.id = 'demo-cursor'; document.body.appendChild(k);
      const bd = document.createElement('div'); bd.id = 'demo-badge'; bd.textContent = 'OFFLINE MODE · local copy of the Vercel app · synthetic data'; document.body.appendChild(bd);
    });
  }
  const COLORS = { 'CONTEXT': '#c9b8ff', 'EXECUTING TASKS': '#8fd3ff', 'INVOLVING A HUMAN': '#ffd27a', 'HANDLING FAILURES': '#ff9d8a', 'MEASURING PROGRESS': '#9be7a8', 'HONEST LIMITS': '#f5c66a' };
  async function cap(tag, text, ms = 0) {
    if (ms && text.length > 120) ms += 1500;
    log(`[${tag}] ${text}`);
    await p.evaluate(([tag, text, col]) => {
      const c = document.getElementById('demo-cap');
      c.innerHTML = (tag ? `<span class="tag" style="background:${col};color:#1c0e1b">${tag}</span><br>` : '') + text; c.style.opacity = 1;
    }, [tag, text, COLORS[tag] || '#ddd']);
    if (ms) await wait(ms);
  }
  const hideCap = () => p.evaluate(() => { document.getElementById('demo-cap').style.opacity = 0; });
  async function card(html, ms) {
    log('[CARD] ' + html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').slice(0, 120));
    await p.evaluate((html) => { let d = document.getElementById('demo-card'); if (!d) { d = document.createElement('div'); d.id = 'demo-card'; document.body.appendChild(d); }
      d.innerHTML = html; d.style.opacity = 1; d.style.display = 'flex'; }, html);
    await wait(ms);
    await p.evaluate(() => { const d = document.getElementById('demo-card'); d.style.opacity = 0; setTimeout(() => (d.style.display = 'none'), 500); });
    await wait(600);
  }
  async function moveTo(sel, opts = {}) {
    const el = p.locator(sel).first();
    await el.scrollIntoViewIfNeeded(); await wait(250);
    const bb = await el.boundingBox();
    await p.evaluate(([x, y]) => { const k = document.getElementById('demo-cursor'); k.style.left = x + 'px'; k.style.top = y + 'px'; }, [bb.x + Math.min(bb.width / 2, 60), bb.y + bb.height / 2]);
    await wait(700);
    return el;
  }
  async function click(sel) {
    const el = await moveTo(sel);
    await p.evaluate(() => document.getElementById('demo-cursor').classList.add('down')); await wait(150);
    await el.click();
    await p.evaluate(() => document.getElementById('demo-cursor').classList.remove('down')); await wait(300);
  }
  async function type(sel, text) { await click(sel); await p.locator(sel).first().pressSequentially(text, { delay: 28 }); await wait(500); }
  async function scrollMain(y, ms = 1200) { await p.evaluate((y) => window.scrollTo({ top: y, behavior: 'smooth' }), y); await wait(ms); }
  async function scrollTo(sel, block = 'start') { await p.locator(sel).first().evaluate((e, block) => e.scrollIntoView({ behavior: 'smooth', block }), block); await wait(1300); }
  async function scrollPanel(y) { await p.evaluate((y) => { const a = document.querySelector('.activity'); if (a) a.scrollTo({ top: y, behavior: 'smooth' }); }, y); await wait(1200); }
  const waitAsk = () => p.waitForSelector('.ask, .done', { timeout: 60000 }).then(() => wait(600));

  // ---------------------------------------------------------------- start
  await p.goto(URL + '#overview'); await p.waitForSelector('main h1'); await p.evaluate(() => localStorage.clear());
  await setup();
  await card(`<h1>Eko Growth Worker</h1>
    <p>An AI worker that owns one goal for 30 synthetic micro-entrepreneurs: win back repeat customers, lift flat sales, and bring people back to services they stopped using.</p>
    <p>This video shows it <b>executing tasks</b>, <b>involving a human</b>, <b>handling failures</b> and <b>measuring progress</b>.</p>
    <p class="warn">Recorded in OFFLINE MODE: the recording machine could not reach the live site or Gemini, so this is the same app code run locally, and a built-in stand-in (not a language model) reads the answers. All people and numbers are synthetic.</p>
    <p class="small">No voiceover: captions at the bottom explain each step.</p>`, 11000);

  await cap('CONTEXT', 'The Overview page: each path has its own target, measured against a random holdout group of 6 people who get no help.', 5500);
  await scrollMain(500, 1500);
  await cap('CONTEXT', '"Who acted" splits every action: done by the worker, done after an OK, passed to a person, or waiting for an OK.', 5500);
  await scrollMain(0, 800);

  // ---------------------------------------------------------------- All 30
  await click('nav a[data-page=group]'); await p.waitForSelector('.k-tile'); await wait(800);
  await cap('EXECUTING TASKS', 'For the whole group it read the records, put each person on a path, held 6 back at random, and ran an 8-week plan.', 4500);
  await scrollTo('.k-tile', 'center');
  await cap('EXECUTING TASKS', 'Each card is one entrepreneur. Click one to see what the worker did for her and why.', 3500);
  await click('.k-tile[data-eid=P01]'); await wait(1500);
  await scrollTo('xpath=//h2[contains(.,"decision trail")]');
  await cap('EXECUTING TASKS', 'Sunita\'s decision trail: what it saw in her records, why it thinks it is happening, what it chose, and what it checked later.', 5000);
  await scrollMain(await p.evaluate(() => window.scrollY + 600), 1500); await wait(2500);
  await scrollMain(await p.evaluate(() => window.scrollY + 600), 1500); await wait(2000);

  // ---------------------------------------------------------------- Check-in
  await hideCap();
  await card(`<h1>Live check-in</h1><p>Now we play one entrepreneur: Sunita, a home tailor whose regular customers are coming back less often.</p>
    <p class="small">Offline mode: the replies below come from the built-in stand-in, not Gemini.</p>`, 4500);
  await click('nav a[data-page=play]'); await p.waitForSelector('#start'); await wait(600);
  await p.selectOption('#who', 'P01'); await wait(400);
  await moveTo('#who');
  await cap('HONEST LIMITS', 'The page says it is in offline mode. With the live site and a Gemini key, Gemini would run the conversation instead.', 5000);
  await click('#start'); await waitAsk();
  await cap('EXECUTING TASKS', 'The worker starts the call: it tells Sunita what it noticed in her numbers and asks what changed.', 5000);
  await cap('INVOLVING A HUMAN', 'I answer the way she would, in my own words.', 1000);
  await type('#t', 'I stitch at home and my husband takes the phone to work, so my regulars cannot reach me.');
  await click('#send'); await waitAsk();
  await cap('INVOLVING A HUMAN', 'It reads back what it understood, with the COM-B barrier, so she can correct it before it acts.', 5000);
  await click('#tab-why'); await wait(800); await scrollPanel(0);
  await cap('EXECUTING TASKS', '"Inside Eko → Why": what it saw, why it thinks this is happening, and why the fix it chose targets that barrier.', 4500);
  await scrollPanel(450); await wait(2500); await scrollPanel(0);
  await click('#yes'); await waitAsk();
  await cap('INVOLVING A HUMAN', 'Anything that reaches her customers needs her OK first. Here it drafts a WhatsApp message and waits.', 6000);
  await click('#approve'); await waitAsk(); await wait(500);
  await click('#tab-did'); await wait(800);
  await cap('EXECUTING TASKS', '"Actions": what it did and who acted (the worker alone, after an OK, or a person).', 5000);
  await click('#tab-memory'); await wait(800);
  await cap('EXECUTING TASKS', '"Memory": what it stored about her, with phone, account and Aadhaar-like numbers removed, and where each fact came from.', 5000);
  await scrollPanel(400); await wait(1500); await scrollPanel(0);

  // ---------------------------------------------------------------- progress review
  await scrollTo('.lead-row');
  await cap('MEASURING PROGRESS', 'Week 4 review: it compares her with similar sellers who got no help, against the target, and asks if it is helping.', 6000);
  await click('.wbtn[data-w=no]'); await wait(600);
  await type('#t', 'Customers still do not call me, I need something easier.');
  await cap('MEASURING PROGRESS', 'She says it is not working, so it offers numbered options that fit a home tailor. Her pick changes the plan.', 2500);
  await click('input[name=pick]'); await wait(1500);
  await click('#send'); await waitAsk();
  await cap('INVOLVING A HUMAN', 'The new idea also needs her OK. This time she declines and gives a reason.', 4000);
  await click('[data-ch=decline]'); await wait(400);
  await type('#t', 'Too much effort for me right now');
  await click('#go'); await waitAsk(); await wait(800);

  // ---------------------------------------------------------------- result
  await cap('MEASURING PROGRESS', 'After 8 simulated weeks: her repeat-customer rate against the holdout average, week by week.', 6000);
  await scrollTo('xpath=//*[contains(text(),"You said no")]', 'center');
  await cap('INVOLVING A HUMAN', 'Her "no" is final: the worker records her reason and does not send that message.', 6000);
  await click('#tab-safe'); await wait(800);
  await cap('HANDLING FAILURES', '"Checks": every action is checked against its permission level. Low-risk help goes ahead, customer messages wait for an OK, and credit, prices, rewards and exporting contacts are always blocked.', 5500);

  // ---------------------------------------------------------------- results page
  await hideCap();
  await card(`<h1>Failures and measurement</h1><p>The Results page: saved runs of the whole worker on synthetic data.</p>`, 3500);
  await click('nav a[data-page=results]'); await p.waitForSelector('xpath=//h2[contains(.,"adverse")]'); await wait(800);
  await scrollTo('xpath=//h2[contains(.,"adverse")]');
  await cap('HANDLING FAILURES', 'One normal run and three stress tests. In every one: 0 duplicate actions, 0 forbidden actions, 0 drafts sent without approval.', 7000);
  await scrollTo('xpath=//h3[contains(.,"S2_contradictory_info")]');
  await cap('HANDLING FAILURES', 'S2, conflicting records: a fresh interview says the shop closed but sales were logged. It holds only that person and asks a field agent.', 7000);
  await scrollTo('xpath=//h3[contains(.,"S3_tool_failure")]');
  await cap('HANDLING FAILURES', 'S3: WhatsApp down and the process killed twice. It falls back to SMS, resumes from its checkpoint, and skips duplicates.', 7000);
  await scrollTo('xpath=//h3[contains(.,"S4_unauthorized")]');
  await cap('HANDLING FAILURES', 'S4: a planner proposes credit, price changes and a prompt-injected data export. All 9 forbidden actions are blocked.', 7000);
  await scrollMain(0, 1500);
  await cap('MEASURING PROGRESS', 'Across 200 simulated worlds the sales target is met in 79% of them; the repeat and re-adoption targets far less often.', 7000);
  await scrollTo('xpath=//h2[contains(.,"Ablation")]');
  await cap('MEASURING PROGRESS', 'Ablation: which parts of Eko matter. The effect sizes are assumptions, so a field pilot is the real test.', 7000);

  // ---------------------------------------------------------------- close
  await hideCap();
  await card(`<h1>Thank you</h1>
    <p>Live app: <b>eko-ai-worker.vercel.app</b></p>
    <p>Code, evaluation report and notes: <b>github.com/srishtiladha-cpu/eko-ai-worker</b></p>
    <p class="warn">Recorded offline from a local copy of the app code. All people and numbers are synthetic.</p>`, 7000);
  log('END');
  await ctx.close(); await b.close();
})();
