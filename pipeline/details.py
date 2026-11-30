"""Step 5: duration, views, upload date and description for kept videos, read from the public
InnerTube player API (no API key). Cached in data/details.json."""
import json, os, re, urllib.parse, urllib.request, concurrent.futures as cf

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
CACHE = os.path.join(DATA, "details.json")

API = "https://www.youtube.com/youtubei/v1/player?prettyPrint=false"
CLIENT = {"clientName": "WEB", "clientVersion": "2.20241126.01.00", "hl": "en"}


def get(v):
    """InnerTube player API: returns videoDetails/microformat even when the watch page is bot-walled."""
    req = urllib.request.Request(API, data=json.dumps({"videoId": v, "context": {"client": CLIENT}}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                j = json.load(r)
            vd = j.get("videoDetails") or {}
            mf = (j.get("microformat") or {}).get("playerMicroformatRenderer") or {}
            ps = j.get("playabilityStatus") or {}
            if not vd.get("lengthSeconds"):
                return v, None
            return v, {
                "dur": int(vd["lengthSeconds"]),
                "views": int(vd["viewCount"]) if vd.get("viewCount") else None,
                "date": (mf.get("uploadDate") or mf.get("publishDate") or "")[:10] or None,
                "status": ps.get("status"),
                "embed": ps.get("playableInEmbed", True) is not False,
                "desc": (vd.get("shortDescription") or "")[:600],
            }
        except Exception:
            pass
    return v, None


def iso_dur(x):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", x or "")
    if not m:
        return None
    d, h, mi, se = (int(g or 0) for g in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def data_api(ids, key):
    """Official YouTube Data API v3 (50 ids per call), used when YOUTUBE_API_KEY is set."""
    out = {}
    for i in range(0, len(ids), 50):
        q = urllib.parse.urlencode({"part": "contentDetails,statistics,snippet,status", "id": ",".join(ids[i:i + 50]), "key": key})
        with urllib.request.urlopen("https://www.googleapis.com/youtube/v3/videos?" + q, timeout=30) as r:
            for it in json.load(r).get("items", []):
                dur = iso_dur(it["contentDetails"].get("duration"))
                if not dur:
                    continue
                out[it["id"]] = {
                    "dur": dur,
                    "views": int(it["statistics"]["viewCount"]) if it["statistics"].get("viewCount") else None,
                    "date": it["snippet"].get("publishedAt", "")[:10] or None,
                    "status": "OK",
                    "embed": it.get("status", {}).get("embeddable", True),
                    "desc": (it["snippet"].get("description") or "")[:600],
                }
    return out


def main():
    lp = os.path.join(DATA, "labels_broad.json")
    labels = json.load(open(lp if os.path.exists(lp) else os.path.join(DATA, "labels.json")))
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    todo = [v for v, t in labels.items() if t and v not in cache]
    print(len(todo), "to fetch", flush=True)
    if os.environ.get("YOUTUBE_API_KEY"):
        cache.update(data_api(todo, os.environ["YOUTUBE_API_KEY"]))
        json.dump(cache, open(CACHE, "w"))
        print("done", len(cache))
        return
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
