"""Step 8: the 10 recommended feeds. Each feed = a plain-English description of the kind of video it wants
(embedded with bge and matched against every video's title + channel + HN story + description) plus hard
metadata filters (era, views, length, HN recommenders, topic). Writes web/data/feeds.json: ranked ids per feed.
The site adds hourly jitter, hides watched videos and spreads out repeated people/channels on top.
Full 768-d embeddings are cached in pipeline/data/emb768.npy (rebuilt when videos.json changes).
Run: <venv with torch+transformers>/python pipeline/feeds.py [--show]"""
import json, math, os, re, sys, zlib
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(ROOT, "..", "web", "data")
CACHE = os.path.join(ROOT, "data", "emb768.npz")
MODEL = "BAAI/bge-base-en-v1.5"
QP = "Represent this sentence for searching relevant passages: "
KEEP = 400  # ids kept per feed

lg = lambda x: math.log1p(x or 0)
ERA_RX = re.compile(r"\b(19[3-9]\d|20[0-2]\d)\b")
def era(v):
    if v.get("y"): return v["y"]
    m = ERA_RX.search(v["t"])
    return int(m.group(1)) if m else int((v.get("u") or "2015")[:4])
up = lambda v: int((v.get("u") or "2015")[:4])
HOW_TOPICS = {"Engineering & How Things Work", "Hardware & Electronics", "Systems & Infrastructure", "Physics", "Space", "Energy & Climate", "Chemistry & Materials", "AI & Machine Learning", "Making & DIY", "Cities & Transport", "Security & Hacking"}
FOUNDERISH = {"Startups & Founders", "Keynotes & Launches", "Tech Companies & Business"}
# famous names: the "under the radar" feed skips titles that name them
FAMOUS_RX = re.compile(r"\b(musk|elon|bezos|zuckerberg|zuck|gates|jobs|wozniak|woz|page|brin|jensen|huang|altman|sutskever|brockman|amodei|dario|chesky|kalanick|collison|dorsey|thiel|hoffman|andreessen|horowitz|ballmer|ellison|benioff|hastings|dell|jack ma|son|hassabis|karpathy|graham|pg|lutke|shopify|sacks|scoble|lean startup|pichai|nadella|cook|hinton|fridman|y ?combinator|\byc\b|startup school|apple|google|microsoft|amazon|facebook|meta|tesla|spacex|openai|nvidia|netflix|uber|airbnb|stripe|twitter)\b", re.I)
LIST_RX = re.compile(r"\b(top \d+|\d+ (things|tips|ways|reasons|mistakes|lessons)|how to|tutorial|course|lecture \d|part \d|lesson)\b", re.I)
BIGCO_RX = re.compile(r"\b(altman|musk|elon|zuckerberg|pichai|nadella|hassabis|jensen|huang|bezos|gates|hinton|suleyman|sutskever|brockman|karpathy|legg|amodei|dario|tim cook|lex fridman|diary of a ceo|tristan harris|godfather of ai|openai|deepmind|sparks of agi)\b", re.I)
NEWS_RX = re.compile(r"\b(cnbc|abc news|nbc|cbs|bloomberg|fox|cnn|bbc news|sky news|60 minutes|today|wall street journal|wsj|financial times|the economist)\b", re.I)
FAIL_RX = re.compile(r"fail|rise and fall|\bfall of|collapse|\bdied\b|death of|\bkilled\b|fraud|scam|bankrupt|downfall|went wrong|post-?mortem|what happened to|implod|blew up|shut ?down|disaster|ponzi|theranos|ftx|wework|enron|quibi|juicero|\bdoomed|mistake", re.I)
PODCAST_RX = re.compile(r"\b(podcast|episode|ep\.? ?\d+|#\d+|panel|fireside|ama|q ?& ?a)\b", re.I)

FEEDS = [
    dict(k="mindblown", n="Mind-Blowing", b="The craziest, most jaw-dropping videos HN ever shared, any topic. Short enough to watch right now.",
         q=["an astonishing, mind-blowing demonstration that seems impossible",
            "incredible footage of something nobody has ever seen before",
            "a fascinating surprising phenomenon explained, you won't believe how it works",
            "an insane engineering feat or experiment that actually works"],
         f=lambda v: (v.get("d") or 0) <= 1500 and not v.get("x") and v["k"] not in ("Programming", "Startups & Founders") and not LIST_RX.search(v["t"]),
         prior=lambda v: 0.05 * lg(v["p"]) + 0.02 * lg(v.get("w"))),
    dict(k="docs", n="Documentaries", b="Full-length documentaries about companies, inventions, scams, hackers and the people behind them.",
         q=["a full-length documentary film about the history of a company",
            "documentary about hackers, inventors and the people behind a technology",
            "investigative documentary about a scandal, fraud or collapse",
            "feature documentary telling the true story of"],
         f=lambda v: (v.get("d") or 0) >= 1200 and not PODCAST_RX.search(v["t"]) and v["k"] not in ("Programming",),
         prior=lambda v: (0.06 if re.search(r"documentary|the story of|the rise and fall", v["t"], re.I) else 0) + 0.02 * lg(v["p"]) + 0.01 * lg(v.get("w"))),
    dict(k="radar", n="Under-the-Radar Founders", b="Founders of real, successful companies you have never heard of, telling how they did it. No Musk, no Zuck.",
         q=["founder of a profitable bootstrapped company explains how they built it",
            "how I grew my small software business to millions in revenue",
            "the founder of a niche company tells their story and lessons learned",
            "indie hacker solo founder shares revenue numbers and what worked"],
         f=lambda v: (v["k"] in FOUNDERISH or v.get("g")) and not FAMOUS_RX.search(v["t"] + " " + v["c"]) and (v.get("w") or 0) < 400000 and not v.get("x"),
         prior=lambda v: 0.02 * lg(v["p"])),
    dict(k="newwave", n="New Wave Founders", b="Founders building right now: AI startups, 2023 and later, mostly the companies of this cycle.",
         q=["founder of a new AI startup explains what they are building",
            "young founder of a fast-growing startup in 2024 interview",
            "how we built and scaled our startup, the story so far",
            "YC founders demo the product they launched",
            "we raised our seed round and here is what we are building"],
         f=lambda v: up(v) >= 2023 and era(v) >= 2022 and (v["k"] in ("Startups & Founders", "AI & Machine Learning") or v.get("g"))
                     and not BIGCO_RX.search(v["t"] + " " + v["c"]) and not NEWS_RX.search(v["c"]),
         prior=lambda v: 0.03 * lg(v["p"]) + 0.01 * lg(v.get("w")) + (0.04 if re.search(r"founder|co-?founder|we built|building|inside", v["t"], re.I) else 0)
                         - (0.08 if re.search(r"startup school|how to|everything we teach|enterprise sales|secrets|lessons from|\| startup", v["t"], re.I) else 0)),
    dict(k="oldschool", n="Old Footage", b="Filmed before 2005: 1970s-2000s TV, demos, interviews and lectures from the people who built computing.",
         q=["vintage television footage of an early computer company",
            "rare old interview with a computer pioneer",
            "1980s demonstration of a new personal computer",
            "archival footage from the early days of the internet"],
         f=lambda v: era(v) <= 2004,
         prior=lambda v: 0.03 * lg(v["p"]) + (0.03 if era(v) <= 1990 else 0)),
    dict(k="gems", n="Hidden Gems", b="Under 50k views on YouTube but recommended by 3+ different people on HN. The best stuff nobody watched.",
         q=["a brilliant talk that deserves far more attention",
            "an excellent, deeply insightful explanation"],
         f=lambda v: not v.get("x") and 0 < (v.get("w") or 0) < 50000 and v["p"] >= 3,
         prior=lambda v: 0.06 * lg(v["p"]) - 0.01 * lg(v.get("w"))),
    dict(k="failures", n="Failures & Post-Mortems", b="Why companies died: rise-and-fall stories, frauds, blowups and founders admitting what went wrong.",
         q=["why our startup failed, a post-mortem",
            "the rise and fall of a company",
            "how a famous tech company collapsed and what went wrong",
            "the fraud and scandal that brought down a startup"],
         f=lambda v: v["k"] in ("Tech Companies & Business", "Startups & Founders", "Economics & Finance", "Computing History & Retro", "Games & Game Dev", "Society, Law & Policy", "Hardware & Electronics", "Keynotes & Launches")
                     and FAIL_RX.search(v["t"]) and not re.search(r"why you (need|should)|embrace|learn from|fail fast|failing forward|how to fail", v["t"], re.I),
         prior=lambda v: 0.02 * lg(v["p"]) + 0.01 * lg(v.get("w"))),
    dict(k="howitworks", n="How It Actually Works", b="Explainers that make you get something for real: chips, engines, networks, markets, factories.",
         q=["how does this machine actually work, explained step by step",
            "a clear visual explanation of how a complex technology works",
            "inside the factory: how it is made",
            "how the internet, a CPU or GPS really works"],
         f=lambda v: (v.get("d") or 0) <= 2700 and not LIST_RX.search(v["t"]) and v["k"] in HOW_TOPICS,
         prior=lambda v: 0.03 * lg(v["p"]) + 0.015 * lg(v.get("w"))),
    dict(k="breakdowns", n="Business Breakdowns", b="How companies actually make money: strategy, moats, pricing, unit economics, deal stories.",
         q=["how this company actually makes money, business model explained",
            "strategy analysis of a tech company's competitive moat",
            "the economics and unit economics of a business explained",
            "why this company won its market, a business case study"],
         f=lambda v: v["k"] in ("Tech Companies & Business", "Economics & Finance", "Startups & Founders") and not PODCAST_RX.search(v["t"])
                     and re.search(r"money|business|econom|strategy|model|makes|profit|pric|market|monopol|moat|why .{0,40}(won|lost|dominat|beat|so cheap|so expensive|cost)|how .{0,40}(won|works|became)|empire|deal|acqui|valuation|revenue", v["t"], re.I),
         prior=lambda v: 0.03 * lg(v["p"]) + 0.01 * lg(v.get("w"))),
    dict(k="legends", n="Legendary Talks", b="The long ones worth the hour: the talks and lectures HN keeps sending people back to, 45 minutes and up.",
         q=["a legendary lecture that changed how people think",
            "a classic, famous talk by a pioneer that everyone should watch",
            "the best talk I have ever seen on this subject"],
         f=lambda v: (v.get("d") or 0) >= 2700 and not v.get("x") and v["p"] >= 4,
         prior=lambda v: 0.08 * lg(v["p"])),
]


def texts_for(vids, shards):
    cache = {}
    def desc(i):
        s = zlib.crc32(i.encode()) % shards
        if s not in cache:
            cache[s] = json.load(open(os.path.join(WEB, "hn", f"{s}.json"), encoding="utf-8"))
        d = cache[s].get(i) or {}
        st = d.get("stories") or []
        return ((st[0]["t"] + ". ") if st else "") + re.sub(r"https?://\S+", "", d.get("desc", ""))[:300]
    return [f"{v['t']}. {v['c']}. {v['k']}. {era(v)}. {desc(v['id'])}" for v in vids]


def main():
    import torch
    from transformers import AutoModel, AutoTokenizer
    idx = json.load(open(os.path.join(WEB, "videos.json"), encoding="utf-8"))
    vids = idx["videos"]
    ids = [v["id"] for v in vids]
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    tok, model = AutoTokenizer.from_pretrained(MODEL), AutoModel.from_pretrained(MODEL).to(dev).half().eval()
    def embed(texts, bs=256):
        out = []
        with torch.no_grad():
            for i in range(0, len(texts), bs):
                b = tok(texts[i:i + bs], padding=True, truncation=True, max_length=128, return_tensors="pt").to(dev)
                out.append(torch.nn.functional.normalize(model(**b).last_hidden_state[:, 0].float(), dim=-1).cpu())
        return torch.cat(out).numpy()
    X = None
    if os.path.exists(CACHE):
        z = np.load(CACHE, allow_pickle=True)
        if list(z["ids"]) == ids:
            X = z["X"]
    if X is None:
        print("embedding", len(vids), "videos...", flush=True)
        X = embed(texts_for(vids, idx["shards"])).astype(np.float16)
        np.savez(CACHE, ids=np.array(ids), X=X)
    X = X.astype(np.float32)
    out = {"built": idx["built"], "feeds": []}
    show = "--show" in sys.argv
    taken = set()
    for fd in FEEDS:
        Q = embed([QP + q for q in fd["q"]])
        sem = (X @ Q.T)
        sem = 0.7 * sem.max(1) + 0.3 * sem.mean(1)
        cand = [(sem[i] + fd["prior"](v) - (0.15 if v["id"] in taken else 0), v) for i, v in enumerate(vids) if fd["f"](v)]
        cand.sort(key=lambda x: -x[0])
        taken.update(v["id"] for _, v in cand[:60])
        top = cand[:KEEP]
        out["feeds"].append({"k": fd["k"], "n": fd["n"], "b": fd["b"], "ids": [v["id"] for _, v in top]})
        print(f"\n== {fd['n']} ({len(cand)} eligible)")
        for sc, v in top[: (25 if show else 12)]:
            print(f"  {sc:.3f} {era(v)} {fmt(v.get('w'))}v {v['p']}hn {(v.get('d') or 0)//60}m | {v['t'][:80]} [{v['c'][:25]}]")
    json.dump(out, open(os.path.join(WEB, "feeds.json"), "w", encoding="utf-8"), separators=(",", ":"))
    print("\nwrote feeds.json")


def fmt(n):
    n = n or 0
    return f"{n/1e6:.1f}M" if n >= 1e6 else f"{n/1e3:.0f}k"


if __name__ == "__main__":
    main()
