"""One-off probe (run on GitHub's servers): which stations offer HLS, and how big is each HLS live window."""
import json, re, subprocess, urllib.parse, sys
ORIGIN = "https://wolftronixsd.github.io"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
def get(url, t=10):
    r = subprocess.run(["curl", "-sS", "-L", "--max-time", str(t), "-H", f"Origin: {ORIGIN}", "-A", UA, "-D", "-", "-w", "\n__URL__%{url_effective}", url], capture_output=True, text=True, errors="replace")
    out = r.stdout; final = re.search(r"__URL__(\S+)", out); final = final.group(1) if final else url
    out = out.rsplit("\n__URL__", 1)[0]
    parts = re.split(r"\r?\n\r?\n", out)
    heads = [p for p in parts if p.startswith("HTTP/")]
    body = "\n\n".join(p for p in parts if not p.startswith("HTTP/"))
    last = heads[-1] if heads else ""
    code = re.match(r"HTTP/\S+ (\d+)", last); code = code.group(1) if code else "000"
    cors = all(re.search(r"^access-control-allow-origin:\s*(\*|" + re.escape(ORIGIN) + ")", h, re.M | re.I) for h in heads) if heads else False
    return code, cors, body, final
def describe(url, depth=0):
    code, cors, body, final = get(url)
    pre = "    " * depth
    if not body.lstrip().startswith("#EXTM3U"):
        print(f"{pre}{url} -> {code} cors={cors} NOT HLS ({body[:60]!r})", flush=True); return
    if "#EXT-X-STREAM-INF" in body:
        print(f"{pre}MASTER {url} -> {code} cors={cors}")
        lines = body.splitlines(); vs = []
        for i, l in enumerate(lines):
            if l.startswith("#EXT-X-STREAM-INF"):
                bw = re.search(r"BANDWIDTH=(\d+)", l); cd = re.search(r'CODECS="([^"]+)"', l)
                u = urllib.parse.urljoin(final, lines[i + 1].strip())
                vs.append((int(bw.group(1)) if bw else 0, cd.group(1) if cd else "", u))
        for bw, cd, u in vs: print(f"{pre}  variant {bw//1000}k {cd} {u}")
        if vs: describe(sorted(vs)[len(vs)//2][2], depth + 1)
        return
    td = re.search(r"#EXT-X-TARGETDURATION:(\d+)", body)
    durs = [float(x) for x in re.findall(r"#EXTINF:([\d.]+)", body)]
    segs = [l for l in body.splitlines() if l and not l.startswith("#")]
    typ = re.search(r"#EXT-X-PLAYLIST-TYPE:(\w+)", body); start = re.search(r"#EXT-X-START:(\S+)", body)
    ext = segs[-1].split("?")[0].rsplit(".", 1)[-1] if segs else "-"
    scode, scors = ("-", "-")
    if segs:
        scode, scors, _, _ = get(urllib.parse.urljoin(final, segs[-1]), 8)
    print(f"{pre}MEDIA {url} -> {code} cors={cors} target={td.group(1) if td else '?'}s segs={len(durs)} window={sum(durs):.0f}s type={typ.group(1) if typ else 'live'} start={start.group(1) if start else '-'} seg.{ext} seg_code={scode} seg_cors={scors}", flush=True)
if __name__ == "__main__":
    if sys.argv[1] == "--url":
        for u in sys.argv[2:]: describe(u)
        sys.exit(0)
    for name in sys.argv[1:]:
        print("\n=== " + name, flush=True)
        code, cors, body, final = get("https://all.api.radio-browser.info/json/stations/search?limit=40&hidebroken=true&name=" + urllib.parse.quote(name), 15)
        try: res = json.loads(body)
        except Exception: print("  radio-browser error", code, body[:100]); res = []
        seen = set()
        for s in res:
            u = s.get("url_resolved") or s.get("url")
            if (s.get("hls") == 1 or ".m3u8" in u) and u not in seen:
                seen.add(u); print(f"  RB: {s['name']} | {s.get('codec')} {s.get('bitrate')}k | {u}")
                describe(u, 1)
        if not seen: print("  (no HLS listed in radio-browser)")
