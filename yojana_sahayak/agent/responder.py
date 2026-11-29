"""
Query routing and answer selection.

Decision order for a (rewritten) query:

1. **greeting / thanks** — only if *nothing substantive* remains after removing
   greeting words ("Hello, PM Kisan ka paisa?" is a scheme question).
2. **named scheme(s)** — deterministic KB lookup by alias. One scheme →
   answer the asked field; several → side-by-side comparison.
3. **follow-up** — no scheme named, but the user continues the previous topic
   ("aur iske documents?", "kitna milega?") → reuse the last scheme.
4. **discovery** — the user describes themselves or a need ("main vidhwa hoon",
   "ghar ke liye madad") → ranked list of matching schemes.
5. **semantic search** over KB + long tail, with script-aware thresholds.
6. **clarify** if the query is about schemes but unclear, else **out of domain**.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dc_field

from yojana_sahayak.agent import answer as A
from yojana_sahayak.agent.discovery import Profile, match_schemes, profile_from_text
from yojana_sahayak.config import (
    CLARIFY_MIN, MAX_COMPARE_SCHEMES, MAX_DISCOVERY_RESULTS, MAX_HISTORY_TURNS,
    RELEVANCE_MIN_DEVANAGARI, RELEVANCE_MIN_LATIN, USE_LLM_GENERATION,
)
from yojana_sahayak.kb import detect_field, find_schemes, load_kb
from yojana_sahayak.text import answer_language, detect_language, words

GREETING = "greeting"
THANKS = "thanks"
SCHEME = "scheme"
COMPARE = "compare"
FOLLOWUP = "followup"
DISCOVERY = "discovery"
LONGTAIL = "longtail"
CLARIFY = "clarify"
OUT_OF_DOMAIN = "out_of_domain"
EMPTY = "empty"

_GREET = set(words("""
hi hii hiii hello helo hello hey heyy namaste namaskar namaskaar pranam salaam salam
hola yo greetings नमस्ते नमस्कार प्रणाम राम good morning afternoon evening
"""))
_THANK = set(words("thanks thank thankyou thx shukriya dhanyavaad dhanyawad dhanyavad धन्यवाद शुक्रिया"))
_FILLER = set(words("""
ji sir madam mam bhai didi bhaiya there you ok okay please pls so very much a lot bahut
dear friend जी सर भाई दीदी भैया बहुत
"""))
_META = {" ".join(words(p)) for p in [
    "who are you", "what are you", "what can you do", "how do you work", "how can you help",
    "help", "help me", "madad", "madad karo", "madad kijiye", "aap kaun ho", "aap kaun hain",
    "tum kaun ho", "kya kar sakte ho", "aap kya kar sakte ho", "aap kya kar sakte hain",
    "kaise ho", "aap kaise ho", "aap kaise hain", "kya haal hai", "how are you",
    "आप कौन हैं", "आप कौन हो", "तुम कौन हो", "मदद", "मदद करो", "मदद कीजिए", "आप क्या कर सकते हैं",
    "आप कैसे हैं", "क्या हाल है",
]}
# Pronouns that refer back to the previous turn's scheme. Deliberately NOT
# generic words like "liye", "aur", "and", "the" — those occur everywhere.
_REFERS_BACK = set(words("""
iske iska iski isme ismein isse iskey uske uska uski usme usmein usse wahi
it its this that same इसके इसका इसकी इसमें इससे उसके उसका उसकी उसमें उससे वही
"""))
_SHORT_FOLLOWUP_MAX_WORDS = 7
# Words that mark a query as being about government schemes at all.
_DOMAIN = set(words("""
yojana yojna scheme schemes sarkari sarkar government govt subsidy pension loan scholarship
ration bima insurance card benefit benefits eligibility eligible apply application labh
yojanaon yojnaye yojanayen madad sahayata
योजना योजनाओं योजनाएं सरकारी सरकार पेंशन लोन छात्रवृत्ति राशन बीमा सब्सिडी कार्ड आवेदन लाभ
पात्रता सहायता मदद
"""))


@dataclass
class ConversationState:
    """Per-user conversation memory (one per browser session / CLI loop)."""
    last_scheme_ids: list[str] = dc_field(default_factory=list)
    last_field: str = ""
    turns: list[tuple[str, str]] = dc_field(default_factory=list)
    profile: Profile = dc_field(default_factory=Profile)
    discovery_scheme_ids: list[str] = dc_field(default_factory=list)

    def remember(self, query: str, reply: str, scheme_ids: list[str], fld: str) -> None:
        if scheme_ids:
            self.last_scheme_ids = list(scheme_ids)
            self.last_field = fld
        self.turns.append((query, reply))
        self.turns = self.turns[-MAX_HISTORY_TURNS:]

    def reset(self) -> None:
        self.last_scheme_ids, self.last_field, self.turns = [], "", []
        self.profile = Profile()
        self.discovery_scheme_ids = []


@dataclass
class Response:
    intent: str
    lang: str
    display: str
    speech: str
    schemes: list[str] = dc_field(default_factory=list)
    field: str = ""
    sources: list[dict] = dc_field(default_factory=list)
    suggestions: list[str] = dc_field(default_factory=list)
    retrieval: list[dict] = dc_field(default_factory=list)


def greeting_kind(query: str) -> str:
    """GREETING / THANKS if the message is only a greeting or meta question, else ''."""
    toks = words(query)
    if not toks:
        return ""
    has_thanks = any(t in _THANK for t in toks)
    has_greet = any(t in _GREET for t in toks)
    residue = [t for t in toks if t not in _GREET and t not in _THANK and t not in _FILLER]
    if not residue:
        return THANKS if has_thanks and not has_greet else GREETING
    no_greet = [t for t in toks if t not in _GREET and t not in _THANK]
    if " ".join(residue) in _META or " ".join(no_greet) in _META:
        return GREETING
    return ""


def refers_back(query: str, state: ConversationState | None) -> bool:
    """'aur iske documents?' / 'what about its benefits' — explicit reference."""
    if not state or not state.last_scheme_ids:
        return False
    toks = words(query)
    return 0 < len(toks) <= 12 and any(t in _REFERS_BACK for t in toks)


def short_field_followup(query: str, state: ConversationState | None, fld: str) -> bool:
    """'kitna milega?' / 'documents?' — a bare field question right after a scheme answer."""
    # "description" is excluded: "what is X" with an unknown X is a new topic.
    if not state or not state.last_scheme_ids or fld in ("", "description"):
        return False
    return 0 < len(words(query)) <= _SHORT_FOLLOWUP_MAX_WORDS


def has_domain_words(query: str) -> bool:
    return any(t in _DOMAIN for t in words(query))


def _kb_sources(schemes, fld: str) -> list[dict]:
    as_of = load_kb().as_of
    return [{"scheme": s.title("en"), "scheme_id": s.id, "field": fld or "description",
             "url": s.source_url, "as_of": as_of, "kind": "kb", "helpline": s.helpline,
             "level": s.level, "states": s.states, "checked": s.checked}
            for s in schemes]


def _scheme_response(intent: str, schemes, fld: str, lang: str) -> Response:
    if len(schemes) == 1:
        display, speech = A.scheme_answer(schemes[0], fld, lang)
        suggestions = A.suggestions_for(schemes[0], lang, exclude=fld or "description")
    else:
        display, speech = A.compare_answer(schemes, fld, lang)
        suggestions = [q for s in schemes for q in A.suggestions_for(s, lang)[:1]]
    return Response(intent=intent, lang=lang, display=display, speech=speech,
                    schemes=[s.id for s in schemes], field=fld,
                    sources=_kb_sources(schemes, fld), suggestions=suggestions)


def discover(profile: Profile, lang: str, state: ConversationState | None = None) -> Response:
    """One discovery path for chat and the form, with session-scoped profile memory."""
    matches = match_schemes(profile, limit=MAX_DISCOVERY_RESULTS)
    if state is not None:
        state.profile = profile
        state.discovery_scheme_ids = [m.scheme.id for m in matches]
        state.last_scheme_ids, state.last_field = [], ""
    if not matches:
        message = ("इस जानकारी से मेरी सूची में कोई योजना नहीं मिली। अपनी जानकारी बदलें या myscheme.gov.in पर खोजें।"
                   if lang == "hi" else
                   "No scheme in my list matches these details. Update your profile or search myscheme.gov.in.")
        return Response(DISCOVERY, lang, A.profile_summary(profile, lang) + "\n\n" + message, message)
    display, speech = A.discovery_answer(matches, lang)
    covered_states = {s for record in load_kb().schemes for s in record.states}
    if not profile.state:
        display += ("\n\nराज्य योजनाएं भी देखने के लिए अपना राज्य बताएं।" if lang == "hi" else
                    "\n\nTell me your state to include the state schemes in this catalogue.")
    elif profile.state not in covered_states:
        display += ("\n\nआपके राज्य की योजनाएं अभी इस सूची में नहीं हैं; ऊपर केंद्र की योजनाएं हैं।" if lang == "hi" else
                    "\n\nThis catalogue does not yet cover your state's schemes; these are central schemes.")
    return Response(DISCOVERY, lang, A.profile_summary(profile, lang) + "\n\n" + display, speech,
                    schemes=[m.scheme.id for m in matches],
                    sources=_kb_sources([m.scheme for m in matches], ""),
                    suggestions=[A.suggestions_for(m.scheme, lang)[0] for m in matches[:3]])


def respond(query: str, retriever, state: ConversationState | None = None,
            lang_pref: str = "auto") -> Response:
    """Route ``query`` and build the response. ``retriever`` is only used when needed."""
    query = (query or "").strip()
    q_lang = detect_language(query)
    lang = answer_language(q_lang, lang_pref)
    if not query:
        return Response(EMPTY, lang, A.EMPTY[lang], A.EMPTY[lang])

    command = " ".join(words(query))
    if command in {"reset profile", "clear profile", "new conversation", "मेरी जानकारी मिटाएं"}:
        if state is not None:
            state.reset()
        message = "आपकी जानकारी मिटा दी गई है।" if lang == "hi" else "Your session profile has been cleared."
        return Response(CLARIFY, lang, message, message)
    if command in {"my profile", "show my profile", "मेरी जानकारी", "mera profile"}:
        message = A.profile_summary(state.profile if state else Profile(), lang)
        return Response(CLARIFY, lang, message, message)

    kind = greeting_kind(query)
    if kind:
        text = (A.THANKS if kind == THANKS else A.GREETING)[lang]
        return Response(kind, lang, text, text)

    fld = detect_field(query)
    named = find_schemes(query)
    if named:
        named = named[:MAX_COMPARE_SCHEMES]
        return _scheme_response(COMPARE if len(named) > 1 else SCHEME, named, fld, lang)

    def _followup() -> Response | None:
        kb = load_kb()
        schemes = [kb.get(i) for i in state.last_scheme_ids if kb.get(i)]
        return _scheme_response(FOLLOWUP, schemes, fld or state.last_field, lang) if schemes else None

    if state and state.discovery_scheme_ids and fld not in ("", "description"):
        if any(w in words(query) for w in _REFERS_BACK) or command in {"documents", "benefits", "eligibility", "how to apply"}:
            candidates = [load_kb().get(sid) for sid in state.discovery_scheme_ids]
            if len(candidates) == 1:
                return _scheme_response(FOLLOWUP, candidates, fld, lang)
            message = "किस योजना के बारे में जानना चाहते हैं?" if lang == "hi" else "Which scheme would you like to explore?"
            return Response(CLARIFY, lang, message, message,
                            suggestions=[A.suggestions_for(s, lang)[0] for s in candidates[:3]])

    if refers_back(query, state):
        resp = _followup()
        if resp:
            return resp

    profile = profile_from_text(query)
    if profile.is_empty() and short_field_followup(query, state, fld):
        resp = _followup()
        if resp:
            return resp

    if not profile.is_empty():
        profile = state.profile.merge(profile) if state is not None else profile
        return discover(profile, lang, state)

    # Semantic search over curated + long-tail facts.
    results = retriever.retrieve(query, top_k=3, field=fld)
    threshold = RELEVANCE_MIN_DEVANAGARI if q_lang == "hi" else RELEVANCE_MIN_LATIN
    top = results[0] if results else None
    if top and top["score"] >= threshold:
        if top["kind"] == "kb":
            scheme = load_kb().get(top["scheme_id"])
            resp = _scheme_response(SCHEME, [scheme], fld or top["field"], lang)
            resp.retrieval = results
            return resp
        display, speech = A.longtail_answer(top, fld, lang)
        if USE_LLM_GENERATION:
            from yojana_sahayak.llm.generator import generate
            phrased = generate(query, context=retriever.format_context(results[:1]),
                               fallback_fact=top["text"])
            display = display.replace(top["text"], phrased)
            speech = speech.replace(top["text"], phrased)
        return Response(
            LONGTAIL, lang, display, speech, field=top["field"],
            sources=[{"scheme": top["scheme"], "scheme_id": None, "field": top["field"],
                      "url": top["source_url"], "as_of": None, "kind": "longtail",
                      "score": top["score"]}],
            retrieval=results,
        )

    if has_domain_words(query) or (top and top["score"] >= CLARIFY_MIN and fld):
        return Response(CLARIFY, lang, A.CLARIFY[lang], A.CLARIFY[lang], retrieval=results)
    return Response(OUT_OF_DOMAIN, lang, A.OUT_OF_DOMAIN[lang], A.OUT_OF_DOMAIN[lang],
                    retrieval=results)
