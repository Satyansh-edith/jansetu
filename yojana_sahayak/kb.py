"""
Curated scheme knowledge base (data/schemes_kb.json).

The KB is the authoritative source for the major central schemes: every scheme
has all four fields in Hindi (Devanagari) and English, a source URL, a helpline
and an as-of date. Lookups here are deterministic — no embeddings — so named
scheme questions are answered exactly and instantly.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from yojana_sahayak.config import KB_PATH
from yojana_sahayak.text import find_phrase, words

FIELDS = ("description", "eligibility", "benefits", "application_process")

FIELD_LABELS = {
    "description": {"en": "About", "hi": "योजना क्या है"},
    "eligibility": {"en": "Who is eligible", "hi": "कौन पात्र है"},
    "benefits": {"en": "Benefits", "hi": "क्या मिलता है"},
    "application_process": {"en": "How to apply", "hi": "आवेदन कैसे करें"},
}


@dataclass
class Scheme:
    id: str
    name: dict
    aliases: list[str]
    fields: dict
    summary: dict
    source_url: str
    helpline: str | None = None
    audience: list[str] = field(default_factory=list)
    needs: list[str] = field(default_factory=list)
    min_age: int | None = None
    max_age: int | None = None
    gender: str = "any"
    review: list[str] = field(default_factory=list)
    requires: list[str] = field(default_factory=list)   # user must be one of these
    level: str = "central"
    states: list[str] = field(default_factory=list)
    checked: str | None = None
    sources: list[str] = field(default_factory=list)
    application_url: str | None = None
    review_note: dict = field(default_factory=dict)

    def text(self, field_name: str, lang: str) -> str:
        entry = self.fields.get(field_name) or {}
        return entry.get(lang) or entry.get("en", "")

    def title(self, lang: str) -> str:
        return self.name.get(lang) or self.name["en"]


@dataclass
class KnowledgeBase:
    version: str
    as_of: str
    schemes: list[Scheme]

    def get(self, scheme_id: str) -> Scheme | None:
        return next((s for s in self.schemes if s.id == scheme_id), None)


@lru_cache(maxsize=4)
def load_kb(path: str = KB_PATH) -> KnowledgeBase:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    schemes = []
    seen = set()
    for s in raw["schemes"]:
        from yojana_sahayak.locations import STATES
        if s["id"] in seen:
            raise ValueError(f"Duplicate KB scheme id: {s['id']}")
        seen.add(s["id"])
        level, states = s.get("level", "central"), s.get("states", [])
        if level not in {"central", "state"} or (level == "state" and not states):
            raise ValueError(f"Invalid jurisdiction for {s['id']}")
        if any(state not in STATES for state in states) or (level == "central" and states):
            raise ValueError(f"Invalid states for {s['id']}")
        missing = [f for f in FIELDS if f not in s["fields"]]
        if missing:
            raise ValueError(f"KB scheme {s['id']} missing fields {missing}")
        schemes.append(Scheme(
            id=s["id"], name=s["name"], aliases=s["aliases"], fields=s["fields"],
            summary=s["summary"], source_url=s["source_url"], helpline=s.get("helpline"),
            audience=s.get("audience", []), needs=s.get("needs", []),
            min_age=s.get("min_age"), max_age=s.get("max_age"),
            gender=s.get("gender", "any"), review=s.get("review", []),
            requires=s.get("requires", []),
            level=level, states=states, checked=s.get("checked"),
            sources=s.get("sources", [s["source_url"]]), application_url=s.get("application_url"),
            review_note=s.get("review_note", {}),
        ))
    return KnowledgeBase(version=raw["version"], as_of=raw["as_of"], schemes=schemes)


# ── Scheme name resolution ────────────────────────────────────────────────────

_URBAN_CUES = ("shahar", "shahri", "shehar", "city", "urban", "nagar", "town",
               "शहर", "शहरी", "नगर", "कस्बा")
_RURAL_CUES = ("gaon", "gaanv", "gramin", "village", "rural", "dehat",
               "गांव", "गाँव", "ग्रामीण", "देहात")


@lru_cache(maxsize=1)
def _alias_index() -> list[tuple[list[str], str]]:
    """(alias tokens, scheme id), longest aliases first."""
    out = []
    for s in load_kb().schemes:
        for alias in set(s.aliases) | {s.name["en"], s.name["hi"]}:
            toks = words(alias)
            if toks:
                out.append((toks, s.id))
    out.sort(key=lambda x: -len(x[0]))
    return out


def find_schemes(text: str) -> list[Scheme]:
    """All KB schemes named in ``text``, in order of first mention.

    Matching is on whole tokens (so 'mudra' never fires inside another word),
    and a shorter alias inside a longer matched alias is ignored
    ('pm awas gramin' → only PMAY-G, not both PMAY variants).
    """
    toks = words(text)
    if not toks:
        return []
    matches: list[tuple[int, int, str]] = []  # (start, end, scheme_id)
    for alias_toks, sid in _alias_index():
        i = find_phrase(toks, alias_toks)
        while i != -1:
            matches.append((i, i + len(alias_toks), sid))
            i = find_phrase(toks, alias_toks, i + 1)
    # Drop matches strictly contained in a longer match of a different span.
    kept = [m for m in matches
            if not any(o[0] <= m[0] and m[1] <= o[1] and (o[1] - o[0]) > (m[1] - m[0])
                       for o in matches)]
    kept.sort(key=lambda m: m[0])

    kb = load_kb()
    ids: list[str] = []
    for _, _, sid in kept:
        if sid not in ids:
            ids.append(sid)

    # Generic "PM Awas" names both variants — narrow by rural/urban cues.
    if "pmay-g" in ids and "pmay-u" in ids:
        urban = any(c in toks for c in words(" ".join(_URBAN_CUES)))
        rural = any(c in toks for c in words(" ".join(_RURAL_CUES)))
        if urban and not rural:
            ids.remove("pmay-g")
        elif rural and not urban:
            ids.remove("pmay-u")
    return [kb.get(i) for i in ids]


# ── Field intent ──────────────────────────────────────────────────────────────

# (phrase, weight). Multi-word phrases outrank single words so "kaise milega"
# (how to get) beats "milega" (will get) and "kaun apply kar sakta" (who can
# apply) beats "apply".
_FIELD_KEYWORDS: dict[str, list[tuple[str, float]]] = {
    "eligibility": [
        ("eligible", 2), ("eligibility", 2), ("qualify", 2), ("criteria", 2),
        ("who can", 2), ("who is", 1), ("can i", 1), ("am i", 1), ("kaun", 1),
        ("patra", 2), ("patrata", 2), ("paatrata", 2), ("condition", 1), ("conditions", 1),
        ("shart", 1), ("sharten", 1), ("kya main", 1), ("apply kar sakta", 3),
        ("apply kar sakte", 3), ("apply kar sakti", 3), ("who can apply", 3),
        ("can apply", 2), ("age limit", 3), ("umar", 2), ("income limit", 3), ("limit", 1),
        ("can a", 1), ("can an", 1), ("free for", 1), ("year old", 1), ("seema", 1),
        ("wale ko", 2), ("walon ko", 2), ("honi chahiye", 2), ("hona chahiye", 2), ("age", 2), ("umra", 2),
        ("पात्र", 2), ("पात्रता", 2), ("कौन", 1), ("एलिजिबल", 2), ("योग्यता", 2),
        ("शर्त", 1), ("शर्तें", 1), ("क्या मैं", 1), ("आवेदन कर सकता", 3),
        ("आवेदन कर सकते", 3), ("आवेदन कर सकती", 3), ("अप्लाई कर सकता", 3),
        ("उम्र", 2), ("सीमा", 1), ("वाले को", 2), ("वालों को", 2), ("होनी चाहिए", 2), ("उम्र सीमा", 3), ("आय सीमा", 3),
    ],
    "benefits": [
        ("benefit", 2), ("benefits", 2), ("how much", 2), ("amount", 2), ("money", 1),
        ("paisa", 1), ("paise", 1), ("rupaye", 1), ("rupees", 1), ("rupay", 1),
        ("kitna", 2), ("kitne", 2), ("kitni", 2), ("fayda", 2), ("fayde", 2),
        ("labh", 2), ("milega", 1), ("milegi", 1), ("milta", 1), ("milti", 1),
        ("subsidy", 2), ("installment", 1), ("instalment", 1), ("kist", 1),
        ("what do i get", 2), ("what will i get", 2), ("kya milta", 2), ("kya milega", 2),
        ("cover", 1), ("coverage", 1), ("interest rate", 2), ("interest", 2), ("byaj", 2),
        ("maturity", 2), ("returns", 2), ("overdraft", 2), ("premium", 2),
        ("लाभ", 2), ("फायदा", 2), ("फायदे", 2), ("कितना", 2), ("कितने", 2),
        ("कितनी", 2), ("पैसा", 1), ("पैसे", 1), ("रुपये", 1), ("राशि", 1),
        ("मिलेगा", 1), ("मिलेगी", 1), ("मिलता", 1), ("मिलती", 1), ("किस्त", 1),
        ("सब्सिडी", 1), ("ब्याज", 2), ("प्रीमियम", 2), ("क्या मिलता", 2), ("क्या मिलेगा", 2),
    ],
    "application_process": [
        ("apply", 1), ("application", 2), ("aavedan", 2), ("avedan", 2),
        ("register", 2), ("registration", 2), ("how to apply", 3), ("how do i apply", 3),
        ("how can i apply", 3), ("how to get", 2), ("form", 1), ("documents", 2),
        ("document", 2), ("kagaz", 2), ("kagaj", 2), ("papers", 1), ("kaise", 1),
        ("kaise kare", 2), ("kaise karein", 2), ("kaise banaye", 3), ("kaise banega", 3),
        ("kaise banwaye", 3), ("kaise milega", 3), ("kaise milegi", 3), ("kaise bhare", 2),
        ("kahan", 1), ("kaha", 1), ("where", 1), ("process", 1), ("procedure", 1),
        ("enrol", 2), ("enroll", 2), ("claim", 2), ("how to", 1), ("join", 1), ("jude", 2),
        ("judna", 2), ("judein", 2), ("list", 1), ("status", 2), ("ekyc", 1), ("e kyc", 1), ("helpline", 1),
        ("आवेदन", 2), ("अप्लाई", 1), ("पंजीकरण", 2), ("रजिस्ट्रेशन", 2), ("फॉर्म", 1),
        ("कागज", 2), ("कागजात", 2), ("दस्तावेज", 2), ("डॉक्यूमेंट्स", 2),
        ("डॉक्यूमेंट", 2), ("कैसे", 1), ("कैसे करें", 2), ("कैसे बनवाएं", 3),
        ("कैसे बनाएं", 3), ("कैसे बनेगा", 3), ("कैसे मिलेगा", 3), ("कैसे मिलेगी", 3),
        ("कहां", 1), ("कहाँ", 1), ("प्रक्रिया", 1), ("जुड़ें", 2), ("सूची", 1), ("क्लेम", 2),
    ],
    "description": [
        # Weak on purpose: "what is the subsidy…" must resolve to benefits.
        ("what is", 1), ("kya hai", 1), ("kya hota", 1), ("tell me about", 2),
        ("about", 1), ("explain", 1), ("details", 1), ("jankari", 1),
        ("क्या है", 1), ("क्या होता", 1), ("बारे में", 1), ("जानकारी", 1),
    ],
}
# Tie-break order when two fields score the same.
_FIELD_PRIORITY = ("eligibility", "benefits", "application_process", "description")

_COMPILED_KEYWORDS = {
    f: [(words(p), w) for p, w in kws] for f, kws in _FIELD_KEYWORDS.items()
}


def detect_field(text: str) -> str:
    """Which scheme field the query asks about ('' if none is clear)."""
    toks = words(text)
    scores = {f: 0.0 for f in _FIELD_PRIORITY}
    for f, kws in _COMPILED_KEYWORDS.items():
        for kw_toks, w in kws:
            if find_phrase(toks, kw_toks) != -1:
                scores[f] += w
    best = max(_FIELD_PRIORITY, key=lambda f: (scores[f], -_FIELD_PRIORITY.index(f)))
    if scores[best] > 0:
        return best
    # "अटल पेंशन में 5000 पेंशन" — an amount with no other cue asks about benefits.
    if "₹" in text or any(t.isdigit() and len(t) >= 3 for t in toks):
        return "benefits"
    return ""
