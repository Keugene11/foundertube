"""Step 6: write the site's data. web/data/videos.json is the light index (every card);
web/data/hn/<shard>.json holds the HN stories/comments per video, loaded when a video opens."""
import json, math, os, re, zlib, time
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
WEB = os.path.join(ROOT, "..", "web", "data")
SHARDS = 512


def shard(v):
    return zlib.crc32(v.encode()) % SHARDS


def main():
    cand = {c["id"]: c for c in json.load(open(os.path.join(DATA, "videos_cand.json")))}
    meta = json.load(open(os.path.join(DATA, "oembed.json")))
    # broad labels (every subject) win over the original startup-only labels when present
    lp = os.path.join(DATA, "labels_broad.json")
    labels = json.load(open(lp if os.path.exists(lp) else os.path.join(DATA, "labels.json")))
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
            "id": v, "t": m["title"], "c": m["channel"], "k": topic,
            "d": d.get("dur"), "w": d.get("views"), "u": d.get("date"),
            "s": round(c["signal"], 1), "p": c["people"], "f": c["first"],
        })
        if d.get("embed") is False:
            idx[-1]["e"] = 0
        hn[shard(v)][v] = {
            "desc": d.get("desc", ""),
            "stories": [{"id": s["id"], "t": s["title"], "s": s["score"], "n": s["n"], "by": s["by"], "at": s["t"]} for s in c["stories"][:4]],
            "comments": [{"id": x["id"], "by": x["by"], "at": x["t"], "x": x["text"][:600]} for x in c["comments"][:6]],
        }
    # extra (non-HN) sources: archives + founder footage, labeled by classify_broad.py EXTRA=1
    xp, lx = os.path.join(DATA, "extra_cand.json"), os.path.join(DATA, "labels_extra.json")
    if os.path.exists(xp) and os.path.exists(lx):
        xl, have, nx = json.load(open(lx)), {x["id"] for x in idx}, 0
        for c in json.load(open(xp)):
            v, lab = c["id"], xl.get(c["id"])
            if not lab and c["src"] == "liked" and meta.get(v):  # your explicit likes are always in
                lab = {"k": "Startups & Founders", "y": int(((det.get(v) or {}).get("date") or "2010")[:4])}
            if not lab or v in have or not meta.get(v):
                continue
            d = det.get(v) or {}
            e = {"id": v, "t": meta[v]["title"], "c": meta[v]["channel"], "k": lab["k"], "d": d.get("dur"), "w": d.get("views"),
                 "u": d.get("date"), "s": round(min(9, max(1.5, math.log1p(d.get("views") or 0) - 6)), 1),  # no HN signal: views
                 "p": 0, "f": c["first"], "x": 1, "y": lab["y"]}
            if c["src"] == "people":
                e["g"] = 1
            if d.get("embed") is False:
                e["e"] = 0
            idx.append(e)
            hn[shard(v)][v] = {"desc": d.get("desc", ""), "stories": [], "comments": []}
            nx += 1
        print("extra videos", nx)
    idx.sort(key=lambda x: (x.get("x", 0), -x["s"]))  # HN copies win re-upload merges
    # merge re-uploads: near-identical titles -> keep the stronger one, pool its recommenders
    STOP = {"the", "a", "of", "and", "in", "on", "at", "to", "hd", "full", "video", "speech", "talk", "with", "by", "-", "|"}
    def words(t):
        return {w for w in re.findall(r"[a-z0-9]+", t.lower().replace("'", "").replace("’", "")) if w not in STOP}
    ROMAN = {"i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "part", "pt"}
    # inverted index: a dup with Jaccard >= 0.75 shares all but <=25% of x's words, so it must contain at
    # least one of x's floor(n/4)+1 rarest words. Only those posting lists are checked (in kept order).
    df = Counter(t for x in idx for t in words(x["t"]))
    post = defaultdict(list)
    kept, dropped = [], 0
    for x in idx:
        w = words(x["t"])
        dup = None
        probe = sorted(w, key=lambda t: df[t])[: len(w) // 4 + 1]
        for j in sorted({j for t in probe for j in post[t]}):
            y = kept[j]
            if y["_d"] == x["d"] or not x["d"] or not y["d"] or abs(y["_d"] - x["d"]) <= max(60, 0.1 * x["d"]):
                inter = len(w & y["_w"])
                nums = {t for t in w if t.isdigit() or t in ROMAN} ^ {t for t in y["_w"] if t.isdigit() or t in ROMAN}
                if w and not nums and inter / len(w | y["_w"]) >= 0.75:
                    dup = y
                    break
        if dup:
            dup["p"] += x["p"]
            hn[shard(dup["id"])][dup["id"]]["comments"] += hn[shard(x["id"])][x["id"]]["comments"][:3]
            hn[shard(dup["id"])][dup["id"]]["stories"] += hn[shard(x["id"])][x["id"]]["stories"][:2]
            dropped += 1
        else:
            x["_w"], x["_d"] = w, x["d"]
            for t in w:
                post[t].append(len(kept))
            kept.append(x)
    for x in kept:
        del x["_w"], x["_d"]
    idx = sorted(kept, key=lambda x: -x["s"])
    # Founders Up Close: g=1 came from a founder search, g=2 = any other video naming one of them
    from people import FOUNDER_RX
    for x in idx:
        if not x.get("g") and FOUNDER_RX.search(x["t"]):
            x["g"] = 2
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
