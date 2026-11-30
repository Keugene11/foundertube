"""Step 4: Sonnet (via `claude -p`, the Claude subscription) keeps only startup / big-tech /
business-of-tech videos and assigns one topic. A generous keyword prefilter runs first so
Sonnet only sees plausible videos. Results cached per video in data/labels.json."""
import json, os, re, subprocess, sys, concurrent.futures as cf

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
LABELS = os.path.join(DATA, "labels.json")

TOPICS = [
    "Startup Advice",          # how to start, ideas, PMF, early hiring, lessons
    "Founder Stories",         # founder interviews, origin stories, postmortems
    "YC & Startup School",     # Y Combinator talks, office hours, demo days
    "Venture & Fundraising",   # VCs, raising, pitching, term sheets, investing in startups
    "Tech CEOs & Leaders",     # Jobs, Gates, Bezos, Musk, Zuck, Huang, Nadella, Altman...
    "Big Tech History",        # documentaries / history of Apple, Microsoft, Google, IBM, Xerox PARC...
    "Keynotes & Launches",     # product unveilings, WWDC, iPhone launch, demos
    "AI Companies & Leaders",  # OpenAI/Anthropic/DeepMind strategy, AI CEOs, AI industry talks
    "Engineering at Scale",    # how big tech/startups build systems & teams (Google, Netflix, Stripe...)
    "Strategy & Business",     # business models, competition, moats, tech economics, case studies
    "Product & Design",        # product management, design thinking, building products people want
    "Growth & Sales",          # marketing, sales, growth, pricing, distribution
    "Chips & Hardware Cos",    # Nvidia, Intel, TSMC, ASML, semis industry, hardware startups
    "Silicon Valley Culture",  # SV history/culture, tech careers, hacker culture, the valley
    "Tech Policy & Antitrust", # regulation, antitrust trials, congressional hearings, tech & society
    "Finance & Markets",       # tech IPOs, markets, fintech, investing, economics talks
]

KW = re.compile(
    r"startup|start-up|founder|y ?combinator|\byc\b|startup school|venture|\bvc\b|investor|invest|fundrais|seed|series [abc]|"
    r"pitch|ipo|ceo|cto|entrepreneur|business|company|companies|bootstrap|saas|product|growth|sales|market|"
    r"silicon valley|valley|google|alphabet|apple|steve jobs|jobs|wozniak|microsoft|gates|amazon|bezos|facebook|meta|zuckerberg|"
    r"netflix|tesla|spacex|musk|nvidia|jensen|intel|amd|tsmc|asml|ibm|xerox|parc|oracle|ellison|uber|airbnb|stripe|paypal|"
    r"thiel|andreessen|a16z|sequoia|graham|altman|openai|anthropic|deepmind|hassabis|karpathy|sutskever|nadella|pichai|cook|"
    r"keynote|wwdc|launch|unveil|iphone|macintosh|demo|interview|lecture|talk|commencement|documentary|history of|"
    r"acquired|stratechery|bloomberg|cnbc|techcrunch|wired|hearing|antitrust|congress|lawsuit|trial|economics|"
    r"hiring|engineering at|scale|scaling|culture|management|leadership|manager|career|lessons|mistakes|failure|"
    r"twitter|x\.com|youtube|linkedin|slack|dropbox|github|shopify|snowflake|palantir|bell labs|hp|sun micro|"
    r"crypto|bitcoin|fintech|bank|money|revenue|profit|monopoly|competition|strategy",
    re.I,
)
CHANNELS = re.compile(
    r"y combinator|stanford|a16z|andreessen|sequoia|acquired|dwarkesh|lex fridman|stripe|bloomberg|cnbc|"
    r"computer history museum|techcrunch|vox|cold fusion|coldfusion|asianometry|lenny|20vc|all-in|"
    r"greylock|first round|khosla|ted|google|apple|microsoft|nvidia|meta|aws|sacca|tim ferriss|"
    r"stanford graduate school of business|stanford ecorner|harvard|mit|berkeley|wall street journal|wsj|"
    r"the verge|wired|60 minutes|charlie rose|no priors|invest like the best|patrick o'shaughnessy",
    re.I,
)

PROMPT = """You are curating a YouTube-style site for people into STARTUPS and BIG TECH: founders, startup advice, VC, how tech companies are built and run, tech CEOs, big tech history, keynotes, AI companies, tech business strategy, tech careers and Silicon Valley.

For each numbered video (title | channel | what Hacker News said), decide if it belongs. Be STRICT: the core subject must be a startup, a founder or tech leader, investors/VC, a specific tech company (its history, strategy, products, culture, launches), the tech industry and its money/power, or building a career/company in tech. Someone who loves YC talks, Acquired, Stripe/Paul Graham essays and Steve Jobs keynotes should want it.

REJECT: programming/language/library tutorials and conference talks, algorithms, security research talks, math/science/health lectures, general history of computing demos with no company angle, rocket launches and product demos with no business angle, product reviews/rants, consumer complaints, non-tech companies (fast food, cars unless Tesla-as-company), politics, comedy, music, games, viral clips, and anything you can't tell. When unsure, reject.

Topics (pick exactly one for kept videos):
{topics}

Reply with ONLY a JSON object mapping number -> topic string, or null to reject. Example: {{"1": "Founder Stories", "2": null}}

Videos:
{items}"""


def context(c):
    if c["stories"]:
        return "HN story: " + c["stories"][0]["title"]
    if c["comments"]:
        t = re.sub(r"https?://\S+", "", c["comments"][0]["text"]).replace("\n", " ")
        return "HN comment: " + t[:160]
    return ""


def ask(batch):
    items = "\n".join(f"{i+1}. {c['title']} | {c['channel']} | {context(c)}" for i, c in enumerate(batch))
    prompt = PROMPT.format(topics="\n".join("- " + t for t in TOPICS), items=items)
    for attempt in range(3):
        p = subprocess.run(
            ["claude", "-p", "--model", "sonnet", "--safe-mode", "--tools", "", "--no-session-persistence"],
            input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=600,
        )
        m = re.search(r"\{.*\}", p.stdout, re.S)
        if m:
            try:
                d = json.loads(m.group(0))
                out = {}
                for i, c in enumerate(batch):
                    t = d.get(str(i + 1))
                    out[c["id"]] = t if t in TOPICS else None
                return out
            except Exception:
                pass
        print("bad reply, retry", p.stdout[:200], p.stderr[:200], flush=True)
    return {}


def main():
    cand = json.load(open(os.path.join(DATA, "videos_cand.json")))
    meta = json.load(open(os.path.join(DATA, "oembed.json")))
    labels = json.load(open(LABELS)) if os.path.exists(LABELS) else {}
    pool = []
    for c in cand:
        m = meta.get(c["id"])
        if not m or c["id"] in labels:
            continue
        c = {**c, **m}
        hay = " ".join([c["title"], c["channel"], context(c)])
        if KW.search(hay) or CHANNELS.search(c["channel"]):
            pool.append(c)
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else len(pool)
    pool = pool[:limit]
    B = 250
    batches = [pool[i : i + B] for i in range(0, len(pool), B)]
    print(len(pool), "to label in", len(batches), "batches", flush=True)
    with cf.ThreadPoolExecutor(4) as ex:
        for i, res in enumerate(ex.map(ask, batches)):
            labels.update(res)
            json.dump(labels, open(LABELS, "w"))
            kept = sum(1 for v in res.values() if v)
            print(f"batch {i+1}/{len(batches)}: kept {kept}/{len(res)}", flush=True)
    print("total kept", sum(1 for v in labels.values() if v), "of", len(labels))


if __name__ == "__main__":
    main()
