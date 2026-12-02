// Real streams: do the clips come out as 30 s of decodable sound?
import { chromium, devices } from 'playwright';
const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
const ctx = await browser.newContext({ userAgent: devices['iPhone 13'].userAgent, viewport: { width: 390, height: 844 } });
const page = await ctx.newPage();
page.on('pageerror', e => console.log('pageerror', e.message));
page.on('console', m => { const t = m.text(); if (/Clip/.test(t)) console.log('  console:', t); });
await page.goto('http://localhost:8000/index.html');
await page.waitForTimeout(1500);
await page.evaluate(() => {
  window.__clips = [];
  saveClip = async (bytes, ext) => {
    const ac = new OfflineAudioContext(1, 44100, 44100);
    let dur = -1; try { const b = await ac.decodeAudioData(bytes.buffer.slice(0)); dur = b.duration; } catch (e) { dur = 'decode error ' + e.message; }
    __clips.push({ st: STATIONS[curIdx].name, ext, kb: Math.round(bytes.length / 1024), dur: typeof dur === 'number' ? +dur.toFixed(1) : dur, name: clipFileName(ext) });
  };
});
async function run(n, label, pre, wait) {
  await page.evaluate(n => play(STATIONS.find(s => s.n === n)), n);
  if (pre) await page.evaluate(pre);
  await page.waitForTimeout(wait);
  const t0 = Date.now();
  await page.evaluate(() => clipNow());
  await page.waitForFunction(() => !clipBusy, null, { timeout: 90000 });
  const r = await page.evaluate(() => __clips[__clips.length - 1]);
  console.log('CLIP', label, JSON.stringify(r), 'took', ((Date.now() - t0) / 1000).toFixed(1) + 's');
}
await run(5, 'HLS SWR3', null, 12000);
await run(41, 'HLS hr-info', null, 10000);
await run(2, 'Icecast next-30s Heart 80s', null, 8000);
await run(49, 'Icecast replay-buffer Regenbogen', () => setReplay(true), 50000);
console.log('CB', JSON.stringify(await page.evaluate(() => ({ on: CB.on, src: CB.src.slice(0, 50), frames: CB.frames.length, burst: CB.burst && Math.round(CB.burst) }))));
await browser.close();
