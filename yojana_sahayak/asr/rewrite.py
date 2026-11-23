"""
ASR transcript correction — whole-token, never substring.

The old implementation ran ``re.sub`` for every dictionary key over the raw
text, so short keys matched inside correct words ('योजन' inside 'योजना' →
'योजनाा', 'ऐस' inside 'ऐसी' → 'गैसी'). This version:

* tokenises into word/separator chunks and only replaces whole words or whole
  multi-word phrases (words separated by spaces or hyphens);
* only contains keys that are *not* valid Hindi/English words themselves
  (entries like 'किसी', 'मिलेगी', 'आवाज', 'केस', 'किसानी' were removed);
* matches nukta-insensitively and case-insensitively, and preserves all
  untouched text byte-for-byte.
"""

from __future__ import annotations

from yojana_sahayak.text import is_word, strip_nukta, tokens_with_separators

# Observed Whisper errors on scheme queries → correction.
# Keys may be multi-word; separators in the transcript may be spaces or hyphens.
ASR_CORRECTIONS: dict[str, str] = {
    # Scheme names (Devanagari)
    "आइसमान": "आयुष्मान",
    "आइश्मान": "आयुष्मान",
    "आयुशमान": "आयुष्मान",
    "पीम": "पीएम",
    "पी म": "पीएम",
    "पी एम": "पीएम",
    "प्यांकिसान": "पीएम किसान",
    "प्यांकिसन": "पीएम किसान",
    "पीएमकिसान": "पीएम किसान",
    "उज्जुला": "उज्ज्वला",
    "उजवला": "उज्ज्वला",
    "मुद्रां": "मुद्रा",
    "सुक्न्या": "सुकन्या",
    "आवस": "आवास",
    "विद्वा": "विधवा",
    "कार्द": "कार्ड",
    "विधुवा": "विधवा",
    "बिधवा": "विधवा",
    "विदवा": "विधवा",
    "किसन": "किसान",
    # Common words (Devanagari) — misspellings only, never valid words
    "इलेजवल": "एलिजिबल",
    "लिजवल": "एलिजिबल",
    "एलिजबल": "एलिजिबल",
    "इलिजिबल": "एलिजिबल",
    "ईलिजिबल": "एलिजिबल",
    "एलिजबिल": "एलिजिबल",
    "होजना": "योजना",
    "योजाना": "योजना",
    "योजन": "योजना",
    "यौजना": "योजना",
    "जोजना": "योजना",
    "फिरीक": "फ्री",
    "ऐस कनेक्शन": "गैस कनेक्शन",
    "बलाएं": "बताएं",
    "बतएं": "बताएं",
    "बतये": "बताइए",
    "बतइए": "बताइए",
    "अपलाई": "अप्लाई",
    "डाकुमेंट्स": "डॉक्यूमेंट्स",
    "काऊन": "कौन",
    "मिलगा": "मिलेगा",
    "केसे": "कैसे",
    "आवदन": "आवेदन",
    "आबेदन": "आवेदन",
    "दस्तवेज": "दस्तावेज",
    "प्रात्रता": "पात्रता",
    # Roman script
    "pm kisaan": "PM Kisan",
    "pm kissan": "PM Kisan",
    "pm kisson": "PM Kisan",
    "ayushmann": "Ayushman",
    "ayusman": "Ayushman",
    "aayushman": "Ayushman",
    "ujwala": "Ujjwala",
    "ujjawala": "Ujjwala",
    "ujwalla": "Ujjwala",
    "mudhra": "Mudra",
    "mudraa": "Mudra",
    "sukannya": "Sukanya",
    "elegible": "eligible",
    "elligible": "eligible",
    "eligable": "eligible",
    "yojna": "yojana",
}

_HYPHENISH = {"-", "‐", "–", "—"}


def _key(word: str) -> str:
    return strip_nukta(word).lower()


def _compile() -> list[tuple[list[str], str]]:
    entries = []
    for wrong, right in ASR_CORRECTIONS.items():
        toks = [_key(t) for t in tokens_with_separators(wrong) if is_word(t)]
        entries.append((toks, right))
    entries.sort(key=lambda e: -len(e[0]))  # longest phrases first
    return entries


_ENTRIES = _compile()


def rewrite_query(text: str) -> str:
    """Correct known ASR errors on whole tokens; leave everything else intact."""
    if not text:
        return ""
    chunks = tokens_with_separators(text)
    out: list[str] = []
    i = 0
    while i < len(chunks):
        if not is_word(chunks[i]):
            out.append(chunks[i])
            i += 1
            continue
        replaced = False
        for key_toks, right in _ENTRIES:
            # Walk word chunks, allowing only space/hyphen separators between them.
            j, k = i, 0
            while k < len(key_toks) and j < len(chunks):
                if _key(chunks[j]) != key_toks[k]:
                    break
                k += 1
                if k == len(key_toks):
                    break
                sep = chunks[j + 1] if j + 1 < len(chunks) else ""
                if not sep.strip(" ") == "" and sep.strip() not in _HYPHENISH:
                    break
                j += 2
            if k == len(key_toks):
                out.append(right)
                i = j + 1
                replaced = True
                break
        if not replaced:
            out.append(chunks[i])
            i += 1
    return "".join(out).strip()
