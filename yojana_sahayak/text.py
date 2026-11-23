"""
Script-aware text utilities shared by every stage.

Python's ``\\b`` / ``\\w`` treat Devanagari vowel signs (matras) as non-word
characters, so regex word boundaries silently break inside Hindi words.
Everything here works on explicit tokens instead.
"""

from __future__ import annotations

import re
import unicodedata

# A "word" character: ASCII alnum or any Devanagari letter/sign/digit
# (U+0900–U+097F) except the danda punctuation marks । (0964) and ॥ (0965).
_WORD = r"A-Za-z0-9ऀ-ॣ०-ॿ"
_TOKEN_RE = re.compile(rf"[{_WORD}]+|[^{_WORD}]+")
_WORD_RE = re.compile(rf"[{_WORD}]+")
_DEVANAGARI_RE = re.compile(r"[ऀ-ॿ]")
_LATIN_RE = re.compile(r"[A-Za-z]")

# Hindi function words written in Roman script → Hinglish. Only grammar words,
# never nouns like scheme names ("kisan", "yojana") that English speakers use
# too, and never words that are also English ("me", "main", "ham", "ya").
_HINGLISH_MARKERS = frozenset("""
hai hain ka ki ke ko se mein mujhe mera meri mere hum aap kya kaise kaun kab kahan
kitna kitne kitni kyu kyun liye chahiye milega milegi milta milti batao bataye
bataiye karna karein kare karo sakta sakti sakte hoon hun tha thi nahi nahin aur bhi
wala wali raha rahi rahe hota hoti iske iska iski uske koi kuch
naya nayi purana byaj dar jude judna judein umar umra beti beta ladki ladka gaon
paisa paise karu karun lena dena wale walon honi hona hoga hogi par mila kab
""".split())
# "me" is Hinglish ("PM Kisan me…") except as an English object pronoun.
_ENGLISH_BEFORE_ME = frozenset("help tell give show let for to send call email about with".split())
_ENGLISH_MARKERS = frozenset("""
the is are was what how who whom which when where why do does did i my me for of to
can could should and in on a an under about get give tell please with from this that
""".split())


def normalize(text: str) -> str:
    """NFC-normalise and lower-case (Latin only; Devanagari has no case)."""
    return unicodedata.normalize("NFC", text or "").lower()


def strip_nukta(text: str) -> str:
    """Remove the nukta sign so 'ज़रूरी' and 'जरूरी' compare equal."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", text).replace("़", ""))


def words(text: str) -> list[str]:
    """Lower-cased word tokens (Latin + Devanagari), nukta-insensitive."""
    return _WORD_RE.findall(strip_nukta(normalize(text)))


def tokens_with_separators(text: str) -> list[str]:
    """Alternating word / separator chunks; ''.join(result) == text."""
    return _TOKEN_RE.findall(text or "")


def is_word(chunk: str) -> bool:
    return bool(_WORD_RE.fullmatch(chunk))


def find_phrase(haystack: list[str], needle: list[str], start: int = 0) -> int:
    """Index of the first occurrence of token list ``needle`` in ``haystack``."""
    n = len(needle)
    if not n:
        return -1
    for i in range(start, len(haystack) - n + 1):
        if haystack[i:i + n] == needle:
            return i
    return -1


def contains_phrase(haystack: list[str], phrase: str) -> bool:
    return find_phrase(haystack, words(phrase)) != -1


def detect_language(text: str) -> str:
    """'hi' (Devanagari), 'hinglish' (Roman Hindi) or 'en'."""
    dev = len(_DEVANAGARI_RE.findall(text or ""))
    lat = len(_LATIN_RE.findall(text or ""))
    if dev and dev >= 0.3 * (dev + lat):
        return "hi"
    toks = words(text)
    hinglish = sum(t in _HINGLISH_MARKERS for t in toks)
    english = sum(t in _ENGLISH_MARKERS and t != "me" for t in toks)
    for i, t in enumerate(toks):
        if t == "me":
            if i > 0 and toks[i - 1] in _ENGLISH_BEFORE_ME:
                english += 1
            else:
                hinglish += 1
    return "hinglish" if hinglish > english else "en"


def answer_language(query_lang: str, preference: str = "auto") -> str:
    """Output language ('hi' or 'en') for a query language and a UI preference."""
    if preference in ("hi", "en"):
        return preference
    return "en" if query_lang == "en" else "hi"
