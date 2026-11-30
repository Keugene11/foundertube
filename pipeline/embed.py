"""Step 7: a 'meaning vector' per video for the AI recommender (For You + Up next).
BAAI/bge-base-en-v1.5 on the GPU embeds title + channel + topic + era + description; PCA squeezes 768 -> 64 dims;
int8-quantized rows are written to web/data/emb.bin in the same order as web/data/videos.json (~2 MB for 35k videos).
Needs torch + transformers (run with any env that has them, e.g. Projects/smartest_human/.venv)."""
import json, os, re, zlib
import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(ROOT, "..", "web", "data")
DIMS = 64


def main():
    idx = json.load(open(os.path.join(WEB, "videos.json"), encoding="utf-8"))
    vids, shards = idx["videos"], idx["shards"]
    cache = {}
    def desc(v):
        s = zlib.crc32(v.encode()) % shards
        if s not in cache:
            cache[s] = json.load(open(os.path.join(WEB, "hn", f"{s}.json"), encoding="utf-8"))
        d = cache[s].get(v) or {}
        st = d.get("stories") or []
        return ((st[0]["t"] + ". ") if st else "") + re.sub(r"https?://\S+", "", d.get("desc", ""))[:300]
    texts = []
    for v in vids:
        era = v.get("y") or (re.search(r"\b(19[3-9]\d|20[0-2]\d)\b", v["t"]) or [None, (v.get("u") or "")[:4]])[1]
        texts.append(f"{v['t']}. {v['c']}. {v['k']}. {era}. {desc(v['id'])}")
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    name = "BAAI/bge-base-en-v1.5"
    tok, model = AutoTokenizer.from_pretrained(name), AutoModel.from_pretrained(name).to(dev).half().eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(texts), 256):
            b = tok(texts[i:i + 256], padding=True, truncation=True, max_length=128, return_tensors="pt").to(dev)
            e = model(**b).last_hidden_state[:, 0]  # CLS pooling (bge)
            out.append(torch.nn.functional.normalize(e.float(), dim=-1).cpu())
            if i % 5120 == 0:
                print(i, "/", len(texts), flush=True)
    X = torch.cat(out).numpy()
    X = X - X.mean(0)
    _, _, Vt = np.linalg.svd(X[np.random.default_rng(0).choice(len(X), min(len(X), 12000), replace=False)], full_matrices=False)
    Z = X @ Vt[:DIMS].T
    Z /= np.linalg.norm(Z, axis=1, keepdims=True) + 1e-9
    Q = np.clip(np.round(Z * 127), -127, 127).astype(np.int8)
    Q.tofile(os.path.join(WEB, "emb.bin"))
    json.dump({"built": idx["built"], "n": len(vids), "dims": DIMS}, open(os.path.join(WEB, "emb.json"), "w"))
    # sanity: nearest neighbours of a few known videos
    for probe in ("Retro Encabulator", "Mark Zuckerberg at Startup School", "Mother of All Demos"):
        i = next((j for j, v in enumerate(vids) if probe.lower() in v["t"].lower()), None)
        if i is None:
            continue
        sims = Q.astype(np.int32) @ Q[i].astype(np.int32)
        print(probe, "->", " | ".join(vids[j]["t"][:40] for j in np.argsort(-sims)[1:6]))
    print("wrote", Q.shape)


if __name__ == "__main__":
    main()
