"""
Optional LLM phrasing with the fine-tuned Qwen2.5-1.5B (MLX, Apple Silicon).

Curated KB answers never go through the model. When ``YS_USE_LLM=1`` the model
only rephrases long-tail facts, and any degenerate output (looping, scrape
noise, too short) falls back to the retrieved fact verbatim.

Hallucination heuristics here are applied to *model output only* — several of
the markers are ordinary Hindi phrases and must never touch real facts.
"""

from __future__ import annotations

import os
import re

from yojana_sahayak.config import (
    LLM_MAX_TOKENS, LLM_NOISE_MARKERS, LLM_TEMPERATURE, MAX_HISTORY_TURNS,
    SCRAPE_MARKERS, SYSTEM_PROMPT, resolve_mlx_model,
)

_FOREIGN_SCRIPT_RE = re.compile(r"[฀-๿一-鿿぀-ヿЀ-ӿ]+")
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?।])(?<!Rs\.)(?<![0-9]\.)\s+")
_HALLUCINATION_MARKERS = re.compile(
    r"(Therefore[,\s]|Thus[,\s]|In this (way|manner)[,\s]|\n\s*\d+\.\s|\n\s*[-•]\s)",
    re.IGNORECASE,
)
_MAX_CHARS = 500
_MAX_SENTENCES = 3

_model = None
_tokenizer = None


def _remove_repetition(text: str) -> str:
    """Cut at the first immediately repeated 3–8 word phrase (model looping).

    Single repeated words ('धीरे धीरे', 'very very') are normal language and kept.
    """
    toks = text.split()
    for n in range(8, 2, -1):
        for i in range(len(toks) - 2 * n + 1):
            if toks[i:i + n] == toks[i + n:i + 2 * n]:
                return " ".join(toks[:i + n]).rstrip(" ,;:।")
    return text


def limit_sentences(text: str, max_sentences: int = _MAX_SENTENCES,
                    max_chars: int = _MAX_CHARS) -> str:
    sentences = _SENTENCE_BOUNDARY.split(text.strip())
    out = " ".join(sentences[:max_sentences]).strip()
    if len(out) > max_chars:
        cut = out[:max_chars]
        ends = [m.end() for m in re.finditer(r"[.!?।](?=\s|$)", cut)]
        out = cut[:ends[-1]] if ends else cut
    return out.strip()


def clean_model_output(text: str) -> str:
    for marker in LLM_NOISE_MARKERS + SCRAPE_MARKERS:
        idx = text.find(marker)
        if idx != -1:
            text = text[:idx]
    m = _FOREIGN_SCRIPT_RE.search(text)
    if m:
        text = text[:m.start()]
    h = _HALLUCINATION_MARKERS.search(text)
    if h and h.start() > 40:
        text = text[:h.start()]
    return limit_sentences(_remove_repetition(text.strip(" \n\t,;:")))


def is_degenerate(raw: str) -> bool:
    t = (raw or "").strip()
    if len(t) < 20:
        return True
    if any(m in t for m in LLM_NOISE_MARKERS + SCRAPE_MARKERS):
        return True
    return len(_remove_repetition(t)) < 0.7 * len(t)


def extractive_answer(fact: str) -> str:
    """A retrieved fact, trimmed to a voice-friendly length. No content heuristics."""
    return limit_sentences(fact)


def load_model():
    global _model, _tokenizer
    if _model is None:
        from mlx_lm import load
        _model, _tokenizer = load(resolve_mlx_model())
    return _model, _tokenizer


def generate(question: str, context: str = "", history: list | None = None,
             fallback_fact: str | None = None) -> str:
    """Rephrase ``context`` as an answer to ``question``; fall back to the fact on failure."""
    try:
        from mlx_lm import generate as mlx_generate
        from mlx_lm.sample_utils import make_sampler
        model, tokenizer = load_model()
    except Exception:
        return extractive_answer(fallback_fact or context)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for turn in (history or [])[-MAX_HISTORY_TURNS:]:
        messages.append({"role": "user", "content": turn["user"]})
        messages.append({"role": "assistant", "content": turn["assistant"]})
    messages.append({"role": "user", "content": (
        f"Reference:\n{context}\n\nQuestion: {question}\n\n"
        "Answer ONLY using the reference above. Be direct and brief."
    ) if context else question})

    prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    response = mlx_generate(model, tokenizer, prompt=prompt, max_tokens=LLM_MAX_TOKENS,
                            sampler=make_sampler(temp=LLM_TEMPERATURE), verbose=False)
    if fallback_fact and is_degenerate(response):
        return extractive_answer(fallback_fact)
    answer = clean_model_output(response)
    if fallback_fact and len(answer) < 25:
        return extractive_answer(fallback_fact)
    return answer


# Backwards-compatible names
_is_degenerate = is_degenerate
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
