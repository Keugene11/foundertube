"""Step 6: write the site's data. web/data/videos.json is the light index (every card);
web/data/hn/<shard>.json holds the HN stories/comments per video, loaded when a video opens."""
import json, os, re, zlib, time
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
WEB = os.path.join(ROOT, "..", "web", "data")
SHARDS = 64


def shard(v):
    return zlib.crc32(v.encode()) % SHARDS


def main():
    cand = {c["id"]: c for c in json.load(open(os.path.join(DATA, "videos_cand.json")))}
    meta = json.load(open(os.path.join(DATA, "oembed.json")))
    labels = json.load(open(os.path.join(DATA, "labels.json")))
    det = json.load(open(os.path.join(DATA, "details.json")))
    os.makedirs(os.path.join(WEB, "hn"), exist_ok=True)
    idx, hn = [], defaultdict(dict)
    for v, topic in labels.items():
        if not topic or v not in cand or not meta.get(v):
            continue
        d = det.get(v) or {}
        # status is not a liveness signal (LOGIN_REQUIRED = YouTube's bot wall); oEmbed already dropped dead videos
        c, m = cand[v], meta[v]
        idx.append({
            "id": v, "t": m["title"], "c": m["channel"], "cu": m.get("channel_url", ""), "k": topic,
            "d": d.get("dur"), "w": d.get("views"), "u": d.get("date"),
            "s": c["signal"], "p": c["people"], "f": c["first"], "e": 0 if d.get("embed") is False else 1,
        })
        hn[shard(v)][v] = {
            "desc": d.get("desc", ""),
            "stories": [{"id": s["id"], "t": s["title"], "s": s["score"], "n": s["n"], "by": s["by"], "at": s["t"]} for s in c["stories"][:4]],
            "comments": [{"id": x["id"], "by": x["by"], "at": x["t"], "x": x["text"][:600]} for x in c["comments"][:6]],
        }
    idx.sort(key=lambda x: -x["s"])
    # merge re-uploads: near-identical titles -> keep the stronger one, pool its recommenders
    STOP = {"the", "a", "of", "and", "in", "on", "at", "to", "hd", "full", "video", "speech", "talk", "with", "by", "-", "|"}
    def words(t):
        return {w for w in re.findall(r"[a-z0-9]+", t.lower().replace("'", "").replace("’", "")) if w not in STOP}
    ROMAN = {"i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "part", "pt"}
    kept, dropped = [], 0
    for x in idx:
        w = words(x["t"])
        dup = None
        for y in kept:
            if y["_d"] == x["d"] or not x["d"] or not y["d"] or abs(y["_d"] - x["d"]) <= max(60, 0.1 * x["d"]):
                inter = len(w & y["_w"])
                nums = {t for t in w if t.isdigit() or t in ROMAN} ^ {t for t in y["_w"] if t.isdigit() or t in ROMAN}
                if w and not nums and inter / len(w | y["_w"]) >= 0.75:
                    dup = y
                    break
        if dup:
            dup["p"] += x["p"]
            dup.setdefault("alt", []).append(x["id"])
            hn[shard(dup["id"])][dup["id"]]["comments"] += hn[shard(x["id"])][x["id"]]["comments"][:3]
            hn[shard(dup["id"])][dup["id"]]["stories"] += hn[shard(x["id"])][x["id"]]["stories"][:2]
            dropped += 1
        else:
            x["_w"], x["_d"] = w, x["d"]
            kept.append(x)
    for x in kept:
        del x["_w"], x["_d"]
    idx = kept
    print("merged", dropped, "re-uploads")
    topics = Counter(x["k"] for x in idx)
    json.dump({"built": int(time.time()), "shards": SHARDS, "topics": topics.most_common(), "videos": idx},
              open(os.path.join(WEB, "videos.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    for s, d in hn.items():
        json.dump(d, open(os.path.join(WEB, "hn", f"{s}.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(len(idx), "videos")
    for t, n in topics.most_common():
        print(f"  {n:5d} {t}")


if __name__ == "__main__":
    main()
