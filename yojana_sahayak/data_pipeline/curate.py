"""
Dataset curation for the JanSetu instruction corpus.

Turns the raw template-generated pairs into a clean, contamination-free,
documented training set. Runs fully offline — exact + near-duplicate (MinHash/LSH)
dedup use only the stdlib; optional semantic dedup reuses the project's existing
sentence-transformers + FAISS stack.

Pipeline:
    load → heuristic filter → exact dedup → near-dup (MinHash/LSH) dedup
         → scheme-level split (no scheme in both train and eval)
         → contamination audit → quality/diversity report → dataset card

CLI:
    python -m yojana_sahayak.data_pipeline.curate \
        --input data/train_clean.jsonl data/eval_clean.jsonl \
        --out data/curated
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable

# ── IO ──────────────────────────────────────────────────────────────────────────


def load_jsonl(path: str | Path) -> list[dict]:
    rows: list[dict] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_jsonl(rows: Iterable[dict], path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


# ── Canonicalization & fingerprints ─────────────────────────────────────────────


def conversation_text(rec: dict) -> str:
    """Stable, role-tagged flattening of a chat record for hashing/dedup."""
    parts = []
    for msg in rec.get("messages", []):
        role = msg.get("role", "")
        content = re.sub(r"\s+", " ", str(msg.get("content", ""))).strip().lower()
        parts.append(f"{role}: {content}")
    return " | ".join(parts)


def fingerprint(rec: dict) -> str:
    return hashlib.blake2b(conversation_text(rec).encode("utf-8"), digest_size=16).hexdigest()


# ── Heuristic quality filter ────────────────────────────────────────────────────

_JUNK_MARKERS = (
    "are you sure", "cancelsign", "sign out", "something went wrong",
    "was this helpful", "\ufeff",
)


def passes_heuristics(rec: dict, min_answer_len: int = 20) -> bool:
    """Drop empty, stub, or junk-laden records before dedup."""
    msgs = rec.get("messages", [])
    if not msgs:
        return False
    user = next((m["content"] for m in msgs if m.get("role") == "user"), "")
    answers = [m.get("content", "") for m in msgs if m.get("role") == "assistant"]
    if not user.strip() or not answers:
        return False
    if any(len(a.strip()) < min_answer_len for a in answers):
        return False
    blob = conversation_text(rec)
    if any(marker in blob for marker in _JUNK_MARKERS):
        return False
    # Template answers wrapped around an empty field ("To be eligible for X:").
    from yojana_sahayak.quality import is_stub
    scheme = rec.get("scheme_name", "")
    if any(is_stub(a, scheme) for a in answers):
        return False
    return True


def heuristic_filter(rows: list[dict]) -> tuple[list[dict], int]:
    kept = [r for r in rows if passes_heuristics(r)]
    return kept, len(rows) - len(kept)


# ── Exact dedup ─────────────────────────────────────────────────────────────────


def exact_dedup(rows: list[dict]) -> tuple[list[dict], int]:
    """Remove byte-identical conversations, keeping first occurrence."""
    seen: set[str] = set()
    out: list[dict] = []
    for r in rows:
        fp = fingerprint(r)
        if fp not in seen:
            seen.add(fp)
            out.append(r)
    return out, len(rows) - len(out)


# ── MinHash + LSH near-duplicate dedup (pure stdlib, offline) ────────────────────

_MERSENNE_P = (1 << 61) - 1  # large prime for universal hashing


def _shingles(text: str, k: int = 3) -> set[int]:
    """Stable hashes of word k-grams (falls back to char-grams for short text)."""
    tokens = re.findall(r"\w+", text.lower())
    if len(tokens) < k:
        grams = [text[i : i + 5] for i in range(max(1, len(text) - 4))]
    else:
        grams = [" ".join(tokens[i : i + k]) for i in range(len(tokens) - k + 1)]
    return {
        int.from_bytes(hashlib.blake2b(g.encode("utf-8"), digest_size=8).digest(), "big")
        % _MERSENNE_P
        for g in grams
    }


def minhash_signature(text: str, num_perm: int = 64, seed: int = 1) -> tuple[int, ...]:
    """MinHash signature using `num_perm` universal hash permutations."""
    shingles = _shingles(text)
    if not shingles:
        return tuple([0] * num_perm)
    rng = random.Random(seed)
    sig = []
    for _ in range(num_perm):
        a = rng.randrange(1, _MERSENNE_P)
        b = rng.randrange(0, _MERSENNE_P)
        sig.append(min(((a * s + b) % _MERSENNE_P) for s in shingles))
    return tuple(sig)


def estimated_jaccard(sig_a: tuple[int, ...], sig_b: tuple[int, ...]) -> float:
    if not sig_a:
        return 0.0
    return sum(x == y for x, y in zip(sig_a, sig_b)) / len(sig_a)


def near_dedup_minhash(
    rows: list[dict], threshold: float = 0.9, num_perm: int = 64, bands: int = 16
) -> tuple[list[dict], int]:
    """LSH-banded near-duplicate removal. Keeps the first record of each cluster."""
    if not rows:
        return rows, 0
    rows_per_band = num_perm // bands
    sigs = [minhash_signature(conversation_text(r), num_perm) for r in rows]

    # Bucket by band; records colliding in any band are candidate near-dupes.
    buckets: dict[tuple, list[int]] = defaultdict(list)
    for idx, sig in enumerate(sigs):
        for b in range(bands):
            band = sig[b * rows_per_band : (b + 1) * rows_per_band]
            buckets[(b, band)].append(idx)

    removed: set[int] = set()
    for members in buckets.values():
        if len(members) < 2:
            continue
        members.sort()
        keeper = members[0]
        if keeper in removed:
            keeper = next((m for m in members if m not in removed), keeper)
        for other in members:
            if other == keeper or other in removed:
                continue
            if estimated_jaccard(sigs[keeper], sigs[other]) >= threshold:
                removed.add(other)

    kept = [r for i, r in enumerate(rows) if i not in removed]
    return kept, len(removed)


# ── Semantic dedup (optional — reuses project embeddings + FAISS) ────────────────


def semantic_dedup(
    rows: list[dict], threshold: float = 0.97, model_name: str | None = None
) -> tuple[list[dict], int]:
    """Cosine near-duplicate removal over sentence embeddings.

    Lazy-imports the heavy stack so the rest of the module stays dependency-light.
    """
    if len(rows) < 2:
        return rows, 0
    import faiss  # type: ignore
    import numpy as np
    from sentence_transformers import SentenceTransformer  # type: ignore

    from ..config import EMBEDDING_MODEL

    model = SentenceTransformer(model_name or EMBEDDING_MODEL)
    texts = [conversation_text(r) for r in rows]
    emb = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    emb = np.asarray(emb, dtype="float32")

    index = faiss.IndexFlatIP(emb.shape[1])
    index.add(emb)
    sims, idxs = index.search(emb, 10)

    removed: set[int] = set()
    for i in range(len(rows)):
        if i in removed:
            continue
        for sim, j in zip(sims[i], idxs[i]):
            if j <= i or j in removed:
                continue
            if sim >= threshold:
                removed.add(int(j))
    kept = [r for i, r in enumerate(rows) if i not in removed]
    return kept, len(removed)


# ── Contamination / train-test leakage audit ─────────────────────────────────────


def detect_contamination(
    train: list[dict], evalset: list[dict], near_threshold: float = 0.9, num_perm: int = 64,
    bands: int = 16,
) -> dict:
    """Quantify how much of `evalset` leaks from `train` (exact + near + scheme).

    Near-dup leakage uses LSH banding so eval rows are only compared against
    train candidates that collide in a band — avoids the O(eval × train) blowup.
    """
    train_fps = {fingerprint(r) for r in train}
    exact = sum(1 for r in evalset if fingerprint(r) in train_fps)

    from yojana_sahayak.quality import normalize_scheme_name
    train_schemes = {normalize_scheme_name(r.get("scheme_name", "")) for r in train}
    eval_schemes = {normalize_scheme_name(r.get("scheme_name", "")) for r in evalset}
    scheme_overlap = train_schemes & eval_schemes

    # LSH index over train signatures: band -> list of train indices.
    rows_per_band = num_perm // bands
    train_sigs = [minhash_signature(conversation_text(r), num_perm) for r in train]
    buckets: dict[tuple, list[int]] = defaultdict(list)
    for idx, sig in enumerate(train_sigs):
        for b in range(bands):
            buckets[(b, sig[b * rows_per_band : (b + 1) * rows_per_band])].append(idx)

    near = 0
    for r in evalset:
        if fingerprint(r) in train_fps:
            continue
        sig = minhash_signature(conversation_text(r), num_perm)
        candidates: set[int] = set()
        for b in range(bands):
            candidates.update(
                buckets.get((b, sig[b * rows_per_band : (b + 1) * rows_per_band]), ())
            )
        if any(estimated_jaccard(sig, train_sigs[c]) >= near_threshold for c in candidates):
            near += 1

    n = max(1, len(evalset))
    return {
        "eval_size": len(evalset),
        "train_size": len(train),
        "exact_leak": exact,
        "exact_leak_pct": round(100 * exact / n, 2),
        "near_dup_leak": near,
        "near_dup_leak_pct": round(100 * near / n, 2),
        "eval_schemes": len(eval_schemes),
        "schemes_also_in_train": len(scheme_overlap),
        "scheme_leak_pct": round(100 * len(scheme_overlap) / max(1, len(eval_schemes)), 2),
    }


# ── Scheme-level split (kills leakage at the source) ─────────────────────────────


def scheme_level_split(
    rows: list[dict], eval_frac: float = 0.1, seed: int = 42
) -> tuple[list[dict], list[dict]]:
    """Split so that no scheme appears in both train and eval (group holdout)."""
    # Group by a normalised name so spelling/mojibake variants of one scheme
    # cannot land on both sides of the split.
    from yojana_sahayak.quality import normalize_scheme_name
    by_scheme: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_scheme[normalize_scheme_name(r.get("scheme_name", "?"))].append(r)

    schemes = sorted(by_scheme)
    random.Random(seed).shuffle(schemes)

    target_eval = eval_frac * len(rows)
    eval_rows: list[dict] = []
    train_rows: list[dict] = []
    for scheme in schemes:
        bucket = by_scheme[scheme]
        if len(eval_rows) < target_eval:
            eval_rows.extend(bucket)
        else:
            train_rows.extend(bucket)
    return train_rows, eval_rows


# ── Quality & diversity report ───────────────────────────────────────────────────


def quality_report(rows: list[dict], label: str = "dataset") -> dict:
    langs = Counter(r.get("language", "?") for r in rows)
    fields = Counter(r.get("field", "?") for r in rows)
    schemes = Counter(r.get("scheme_name", "?") for r in rows)
    answer_lens = [
        len(m.get("content", ""))
        for r in rows
        for m in r.get("messages", [])
        if m.get("role") == "assistant"
    ]
    unique = len({fingerprint(r) for r in rows})
    answer_lens.sort()
    n = len(answer_lens)
    return {
        "label": label,
        "rows": len(rows),
        "unique_conversations": unique,
        "duplicate_rate_pct": round(100 * (len(rows) - unique) / max(1, len(rows)), 2),
        "languages": dict(langs),
        "fields": dict(fields),
        "schemes_covered": len(schemes),
        "answer_len_min": answer_lens[0] if n else 0,
        "answer_len_median": answer_lens[n // 2] if n else 0,
        "answer_len_max": answer_lens[-1] if n else 0,
    }


# ── Dataset card ─────────────────────────────────────────────────────────────────


def build_dataset_card(report: dict, version: str) -> str:
    before = report["contamination_before"]
    after = report["contamination_after"]
    tr, ev = report["train"], report["eval"]
    sources = report.get("sources", [])
    return f"""# JanSetu Instruct — Curated (v{version})

Bilingual (English + Hindi/Hinglish) instruction-tuning corpus on Indian
government welfare schemes, curated for de-duplication and benchmark integrity.

## Provenance
- **Source:** myscheme.gov.in scheme PDFs → structured extraction → templated QA generation
- **Raw inputs:** {', '.join(sources) if sources else 'n/a'}
- **Curation version:** v{version}

## Curation pipeline
1. Heuristic quality filter (empty/stub/junk removal)
2. Exact de-duplication (blake2b conversation fingerprint)
3. Near-duplicate de-duplication (MinHash + LSH, 64 perms / 16 bands)
4. **Scheme-level split** — no scheme appears in both train and eval
5. Contamination audit (exact + near-dup train↔eval leakage)

## Why this matters
The original random split leaked schemes and verbatim examples into the eval
set, inflating reported metrics. Curation removes this contamination so eval
scores reflect generalization, not memorization.

| Metric | Before curation | After curation |
|--------|----------------:|---------------:|
| Eval rows leaked verbatim from train | {before['exact_leak']} ({before['exact_leak_pct']}%) | {after['exact_leak']} ({after['exact_leak_pct']}%) |
| Eval near-duplicates of train | {before['near_dup_leak']} ({before['near_dup_leak_pct']}%) | {after['near_dup_leak']} ({after['near_dup_leak_pct']}%) |
| Eval schemes also in train | {before['schemes_also_in_train']} ({before['scheme_leak_pct']}%) | {after['schemes_also_in_train']} ({after['scheme_leak_pct']}%) |

## Splits
| Split | Rows | Unique | Dup rate | Schemes | Languages |
|-------|-----:|-------:|---------:|--------:|-----------|
| train | {tr['rows']} | {tr['unique_conversations']} | {tr['duplicate_rate_pct']}% | {tr['schemes_covered']} | {tr['languages']} |
| eval  | {ev['rows']} | {ev['unique_conversations']} | {ev['duplicate_rate_pct']}% | {ev['schemes_covered']} | {ev['languages']} |

## Fields
- train: {tr['fields']}
- eval: {ev['fields']}

_Generated by `yojana_sahayak.data_pipeline.curate`._
"""


# ── Orchestrator ─────────────────────────────────────────────────────────────────


def curate(
    inputs: list[str],
    out_dir: str = "data/curated",
    eval_frac: float = 0.1,
    seed: int = 42,
    near_threshold: float = 0.9,
    use_semantic: bool = False,
    version: str = "2.0",
) -> dict:
    """Run the full curation pipeline and write splits, report, and card."""
    out = Path(out_dir)

    missing = [p for p in inputs if not Path(p).exists()]
    if missing:
        msg = f"Input file(s) not found: {', '.join(missing)}. Download the raw dataset or run extract -> generate_qa first."
        raise FileNotFoundError(msg)

    per_file = [load_jsonl(p) for p in inputs]
    rows: list[dict] = [r for chunk in per_file for r in chunk]
    print(f"Loaded {len(rows)} rows from {len(inputs)} file(s)")

    # "Before" baseline: contamination of the dataset *as shipped*. When two inputs
    # are given we treat them as the original train/eval split and audit it directly.
    if len(per_file) == 2:
        contamination_before = detect_contamination(per_file[0], per_file[1], near_threshold)
    else:
        shuffled = list(rows)
        random.Random(seed).shuffle(shuffled)
        cut0 = int(len(shuffled) * (1 - eval_frac))
        contamination_before = detect_contamination(
            shuffled[:cut0], shuffled[cut0:], near_threshold
        )

    rows, n_junk = heuristic_filter(rows)
    print(f"Heuristic filter: removed {n_junk}")

    rows, n_exact = exact_dedup(rows)
    print(f"Exact dedup: removed {n_exact}")

    rows, n_near = near_dedup_minhash(rows, threshold=near_threshold)
    print(f"MinHash/LSH near-dedup: removed {n_near}")

    if use_semantic:
        rows, n_sem = semantic_dedup(rows)
        print(f"Semantic dedup: removed {n_sem}")
    else:
        n_sem = 0

    # Curated: scheme-level holdout (no scheme in both splits).
    train, evalset = scheme_level_split(rows, eval_frac=eval_frac, seed=seed)
    contamination_after = detect_contamination(train, evalset, near_threshold)

    write_jsonl(train, out / "train.jsonl")
    write_jsonl(evalset, out / "eval.jsonl")

    report = {
        "version": version,
        "sources": inputs,
        "removed": {
            "heuristic": n_junk,
            "exact_dup": n_exact,
            "near_dup": n_near,
            "semantic_dup": n_sem,
        },
        "train": quality_report(train, "train"),
        "eval": quality_report(evalset, "eval"),
        "contamination_before": contamination_before,
        "contamination_after": contamination_after,
    }

    (out / "curation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / "DATASET_CARD.md").write_text(build_dataset_card(report, version), encoding="utf-8")

    print(
        f"\nDone → {out}/\n"
        f"  train.jsonl: {len(train)} | eval.jsonl: {len(evalset)}\n"
        f"  contamination (exact eval leak): "
        f"{contamination_before['exact_leak_pct']}% → {contamination_after['exact_leak_pct']}%\n"
        f"  scheme leak: "
        f"{contamination_before['scheme_leak_pct']}% → {contamination_after['scheme_leak_pct']}%"
    )
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description="Curate the JanSetu instruction corpus.")
    ap.add_argument(
        "--input",
        nargs="+",
        default=["data/train_clean.jsonl", "data/eval_clean.jsonl"],
        help="Input JSONL file(s) to merge and curate.",
    )
    ap.add_argument("--out", default="data/curated", help="Output directory.")
    ap.add_argument("--eval-frac", type=float, default=0.1)
    ap.add_argument("--near-threshold", type=float, default=0.9)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument(
        "--semantic",
        action="store_true",
        help="Also run embedding-based semantic dedup (loads MiniLM + FAISS).",
    )
    ap.add_argument("--version", default="2.0")
    args = ap.parse_args()

    try:
        curate(
            inputs=args.input,
            out_dir=args.out,
            eval_frac=args.eval_frac,
            seed=args.seed,
            near_threshold=args.near_threshold,
            use_semantic=args.semantic,
            version=args.version,
        )
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
