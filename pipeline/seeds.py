"""Seeds for 'more like this' expansion: the top videos of each fun feed (same recipes as web/app.js).
extra.py pulls YouTube's own related videos for each seed. Writes data/seeds.json."""
import json, math, os, re

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(ROOT, "..", "web", "data")
I = re.I
TALKY = re.compile(r"\b(interview|podcast|conversation|fireside|panel|keynote|lecture|talk|q ?& ?a|ama|episode|#\d+|conference|summit)\b", I)
DRAMA = re.compile(r"\b(scandal|fraud|downfall|collapse|rise and fall|fall of|lawsuit|sued|fired|feud|drama|bankrupt\w*|implod\w*|theranos|ftx|enron|wework|shkreli|disaster|failed|failure|death of|killed)\b", I)
WTF = re.compile(r"\b(impossible|bizarre|weird|strange|insane|crazy|unbelievable|world'?s (first|largest|smallest|biggest|fastest|only)|never seen|mystery|secret|strangest|absurd|ridiculous|what happens (if|when))\b", I)
HACK = re.compile(r"\b(hack(ed|er|ing)?|heist|scams?|stole|exploit\w*|cheat\w*|jailbreak|pwn\w*|phish\w*|ransom\w*)\b", I)
BOOM = re.compile(r"\b(explo\w*|rockets?|launch|crash\w*|blow\w* up|boom|nuclear|fire|destroy\w*|smash\w*|fail\w*|collapse\w*|implo\w*|lightning|meltdown)\b", I)
SCI = {"Math", "Physics", "Space", "Biology & Medicine", "Chemistry & Materials", "Nature & Earth", "Psychology & Mind"}
d = lambda x: x.get("d") or 0
FEEDS = {
    "lol": lambda x: x["k"] == "Tech Humor & Classics",
    "drama": lambda x: DRAMA.search(x["t"]) and not TALKY.search(x["t"]),
    "wtf": lambda x: WTF.search(x["t"]) and d(x) < 2400,
    "hacks": lambda x: (x["k"] == "Security & Hacking" or HACK.search(x["t"])) and d(x) < 3000,
    "builds": lambda x: x["k"] in ("Making & DIY", "Engineering & How Things Work", "Hardware & Electronics") and d(x) < 1800 and not TALKY.search(x["t"]),
    "boom": lambda x: BOOM.search(x["t"]) and d(x) < 1800 and not TALKY.search(x["t"]),
    "games": lambda x: x["k"] == "Games & Game Dev" and d(x) < 2700 and not TALKY.search(x["t"]),
    "retro": lambda x: x["k"] in ("Computing History & Retro", "Keynotes & Launches", "Tech Humor & Classics") and d(x) < 1200 and not TALKY.search(x["t"]),
    "mind": lambda x: x["k"] in SCI and d(x) < 1500 and not TALKY.search(x["t"]),
}
PER_FEED = int(os.environ.get("SEEDS_PER_FEED", "40"))


def main():
    v = json.load(open(os.path.join(WEB, "videos.json"), encoding="utf-8"))["videos"]
    fun = lambda x: 0.6 * math.log1p(x["s"]) + 0.25 * math.log1p(x.get("w") or 0)
    seeds = []
    for k, f in FEEDS.items():
        top = sorted((x for x in v if f(x)), key=fun, reverse=True)[:PER_FEED]
        seeds += [x["id"] for x in top]
    seeds = list(dict.fromkeys(seeds))
    json.dump(seeds, open(os.path.join(ROOT, "data", "seeds.json"), "w"))
    print(len(seeds), "seeds")


if __name__ == "__main__":
    main()
