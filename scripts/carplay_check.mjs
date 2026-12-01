// Real streams in WebKit (Playwright) with an iPhone profile: does the HLS cushion work, and is no AudioContext alive?
import { webkit, devices } from 'playwright';
const browser = await webkit.launch();
const ctx = await browser.newContext({ ...devices['iPhone 13'] });
await ctx.addInitScript(() => {
  window.__ac = { made: 0, closed: 0 };
  const C = window.AudioContext || window.webkitAudioContext;
  if (C) { const W = class extends C { constructor(...a) { super(...a); __ac.made++; } close() { __ac.closed++; return super.close(); } };
    window.AudioContext = W; window.webkitAudioContext = W; }
});
const page = await ctx.newPage();
page.on('pageerror', e => console.log('pageerror', e.message));
page.on('console', m => { const t = m.text(); if (/HLS|KeepAlive|Audio|Watchdog/.test(t)) console.log('  console:', t); });
await page.goto('http://localhost:8000/index.html');
await page.waitForTimeout(2000);
console.log('canPlay m3u8:', await page.evaluate(() => document.createElement('audio').canPlayType('application/vnd.apple.mpegurl')), 'IS_IOS', await page.evaluate(() => IS_IOS));
for (const n of [5, 26, 39, 37, 2, 49]) {
  await page.locator('#stn-' + n).first().scrollIntoViewIfNeeded().catch(() => {});
  await page.locator('#stn-' + n).first().click({ timeout: 5000 }).catch(e => console.log('click fail', e.message));
  for (const t of [8, 25]) {
    await page.waitForTimeout(t === 8 ? 8000 : 17000);
    const s = await page.evaluate(() => {
      const a = out(); const sk = a.seekable, bf = a.buffered;
      return { st: STATIONS[curIdx]?.name, src: a.src.slice(0, 70), rs: a.readyState, paused: a.paused, t: +a.currentTime.toFixed(1),
        seek: sk.length ? [+sk.start(0).toFixed(0), +sk.end(sk.length - 1).toFixed(0)] : null,
        ahead: bf.length ? +(bf.end(bf.length - 1) - a.currentTime).toFixed(1) : null, hlsLag, diag: document.getElementById('npDiag').textContent,
        meta: document.getElementById('npMeta').textContent, ac: { ...__ac }, ka: !!keepAliveCtx, err: a.error && a.error.code };
    });
    console.log(`#${n} @${t}s`, JSON.stringify(s));
  }
}
await browser.close();
