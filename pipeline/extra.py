"""Extra (non-HN) sources, via the YouTube Data API (needs YOUTUBE_API_KEY):
  - vintage archive channels (feed the Tech Time Machine)
  - YouTube searches for candid footage of famous founders (feed Founders Up Close)
Writes data/extra_cand.json (same shape as videos_cand.json, no HN mentions) and merges title/channel
into oembed.json and duration/views/date into details.json. Raw API results are cached in
data/extra_raw.json, so a run that hits the daily quota resumes where it stopped."""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
KEY = os.environ["YOUTUBE_API_KEY"]
RAW = os.path.join(DATA, "extra_raw.json")

TECH_PEOPLE = (r"jobs|wozniak|gates|ballmer|bezos|page|brin|zuckerberg|musk|ellison|dell|grove|andreessen|thiel|hastings|"
               r"benioff|dorsey|schmidt|nadella|tim cook|huang|hoffman|jobs|case|filo|yang|omidyar|whitman|sandberg|"
               r"systrom|kalanick|chesky|altman|pichai|bezos|mayer|chambers|mcnealy|joy|metcalfe|cerf|berners-lee|"
               r"google|apple|microsoft|amazon|facebook|netflix|twitter|tesla|spacex|intel|oracle|yahoo|ebay|paypal|"
               r"aol|netscape|silicon valley|internet|computer|software|technology")
# channel handle -> (title filter or None, minimum seconds)
CHANNELS = {
    "ComputerHistory": (None, 180),
    "ATTTechChannel": (None, 120),
    "charlierose": (re.compile(TECH_PEOPLE, re.I), 300),
    "AppleKeynotes": (None, 120),
    "appleexplained": (None, 240),
    "CuriousMarc": (None, 300),
}
from people import PEOPLE, ANGLES


class Quota(Exception):
    pass


def api(path, **q):
    q["key"] = KEY
    for i in range(4):
        try:
            with urllib.request.urlopen(f"https://www.googleapis.com/youtube/v3/{path}?" + urllib.parse.urlencode(q), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 403 and b"quota" in e.read().lower():
                raise Quota()
            if i == 3:
                raise
        except Exception:
            if i == 3:
                raise
        time.sleep(2 ** i)


def isearch(q):
    """YouTube's own (keyless) search endpoint: ~20 videos per query, no Data API quota."""
    body = {"query": q, "params": "EgIQAQ==", "context": {"client": {"clientName": "WEB", "clientVersion": "2.20241126.01.00", "hl": "en"}}}
    req = urllib.request.Request("https://www.youtube.com/youtubei/v1/search?prettyPrint=false", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        txt = r.read().decode("utf-8", "ignore")
    return list(dict.fromkeys(re.findall(r'"videoRenderer":\{"videoId":"([A-Za-z0-9_-]{11})"', txt)))


def related(v):
    """YouTube's own 'up next' list for a video (keyless): ~19 related videos."""
    body = {"videoId": v, "context": {"client": {"clientName": "WEB", "clientVersion": "2.20241126.01.00", "hl": "en"}}}
    req = urllib.request.Request("https://www.youtube.com/youtubei/v1/next?prettyPrint=false", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        txt = r.read().decode("utf-8", "ignore")
    ids = re.findall(r'"contentId":"([A-Za-z0-9_-]{11})"', txt) + re.findall(r'"compactVideoRenderer":\{"videoId":"([A-Za-z0-9_-]{11})"', txt)
    return [i for i in dict.fromkeys(ids) if i != v]


def iso_dur(x):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", x or "")
    return sum(int(g or 0) * k for g, k in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0


def main():
    raw = json.load(open(RAW)) if os.path.exists(RAW) else {"done": [], "src": {}, "items": {}}
    save = lambda: json.dump(raw, open(RAW, "w"))
    try:
        # 1) list ids per source
        for h in CHANNELS:
            if "ch:" + h in raw["done"]:
                continue
            cid = api("channels", part="id", forHandle="@" + h)["items"][0]["id"]
            tok, ids = None, []
            while True:
                q = {"part": "contentDetails", "playlistId": "UU" + cid[2:], "maxResults": 50}
                if tok:
                    q["pageToken"] = tok
                j = api("playlistItems", **q)
                ids += [it["contentDetails"]["videoId"] for it in j.get("items", [])]
                tok = j.get("nextPageToken")
                if not tok:
                    break
            raw["src"].update({v: "ch:" + h for v in ids if v not in raw["src"]})
            raw["done"].append("ch:" + h); save()
            print(f"{h}: {len(ids)} uploads", flush=True)
        for who in PEOPLE:
            for ang in ANGLES:
                key = f"q:{who} {ang}"
                if key in raw["done"]:
                    continue
                try:
                    ids = isearch(f"{who} {ang}")
                except Exception as e:
                    print("search stopped:", e); raise Quota()
                time.sleep(0.4)
                raw["src"].update({v: "people" for v in ids if v not in raw["src"]})
                raw["done"].append(key); save()
                print(f"{key}: {len(ids)}", flush=True)
        # your likes: always included, plus YouTube's related videos 2 hops out (first 6 of each hop-1 list)
        up = os.path.join(DATA, "user_likes.json")
        for like in (json.load(open(up)) if os.path.exists(up) else []):
            raw["src"][like] = "liked"
            for hop, vids in ((1, [like]),):
                if "u1:" + like in raw["done"]:
                    continue
                try:
                    r1 = related(like)
                    raw["src"].update({v: "related" for v in r1 if v not in raw["src"]})
                    for v2 in r1[:6]:
                        raw["src"].update({v: "related" for v in related(v2) if v not in raw["src"]})
                        time.sleep(0.3)
                except Exception as e:
                    print("related stopped:", e); raise Quota()
                raw["done"].append("u1:" + like); save()
                print("liked seed", like, "->", len(raw["src"]), flush=True)
        sp = os.path.join(DATA, "seeds.json")
        for seed in (json.load(open(sp)) if os.path.exists(sp) else []):
            key = "r:" + seed
            if key in raw["done"]:
                continue
            try:
                ids = related(seed)
            except Exception as e:
                print("related stopped:", e); raise Quota()
            raw["src"].update({v: "related" for v in ids if v not in raw["src"]})
            raw["done"].append(key)
            if len(raw["done"]) % 25 == 0:
                save(); print("related", len(raw["done"]), flush=True)
            time.sleep(0.4)
        save()
        # 2) details for every id not fetched yet
        todo = [v for v in raw["src"] if v not in raw["items"]]
        for i in range(0, len(todo), 50):
            got = api("videos", part="contentDetails,statistics,snippet,status", id=",".join(todo[i:i + 50]))
            for it in got.get("items", []):
                sn = it["snippet"]
                raw["items"][it["id"]] = {"t": sn["title"], "c": sn["channelTitle"], "cid": sn["channelId"],
                                          "d": iso_dur(it["contentDetails"].get("duration")),
                                          "w": int(it["statistics"].get("viewCount", 0)), "u": sn.get("publishedAt", "")[:10],
                                          "e": it.get("status", {}).get("embeddable", True), "desc": (sn.get("description") or "")[:600],
                                          "live": sn.get("liveBroadcastContent")}
            for v in todo[i:i + 50]:
                raw["items"].setdefault(v, None)  # deleted/private
            save()
    except Quota:
        save()
        print("YouTube API daily quota hit; rerun after midnight Pacific to resume.")
    # 3) write candidates + merge metadata
    meta = json.load(open(os.path.join(DATA, "oembed.json")))
    det = json.load(open(os.path.join(DATA, "details.json")))
    out = []
    for v, it in raw["items"].items():
        if not it or it["live"] in ("live", "upcoming") or not it["d"]:
            continue
        src = raw["src"][v]
        if src.startswith("ch:"):
            flt, mind = CHANNELS[src[3:]]
            if it["d"] < mind or (flt and not flt.search(it["t"])):
                continue
        elif it["d"] < 60:
            continue
        meta[v] = {"title": it["t"], "channel": it["c"], "channel_url": f"https://www.youtube.com/channel/{it['cid']}"}
        det[v] = {"dur": it["d"], "views": it["w"], "date": it["u"] or None, "status": "OK", "embed": it["e"], "desc": it["desc"]}
        out.append({"id": v, "src": src, "people": 0, "n_stories": 0, "n_comments": 0, "top_story": 0, "sum_story": 0,
                    "signal": 0, "first": int(time.mktime(time.strptime(it["u"], "%Y-%m-%d"))) if it["u"] else 0,
                    "last": 0, "stories": [], "comments": []})
    json.dump(meta, open(os.path.join(DATA, "oembed.json"), "w"))
    json.dump(det, open(os.path.join(DATA, "details.json"), "w"))
    json.dump(out, open(os.path.join(DATA, "extra_cand.json"), "w"))
    print(len(out), "extra candidates")


if __name__ == "__main__":
    main()
