"""
Searchable index of the blog's own posts.

Blogger JSON feed  ->  clean text  ->  ~900-char chunks (title-prefixed)
                   ->  hybrid search:  semantic (bge-small embeddings, CPU)  +  keyword (BM25)
                   ->  relevance gate  ->  best 1-2 chunks per post

* Refreshes in the background every BLOG_REFRESH_HOURS; only new/edited posts are re-embedded.
* build_index.py builds the index once at deploy time; on start-up it's loaded in seconds (important on hosts
  that sleep when idle, like Render's free tier), then only posts published since the build are processed.
* If the embedding model can't load (or EMBEDDINGS=off), it keeps working with keyword search only.
"""

import asyncio
import json
import math
import os
import re
import time
from collections import Counter, defaultdict

import httpx
import lxml.html
import numpy as np

STOP = set(
    "the a an and or of to in on for with is are was be how what why when do does did i my me we our it this that "
    "these those can could should would from at by as not no yes please help issue problem get getting use using "
    "you your about any there here which who will has have had".split()
    # words that describe the blog itself rather than the topic
    + "blog blogs post posts article articles written write wrote covered cover vikash".split()
)
TOKEN = re.compile(r"[a-z0-9][a-z0-9\-_.]*")
BLOCK_TAGS = re.compile(r"</?(p|div|br|li|ul|ol|h[1-6]|pre|tr|table|blockquote|section|article|hr)\b[^>]*>", re.I)


def tokenize(s: str) -> list:
    return [t.strip(".-_") for t in TOKEN.findall(s.lower()) if len(t) > 1 and t not in STOP]


def html_to_text(raw: str) -> str:
    if not raw:
        return ""
    raw = re.sub(r"(?is)<(script|style|iframe)[^>]*>.*?</\1>", " ", raw)
    raw = BLOCK_TAGS.sub("\n", raw)
    try:
        text = lxml.html.fromstring(f"<div>{raw}</div>").text_content()
    except Exception:
        text = re.sub(r"<[^>]+>", " ", raw)
    lines = (re.sub(r"[ \t ]+", " ", ln).strip() for ln in text.split("\n"))
    return "\n".join(ln for ln in lines if ln)


def chunk_text(text: str, size: int = 900) -> list:
    """Split into ~size-char chunks on line boundaries, carrying one short line over for context."""
    lines = []
    for ln in text.split("\n"):
        while len(ln) > size * 1.5:  # very long paragraph: hard split
            cut = ln.rfind(". ", 0, size)
            cut = cut + 1 if cut > size // 2 else size
            lines.append(ln[:cut].strip())
            ln = ln[cut:].strip()
        if ln:
            lines.append(ln)
    chunks, cur, cur_len = [], [], 0
    for ln in lines:
        if cur and cur_len + len(ln) > size:
            chunks.append("\n".join(cur))
            carry = cur[-1] if len(cur[-1]) < 250 else None
            cur, cur_len = ([carry], len(carry)) if carry else ([], 0)
        cur.append(ln)
        cur_len += len(ln) + 1
    if cur and (not chunks or cur_len > 80):
        chunks.append("\n".join(cur))
    return chunks


class BM25:
    def __init__(self, docs: list, k1: float = 1.4, b: float = 0.75):
        self.n = len(docs)
        self.k1, self.b = k1, b
        self.lens = np.array([len(d) for d in docs], dtype=np.float32)
        self.avg = float(self.lens.mean()) if self.n else 1.0
        self.postings = defaultdict(list)
        for i, d in enumerate(docs):
            for t, f in Counter(d).items():
                self.postings[t].append((i, f))
        self.idf = {t: math.log(1 + (self.n - len(p) + 0.5) / (len(p) + 0.5)) for t, p in self.postings.items()}

    def scores(self, q: list) -> np.ndarray:
        out = np.zeros(self.n, dtype=np.float32)
        for t in set(q):
            idf = self.idf.get(t)
            if not idf:
                continue
            for i, f in self.postings[t]:
                out[i] += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.lens[i] / self.avg))
        return out


def parse_entry(e: dict):
    url = next((ln.get("href") for ln in e.get("link", []) if ln.get("rel") == "alternate"), None)
    if not url:
        return None
    body = (e.get("content") or e.get("summary") or {}).get("$t", "")
    return {
        "id": e.get("id", {}).get("$t", url),
        "title": (e.get("title", {}).get("$t") or "Untitled").strip(),
        "url": url.split("?")[0],
        "published": e.get("published", {}).get("$t", "")[:10],
        "updated": e.get("updated", {}).get("$t", ""),
        "labels": [c.get("term", "") for c in e.get("category", []) if c.get("term")],
        "html": body,
    }


class BlogIndex:
    def __init__(self, site: str):
        self.site = site
        self.model_name = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
        self.cache_dir = os.getenv("EMBED_CACHE") or None
        self.min_sim = float(os.getenv("BLOG_MIN_SIMILARITY", "0.60"))
        self.skip_labels = {s.strip().lower() for s in os.getenv("BLOG_SKIP_LABELS", "").split(",") if s.strip()}
        self.use_embeddings = os.getenv("EMBEDDINGS", "on").strip().lower() not in ("off", "false", "0", "no")
        self.threads = int(os.getenv("EMBED_THREADS", "1") or 1)  # small hosts: 1 thread avoids CPU thrashing
        self.index_dir = os.getenv("INDEX_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "index"))
        self.embedder = None
        self._embedder_tried = False
        self._cache: dict = {}  # (post_id, updated) -> {"chunks": [...], "vecs": ndarray|None}
        self.posts: dict = {}
        self.chunks: list = []  # {"post": id, "text": str}
        self.tok_sets: list = []
        self.vecs = None
        self.bm25 = None
        self.ready = False
        self.last_refresh = 0.0
        self.status = "not loaded"
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ build
    def _load_embedder(self):
        self._embedder_tried = True
        if not self.use_embeddings:
            self.embedder = None
            return
        try:
            from fastembed import TextEmbedding

            self.embedder = TextEmbedding(model_name=self.model_name, cache_dir=self.cache_dir, threads=self.threads)
        except Exception as e:  # keyword-only mode
            self.embedder = None
            print(f'{{"blog_index": "embeddings unavailable, keyword search only: {type(e).__name__}"}}', flush=True)

    def _embed(self, texts: list) -> np.ndarray:
        v = np.array(list(self.embedder.passage_embed(texts, batch_size=32)), dtype=np.float32)
        return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)

    def _embed_query(self, q: str) -> np.ndarray:
        v = np.array(list(self.embedder.query_embed(q))[0], dtype=np.float32)
        return v / max(float(np.linalg.norm(v)), 1e-9)

    async def fetch_posts(self, client: httpx.AsyncClient) -> list:
        posts, start = [], 1
        while start < 10000:
            r = await client.get(
                f"https://{self.site}/feeds/posts/default",
                params={"alt": "json", "max-results": 150, "start-index": start},
                timeout=30,
                follow_redirects=True,
            )
            r.raise_for_status()
            entries = r.json().get("feed", {}).get("entry") or []
            if not entries:
                break
            posts.extend(p for p in (parse_entry(e) for e in entries) if p)
            start += len(entries)
        return posts

    async def refresh(self, client: httpx.AsyncClient):
        async with self._lock:
            t0 = time.time()
            try:
                posts = await self.fetch_posts(client)
                if not self._embedder_tried:
                    await asyncio.to_thread(self._load_embedder)

                meta, new_cache, pending = {}, {}, []
                for p in posts:
                    html = p.pop("html")
                    if self.skip_labels and {lb.lower() for lb in p["labels"]} & self.skip_labels:
                        continue
                    key = (p["id"], p["updated"])
                    entry = self._cache.get(key)
                    if entry is None:
                        entry = {"chunks": [f"{p['title']}\n{c}" for c in chunk_text(html_to_text(html))], "vecs": None}
                    if self.embedder is not None and entry["vecs"] is None and entry["chunks"]:
                        pending.append(entry)
                    new_cache[key] = entry
                    meta[p["id"]] = p

                if pending:  # embed only new or edited posts
                    texts = [c for e in pending for c in e["chunks"]]
                    vecs = await asyncio.to_thread(self._embed, texts)
                    i = 0
                    for e in pending:
                        n = len(e["chunks"])
                        e["vecs"] = vecs[i : i + n]
                        i += n

                self._install(meta, new_cache, f"refreshed in {time.time() - t0:.0f}s")
                print(f'{{"blog_index": "{self.status}", "embedded_now": {len(pending)}}}', flush=True)
            except Exception as e:
                self.status = f"refresh failed: {type(e).__name__}: {e}"[:200]
                print(f'{{"blog_index_error": "{self.status}"}}', flush=True)

    def _install(self, meta: dict, cache: dict, note: str):
        """Swap in a new index atomically."""
        chunks, vec_parts = [], []
        for (pid, _), e in cache.items():
            chunks.extend({"post": pid, "text": t} for t in e["chunks"])
            if e["chunks"]:
                vec_parts.append(e["vecs"])
        tokens = [tokenize(c["text"]) for c in chunks]
        use_vecs = self.embedder is not None and vec_parts and all(v is not None for v in vec_parts)
        self._cache, self.posts, self.chunks = cache, meta, chunks
        self.tok_sets = [set(t) for t in tokens]
        self.bm25 = BM25(tokens)
        self.vecs = np.vstack(vec_parts) if use_vecs else None
        self.ready = bool(chunks)
        self.last_refresh = time.time()
        mode = "semantic+keyword" if self.vecs is not None else "keyword only"
        self.status = f"{len(meta)} posts, {len(chunks)} chunks, {mode}, {note}"

    # ------------------------------------------------------------------ save / load (pre-built index)
    def save(self, directory: str | None = None) -> str:
        d = directory or self.index_dir
        os.makedirs(d, exist_ok=True)
        posts, vec_parts = [], []
        for (pid, upd), e in self._cache.items():
            posts.append({**self.posts[pid], "updated": upd, "chunks": e["chunks"]})
            if e["chunks"] and e["vecs"] is not None:
                vec_parts.append(e["vecs"])
        has_vecs = bool(vec_parts) and len(vec_parts) == sum(1 for p in posts if p["chunks"])
        meta = {"site": self.site, "model": self.model_name if has_vecs else None, "built": time.time(), "posts": posts}
        with open(os.path.join(d, "blog_index.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False)
        if has_vecs:
            np.save(os.path.join(d, "blog_vectors.npy"), np.vstack(vec_parts).astype(np.float32))
        return d

    def load(self, directory: str | None = None) -> bool:
        d = directory or self.index_dir
        path = os.path.join(d, "blog_index.json")
        if not os.path.exists(path):
            return False
        t0 = time.time()
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("site") != self.site:
            return False
        if not self._embedder_tried:
            self._load_embedder()
        vecs = None
        vec_path = os.path.join(d, "blog_vectors.npy")
        if self.embedder is not None and data.get("model") == self.model_name and os.path.exists(vec_path):
            vecs = np.load(vec_path)
        meta, cache, offset = {}, {}, 0
        for p in data["posts"]:
            chunks = p.pop("chunks")
            if self.skip_labels and {lb.lower() for lb in p.get("labels", [])} & self.skip_labels:
                offset += len(chunks) if vecs is not None else 0
                continue
            v = None
            if vecs is not None and chunks:
                v = vecs[offset : offset + len(chunks)]
                offset += len(chunks)
            meta[p["id"]] = p
            cache[(p["id"], p["updated"])] = {"chunks": chunks, "vecs": v}
        built = time.strftime("%Y-%m-%d", time.gmtime(data.get("built", 0)))
        self._install(meta, cache, f"loaded pre-built index from {built} in {time.time() - t0:.1f}s")
        print(f'{{"blog_index": "{self.status}"}}', flush=True)
        return self.ready

    async def run_forever(self, client: httpx.AsyncClient, hours: float):
        loaded = False
        if not self.ready:
            try:
                loaded = await asyncio.to_thread(self.load)
            except Exception as e:
                print(f'{{"blog_index_error": "load failed: {type(e).__name__}"}}', flush=True)
        if loaded:  # answer immediately from the pre-built index; check for new posts a little later
            await asyncio.sleep(float(os.getenv("BLOG_REFRESH_DELAY", "120")))
        while True:
            await self.refresh(client)
            await asyncio.sleep(max(0.25, hours) * 3600 if self.ready else 300)  # retry sooner if it failed

    # ------------------------------------------------------------------ search
    def search(self, query: str, max_posts: int = 2, chunks_per_post: int = 2, max_chars: int = 1800) -> list:
        if not self.ready:
            return []
        n = len(self.chunks)
        q_tokens = tokenize(query)
        q_set = set(q_tokens)
        bm = self.bm25.scores(q_tokens)
        dense = None
        if self.vecs is not None:
            try:
                dense = self.vecs @ self._embed_query(query)
            except Exception:
                dense = None

        # reciprocal rank fusion of keyword and semantic rankings
        fused = np.zeros(n, dtype=np.float32)
        for r, i in enumerate(np.argsort(-bm)[:60]):
            if bm[i] > 0:
                fused[i] += 1.0 / (60 + r)
        if dense is not None:
            for r, i in enumerate(np.argsort(-dense)[:60]):
                fused[i] += 1.0 / (60 + r)

        def relevant(i: int) -> bool:
            coverage = len(q_set & self.tok_sets[i]) / max(1, min(len(q_set), 6))
            if dense is not None:
                return dense[i] >= self.min_sim or (coverage >= 0.6 and bm[i] > 0)
            return coverage >= 0.5 and bm[i] > 0

        by_post: dict = defaultdict(list)
        for i in np.argsort(-fused)[:40]:
            i = int(i)
            if fused[i] <= 0 or not relevant(i):
                continue
            pid = self.chunks[i]["post"]
            if len(by_post) >= max_posts and pid not in by_post:
                continue
            if len(by_post[pid]) < chunks_per_post:
                by_post[pid].append(i)

        results = []
        for pid, idxs in by_post.items():
            p = self.posts[pid]
            title_prefix = p["title"] + "\n"
            parts = [self.chunks[i]["text"].removeprefix(title_prefix) for i in sorted(idxs)]
            results.append({
                "title": p["title"],
                "url": p["url"],
                "published": p["published"],
                "labels": p["labels"][:5],
                "excerpt": "\n".join(parts)[:max_chars],
                "similarity": round(float(max(dense[i] for i in idxs)), 3) if dense is not None else None,
            })
        return results
