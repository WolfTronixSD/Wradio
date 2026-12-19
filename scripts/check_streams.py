"""Check that every station stream in index.html answers with audio.

Usage: python3 scripts/check_streams.py [extra URL ...]
For each URL it reports the HTTP status, content type, whether the server
allows cross-origin reads on every redirect hop (needed for the real FFT
visualizer; 'end' means only the final hop allows it, which browsers reject) and how many
bytes arrived in a few seconds. Exits 1 if a music or German station fails; ATC feeds that are offline are only listed.
"""
import re, subprocess, sys, urllib.parse

ORIGIN = "https://wolftronixsd.github.io"
# Some servers send a "player not supported" clip to non-browser clients
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
html = open("index.html", encoding="utf-8").read()
stations = re.findall(r'\{n:\s*(\d+),\s*name:"([^"]+)",\s*url:"([^"]+)",\s*cat:"(\w+)"', html)
# Sturdier streams (HLS or 64k AAC) the iPhone plays with the screen locked / in CarPlay
sturdy = [(n, name + " (sturdy)", u, cat) for n, name, u, cat in
          re.findall(r'\{n:\s*(\d+),\s*name:"([^"]+)",\s*url:"[^"]+",\s*cat:"(\w+)",\s*hls:"([^"]+)"', html)]
sturdy = [(n, name, u, cat) for n, name, cat, u in sturdy]
extra = [("+", u, u, "extra") for u in sys.argv[1:]]

def probe(url):
    out = subprocess.run(
        ["curl", "-sS", "-L", "--max-time", "6", "-H", f"Origin: {ORIGIN}", "-H", "Icy-MetaData: 0", "-A", UA,
         "-D", "-", "-o", "/dev/null", "-w", "\n__BYTES__%{size_download} __CODE__%{http_code} __URL__%{url_effective}", url],
        capture_output=True, text=True, errors="replace")
    text = out.stdout
    code = re.search(r"__CODE__(\d+)", text)
    size = re.search(r"__BYTES__(\d+)", text)
    final = re.search(r"__URL__(\S+)", text)
    heads = text.split("\n__BYTES__")[0].lower()
    ctype = re.findall(r"^content-type:\s*([^\r\n;]+)", heads, re.M)
    acao = re.findall(r"^access-control-allow-origin:\s*([^\r\n]+)", heads, re.M)
    # A browser needs the CORS header on every hop of a redirect chain, not just the last one
    hops = [h for h in re.split(r"\r?\n\r?\n", heads) if h.strip().startswith("http")]
    every_hop = all(re.search(r"^access-control-allow-origin:\s*(\*|" + re.escape(ORIGIN) + ")", h, re.M) for h in hops) if hops else False
    return {
        "code": code.group(1) if code else "000",
        "bytes": int(size.group(1)) if size else 0,
        "type": ctype[-1].strip() if ctype else "-",
        "cors": ("yes" if every_hop else "end") if acao and (acao[-1].strip() in ("*", ORIGIN)) else "no",
        "final": final.group(1) if final else url,
    }

bad, offline = 0, []
print(f"{'#':>3} {'name':<26} {'code':>4} {'KB':>6} {'cors':>4} type / url")
for n, name, url, cat in stations + sturdy + extra:
    for u in ([url, url.replace("http://", "https://", 1)] if url.startswith("http://") else [url]):
        r = probe(u)
        # ATC feeds are low bitrate and quiet between calls, so a few KB is enough to prove they're live
        ok = r["code"].startswith("2") and "audio" in r["type"] and r["bytes"] > 2000 and "alert.mp3" not in r["final"]
        if "mpegurl" in r["type"].lower():  # HLS playlist: small text file, Safari fetches the chunks itself
            ok = r["code"].startswith("2") and r["bytes"] > 50
        if n != "+" and u == url and not ok:
            # LiveATC feeds go offline when a volunteer's receiver is down; report, don't fail
            if cat == "atc": offline.append(name)
            else: bad += 1
        print(f"{n:>3} {name[:26]:<26} {r['code']:>4} {r['bytes']//1024:>6} {r['cors']:>4} {'OK ' if ok else 'BAD'} {r['type']} {u}"
              + (f" -> {r['final']}" if r["final"] != u else ""))
# On-demand news (v2.69): the podcast feed must be readable from the page and its newest episode must play
RELAY = "https://darling-kheer-93b7f4.netlify.app/api/feed?url="
for n, name, feed, relay in re.findall(r'\{n:\s*(\d+),\s*name:"([^"]+)",\s*url:"",\s*feed:"([^"]+)"(,\s*feedRelay:true)?', html):
    # feedRelay: the page reads this feed through the Netlify relay, so check the relay's answer instead
    src = RELAY + urllib.parse.quote(feed, safe="") if relay else feed
    xml = subprocess.run(["curl", "-sS", "-L", "--max-time", "12", "-H", f"Origin: {ORIGIN}", "-A", UA, "-D", "-", src],
                         capture_output=True, text=True, errors="replace").stdout
    cors = re.search(r"^access-control-allow-origin:\s*(\*|" + re.escape(ORIGIN) + r")", xml, re.M | re.I)
    ep = re.search(r'<enclosure[^>]*url="([^"]+)"', xml) or re.search(r'"url":\s*"([^"]+)"', xml)
    r = probe(ep.group(1)) if ep else {"code": "000", "bytes": 0, "type": "-"}
    ok = bool(cors) and bool(ep) and r["code"].startswith("2") and "audio" in r["type"] and r["bytes"] > 2000
    if not ok: bad += 1
    print(f"{n:>3} {name[:26]:<26} {r['code']:>4} {r['bytes']//1024:>6} {'yes' if cors else 'no':>4} {'OK ' if ok else 'BAD'} feed -> {ep.group(1) if ep else 'no episode'}")
if offline:
    print("\nATC feeds offline right now (often temporary): " + ", ".join(offline))
    # When every feed fails at once it's usually LiveATC changing how it serves streams:
    # show the redirect hops of one feed with a few header variants so the cause is visible in the log
    if len(offline) == len([s for s in stations if s[3] == "atc"]):
        feed = next(s[2] for s in stations if s[3] == "atc")
        DESK = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
        for label, args in [("page-like", ["-H", f"Origin: {ORIGIN}", "-A", UA]),
                            ("plain desktop", ["-A", DESK]),
                            ("liveatc referer", ["-A", DESK, "-e", "https://www.liveatc.net/"])]:
            out = subprocess.run(["curl", "-sS", "-L", "--max-redirs", "6", "--max-time", "8", "-D", "-", "-o", "/dev/null",
                                  "-w", "__CODE__%{http_code} __BYTES__%{size_download} __REDIRS__%{num_redirects}"] + args + [feed],
                                 capture_output=True, text=True, errors="replace")
            print(f"\n--- every feed failed: hops for {feed} ({label}) ---")
            for line in (out.stdout + out.stderr).splitlines():
                if re.match(r"(?i)(http/|location|server|content-type|content-length|set-cookie|cf-|__CODE__|curl)", line.strip()):
                    print("   " + line.strip()[:200])
sys.exit(1 if bad else 0)
