# FounderTube

YouTube without the algorithm, for startups and big tech. Every video was recommended by real people on Hacker News. A riff on Karpathy's [HackerTube](https://karpathy.bearblog.dev/hacker-tube/), filtered to founders, startup advice, VC, big tech, AI companies and the business of tech.

## Pipeline (`pipeline/`)

1. `extract.py` scans every HN story + comment since 2006 (`open-index/hacker-news` parquet on Hugging Face, via DuckDB over HTTP) for YouTube links.
2. `videos.py` groups mentions per video and scores them (distinct recommenders + log story upvotes). Candidates = 2+ distinct people or a story with 10+ points.
3. `meta.py` gets title/channel from YouTube oEmbed (no API key), dropping dead videos.
4. `classify.py` keyword-prefilters, then Claude Sonnet (`claude -p`) keeps startup/big-tech videos and assigns one of 16 topics.
5. `details.py` gets duration, views, upload date and description: YouTube Data API v3 when `YOUTUBE_API_KEY` is set (50 ids/call), else the keyless InnerTube player API (gets bot-walled after ~1k calls per IP).
6. `build.py` writes `web/data/videos.json` (index) and `web/data/hn/*.json` (HN mentions, sharded).

7. `shows.py` (needs `YOUTUBE_API_KEY`) pulls full catalogs of 21 founder/investor shows and 6 tech-news shows into `web/data/shows.json` + `web/data/sd/*.json` (descriptions). Interviews keep full episodes only (8 min+); news keeps the last 120 days. Rerun to refresh.

## Site (`web/`)

Static, no build step. Startup news is fetched live from the HN Algolia API in the browser. Hash routes, mid-video thumbnails (`hq2.jpg`), HN comments under each video, "For You" learned in localStorage, keyboard shortcuts (`?`).

Deploy: `cd web && vercel deploy --prod`.
