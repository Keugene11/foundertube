# FounderTube

**YouTube clone focused on startup and founder content, heavily inspired by Andrej Karpathy's [HackerTube](https://karpathy.bearblog.dev/hacker-tube/).** YouTube without the algorithm: only videos that real people recommended on Hacker News.

Live: https://foundertube-hazel.vercel.app

- Scans Hugging Face's copy of Hacker News, which has over 257,000 comments with YouTube links, and scores each video by how many people talked about it
- Offers 10 different feeds focusing on topics such as interviews, new founders, interesting stuff, etc., so you can find what you want
- I thought HackerTube was too technical, so I wanted something that would recommend videos I like. I was also dissatisfied with YouTube's default AI recommendations

## Pipeline (`pipeline/`)

1. `extract.py` scans every HN story + comment since 2006 (`open-index/hacker-news` parquet on Hugging Face, via DuckDB over HTTP) for YouTube links.
2. `videos.py` groups mentions per video and scores them (distinct recommenders + log story upvotes). Candidates = 2+ distinct people or a story with 10+ points.
3. `meta.py` gets title/channel from YouTube oEmbed (no API key), dropping dead videos.
4. `classify.py` keyword-prefilters, then Claude Sonnet (`claude -p`) keeps startup/big-tech videos and assigns one of 16 topics.
5. `details.py` gets duration, views, upload date and description: YouTube Data API v3 when `YOUTUBE_API_KEY` is set (50 ids/call), else the keyless InnerTube player API (gets bot-walled after ~1k calls per IP).
6. `build.py` writes `web/data/videos.json` (index) and `web/data/hn/*.json` (HN mentions, sharded).

## Site (`web/`)

Static, no build step. Hash routes, mid-video thumbnails (`hq2.jpg`), HN comments under each video, "For You" learned in localStorage, keyboard shortcuts (`?`).

Deploy: `cd web && vercel deploy --prod`.
