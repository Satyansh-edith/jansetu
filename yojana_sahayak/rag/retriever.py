"""
Semantic retrieval over two sources:

1. **Curated KB** (data/schemes_kb.json) — every field of every major scheme in
   Hindi and English. Authoritative.
2. **Long tail** (data/train_clean.jsonl + eval_clean.jsonl, optional) — facts
   for ~1,000 more schemes scraped from myscheme.gov.in, admitted only if they
   pass the quality gate in ``yojana_sahayak.quality``. English only.

Embeddings cover the fact *content* (not just the templated question), so
need-based queries ("ghar banane ke liye paisa") can match. The FAISS index is
cached on disk, keyed by a hash of the inputs, so restarts are fast.

All diagnostics go through ``logging`` (stderr) — never stdout, which the MCP
stdio transport uses for protocol messages.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections import Counter
from pathlib import Path

import numpy as np

from yojana_sahayak.config import (
    EMBEDDING_MODEL, ENABLE_LONGTAIL, INDEX_CACHE_DIR, KB_PATH, LONGTAIL_PATHS, RAG_TOP_K,
)
from yojana_sahayak.kb import FIELD_LABELS, FIELDS, load_kb
from yojana_sahayak.quality import clean_fact, fix_mojibake, normalize_scheme_name, valid_scheme_name

log = logging.getLogger(__name__)

INDEX_VERSION = "3"          # bump when doc construction changes
_FIELD_BOOST = 0.08          # nudge for the field the user asked about
_KB_BOOST = 0.03             # prefer curated facts on near-ties


class SchemeRetriever:
    def __init__(self, kb_path: str = KB_PATH, longtail_paths: list[str] | None = None,
                 cache_dir: Path | None = INDEX_CACHE_DIR):
        self._kb_path = kb_path
        if longtail_paths is None:
            longtail_paths = LONGTAIL_PATHS if ENABLE_LONGTAIL else []
        self._longtail_paths = list(longtail_paths)
        self._cache_dir = Path(cache_dir) if cache_dir else None
        self._index = None
        self._docs: list[dict] = []
        self._encoder = None
        self.stats: dict = {}

    # ── Introspection ────────────────────────────────────────────────────────
    @property
    def is_loaded(self) -> bool:
        return self._index is not None

    @property
    def doc_count(self) -> int:
        return len(self._docs)

    @property
    def scheme_names(self) -> list[str]:
        return sorted({d["scheme"] for d in self._docs})

    @property
    def docs(self) -> list[dict]:
        return self._docs

    # ── Build ────────────────────────────────────────────────────────────────
    def _encoder_model(self):
        if self._encoder is None:
            from sentence_transformers import SentenceTransformer
            self._encoder = SentenceTransformer(EMBEDDING_MODEL)
        return self._encoder

    def _encode(self, texts: list[str]) -> np.ndarray:
        emb = self._encoder_model().encode(
            texts, batch_size=128, show_progress_bar=False, normalize_embeddings=True,
        )
        return np.asarray(emb, dtype=np.float32)

    def _fingerprint(self) -> str:
        h = hashlib.sha1(f"{INDEX_VERSION}|{EMBEDDING_MODEL}".encode())
        h.update(Path(self._kb_path).read_bytes())
        for p in self._longtail_paths:
            path = Path(p)
            if path.exists():
                st = path.stat()
                h.update(f"{path.name}|{st.st_size}|{int(st.st_mtime)}".encode())
        return h.hexdigest()[:16]

    def build_index(self) -> None:
        if self._index is not None:
            return
        import faiss

        key = self._fingerprint()
        if self._cache_dir:
            idx_path = self._cache_dir / f"{key}.faiss"
            meta_path = self._cache_dir / f"{key}.json"
            if idx_path.exists() and meta_path.exists():
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                self._docs, self.stats = meta["docs"], meta["stats"]
                # Python handles Unicode Windows paths; FAISS native file I/O may not.
                self._index = faiss.deserialize_index(np.frombuffer(idx_path.read_bytes(), dtype=np.uint8))
                log.info("RAG index loaded from cache: %d docs", len(self._docs))
                return

        log.info("Building RAG index...")
        docs = self._kb_docs()
        longtail, stats = self._longtail_docs()
        docs.extend(longtail)
        stats["kb_docs"] = len(docs) - len(longtail)
        stats["longtail_docs"] = len(longtail)
        stats["longtail_schemes"] = len({d["scheme"] for d in longtail})

        emb = self._encode([d["embed"] for d in docs])
        index = faiss.IndexFlatIP(emb.shape[1])
        index.add(emb)
        for d in docs:
            d.pop("embed", None)
        self._index, self._docs, self.stats = index, docs, stats
        log.info("RAG index ready: %d docs (%d curated, %d long-tail)",
                 len(docs), stats["kb_docs"], stats["longtail_docs"])

        if self._cache_dir:
            try:
                self._cache_dir.mkdir(parents=True, exist_ok=True)
                (self._cache_dir / f"{key}.faiss").write_bytes(faiss.serialize_index(index).tobytes())
                (self._cache_dir / f"{key}.json").write_text(
                    json.dumps({"docs": docs, "stats": stats}, ensure_ascii=False),
                    encoding="utf-8")
            except OSError as exc:
                log.warning("Could not write index cache: %s", exc)

    def _kb_docs(self) -> list[dict]:
        docs = []
        for s in load_kb(self._kb_path).schemes:
            names = f"{s.name['en']} / {s.name['hi']}"
            for f in FIELDS:
                for lang in ("en", "hi"):
                    text = s.text(f, lang)
                    docs.append({
                        "kind": "kb", "scheme_id": s.id, "scheme": s.name["en"],
                        "field": f, "lang": lang, "text": text,
                        "source_url": s.source_url,
                        "embed": f"{names}. {FIELD_LABELS[f][lang]}. {s.summary[lang]} {text}",
                    })
        return docs

    def _longtail_docs(self) -> tuple[list[dict], dict]:
        """Best clean fact per (scheme, field). Validation runs BEFORE dedup."""
        kb_names = set()
        for s in load_kb(self._kb_path).schemes:
            kb_names.update(normalize_scheme_name(a) for a in s.aliases)
            kb_names.update(normalize_scheme_name(n) for n in s.name.values())

        rejects: Counter = Counter()
        best: dict[tuple[str, str], dict] = {}
        seen_files = 0
        for path in self._longtail_paths:
            p = Path(path)
            if not p.exists():
                continue
            seen_files += 1
            with open(p, encoding="utf-8") as fh:
                for line in fh:
                    rec = json.loads(line)
                    field = rec.get("field", "")
                    if field not in FIELDS:
                        rejects["unsupported_field"] += 1
                        continue
                    name = fix_mojibake(rec.get("scheme_name", "")).strip()
                    if not valid_scheme_name(name):
                        rejects["bad_scheme_name"] += 1
                        continue
                    if normalize_scheme_name(name) in kb_names:
                        rejects["covered_by_kb"] += 1
                        continue
                    msgs = rec.get("messages", [])
                    user = next((m["content"] for m in msgs if m["role"] == "user"), "")
                    ans = next((m["content"] for m in msgs if m["role"] == "assistant"), "")
                    text, reason = clean_fact(ans, name)
                    if reason:
                        rejects[reason] += 1
                        continue
                    key = (normalize_scheme_name(name), field)
                    cur = best.get(key)
                    # Prefer the longer (more complete) clean fact.
                    if cur is None or len(text) > len(cur["text"]):
                        best[key] = {
                            "kind": "longtail", "scheme_id": None, "scheme": name,
                            "field": field, "lang": "hi" if _is_devanagari(text) else "en",
                            "text": text, "source_url": "https://www.myscheme.gov.in",
                            "embed": f"{name}. {field.replace('_', ' ')}. {user} {text}",
                        }
        if self._longtail_paths and not seen_files:
            log.warning("No long-tail data found (%s). Only the curated KB will be "
                        "searchable; download the dataset to add ~1,000 more schemes.",
                        ", ".join(self._longtail_paths))
        return list(best.values()), {"longtail_rejects": dict(rejects)}

    # ── Query ────────────────────────────────────────────────────────────────
    def retrieve(self, query: str, top_k: int = RAG_TOP_K, field: str = "",
                 scheme_ids: list[str] | None = None, kb_only: bool = False) -> list[dict]:
        """
        Ranked facts for ``query``. Each result has scheme, scheme_id, field,
        text, lang, kind, source_url and ``score`` (raw cosine similarity).

        Results are de-duplicated per (scheme, field), preferring the document
        in the query's script; ``field`` gives a small ranking boost.
        """
        self.build_index()
        top_k = max(1, min(int(top_k), 20))
        q = self._encode([query])
        k = min(len(self._docs), 80)
        scores, idxs = self._index.search(q, k)
        q_is_hi = _is_devanagari(query)

        best: dict[tuple[str, str], dict] = {}
        for score, i in zip(scores[0], idxs[0]):
            if i < 0:
                continue
            d = self._docs[i]
            if kb_only and d["kind"] != "kb":
                continue
            if scheme_ids is not None and d.get("scheme_id") not in scheme_ids:
                continue
            rank = float(score)
            if field and d["field"] == field:
                rank += _FIELD_BOOST
            if d["kind"] == "kb":
                rank += _KB_BOOST
            if d["lang"] == ("hi" if q_is_hi else "en"):
                rank += 0.03  # prefer the query's script on near-ties
            key = (d["scheme"], d["field"])
            if key not in best or rank > best[key]["_rank"]:
                best[key] = {**d, "score": round(float(score), 4), "_rank": rank}

        results = sorted(best.values(), key=lambda r: r["_rank"], reverse=True)[:top_k]
        for r in results:
            r.pop("_rank", None)
        return results

    @staticmethod
    def format_context(results: list[dict]) -> str:
        return "\n\n".join(f"Scheme: {r['scheme']}\n{r['text']}" for r in results)


def _is_devanagari(text: str) -> bool:
    dev = sum("ऀ" <= ch <= "ॿ" for ch in text)
    lat = sum(ch.isascii() and ch.isalpha() for ch in text)
    return dev > 0 and dev >= 0.3 * (dev + lat)
