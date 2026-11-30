"""Step 4 (broad): Claude Haiku (via `claude -p`, the Claude subscription) screens EVERY live candidate,
keeping anything genuinely interesting across all subjects, and assigns one topic.
Cached per video in data/labels_broad.json. Usage: python classify_broad.py [limit]"""
import json, os, re, subprocess, sys, concurrent.futures as cf
from classify import context

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
LABELS = os.path.join(DATA, "labels_broad.json")
MODEL = os.environ.get("CLASSIFY_MODEL", "haiku")
B = int(os.environ.get("CLASSIFY_BATCH", "150"))

TOPICS = [
    "Startups & Founders",          # founders, startup advice, YC, VC, fundraising
    "Tech Companies & Business",    # company histories/strategy, tech CEOs, business of tech, antitrust
    "Keynotes & Launches",          # product unveilings, famous demos, launch events
    "AI & Machine Learning",
    "Programming",                  # languages, coding talks, compilers, craft of software
    "Systems & Infrastructure",     # distributed systems, databases, OS, networking, scale
    "Security & Hacking",
    "Hardware & Electronics",       # chips, circuits, CPUs, teardowns
    "Computing History & Retro",    # old computers, internet history, demoscene, retro tech
    "Math",
    "Physics",
    "Space",
    "Biology & Medicine",
    "Chemistry & Materials",
    "Engineering & How Things Work",  # machines, infrastructure, manufacturing, aviation, cars
    "Making & DIY",                 # building things, workshops, restoration, crafts
    "Design",                       # UX, typography, product/industrial design, architecture
    "Games & Game Dev",
    "History",                      # non-tech history, wars, empires, people
    "Economics & Finance",
    "Psychology & Mind",
    "Philosophy & Ideas",
    "Society, Law & Policy",
    "Cities & Transport",
    "Energy & Climate",
    "Nature & Earth",               # geology, weather, animals, oceans
    "Music & Sound",                # music theory, audio engineering, synths (not music videos)
    "Art & Film",                   # animation, filmmaking craft, visual effects, art
    "Tech Humor & Classics",        # hacker-culture comedy, iconic commercials and clips HN loves
]

PROMPT = """You are curating a YouTube-without-the-algorithm site for curious, smart people (the Hacker News crowd). Every video below was shared on Hacker News by at least two people. Keep videos that are genuinely interesting, educational or remarkable to watch: great talks and lectures, documentaries, deep explainers, interviews with notable people, impressive builds and experiments, classic keynotes and demos, fascinating oddities.

ALSO KEEP the funny and iconic stuff that is part of hacker/tech culture (e.g. "MongoDB is web scale", Rockwell Retro Encabulator, The Expert sketch, Ballmer laughing at the iPhone, the 1984 Macintosh ad, famous tech-satire bits) as "Tech Humor & Classics".

REJECT: music videos and songs, movie/TV clips and trailers with no tech angle, generic memes and viral clips, comedy with no tech/science angle, sports highlights, ads and promos, reaction videos, livestream VODs of nothing in particular, outrage/partisan political segments, very low-effort or clickbait content, and anything you can't tell is worth watching from the title. When genuinely unsure, lean on the HN context.

Topics (pick exactly one for kept videos, the video's main subject):
{topics}

Reply with ONLY a JSON object mapping number -> topic string, or null to reject. Example: {{"1": "Physics", "2": null}}

Videos:
{items}"""


def ask(batch):
    items = "\n".join(f"{i+1}. {c['title']} | {c['channel']} | {context(c)}" for i, c in enumerate(batch))
    prompt = PROMPT.format(topics="\n".join("- " + t for t in TOPICS), items=items)
    for attempt in range(3):
        try:
            p = subprocess.run(
                ["claude", "-p", "--model", MODEL, "--safe-mode", "--tools", "", "--no-session-persistence"],
                input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=600,
            )
        except subprocess.TimeoutExpired:
            continue
        m = re.search(r"\{.*\}", p.stdout, re.S)
        if m:
            try:
                d = json.loads(m.group(0))
                return {c["id"]: (d.get(str(i + 1)) if d.get(str(i + 1)) in TOPICS else None) for i, c in enumerate(batch)}
            except Exception:
                pass
        print("bad reply, retry", p.stdout[:200], p.stderr[:200], flush=True)
    return {}


def main():
    cand = json.load(open(os.path.join(DATA, "videos_cand.json")))
    meta = json.load(open(os.path.join(DATA, "oembed.json")))
    labels = json.load(open(LABELS)) if os.path.exists(LABELS) else {}
    pool = [{**c, **meta[c["id"]]} for c in cand if meta.get(c["id"]) and c["id"] not in labels]
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else len(pool)
    pool = pool[:limit]
    batches = [pool[i:i + B] for i in range(0, len(pool), B)]
    print(len(pool), "to label in", len(batches), "batches with", MODEL, flush=True)
    with cf.ThreadPoolExecutor(int(os.environ.get("CLASSIFY_WORKERS", "4"))) as ex:
        for i, res in enumerate(ex.map(ask, batches)):
            labels.update(res)
            json.dump(labels, open(LABELS, "w"))
            print(f"batch {i+1}/{len(batches)}: kept {sum(1 for v in res.values() if v)}/{len(res)}", flush=True)
    print("total kept", sum(1 for v in labels.values() if v), "of", len(labels))


if __name__ == "__main__":
    main()
