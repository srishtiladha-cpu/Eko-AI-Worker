// Records the Results page (saved runs) with smooth scrolling and no overlays; prints when each section is on screen.
const { chromium } = require('playwright');
const URL = process.env.EKO_URL || 'http://127.0.0.1:8765/';
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 }, recordVideo: { dir: '/tmp/demo/res', size: { width: 1440, height: 900 } } });
  const p = await ctx.newPage(); const T0 = Date.now();
  const wait = (ms) => p.waitForTimeout(ms);
  const log = (s) => console.log(((Date.now() - T0) / 1000).toFixed(2), s);
  const to = async (sel, ms) => { await p.locator(sel).first().evaluate((e) => e.scrollIntoView({ behavior: 'smooth', block: 'start' })); await wait(1200); log(sel); await wait(ms); };
  await p.goto(URL + '#results'); await p.waitForSelector('xpath=//h2[contains(.,"things going wrong")]'); await wait(500);
  log('results-top'); await wait(1500);
  await to('xpath=//h2[contains(.,"things going wrong")]', 7000);
  await to('xpath=//h3[contains(.,"Sources disagree")]', 7000);
  await to('xpath=//h3[contains(.,"WhatsApp down")]', 8000);
  await to('xpath=//h3[contains(.,"forbidden things")]', 7000);
  await p.evaluate(() => window.scrollTo({ top: 0, behavior: 'smooth' })); await wait(1200); log('worlds'); await wait(7500);
  await to('xpath=//h2[contains(.,"Which parts of Eko matter")]', 9000);
  log('END'); await ctx.close(); await b.close();
})();
