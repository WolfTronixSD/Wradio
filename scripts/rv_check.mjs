// Checks the iPhone real visualizer against the real sound, in Chromium with an iPhone user agent.
// Icecast: the bars' loudness curve vs the true output's (captureStream) -> sync offset.
// HLS: chunks fetched, TS demuxed and decoded into bars (clock from a stub start date).
import { chromium, devices } from 'playwright';
const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
const ctx = await browser.newContext({ userAgent: devices['iPhone 13'].userAgent, viewport: { width: 390, height: 844 } });
await ctx.addInitScript(() => {
  window.__ac = 0; const C = window.AudioContext;
  const rm = Element.prototype.removeAttribute;
  Element.prototype.removeAttribute = function (n) { if (n === 'crossorigin' && this.id === 'audio') return; return rm.call(this, n); };
  document.addEventListener('DOMContentLoaded', () => { const a = document.getElementById('audio'); if (a) a.crossOrigin = 'anonymous'; });
});
const page = await ctx.newPage();
page.on('pageerror', e => console.log('pageerror', e.message));
page.on('console', m => { const t = m.text(); if (/RealViz|HLS\]/.test(t)) console.log('  console:', t); });
await page.goto('http://localhost:8000/index.html');
await page.waitForTimeout(1500);
// open the visualizer tab
await page.evaluate(() => { const b = [...document.querySelectorAll('[onclick]')].find(x => /panel-viz|'viz'/.test(x.getAttribute('onclick'))); b && b.click(); });
await page.waitForTimeout(500);
console.log('viz panel visible:', await page.evaluate(() => document.getElementById('panel-viz').offsetParent !== null));

async function icecast(n) {
  await page.evaluate(n => play(STATIONS.find(s => s.n === n)), n);
  await page.waitForTimeout(9000);
  for (const mode of ['', 'buf']) {
  const r = await page.evaluate(async (mode) => {
    RV.mode = mode;
    const a = audio, st = STATIONS[curIdx];
    const ac = new AudioContext(); const an = ac.createAnalyser(); an.fftSize = 2048; an.smoothingTimeConstant = 0.82;
    ac.createMediaStreamSource(a.captureStream()).connect(an);
    const fa = new Uint8Array(1024), fb = new Uint8Array(1024), A = [], B = [];
    for (let i = 0; i < 400; i++) {          // 20 s at 50 ms
      an.getByteFrequencyData(fa); rvAnalyser.getByteFrequencyData(fb);
      let sa = 0, sb = 0; for (let k = 2; k < 200; k++) { sa += fa[k]; sb += fb[k]; }
      A.push(sa); B.push(rvHas ? sb : NaN);
      await new Promise(r => setTimeout(r, 50));
    }
    const ok = B.filter(x => !isNaN(x)).length;
    const z = v => { const m = v.reduce((s, x) => s + (x || 0), 0) / v.length; return v.map(x => (x || m) - m); };
    const za = z(A), zb = z(B.map(x => isNaN(x) ? 0 : x));
    let best = [-1, 0];
    for (let lag = -100; lag <= 100; lag++) {   // ±5 s, positive = bars late
      let s = 0, na = 0, nb = 0;
      for (let i = 100; i < za.length - 100; i++) { s += za[i] * zb[i + lag]; na += za[i] ** 2; nb += zb[i + lag] ** 2; }
      const c = s / Math.sqrt(na * nb || 1); if (c > best[0]) best = [c, lag * 50];
    }
    return { st: st.name, src: a.src.slice(0, 60), kind: RV.kind, state: RV.state, mode: mode || 'connect', liveFrames: ok + '/400', burst: RV.burst && Math.round(RV.burst), corr: +best[0].toFixed(2), lagMs: best[1],
      buf: a.buffered.length ? +(a.buffered.end(a.buffered.length - 1) - a.currentTime).toFixed(1) : null, off: RV.off && Math.round(RV.off), dSm: RV.dSm && Math.round(RV.dSm),
      label: document.getElementById('vizSrc').textContent, ac: typeof __ac };
  }, mode);
  console.log('ICECAST', JSON.stringify(r));
  }
}
for (const n of [49, 52, 2]) await icecast(n);

// HLS decode check with a stub clock 90 s behind now
await page.evaluate(() => play(STATIONS.find(s => s.n === 5)));
await page.waitForTimeout(3000);
await page.evaluate(() => { const t0 = Date.now() - 90000 - audio.currentTime * 1000; audio.getStartDate = () => new Date(t0); });
await page.waitForTimeout(12000);
console.log('HLS', JSON.stringify(await page.evaluate(() => {
  const f = new Uint8Array(1024); rvAnalyser.getByteFrequencyData(f);
  return { st: STATIONS[curIdx].name, kind: RV.kind, state: RV.state, chunks: RV.chunks.length, secs: RV.chunks.map(c => +(c.d.length / RV_SR).toFixed(2)).slice(0, 4), rvHas, sum: f.reduce((s, x) => s + x, 0), label: document.getElementById('vizSrc').textContent };
})));
await browser.close();
