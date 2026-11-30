"""Founder shows: full catalogs of hand-picked founder/startup/VC channels plus tech-news shows,
via the YouTube Data API (needs YOUTUBE_API_KEY). Writes web/data/shows.json (index) and
web/data/sd/<shard>.json (descriptions, loaded when a video opens)."""
import json, os, re, time, zlib, urllib.parse, urllib.request
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(ROOT, "..", "web", "data")
KEY = os.environ["YOUTUBE_API_KEY"]
SHARDS = 64
PER_CHANNEL = {"interviews": 2500, "news": 500}  # most recent uploads scanned per channel
NEWS_DAYS = 120            # news shows: only keep recent episodes

# key, channel id, display name, kind, one-line blurb
SHOWS = [
    ("yc", "UCcefcZRL2oaA_uBNeo5UOWg", "Y Combinator", "interviews", "Lightcone, How to Start a Startup, founder talks"),
    ("lenny", "UC6t1O76G0jYXOAoYCm153dA", "Lenny's Podcast", "interviews", "Product and growth leaders on how they built it"),
    ("20vc", "UCf0PBRjhf0rF8fWBIxTuoWA", "20VC", "interviews", "Harry Stebbings with founders and investors"),
    ("acquired", "UCyFqFYfTW2VoIQKylJ04Rtw", "Acquired", "interviews", "The stories and strategies of great companies"),
    ("founders", "UCQ-rrUCsJLNjFdPtKq0YOfA", "Founders", "interviews", "David Senra on the biographies of history's founders"),
    ("dwarkesh", "UCXl4i9dYBrFOabk0xGmbkRA", "Dwarkesh Patel", "interviews", "Long-form with AI lab leaders and builders"),
    ("nopriors", "UCSI7h9hydQ40K5MJHnCrQvw", "No Priors", "interviews", "Sarah Guo and Elad Gil with AI founders"),
    ("mfm", "UCyaN6mg5u8Cjy2ZI4ikWaug", "My First Million", "interviews", "Business ideas and the people who built them"),
    ("sequoia", "UCWrF0oN6unbXrWsTN7RctTw", "Sequoia Capital", "interviews", "Training Data, Crucible Moments, founder stories"),
    ("a16z", "UC9cn0TuPq4dnbTY-CBsm8XA", "a16z", "interviews", "Andreessen Horowitz partners and portfolio founders"),
    ("logan", "UCugS0jD5IAdoqzjaNYzns7w", "The Logan Bartlett Show", "interviews", "Operators and investors, unfiltered"),
    ("sourcery", "UCryX1BS5mlkAT7rwwJ45jwA", "Sourcery", "interviews", "Molly O'Shea inside fast-growing startups"),
    ("uncapped", "UC6wghONDqjhSw5KsXrnSTuA", "Uncapped", "interviews", "Jack Altman with founders and investors"),
    ("cheekypint", "UCXi7Hg2nSB40ujzM2CMtF-Q", "Cheeky Pint", "interviews", "John Collison of Stripe interviews founders"),
    ("garrytan", "UCIBgYfDjtWlbJhg--Z4sOgQ", "Garry Tan", "interviews", "YC's president on startups"),
    ("latentspace", "UCxBcwypKK-W3GHd_RZ9FZrQ", "Latent Space", "interviews", "AI engineering founders and researchers"),
    ("spc", "UCMR-rPSUI34DRQXUkvFuIUQ", "South Park Commons", "interviews", "Founders at the -1 to 0 stage"),
    ("breakdowns", "UCfnHKTFEryHWyqr4Xjsjb3w", "Business Breakdowns", "interviews", "One business, explained end to end"),
    ("ecorner", "UCctkeBNtFIOn7Yl_9TTj_4w", "Stanford eCorner", "interviews", "Entrepreneurial Thought Leaders talks"),
    ("gsb", "UCGwuxdEeCf0TIA2RbPOj-8g", "Stanford GSB", "interviews", "View From The Top and CEO talks"),
    ("hibt", "UCpgddymxIIzX914mF6BnzzQ", "How I Built This", "interviews", "Guy Raz with founders of iconic companies"),
    ("tbpn", "UC-DRzaGnL_vtBUpCFH5M0tg", "TBPN", "news", "Daily live tech and startup news show"),
    ("allin", "UCESLZhusAkFfsNsApnjF_Cg", "All-In", "news", "Four VCs on the week in tech and markets"),
    ("bloomberg", "UCrM7B7SL_g1edFOnmj-SDKg", "Bloomberg Tech", "news", "Tech business news and CEO interviews"),
    ("information", "UCoKqUtcUtf8QPb0GWxe5e7Q", "The Information", "news", "Scoops on tech companies and dealmaking"),
    ("hardfork", "UCZcR2SVWaGWNlMqPxvQS3vw", "Hard Fork", "news", "NYT's weekly tech show"),
    ("bigtech", "UCaKiCexVhZ459j9sZ2e7XdQ", "Big Technology", "news", "Alex Kantrowitz on big tech and AI"),
]


# broad channels: keep only founder/CEO/investor talks
ONLY = {
    "gsb": re.compile(r"view from the top|\bceo\b|founder|entrepreneur|startup|venture|\bvc\b|chair(man|woman)|"
                      r"co-?founder|built|investor|president|silicon valley", re.I),
}


def api(path, **q):
    q["key"] = KEY
    for i in range(4):
        try:
            with urllib.request.urlopen(f"https://www.googleapis.com/youtube/v3/{path}?" + urllib.parse.urlencode(q), timeout=30) as r:
                return json.load(r)
        except Exception as e:
            if i == 3:
                raise
            time.sleep(2 ** i)


def iso_dur(x):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", x or "")
    if not m:
        return 0
    d, h, mi, se = (int(g or 0) for g in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def shard(v):
    return zlib.crc32(v.encode()) % SHARDS


def main():
    hn_ids = {v["id"] for v in json.load(open(os.path.join(WEB, "videos.json"), encoding="utf-8"))["videos"]}
    cutoff = time.strftime("%Y-%m-%d", time.gmtime(time.time() - NEWS_DAYS * 86400))
    out, desc, shows = [], defaultdict(dict), []
    for key, cid, name, kind, blurb in SHOWS:
        ids, tok = [], None
        while len(ids) < PER_CHANNEL[kind]:
            q = {"part": "contentDetails", "playlistId": "UU" + cid[2:], "maxResults": 50}
            if tok:
                q["pageToken"] = tok
            j = api("playlistItems", **q)
            ids += [it["contentDetails"]["videoId"] for it in j.get("items", [])]
            tok = j.get("nextPageToken")
            if not tok:
                break
        n = 0
        for i in range(0, len(ids), 50):
            j = api("videos", part="contentDetails,statistics,snippet,status", id=",".join(ids[i:i + 50]))
            for it in j.get("items", []):
                sn, d = it["snippet"], iso_dur(it["contentDetails"].get("duration"))
                date = sn.get("publishedAt", "")[:10]
                if sn.get("liveBroadcastContent") in ("live", "upcoming") or not d:
                    continue
                if kind == "news" and (d < 180 or date < cutoff):
                    continue
                if kind == "interviews" and d < 480:  # drop shorts and clips
                    continue
                if key in ONLY and not ONLY[key].search(sn["title"]):
                    continue
                v = {"id": it["id"], "t": sn["title"], "sh": key, "d": d, "u": date,
                     "w": int(it["statistics"].get("viewCount", 0))}
                if it.get("status", {}).get("embeddable") is False:
                    v["e"] = 0
                if it["id"] in hn_ids:
                    v["hn"] = 1
                out.append(v)
                desc[shard(it["id"])][it["id"]] = (sn.get("description") or "")[:500]
                n += 1
        shows.append({"k": key, "n": name, "kind": kind, "b": blurb, "cid": cid, "count": n})
        print(f"{name:26} {len(ids):4} uploads -> {n} kept", flush=True)
    out.sort(key=lambda v: v["u"], reverse=True)
    os.makedirs(os.path.join(WEB, "sd"), exist_ok=True)
    json.dump({"built": int(time.time()), "shards": SHARDS, "shows": shows, "videos": out},
              open(os.path.join(WEB, "shows.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    for s, d in desc.items():
        json.dump(d, open(os.path.join(WEB, "sd", f"{s}.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("total", len(out))


if __name__ == "__main__":
    main()
