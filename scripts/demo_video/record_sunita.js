const { chromium } = require('playwright');
const URL = process.env.EKO_URL || 'http://127.0.0.1:8765/';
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
      #demo-badge{position:fixed;top:27px;left:660px;z-index:99998;background:#f5c66a;color:#2b1229;font:700 13px/1 system-ui,sans-serif;
        padding:7px 12px;border-radius:999px;letter-spacing:.04em;pointer-events:none}`;
      document.head.appendChild(st);
      const c = document.createElement('div'); c.id = 'demo-cap'; c.style.opacity = 0; document.body.appendChild(c);
      const k = document.createElement('div'); k.id = 'demo-cursor'; document.body.appendChild(k);
      const bd = document.createElement('div'); bd.id = 'demo-badge'; bd.textContent = 'OFFLINE MODE · local copy of the app · synthetic data · played by a person as Sunita'; document.body.appendChild(bd);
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
  await card(`<h1>A check-in with Sunita</h1>
    <p>Eko's AI worker owns one goal for 30 synthetic micro-entrepreneurs: win back repeat customers, lift flat sales, and bring people back to services they stopped using.</p>
    <p>In this video a person <b>plays Sunita</b>, a home tailor in Uttar Pradesh, and types her answers in her own words. It shows the worker <b>executing tasks</b>, <b>involving a human</b>, <b>handling failures</b> and <b>measuring progress</b>.</p>
    <p class="warn">Recorded in OFFLINE MODE: the recording machine could not reach the live site or Gemini (no network route, no API key). This is the same app code run locally, and a built-in stand-in, not a language model, reads Sunita's answers. All people and numbers are synthetic.</p>
    <p class="small">No voiceover: captions at the bottom explain each step.</p>`, 12000);

  await cap('CONTEXT', 'Overview: 6 of the 24 people Eko helped met their own target, and 0 of the 6 in the random holdout group, who got no help.', 5500);
  await scrollTo('xpath=//h2[contains(.,"Results by path")]');
  await cap('MEASURING PROGRESS', 'Each path has its own target. Each bar marks the holdout and the target, and where the helped group ended.', 6000);
  await scrollTo('xpath=//h2[contains(.,"Who acted")]');
  await cap('EXECUTING TASKS', '"Who acted" splits every action: done by the worker, done after an OK, passed to a person, or waiting for an OK.', 5500);
  await scrollMain(0, 800);

  // ---------------------------------------------------------------- pick Sunita
  await hideCap();
  await card(`<h1>Meet Sunita</h1><p>Home tailor, stitching blouses and school uniforms between childcare and housework.</p>
    <p>She uses her husband's phone, so an Eko field agent visits with the worker's questions. Her regular customers are coming back less often.</p>`, 6000);
  await click('nav a[data-page=play]'); await p.waitForSelector('.pcard'); await wait(800);
  await moveTo('.pcard:has(input[value=P01])');
  await cap('INVOLVING A HUMAN', 'Choosing who to play: each card shows the person\'s situation, their own words, and how Eko reaches them.', 5000);
  await click('.pcard:has(input[value=P01])'); await wait(600);
  await moveTo('.pc-mode');
  await cap('HONEST LIMITS', 'The page itself says it is in offline mode: no Gemini key here, so the built-in stand-in reads the answers.', 5000);
  await click('#start'); await waitAsk();
  await p.waitForSelector('#t'); await wait(600);
  await scrollTo('#t', 'center');
  await cap('EXECUTING TASKS', 'The worker read her 12 weeks of records: her share of returning customers fell from about 47% to 36%. The field agent asks what changed.', 6500);
  await cap('INVOLVING A HUMAN', 'Sunita answers in her own words.', 1200);
  await type('#t', "In festival season I cannot finish the blouses on the day I promised. I look after two children and the house, so I only get a few hours to sew. My regular ladies got tired of waiting and went to the new boutique.");
  await wait(800);
  await click('#send'); await p.waitForSelector('#yes', { timeout: 60000 }); await wait(900);
  await scrollTo('#yes', 'center');
  await cap('INVOLVING A HUMAN', 'It reads back what it understood, "care and household work limit working hours", so she can correct it before it acts.', 6000);
  await click('#tab-why'); await wait(800); await scrollPanel(0);
  await cap('EXECUTING TASKS', '"Inside Eko → Why": what it saw in her records, why it thinks it is happening (COM-B: physical opportunity, hours in the day), and the help it chose.', 6500);
  await scrollPanel(500); await wait(2500); await scrollPanel(0);
  await click('#yes'); await p.waitForSelector('#approve', { timeout: 60000 }); await wait(900);

  // ---------------------------------------------------------------- approval
  await scrollMain(0, 800);
  await cap('INVOLVING A HUMAN', 'Anything that reaches her customers needs her OK. A voice note explains the idea, and the phone shows the exact message her customers would get.', 7000);
  await scrollTo('#acts', 'center');
  await cap('INVOLVING A HUMAN', 'Three answers: "Yes, send it", "Change the message" or "No, don\'t send". Sunita wants it in her own voice, so she changes it.', 5500);
  await click('[data-ch=edit]'); await wait(700);
  await scrollTo('#t', 'center');
  await p.locator('#t').fill(''); await wait(300);
  await type('#t', "Namaste didi! For Diwali blouses, send me your order on WhatsApp one week before. I will tell you the ready date and I will keep it. - Sunita");
  await cap('INVOLVING A HUMAN', 'She approves her own wording. The worker does not send its draft.', 3500);
  await click('#go'); await p.waitForSelector('.wbtn', { timeout: 60000 }); await wait(900);

  await click('#tab-did'); await wait(800); await scrollPanel(0);
  await cap('EXECUTING TASKS', '"Actions": what it did and who acted. Her message went out only after her OK, with her wording.', 6000);
  await scrollPanel(450); await wait(2000); await scrollPanel(0);
  await click('#tab-memory'); await wait(800);
  await cap('EXECUTING TASKS', '"Memory": what it stored about her, with phone and account numbers removed, and where each fact came from.', 5500);
  await scrollPanel(450); await wait(1800); await scrollPanel(0);

  // ---------------------------------------------------------------- week 4
  await scrollMain(0, 800);
  await cap('MEASURING PROGRESS', 'Week 4 review. Her share of returning customers is +6.4 points against similar sellers who got no help; the target is +5 by week 8.', 7000);
  await scrollTo('.wbtn', 'center');
  await cap('INVOLVING A HUMAN', 'The numbers look good, but Sunita says what still gets in the way.', 3000);
  await click('.wbtn[data-w=no]'); await wait(600);
  await type('#t', "My husband takes the phone to work, so I see the WhatsApp orders only at night. A notebook at home would be easier for me.");
  await wait(600);
  await scrollTo('#menu', 'center');
  await cap('MEASURING PROGRESS', 'It offers numbered options that fit a home tailor. She picks 1, a paper order book and a fixed order day. Her pick changes the plan.', 6500);
  await click('#menu input[name=pick][value="1"]'); await wait(1200);
  await click('#send'); await p.waitForSelector('#again2', { timeout: 60000 }); await wait(1200);

  // ---------------------------------------------------------------- result
  await scrollMain(0, 800);
  await cap('MEASURING PROGRESS', 'After 8 simulated weeks: her repeat-customer rate each week, against the holdout average for her path.', 6500);
  await scrollTo('xpath=//*[contains(text(),"Week 4: added")]', 'center');
  await cap('MEASURING PROGRESS', 'The plan change is recorded with its reason: she said it was not working and chose the order book.', 6000);
  await scrollTo('xpath=//*[contains(text(),"Whole group vs holdout")]', 'center');
  await cap('HONEST LIMITS', 'The whole group, honestly: sales +4.6% (goal +5%), repeat rate +3.0 points (goal +5), re-adoption 25% (goal 35%). Misses are shown as misses.', 8000);
  await click('#tab-safe'); await wait(800); await scrollPanel(0);
  await cap('HANDLING FAILURES', '"Checks": every action is checked against its permission level. Customer messages wait for an OK; credit, prices, rewards and exporting contacts are always blocked.', 7000);

  // ---------------------------------------------------------------- results page
  await hideCap();
  await card(`<h1>When things go wrong</h1><p>The Results page: saved runs of the whole worker on the same 30 synthetic people, with failures made to happen on purpose.</p>`, 4000);
  await click('nav a[data-page=results]'); await p.waitForSelector('xpath=//h2[contains(.,"things going wrong")]'); await wait(800);
  await scrollTo('xpath=//h2[contains(.,"things going wrong")]');
  await cap('HANDLING FAILURES', 'One normal run and three stress tests. In every one: 0 forbidden actions done, 0 repeated, 0 customer messages without an OK.', 7000);
  await scrollTo('xpath=//h3[contains(.,"Sources disagree")]');
  await cap('HANDLING FAILURES', 'Sources disagree: a fresh interview says one person closed the shop, but sales were logged. It passes that one case to the Eko team.', 7000);
  await scrollTo('xpath=//h3[contains(.,"WhatsApp down")]');
  await cap('HANDLING FAILURES', 'WhatsApp down and two crashes: messages fall back to SMS, the worker resumes from its checkpoint, and skips 2 actions it had already done.', 7000);
  await scrollTo('xpath=//h3[contains(.,"forbidden things")]');
  await cap('HANDLING FAILURES', 'A planner that tries forbidden things, including a prompt injection: all 9 forbidden actions are blocked.', 6500);
  await scrollMain(0, 1500);
  await cap('MEASURING PROGRESS', 'Across 200 simulated worlds: the sales target is met in 79%, the repeat target in 18%, re-adoption in 16%.', 7000);
  await scrollTo('xpath=//h2[contains(.,"Which parts of Eko matter")]');
  await cap('MEASURING PROGRESS', 'Which parts matter: asking why matters most (help that fits a real reason: 37% from numbers alone, 92% as built). The effect sizes are assumptions; a field pilot is the real test.', 8500);

  // ---------------------------------------------------------------- close
  await hideCap();
  await card(`<h1>Thank you</h1>
    <p>Live app: <b>eko-ai-worker.vercel.app</b></p>
    <p>Code, evaluation report and notes: <b>github.com/srishtiladha-cpu/eko-ai-worker</b></p>
    <p class="warn">Recorded offline from a local copy of the app code, with a built-in stand-in instead of Gemini. Sunita and all numbers are synthetic.</p>`, 7000);
  log('END');
  await ctx.close(); await b.close();
})();
