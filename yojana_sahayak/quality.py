"""
Data-quality rules shared by the retriever (index-time gate) and the curation
pipeline. Each check returns a reject *reason* so both can publish a report of
what was dropped and why.
"""

from __future__ import annotations

import re

from yojana_sahayak.config import SCRAPE_MARKERS

_MOJIBAKE = {
    "â‚¹": "₹", "â€œ": '"', "â€\x9d": '"', "â€™": "'", "â€˜": "'",
    "â€“": "–", "â€”": "—", "â€¦": "…", "â€": '"', "Â": "",
}

# "<echoed FAQ question>?<real answer>" at the start of scraped answers.
_ECHO_QUESTION = re.compile(r"^[^?]{0,80}\?\s*")
# Two words glued together by the scraper: "schemeUnder", "NowCheck".
_GLUED = re.compile(r"[a-z]{3,}[A-Z][a-z]{2,}")
_SENTENCE_END = re.compile(r"[.!?।)]\s*$")
_LAST_SENTENCE_END = re.compile(r"^(.*[.!?।])(?:\s|$)", re.DOTALL)
_FAQ_VERDICT = re.compile(r"^(no|yes|nope|yeah)\b[,.!]?", re.IGNORECASE)
# Page chrome and contact blocks that leak into scraped fields.
_UI_FRAGMENT = re.compile(
    r"\bbutton\b|\bStep\s*0\d|Appellate Authority|\bTel:|\bFax:|Click on|Page No\.|"
    r"Create a Username|ï»¿", re.IGNORECASE)

_TEMPLATE_PREFIXES = (
    "here are the eligibility conditions for",
    "to be eligible for", "eligibility for",
    "if eligible, you will receive under", "if eligible, you will receive",
    "you can apply for", "to apply for", "under",
)

MIN_FACT_CHARS = 60
MAX_FACT_CHARS = 600


def fix_mojibake(text: str) -> str:
    for bad, good in _MOJIBAKE.items():
        text = text.replace(bad, good)
    return text


def normalize_scheme_name(name: str) -> str:
    """Canonical key for a scheme name (case, spacing, punctuation, mojibake)."""
    n = fix_mojibake(name).casefold()
    n = re.sub(r"[^\wऀ-ॿ]+", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def valid_scheme_name(name: str) -> bool:
    n = name.strip()
    return bool(n) and len(n) <= 160 and "?" not in n and "Are you" not in n


def strip_echo_question(text: str) -> str:
    m = _ECHO_QUESTION.match(text)
    if m and len(text) - m.end() >= 40:
        return text[m.end():].strip()
    return text


def is_stub(answer: str, scheme: str) -> bool:
    """Template prefix with no real content, e.g. 'To be eligible for X:'."""
    norm = re.sub(r"\s+", " ", fix_mojibake(answer).casefold()).strip()
    sch = re.sub(r"\s+", " ", fix_mojibake(scheme).casefold()).strip()
    if sch:
        norm = norm.replace(sch, " ")
    norm = norm.strip(" :.-")
    for pre in _TEMPLATE_PREFIXES:
        if norm.startswith(pre):
            norm = norm[len(pre):]
            break
    residual = re.sub(r"[^a-z0-9ऀ-ॿ]+", "", norm)
    return len(residual) < 18


def trim_to_sentence(text: str) -> str:
    """Cut a trailing partial sentence; '' if there is no complete sentence."""
    text = text.strip()
    if _SENTENCE_END.search(text):
        return text
    m = _LAST_SENTENCE_END.match(text)
    return m.group(1).strip() if m else ""


def clean_fact(answer: str, scheme: str) -> tuple[str, str]:
    """Clean a scraped answer. Returns (clean_text, '') or ('', reject_reason)."""
    if not answer or not answer.strip():
        return "", "empty"
    text = fix_mojibake(answer).strip()
    if any(m in text for m in SCRAPE_MARKERS):
        return "", "scrape_marker"
    text = strip_echo_question(text)
    text = re.sub(r"\s+", " ", text)
    if "?" in text:
        return "", "faq_fragment"
    if _FAQ_VERDICT.match(text):
        return "", "faq_yes_no"
    if _GLUED.search(text):
        return "", "glued_words"
    if _UI_FRAGMENT.search(text):
        return "", "ui_fragment"
    first = text.lstrip("\"'(“")[:1]
    if first and (first.isdigit() or (first.isalpha() and first.islower())):
        return "", "starts_mid_sentence"
    if is_stub(text, scheme):
        return "", "template_stub"
    # Template prefix whose scheme name ran past the truncated record name:
    # "Here are the eligibility conditions for <long name>: <content>".
    low = text.casefold()
    if any(low.startswith(p) for p in _TEMPLATE_PREFIXES):
        tail = text.split(":", 1)[1].strip() if ":" in text else ""
        if len(tail) < MIN_FACT_CHARS:
            return "", "template_stub"
        text = tail
    text = trim_to_sentence(text[:MAX_FACT_CHARS])
    if not text:
        return "", "no_complete_sentence"
    if len(text.replace(scheme, "").strip()) < MIN_FACT_CHARS:
        return "", "too_short"
    return text, ""
