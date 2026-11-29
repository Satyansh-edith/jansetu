"""User-facing wording, in Hindi (Devanagari) and English. No logic beyond formatting."""

from __future__ import annotations

from yojana_sahayak.kb import FIELD_LABELS, Scheme

_MONTHS_HI = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त",
              "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
_MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

GREETING = {
    "hi": ("नमस्ते! मैं जनसेतु हूं। मैं सरकारी योजनाओं के बारे में बताता हूं — कौन पात्र है, "
           "क्या मिलता है और आवेदन कैसे करें। किसी योजना का नाम पूछें, जैसे पीएम-किसान या आयुष्मान भारत, "
           "या अपने बारे में बताएं, जैसे 'मैं किसान हूं' या 'मेरी उम्र 65 साल है', तो मैं आपके लिए योजनाएं ढूंढूंगा।"),
    "en": ("Namaste! I am JanSetu. I explain government schemes — who is eligible, what you get, "
           "and how to apply. Ask about a scheme such as PM-KISAN or Ayushman Bharat, or tell me about "
           "yourself, like 'I am a farmer' or 'I am 65 years old', and I will find schemes for you."),
}
THANKS = {
    "hi": "आपका स्वागत है! किसी और योजना के बारे में जानना हो तो पूछिए।",
    "en": "You're welcome! Ask me about any other scheme.",
}
OUT_OF_DOMAIN = {
    "hi": ("माफ़ कीजिए, मैं सिर्फ़ सरकारी कल्याण योजनाओं के बारे में मदद कर सकता हूं। "
           "किसी योजना का नाम पूछें, या अपने बारे में बताएं ताकि मैं आपके लिए योजनाएं ढूंढ सकूं।"),
    "en": ("Sorry, I can only help with government welfare schemes. Ask about a scheme by name, "
           "or tell me about yourself so I can find schemes for you."),
}
CLARIFY = {
    "hi": ("मुझे ठीक से समझ नहीं आया कि आप किस योजना के बारे में पूछ रहे हैं। योजना का नाम बताएं "
           "(जैसे पीएम-किसान, आयुष्मान भारत, उज्ज्वला), या अपने बारे में बताएं — जैसे 'मैं विधवा हूं' "
           "या 'मुझे घर बनाने के लिए मदद चाहिए'। अगर आप किसी राज्य या दूसरी योजना के बारे में पूछ रहे हैं, "
           "तो उसकी जानकारी अभी मेरे पास सत्यापित नहीं है — myscheme.gov.in पर खोजें या नज़दीकी "
           "कॉमन सर्विस सेंटर से पूछें।"),
    "en": ("I couldn't tell which scheme you mean. Tell me the scheme name (for example PM-KISAN, "
           "Ayushman Bharat, Ujjwala), or tell me about yourself — for example 'I am a widow' or "
           "'I need help building a house'. If you are asking about a state or other scheme, I don't "
           "have verified information on it yet — search myscheme.gov.in or ask at your nearest "
           "Common Service Centre."),
}
EMPTY = {
    "hi": "कृपया अपना सवाल लिखें या बोलें।",
    "en": "Please type or speak your question.",
}
ERROR = {
    "hi": "माफ़ कीजिए, कुछ गड़बड़ हो गई। कृपया दोबारा कोशिश करें।",
    "en": "Sorry, something went wrong. Please try again.",
}
NO_SPEECH = {
    "hi": "मुझे आपकी आवाज़ साफ़ सुनाई नहीं दी। कृपया दोबारा बोलें या सवाल लिखें।",
    "en": "I couldn't hear you clearly. Please speak again or type your question.",
}
ENGLISH_ONLY_NOTE = {"hi": "(यह जानकारी अभी सिर्फ़ अंग्रेज़ी में उपलब्ध है।)", "en": ""}
DISCLAIMER = {
    "hi": "नियम बदलते रहते हैं — आवेदन से पहले आधिकारिक साइट या हेल्पलाइन से पुष्टि करें।",
    "en": "Rules change — please confirm on the official site or helpline before applying.",
}


def short_name(scheme: Scheme, lang: str) -> str:
    """'PM-KISAN (Pradhan Mantri…)' → 'PM-KISAN'."""
    return scheme.title(lang).split(" (")[0].strip()


def month_label(as_of: str, lang: str) -> str:
    try:
        year, month = as_of.split("-")[:2]
        names = _MONTHS_HI if lang == "hi" else _MONTHS_EN
        return f"{names[int(month) - 1]} {year}"
    except Exception:
        return as_of


def field_label(field: str, lang: str) -> str:
    return FIELD_LABELS.get(field, {}).get(lang, field.replace("_", " "))


def suggestions_for(scheme: Scheme, lang: str, exclude: str = "") -> list[str]:
    n = short_name(scheme, lang)
    if lang == "hi":
        options = {
            "eligibility": f"{n} के लिए कौन पात्र है?",
            "benefits": f"{n} में क्या मिलता है?",
            "application_process": f"{n} के लिए आवेदन कैसे करें?",
            "description": f"{n} क्या है?",
        }
    else:
        options = {
            "eligibility": f"Who is eligible for {n}?",
            "benefits": f"What are the benefits of {n}?",
            "application_process": f"How do I apply for {n}?",
            "description": f"What is {n}?",
        }
    return [q for f, q in options.items() if f != exclude][:3]


def scheme_answer(scheme: Scheme, field: str, lang: str) -> tuple[str, str]:
    """(display_markdown, speech) for one field of one scheme. No field → overview."""
    title = scheme.title(lang)
    if field:
        body = scheme.text(field, lang)
        display = f"**{title}** — {field_label(field, lang)}\n\n{body}"
        speech = f"{short_name(scheme, lang)}. {body}"
    else:
        body = f"{scheme.text('description', lang)} {scheme.summary[lang]}"
        display = f"**{title}**\n\n{body}"
        speech = body
    display += "\n\n" + jurisdiction_line(scheme, lang)
    if scheme.checked:
        display += (" · स्रोत देखा गया: " if lang == "hi" else " · Source checked: ") + scheme.checked
    if scheme.review_note:
        display += "\n\n" + scheme.review_note.get(lang, scheme.review_note.get("en", ""))
    return display, speech


def jurisdiction_line(scheme: Scheme, lang: str) -> str:
    from yojana_sahayak.locations import STATES
    if scheme.level == "central":
        return "केंद्र सरकार की योजना" if lang == "hi" else "Central government scheme"
    names = ", ".join(STATES[s] if lang == "hi" else s for s in scheme.states)
    return ("राज्य योजना: " if lang == "hi" else "State scheme: ") + names


def compare_answer(schemes: list[Scheme], field: str, lang: str) -> tuple[str, str]:
    intro = {"hi": "इन योजनाओं की जानकारी:", "en": "Here is how these schemes compare:"}[lang]
    parts, speech = [intro], [intro]
    for s in schemes:
        body = s.text(field, lang) if field else s.summary[lang]
        parts.append(f"**{s.title(lang)}**" + (f" — {field_label(field, lang)}" if field else "")
                     + f"\n{body}\n\n{jurisdiction_line(s, lang)}")
        speech.append(f"{short_name(s, lang)}: {body}")
    return "\n\n".join(parts), " ".join(speech)


def profile_summary(profile, lang: str) -> str:
    from yojana_sahayak.agent.discovery import AUDIENCE_LABELS, NEED_LABELS
    index = 1 if lang == "hi" else 0
    values = [AUDIENCE_LABELS[a][index] for a in sorted(profile.audiences)]
    values += [NEED_LABELS[n][index] for n in sorted(profile.needs)]
    if profile.state:
        from yojana_sahayak.locations import STATES
        values.append(("राज्य: " + STATES.get(profile.state, profile.state)) if lang == "hi"
                      else "State: " + profile.state)
    if profile.age is not None:
        values.append(("उम्र: " if lang == "hi" else "Age: ") + str(profile.age))
    if profile.daughter_age is not None:
        values.append(("बेटी की उम्र: " if lang == "hi" else "Daughter's age: ") + str(profile.daughter_age))
    if profile.gender != "any":
        values.append({"female": "महिला", "male": "पुरुष"}[profile.gender] if lang == "hi" else profile.gender)
    for tag in sorted(profile.excluded_audiences):
        values.append(("नहीं: " if lang == "hi" else "Not: ") + AUDIENCE_LABELS[tag][index])
    for tag in sorted(profile.excluded_needs):
        values.append(("ज़रूरत नहीं: " if lang == "hi" else "Not needed: ") + NEED_LABELS[tag][index])
    title = "इस बातचीत में आपकी जानकारी" if lang == "hi" else "Your profile in this conversation"
    empty = "अभी जानकारी नहीं दी गई है" if lang == "hi" else "No details provided yet"
    return f"**{title}:** " + (" · ".join(values) or empty)


def discovery_answer(matches, lang: str) -> tuple[str, str]:
    from yojana_sahayak.agent.discovery import AUDIENCE_LABELS, NEED_LABELS
    from yojana_sahayak.kb import load_kb
    labels = {en: hi for en, hi in [*AUDIENCE_LABELS.values(), *NEED_LABELS.values()]}
    from yojana_sahayak.locations import STATES
    labels.update(STATES)
    missing_labels = {**AUDIENCE_LABELS, "age": ("Age", "उम्र"),
                      "daughter_age": ("Daughter's age", "बेटी की उम्र"), "gender": ("Gender", "लिंग")}
    if lang == "hi":
        intro = "आपके बारे में दी गई जानकारी के आधार पर ये योजनाएं आपके काम की हो सकती हैं:"
        outro = "किसी योजना पर क्लिक करें या उसका नाम पूछें, तो मैं पात्रता और आवेदन का तरीका बताऊंगा।"
    else:
        intro = "Based on what you told me, these schemes may help you:"
        outro = "Tap a scheme or ask about it by name to see eligibility and how to apply."
    lines = [intro]
    speech = [intro]
    for i, m in enumerate(matches, 1):
        reason = ", ".join(labels.get(r, r) if lang == "hi" else r for r in m.reasons)
        card = f"{i}. **{m.scheme.title(lang)}** — {m.scheme.summary[lang]}"
        card += "\n\n   " + jurisdiction_line(m.scheme, lang)
        card += "\n\n   " + ("मिलान का कारण: " if lang == "hi" else "Why this matches: ") + reason
        if m.missing:
            unknown = ", ".join(missing_labels[k][1 if lang == "hi" else 0] for k in m.missing)
            card += "\n\n   " + ("अभी पुष्टि करें (लागू विकल्प): " if lang == "hi" else "Still to confirm (applicable options): ") + unknown
        card += "\n\n   " + ("आधिकारिक स्रोत" if lang == "hi" else "Official source") + f": {m.scheme.source_url}"
        card += " · " + ("जानकारी: " if lang == "hi" else "KB date: ") + load_kb().as_of
        if m.scheme.checked:
            card += (" · स्रोत देखा गया: " if lang == "hi" else " · Source checked: ") + m.scheme.checked
        if m.scheme.review_note:
            card += "\n\n   " + m.scheme.review_note.get(lang, m.scheme.review_note.get("en", ""))
        if m.scheme.review:
            card += "\n\n   " + ("नियमों में बदलाव की समीक्षा आवश्यक है; वर्तमान शर्तें आधिकारिक स्रोत पर देखें।" if lang == "hi" else
                                      "Rule changes need review; confirm current conditions with the official source.")
        lines.append(card)
        speech.append(f"{i}. {short_name(m.scheme, lang)}: {m.scheme.summary[lang]}")
    note = ("ये संभावित मिलान हैं, पात्रता की पुष्टि नहीं। पूरी पात्रता की शर्तें जांचें।" if lang == "hi" else
            "These are potential matches, not confirmed eligibility. Check the complete eligibility criteria.")
    lines.append(note + "\n\n" + outro)
    return "\n\n".join(lines), " ".join(speech) + " " + note


def longtail_answer(result: dict, requested_field: str, lang: str) -> tuple[str, str]:
    """Answer from a scraped long-tail fact (English). Discloses field mismatch."""
    scheme, field, text = result["scheme"], result["field"], result["text"]
    notes = []
    if requested_field and requested_field != field:
        if lang == "hi":
            notes.append(f"इस योजना के लिए '{field_label(requested_field, 'hi')}' की जानकारी मेरे पास नहीं है। "
                         f"यह '{field_label(field, 'hi')}' की जानकारी है:")
        else:
            notes.append(f"I don't have '{field_label(requested_field, 'en')}' details for this scheme. "
                         f"Here is '{field_label(field, 'en')}':")
    if lang == "hi" and result.get("lang") == "en":
        notes.append(ENGLISH_ONLY_NOTE["hi"])
    note = " ".join(notes)
    display = f"**{scheme}** — {field_label(field, lang)}\n\n" + (f"_{note}_\n\n" if note else "") + text
    return display, f"{note} {scheme}. {text}".strip()


def source_line(url: str, as_of: str | None, lang: str) -> str:
    domain = url.split("//")[-1].rstrip("/")
    if lang == "hi":
        when = f" · जानकारी {month_label(as_of, 'hi')} तक की" if as_of else ""
        return f"स्रोत: {domain}{when}"
    when = f" · info as of {month_label(as_of, 'en')}" if as_of else ""
    return f"Source: {domain}{when}"
