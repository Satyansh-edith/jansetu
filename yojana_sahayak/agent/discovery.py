"""
Scheme discovery: "which schemes can I get?"

Most citizens don't know scheme names — they describe themselves ("I am a
widow", "main kisan hoon", "65 saal ka hoon") or a need ("ghar banana hai",
"loan chahiye"). This module turns that into a profile (who + needs + age +
gender) and ranks the curated KB schemes by structured match. It is
deterministic and explainable: each result carries the reasons it matched.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from yojana_sahayak.kb import Scheme, load_kb
from yojana_sahayak.locations import normalize_state, state_from_text
from yojana_sahayak.text import find_phrase, words

# Profile vocabulary (Roman + Devanagari). Keys are KB audience/need tags.
AUDIENCE_KEYWORDS: dict[str, list[str]] = {
    "farmer": ["farmer", "farmers", "kisan", "kisaan", "krishak", "kheti", "kheti karta",
               "agriculture", "किसान", "कृषक", "खेती", "किसानी"],
    "fisher": ["fisher", "fisherman", "fishermen", "fishing", "machhuara", "machuara",
               "machhli palan", "fish farming", "मछुआरा", "मछुआरे", "मछली पालन"],
    "livestock": ["animal husbandry", "pashupalan", "dairy", "cattle", "goat", "poultry",
                  "पशुपालन", "डेयरी", "पशु"],
    "woman": ["woman", "women", "mahila", "aurat", "lady", "housewife", "grihini",
              "महिला", "औरत", "गृहिणी", "स्त्री"],
    "girl_child": ["daughter", "girl child", "beti", "bitiya", "ladki", "betiyon", "betiyan",
                   "बेटी", "बिटिया", "बेटियों", "लड़की", "लड़कियों"],
    "senior": ["senior citizen", "old age", "elderly", "budhapa", "buzurg", "bujurg",
               "vridh", "बुज़ुर्ग", "बुजुर्ग", "वृद्ध", "बुढ़ापा", "बूढ़े", "वरिष्ठ नागरिक"],
    "widow": ["widow", "vidhwa", "vidhva", "vidhawa", "pati ki maut", "pati nahi",
              "विधवा", "पति की मृत्यु", "पति नहीं"],
    "disabled": ["disabled", "disability", "handicapped", "viklang", "divyang",
                 "विकलांग", "दिव्यांग", "विकलांगता"],
    # "padhai"/"study" are needs (education), not proof that the user is a student.
    "student": ["student", "students", "college student", "chhatra", "vidyarthi",
                "छात्र", "छात्रा", "विद्यार्थी"],
    "sc_st": ["sc", "st", "scheduled caste", "scheduled tribe", "dalit", "adivasi",
              "anusuchit", "एससी", "एसटी", "अनुसूचित", "दलित", "आदिवासी"],
    "street_vendor": ["street vendor", "vendor", "rehdi", "rehri", "thela", "thele",
                      "patri", "hawker", "रेहड़ी", "ठेला", "ठेले", "पटरी", "फेरीवाला"],
    "artisan": ["artisan", "karigar", "carpenter", "badhai", "lohar", "kumhar", "darzi",
                "tailor", "mochi", "nai", "barber", "sunar", "mistri", "कारीगर", "बढ़ई",
                "लोहार", "कुम्हार", "दर्ज़ी", "दर्जी", "मोची", "नाई", "सुनार", "राजमिस्त्री"],
    "rural_worker": ["labour", "labourer", "laborer", "mazdoor", "majdoor", "worker",
                     "daily wage", "majduri", "mazdoori", "मज़दूर", "मजदूर", "मज़दूरी", "मजदूरी"],
    "entrepreneur": ["business", "vyapar", "dukaan", "dukan", "shop", "startup",
                     "entrepreneur", "udyami", "व्यापार", "दुकान", "उद्यमी", "बिज़नेस", "धंधा"],
    "pregnant": ["pregnant", "pregnancy", "garbhvati", "garbhavati", "delivery", "maternity",
                 "गर्भवती", "प्रसव", "डिलीवरी"],
    "poor": ["poor", "garib", "gareeb", "bpl", "below poverty", "गरीब", "बीपीएल"],
    "youth": ["youth", "yuva", "unemployed", "berozgar", "naukri", "job", "युवा",
              "बेरोज़गार", "बेरोजगार", "नौकरी"],
    "urban": ["city", "shahar", "urban", "शहर", "शहरी"],
}
NEED_KEYWORDS: dict[str, list[str]] = {
    "income": ["income", "aay", "aamdani", "financial help", "arthik madad", "आय", "आमदनी", "आर्थिक मदद"],
    "health": ["health", "hospital", "treatment", "ilaj", "ilaaj", "bimari", "operation",
               "इलाज", "अस्पताल", "बीमारी", "स्वास्थ्य"],
    "housing": ["house", "home", "ghar", "makan", "awas", "pakka ghar", "घर", "मकान", "आवास", "पक्का घर"],
    "gas": ["gas", "lpg", "cylinder", "chulha", "गैस", "सिलेंडर", "चूल्हा"],
    "loan": ["loan", "credit", "karz", "karza", "rin", "लोन", "कर्ज़", "कर्ज", "ऋण"],
    "business": ["business", "vyapar", "dukaan", "shop", "व्यापार", "दुकान"],
    "savings": ["savings", "bachat", "save money", "बचत"],
    "pension": ["pension", "पेंशन"],
    "insurance": ["insurance", "bima", "beema", "बीमा"],
    "crop_insurance": ["crop insurance", "fasal bima", "fasal kharab", "फसल बीमा", "फ़सल बीमा", "फसल खराब"],
    "education": ["education", "padhai", "scholarship", "chhatravritti", "fees", "fee",
                  "शिक्षा", "पढ़ाई", "छात्रवृत्ति", "फीस"],
    "employment": ["employment", "work", "kaam", "rozgar", "naukri", "job", "रोज़गार", "रोजगार", "काम", "नौकरी"],
    "food": ["food", "ration", "anaj", "khana", "राशन", "अनाज", "खाना"],
    "electricity": ["electricity", "bijli", "solar", "बिजली", "सोलर"],
    "banking": ["bank account", "khata", "bank khata", "खाता", "बैंक खाता"],
    "skills": ["skill", "skills", "training", "hunar", "prashikshan", "कौशल", "प्रशिक्षण", "हुनर", "ट्रेनिंग"],
}
# Gender hints (only used to filter women-only schemes out for men).
_MALE = ["main ladka", "i am a man", "i am male", "purush", "पुरुष", "आदमी हूं", "आदमी हूँ"]
_FEMALE_IMPLIED = {"woman", "widow", "pregnant"}

_AGE_RE = re.compile(
    r"(\d{1,3})\s*(?:saal|sal|years?|yrs?|year old|varsh|वर्ष|साल|बरस)"
    r"|(?:age|umar|umra|उम्र|आयु)\s*(?:is|hai|है|:)?\s*(\d{1,3})",
    re.IGNORECASE,
)

AUDIENCE_LABELS = {
    "farmer": ("Farmer", "किसान"), "fisher": ("Fisher", "मछुआरा"),
    "livestock": ("Livestock / dairy", "पशुपालक"), "woman": ("Woman", "महिला"),
    "girl_child": ("Parent of a daughter", "बेटी के माता-पिता"),
    "senior": ("Senior citizen (60+)", "बुज़ुर्ग (60+)"), "widow": ("Widow", "विधवा"),
    "disabled": ("Person with disability", "दिव्यांग"), "student": ("Student", "छात्र"),
    "sc_st": ("SC / ST", "एससी / एसटी"), "street_vendor": ("Street vendor", "रेहड़ी-पटरी वाले"),
    "artisan": ("Artisan / craftsperson", "कारीगर"), "rural_worker": ("Labourer", "मज़दूर"),
    "entrepreneur": ("Small business", "छोटा व्यापार"), "pregnant": ("Pregnant / new mother", "गर्भवती / नई मां"),
    "poor": ("Poor / BPL family", "गरीब / बीपीएल परिवार"), "youth": ("Youth / job seeker", "युवा / नौकरी की तलाश"),
    "urban": ("Lives in a city", "शहर में रहते हैं"),
}
NEED_LABELS = {
    "income": ("Money support", "आर्थिक मदद"), "health": ("Medical treatment", "इलाज"),
    "housing": ("House", "घर"), "gas": ("Cooking gas", "रसोई गैस"), "loan": ("Loan", "लोन"),
    "savings": ("Savings", "बचत"), "pension": ("Pension", "पेंशन"), "insurance": ("Insurance", "बीमा"),
    "education": ("Education", "पढ़ाई"), "employment": ("Work / job", "काम / रोज़गार"),
    "food": ("Ration / food", "राशन"), "electricity": ("Electricity / solar", "बिजली / सोलर"),
    "banking": ("Bank account", "बैंक खाता"), "skills": ("Skill training", "कौशल प्रशिक्षण"),
    "crop_insurance": ("Crop insurance", "फ़सल बीमा"), "business": ("Business", "व्यापार"),
}


@dataclass
class Profile:
    audiences: set[str] = field(default_factory=set)
    needs: set[str] = field(default_factory=set)
    age: int | None = None
    gender: str = "any"   # "female", "male" or "any"
    excluded_audiences: set[str] = field(default_factory=set)
    excluded_needs: set[str] = field(default_factory=set)
    daughter_age: int | None = None
    state: str | None = None

    def is_empty(self) -> bool:
        return not (self.audiences or self.needs or self.age is not None or
                    self.gender != "any" or self.excluded_audiences or self.excluded_needs or
                    self.daughter_age is not None or self.state is not None)

    def merge(self, update: Profile) -> Profile:
        """Return a fresh profile; explicit denials remove previous facts."""
        p = Profile(
            audiences=(self.audiences | update.audiences) - update.excluded_audiences,
            needs=(self.needs | update.needs) - update.excluded_needs,
            age=update.age if update.age is not None else self.age,
            gender=update.gender if update.gender != "any" else self.gender,
            excluded_audiences=(self.excluded_audiences | update.excluded_audiences) - update.audiences,
            excluded_needs=(self.excluded_needs | update.excluded_needs) - update.needs,
            daughter_age=update.daughter_age if update.daughter_age is not None else self.daughter_age,
            state=update.state if update.state is not None else self.state,
        )
        if update.age is not None:
            p.audiences.discard("senior")
        if p.age is not None and p.age >= 60:
            p.audiences.add("senior")
        if update.gender == "male":
            p.audiences -= _FEMALE_IMPLIED
        if p.audiences & _FEMALE_IMPLIED:
            p.gender = "female"
        elif update.excluded_audiences & _FEMALE_IMPLIED and update.gender == "any":
            p.gender = "any"
        return p


_NEGATORS = set(words("not no never nahi nahin नहीं नही"))
_RELATIVES = set(words("daughter son mother father wife husband sister brother beti beta maa pita बेटी बेटा मां माता पिता पत्नी पति बहन भाई"))
_DAUGHTER = set(words("daughter beti बेटी बिटिया"))


def _signed_hits(toks, table):
    positive, negative = set(), set()
    for tag, kws in table.items():
        for kw in kws:
            needle = words(kw)
            start = find_phrase(toks, needle)
            while start != -1:
                before = toks[max(0, start - 3):start]
                after = toks[start + len(needle):start + len(needle) + 2]
                # English precedes the noun; Hindi/Hinglish also negates after it.
                before = [t for i, t in enumerate(before)
                          if not (t == "not" and before[i + 1:i + 2] == ["only"])]
                denied = bool(set(before) & _NEGATORS or set(after) & (_NEGATORS - {"not", "no", "never"}))
                (negative if denied else positive).add(tag)
                start = find_phrase(toks, needle, start + 1)
    return positive - negative, negative


def _hits(toks: list[str], table: dict[str, list[str]]) -> set[str]:
    out = set()
    for tag, kws in table.items():
        if any(find_phrase(toks, words(k)) != -1 for k in kws):
            out.add(tag)
    return out


def profile_from_text(text: str) -> Profile:
    toks = words(text)
    p = Profile(state=state_from_text(text))
    # Scope negation and ages to clauses, so a relative never changes the applicant's age.
    clauses = re.split(
        r"[,;.!?।]|\s+(?:and|but|aur|lekin|और|लेकिन)\s+"
        r"|\s+(?=(?:my|meri|mera|mere|मेरी|मेरा|मेरे)\s+"
        r"(?:daughter|son|mother|father|wife|husband|beti|beta|बेटी|बेटा|मां|पिता|पति|पत्नी))",
        text or "", flags=re.I)
    for clause in clauses:
        ct = words(clause)
        relatives = set(ct) & _RELATIVES
        aud, neg_aud = _signed_hits(ct, AUDIENCE_KEYWORDS)
        needs, neg_needs = _signed_hits(ct, NEED_KEYWORDS)
        # Lacking an account is a banking need, not a request to exclude banking.
        # Keep explicit "do not need/want" statements as exclusions.
        if "banking" in neg_needs:
            possession = set(words("have paas पास")) & set(ct)
            refusal = set(words("need want chahiye zarurat जरूरत ज़रूरत चाहिए")) & set(ct)
            if possession and not refusal:
                neg_needs.discard("banking")
                needs.add("banking")
        spouse_loss = "widow" in aud and relatives <= set(words("husband pati पति"))
        if relatives and not spouse_loss:
            aud &= {"girl_child"}
            neg_aud &= {"girl_child"}
        if not relatives:
            if "female" in ct and not _signed_hits(ct, {"female": ["female"]})[1]:
                p.gender = "female"
            elif any(find_phrase(ct, words(k)) != -1 for k in _MALE):
                p.gender = "male"
        p.audiences = (p.audiences | aud) - neg_aud
        p.excluded_audiences = (p.excluded_audiences | neg_aud) - aud
        p.needs = (p.needs | needs) - neg_needs
        p.excluded_needs = (p.excluded_needs | neg_needs) - needs
        for m in _AGE_RE.finditer(clause):
            age = int(m.group(1) or m.group(2))
            if not 0 <= age <= 120:
                continue
            if set(words(clause[max(0, m.start() - 10):m.start()])) & _NEGATORS:
                continue
            if relatives & _DAUGHTER:
                p.daughter_age = age
            elif not relatives:
                p.age = age
    if p.age is not None and p.age >= 60:
        p.audiences.add("senior")
    if p.audiences & _FEMALE_IMPLIED:
        p.gender = "female"
    # "sc"/"st" are also common English words in lowercase chat; require context.
    if "sc_st" in p.audiences and not ({"student", "entrepreneur"} & p.audiences or
                                       any(t in toks for t in ("caste", "tribe", "jati", "जाति"))):
        if not any(t in toks for t in words("scheduled anusuchit dalit adivasi अनुसूचित दलित आदिवासी")):
            p.audiences.discard("sc_st")
    return p


@dataclass
class Match:
    scheme: Scheme
    score: float
    reasons: list[str]
    missing: list[str] = field(default_factory=list)


def match_schemes(profile: Profile, limit: int = 5) -> list[Match]:
    """Rank KB schemes for a profile. Hard filters: age range and women-only."""
    out: list[Match] = []
    for s in load_kb().schemes:
        # Unknown residence never silently implies eligibility in every state.
        state_match = s.level == "state" and normalize_state(profile.state) in s.states
        if s.level == "state" and not state_match:
            continue
        if s.requires and set(s.requires) <= profile.excluded_audiences:
            continue
        if set(s.audience) <= profile.excluded_audiences:
            continue
        age = profile.daughter_age if "girl_child" in s.audience else profile.age
        if age is not None:
            if s.min_age is not None and age < s.min_age:
                continue
            if s.max_age is not None and age > s.max_age:
                continue
        if s.gender == "female" and profile.gender == "male":
            continue
        aud = profile.audiences & set(s.audience)
        need = profile.needs & set(s.needs)
        # The user said who they are, and this scheme targets a different specific
        # group (e.g. a farmer asking for a loan ≠ street-vendor loans) → skip.
        if profile.audiences and not aud and "everyone" not in s.audience:
            continue
        score = 3.0 * len(need) + 2.0 * len(aud)
        if "everyone" in s.audience and need:
            score += 0.5
        if not (aud or need or state_match):
            continue
        if state_match:
            score += 2.0
        # Hard requirement the user hasn't stated (disability pension needs a
        # disability, widow pension needs a widow) → keep, but rank low.
        if s.requires and not (set(s.requires) & profile.audiences):
            score *= 0.3
        # A scheme matched only by a broad audience tag ("poor", "woman") with
        # an explicit, different need is a weak match — keep but rank low.
        if profile.needs and not need:
            score *= 0.4
        reasons = [AUDIENCE_LABELS[a][0] for a in sorted(aud)] + \
                  [NEED_LABELS[n][0] for n in sorted(need)]
        if state_match:
            reasons.append(profile.state)
        missing = []
        if age is None and (s.min_age is not None or s.max_age is not None):
            missing.append("daughter_age" if "girl_child" in s.audience else "age")
        if s.gender == "female" and profile.gender == "any":
            missing.append("gender")
        if s.requires and not set(s.requires) & profile.audiences:
            missing.extend(a for a in s.requires if a not in profile.excluded_audiences)
        out.append(Match(scheme=s, score=score, reasons=reasons, missing=missing))
    out.sort(key=lambda m: (-m.score, m.scheme.id))
    return out[:limit]
