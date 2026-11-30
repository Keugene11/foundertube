"""Step 5: duration, views, upload date and description for kept videos, read from the public
watch page (no API key). Cached in data/details.json."""
import json, os, re, urllib.request, concurrent.futures as cf

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
CACHE = os.path.join(DATA, "details.json")

PATS = {
    "dur": re.compile(r'"lengthSeconds":"(\d+)"'),
    "views": re.compile(r'"viewCount":"(\d+)"'),
    "date": re.compile(r'"uploadDate":"([0-9-]{10})'),
    "status": re.compile(r'"playabilityStatus":\{"status":"([A-Z_]+)"'),
    "embed": re.compile(r'"playableInEmbed":(true|false)'),
}
DESC = re.compile(r'"shortDescription":"((?:[^"\\]|\\.)*)"')


def get(v):
    req = urllib.request.Request(
        f"https://www.youtube.com/watch?v={v}&hl=en",
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
                 "Accept-Language": "en-US,en;q=0.9", "Cookie": "CONSENT=YES+1"},
    )
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                h = r.read().decode("utf-8", "ignore")
            d = {}
            for k, p in PATS.items():
                m = p.search(h)
                d[k] = m.group(1) if m else None
            m = DESC.search(h)
            d["desc"] = json.loads('"' + m.group(1) + '"')[:600] if m else ""
            d["dur"] = int(d["dur"]) if d["dur"] else None
            d["views"] = int(d["views"]) if d["views"] else None
            d["embed"] = d["embed"] != "false"
            return v, d
        except Exception:
            pass
    return v, None


def main():
    labels = json.load(open(os.path.join(DATA, "labels.json")))
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    todo = [v for v, t in labels.items() if t and v not in cache]
    print(len(todo), "to fetch", flush=True)
    with cf.ThreadPoolExecutor(int(os.environ.get("DETAILS_WORKERS", "12"))) as ex:
        for i, (v, d) in enumerate(ex.map(get, todo)):
            if d:
                cache[v] = d
            if i % 250 == 249:
                json.dump(cache, open(CACHE, "w"))
                print(i + 1, flush=True)
    json.dump(cache, open(CACHE, "w"))
    print("done", len(cache))


if __name__ == "__main__":
    main()
