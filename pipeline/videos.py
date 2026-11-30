"""Step 2: turn raw HN items into one row per YouTube video, with the HN mentions attached."""
import glob, html, json, os, re, math
from collections import defaultdict
import duckdb

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")

VID = re.compile(
    r"(?:youtube\.com/(?:watch\?(?:[^\"'\s<>]*?&(?:amp;)?)?v=|live/|embed/|v/|shorts/)|youtu\.be/)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])"
)
TAG = re.compile(r"<[^>]+>")


def clean(t):
    t = t or ""
    t = t.replace("<p>", "\n\n")
    t = TAG.sub("", t)
    return html.unescape(t).strip()


def main():
    con = duckdb.connect()
    rows = con.execute(
        f"SELECT id, type, \"by\", epoch(time)::BIGINT, parent, score, descendants, title, url, text FROM read_parquet('{DATA}/raw/*.parquet')"
    ).fetchall()
    print(len(rows), "raw items")
    vids = defaultdict(lambda: {"stories": [], "comments": []})
    for id_, typ, by, t, parent, score, desc, title, url, text in rows:
        if typ == 1:
            for v in set(VID.findall(html.unescape(url or ""))):
                vids[v]["stories"].append(
                    {"id": id_, "by": by, "t": t, "score": score or 0, "n": desc or 0, "title": html.unescape(title or "")}
                )
        else:
            raw = html.unescape(text or "")
            ids = set(VID.findall(raw))
            if not ids or len(ids) > 6:  # skip link dumps
                continue
            body = clean(text)
            for v in ids:
                vids[v]["comments"].append({"id": id_, "by": by, "t": t, "text": body[:700], "k": len(ids)})

    out = []
    for v, d in vids.items():
        st, cm = d["stories"], d["comments"]
        people = {x["by"] for x in st + cm if x["by"]}
        top_story = max((s["score"] for s in st), default=0)
        sum_story = sum(s["score"] for s in st)
        # signal: distinct people pointing at it, plus story upvotes (log-damped)
        signal = len(people) + 2.0 * math.log1p(sum_story)
        times = [x["t"] for x in st + cm]
        out.append(
            {
                "id": v,
                "people": len(people),
                "n_stories": len(st),
                "n_comments": len(cm),
                "top_story": top_story,
                "sum_story": sum_story,
                "signal": round(signal, 3),
                "first": min(times),
                "last": max(times),
                "stories": sorted(st, key=lambda s: -s["score"])[:5],
                "comments": sorted(cm, key=lambda c: (c["k"], -len(c["text"])))[:8],
            }
        )
    out.sort(key=lambda x: -x["signal"])
    json.dump(out, open(os.path.join(DATA, "videos_all.json"), "w"))
    # candidate pool: someone besides one lone link-poster vouched for it
    cand = [x for x in out if x["people"] >= 2 or x["top_story"] >= 10]
    json.dump(cand, open(os.path.join(DATA, "videos_cand.json"), "w"))
    print(len(out), "videos;", len(cand), "candidates")


if __name__ == "__main__":
    main()
