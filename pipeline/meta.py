"""Step 3: oEmbed metadata (title + channel) for every candidate video. No API key needed.
Dead/private videos come back 401/404 and are dropped. Cached in data/oembed.json."""
import json, os, sys, urllib.request, urllib.error, concurrent.futures as cf

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
CACHE = os.path.join(DATA, "oembed.json")


def get(v):
    u = f"https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v={v}"
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=15) as r:
                d = json.load(r)
            return v, {"title": d.get("title", ""), "channel": d.get("author_name", ""), "channel_url": d.get("author_url", "")}
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404):
                return v, None
        except Exception:
            pass
    return v, "retry"


def main():
    cand = json.load(open(os.path.join(DATA, "videos_cand.json")))
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    todo = [c["id"] for c in cand if c["id"] not in cache]
    print(len(cand), "candidates,", len(todo), "to fetch", flush=True)
    with cf.ThreadPoolExecutor(32) as ex:
        for i, (v, m) in enumerate(ex.map(get, todo)):
            if m != "retry":
                cache[v] = m
            if i % 1000 == 999:
                json.dump(cache, open(CACHE, "w"))
                print(i + 1, flush=True)
    json.dump(cache, open(CACHE, "w"))
    alive = sum(1 for v in cache.values() if v)
    print("alive", alive, "dead", len(cache) - alive)


if __name__ == "__main__":
    main()
