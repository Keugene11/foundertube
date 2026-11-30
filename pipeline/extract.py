"""Step 1: pull every HN story linking to YouTube and every comment containing a YouTube link.

Reads the open-index/hacker-news parquet files over HTTP (only the needed columns)
and writes one small parquet per month into data/raw/.
"""
import json, os, sys, urllib.request, concurrent.futures as cf
import duckdb

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "data", "raw")
os.makedirs(OUT, exist_ok=True)
BASE = "https://huggingface.co/datasets/open-index/hacker-news/resolve/main/"


def files():
    with urllib.request.urlopen("https://huggingface.co/api/datasets/open-index/hacker-news") as r:
        d = json.load(r)
    return sorted(s["rfilename"] for s in d["siblings"] if s["rfilename"].startswith("data/") and s["rfilename"].endswith(".parquet"))


def run(f):
    name = os.path.basename(f)
    dst = os.path.join(OUT, name)
    if os.path.exists(dst):
        return name, "skip"
    con = duckdb.connect()
    con.sql("LOAD httpfs;")
    q = f"""
    COPY (
      SELECT id, type, "by", time, parent, score, descendants, title, url, text
      FROM '{BASE}{f}'
      WHERE (deleted IS NULL OR deleted = 0) AND (dead IS NULL OR dead = 0) AND (
        (type = 1 AND (url ILIKE '%youtube.com%' OR url ILIKE '%youtu.be%'))
        OR (type = 2 AND regexp_matches(text, '(?i)(youtube\.com(&#x2F;|/)(watch|live|embed|v)|youtu\.be(&#x2F;|/))'))
      )
    ) TO '{dst}.tmp' (FORMAT parquet)
    """
    con.sql(q)
    os.replace(dst + ".tmp", dst)
    n = con.execute(f"SELECT count(*) FROM '{dst}'").fetchone()[0]
    return name, n


if __name__ == "__main__":
    duckdb.connect().sql("INSTALL httpfs;")
    fs = files()
    print(len(fs), "files", flush=True)
    with cf.ThreadPoolExecutor(6) as ex:
        for name, n in ex.map(run, fs):
            print(name, n, flush=True)
