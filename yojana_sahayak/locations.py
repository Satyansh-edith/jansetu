"""Canonical state/UT names for catalogue scope and explicit profile locations."""
from yojana_sahayak.text import find_phrase, words

STATES = {
    "Andhra Pradesh": "आंध्र प्रदेश", "Arunachal Pradesh": "अरुणाचल प्रदेश",
    "Assam": "असम", "Bihar": "बिहार", "Chhattisgarh": "छत्तीसगढ़",
    "Goa": "गोवा", "Gujarat": "गुजरात", "Haryana": "हरियाणा",
    "Himachal Pradesh": "हिमाचल प्रदेश", "Jharkhand": "झारखंड",
    "Karnataka": "कर्नाटक", "Kerala": "केरल", "Madhya Pradesh": "मध्य प्रदेश",
    "Maharashtra": "महाराष्ट्र", "Manipur": "मणिपुर", "Meghalaya": "मेघालय",
    "Mizoram": "मिजोरम", "Nagaland": "नागालैंड", "Odisha": "ओडिशा",
    "Punjab": "पंजाब", "Rajasthan": "राजस्थान", "Sikkim": "सिक्किम",
    "Tamil Nadu": "तमिलनाडु", "Telangana": "तेलंगाना", "Tripura": "त्रिपुरा",
    "Uttar Pradesh": "उत्तर प्रदेश", "Uttarakhand": "उत्तराखंड", "West Bengal": "पश्चिम बंगाल",
    "Andaman and Nicobar Islands": "अंडमान और निकोबार द्वीपसमूह",
    "Chandigarh": "चंडीगढ़", "Dadra and Nagar Haveli and Daman and Diu": "दादरा और नगर हवेली और दमन और दीव",
    "Delhi": "दिल्ली", "Jammu and Kashmir": "जम्मू और कश्मीर",
    "Ladakh": "लद्दाख", "Lakshadweep": "लक्षद्वीप", "Puducherry": "पुदुचेरी",
}
_ALIASES = {"Orissa": "Odisha", "उड़ीसा": "Odisha", "Tamilnadu": "Tamil Nadu",
            "तमिल नाडु": "Tamil Nadu", "मध्यप्रदेश": "Madhya Pradesh",
            "उत्तरप्रदेश": "Uttar Pradesh", "West Bengal": "West Bengal"}


def normalize_state(value: str | None) -> str | None:
    tokens = words(value or "")
    for en, hi in STATES.items():
        if tokens in (words(en), words(hi)):
            return en
    return next((state for alias, state in _ALIASES.items() if tokens == words(alias)), None)


def state_from_text(text: str) -> str | None:
    """Recognize unambiguous full names; avoid UP/MP abbreviations in ordinary prose."""
    tokens = words(text)
    matches = set()
    for alias, state in [(a, en) for en, hi in STATES.items() for a in (en, hi)] + list(_ALIASES.items()):
        start = find_phrase(tokens, words(alias))
        if start < 0:
            continue
        before = tokens[max(0, start - 3):start]
        after = tokens[start + len(words(alias)):start + len(words(alias)) + 2]
        if set(before) & set(words("not nahi nahin नहीं")) or set(after) & set(words("nahi nahin नहीं")):
            continue
        matches.add(state)
    return next(iter(matches)) if len(matches) == 1 else None
