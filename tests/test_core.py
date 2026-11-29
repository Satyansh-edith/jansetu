"""
Regression tests for JanSetu.

Run: pytest tests/
"""

import json
import queue
import threading
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


# ── ASR rewrite must never corrupt correct text ───────────────────────────────

class TestRewrite:
    CORRECT_SENTENCES = [
        "पीएम आवास योजना के लिए अप्लाई कैसे करें",
        "ऐसी कोई योजना है क्या जो बुज़ुर्गों को पेंशन दे",
        "किसी भी किसान को कितना पैसा मिलेगा",
        "लड़कियों के लिए कौन सी योजना है",
        "मुझे आवाज़ नहीं आ रही",
        "मेरे केस में क्या होगा",
        "पेंशन मिलेगी क्या",
        "किसानी के लिए लोन चाहिए",
        "मुद्रा लोन के लिए क्या डॉक्यूमेंट्स चाहिए",
        "जरूरी कागज़ कौन से हैं",
        "PM Kisan ke liye kaun eligible hai?",
        "How do I apply for Ayushman Bharat?",
    ]

    @pytest.mark.parametrize("sentence", CORRECT_SENTENCES)
    def test_correct_text_unchanged(self, sentence):
        from yojana_sahayak.asr.rewrite import rewrite_query
        assert rewrite_query(sentence) == sentence

    @pytest.mark.parametrize("wrong,expected", [
        ("पी-एम किसान के लिए कौन इलेजवल हैं?", "पीएम किसान के लिए कौन एलिजिबल हैं?"),
        ("आइसमान भारत में कितना पैसा मिलता है?", "आयुष्मान भारत में कितना पैसा मिलता है?"),
        ("पी-म आवास योजना के लिए अपलाई कैसे करें", "पीएम आवास योजना के लिए अप्लाई कैसे करें"),
        ("उज्जुला योजना", "उज्ज्वला योजना"),
        ("pm kisaan scheme", "PM Kisan scheme"),
        ("ayushmann bharat", "Ayushman bharat"),
    ])
    def test_known_errors_fixed(self, wrong, expected):
        from yojana_sahayak.asr.rewrite import rewrite_query
        assert rewrite_query(wrong) == expected

    def test_asr_widow_variants(self):
        from yojana_sahayak.asr.rewrite import rewrite_query
        assert rewrite_query("मैं विद्वा हूँ") == "मैं विधवा हूँ"

    def test_silence_and_noise_are_not_transcribed(self, tmp_path):
        """Whisper hallucinates 'Thank you.' on silence; such clips must be rejected first."""
        np = pytest.importorskip("numpy")
        sf = pytest.importorskip("soundfile")
        from yojana_sahayak.asr.whisper import speech_seconds, transcribe
        silent, noisy = tmp_path / "s.wav", tmp_path / "n.wav"
        sf.write(silent, np.zeros(16000 * 3, dtype="float32"), 16000)
        sf.write(noisy, (np.random.default_rng(0).standard_normal(16000 * 3) * 0.01).astype("float32"), 16000)
        assert speech_seconds(str(silent)) == 0.0
        assert speech_seconds(str(noisy)) < 0.3
        for f in (silent, noisy):   # returns before any model is loaded
            out = transcribe(str(f))
            assert out["text"] == "" and out["no_speech"]

    def test_tone_counts_as_voiced(self, tmp_path):
        np = pytest.importorskip("numpy")
        sf = pytest.importorskip("soundfile")
        from yojana_sahayak.asr.whisper import speech_seconds
        t = np.arange(16000) / 16000
        clip = np.concatenate([np.zeros(16000), 0.05 * np.sin(2 * np.pi * 220 * t), np.zeros(16000)])
        f = tmp_path / "tone.wav"
        sf.write(f, clip.astype("float32"), 16000)
        assert 0.8 < speech_seconds(str(f)) < 1.2

    def test_whisper_module_reexports(self):
        from yojana_sahayak.asr.whisper import rewrite_query
        assert rewrite_query("होजना") == "योजना"


# ── Text utilities ────────────────────────────────────────────────────────────

class TestText:
    @pytest.mark.parametrize("text,lang", [
        ("पीएम किसान के लिए कौन पात्र है", "hi"),
        ("PM Kisan ke liye kaun eligible hai?", "hinglish"),
        ("pm kisan me naya registration", "hinglish"),
        ("How do I register for PM-KISAN?", "en"),
        ("Who is eligible for PM Kisan?", "en"),
        ("help me apply for PM Awas", "en"),
    ])
    def test_detect_language(self, text, lang):
        from yojana_sahayak.text import detect_language
        assert detect_language(text) == lang

    def test_answer_language(self):
        from yojana_sahayak.text import answer_language
        assert answer_language("hinglish") == "hi"
        assert answer_language("en") == "en"
        assert answer_language("hi", "en") == "en"

    def test_words_nukta_insensitive(self):
        from yojana_sahayak.text import words
        assert words("ज़रूरी") == words("जरूरी")


# ── Knowledge base ────────────────────────────────────────────────────────────

class TestKB:
    def test_every_scheme_complete_and_sourced(self):
        from yojana_sahayak.kb import FIELDS, load_kb
        kb = load_kb()
        assert len(kb.schemes) >= 25
        for s in kb.schemes:
            assert s.source_url.startswith("https://"), s.id
            for f in FIELDS:
                for lang in ("en", "hi"):
                    assert len(s.text(f, lang)) > 30, (s.id, f, lang)
            assert any("ऀ" <= ch <= "ॿ" for ch in s.text("benefits", "hi")), s.id
            assert s.summary["en"] and s.summary["hi"]

    def test_every_alias_resolves_to_its_scheme(self):
        from yojana_sahayak.kb import find_schemes, load_kb
        for s in load_kb().schemes:
            for alias in s.aliases:
                assert s.id in [m.id for m in find_schemes(alias)], (s.id, alias)

    def test_alias_matching_is_whole_word(self):
        from yojana_sahayak.kb import find_schemes
        assert find_schemes("mudrank duty") == []
        assert [s.id for s in find_schemes("Mudra loan chahiye")] == ["pm-mudra"]

    def test_pm_awas_disambiguation(self):
        from yojana_sahayak.kb import find_schemes
        assert {s.id for s in find_schemes("PM Awas Yojana")} == {"pmay-g", "pmay-u"}
        assert [s.id for s in find_schemes("gaon me PM Awas")] == ["pmay-g"]
        assert [s.id for s in find_schemes("shahar me PM Awas")] == ["pmay-u"]

    def test_multiple_schemes_found_in_order(self):
        from yojana_sahayak.kb import find_schemes
        assert [s.id for s in find_schemes("PM Kisan aur Ayushman me fark")] == ["pm-kisan", "pm-jay"]

    @pytest.mark.parametrize("query,field", [
        ("PM Kisan ke liye kaun eligible hai?", "eligibility"),
        ("PM Awas Yojana ke liye kaun apply kar sakta hai?", "eligibility"),
        ("Ujjwala gas connection kaise milega?", "application_process"),
        ("Atal pension mein kitni pension milegi", "benefits"),
        ("What is the subsidy under Ujjwala?", "benefits"),
        ("Sukanya Samriddhi Yojana kya hai?", "description"),
        ("मुद्रा लोन के लिए क्या कागज़ चाहिए", "application_process"),
        ("अटल पेंशन योजना की उम्र सीमा क्या है", "eligibility"),
        ("अटल पेंशन में 5000 पेंशन", "benefits"),
    ])
    def test_detect_field(self, query, field):
        from yojana_sahayak.kb import detect_field
        assert detect_field(query) == field

    def test_suggestions_route_back_to_same_scheme_and_field(self):
        """Every suggestion chip must answer exactly what it says."""
        from yojana_sahayak.agent.answer import suggestions_for
        from yojana_sahayak.kb import FIELDS, detect_field, find_schemes, load_kb
        for s in load_kb().schemes:
            for lang in ("hi", "en"):
                for q in suggestions_for(s, lang, exclude="none"):
                    assert s.id in [m.id for m in find_schemes(q)], (s.id, q)
                    assert detect_field(q) in FIELDS, q


# ── Data quality gate ─────────────────────────────────────────────────────────

class TestQuality:
    @pytest.mark.parametrize("answer,reason", [
        ("NowCheck EligibilityUttar PradeshAtal Awasiya Vidyala YojanaFree Education", "scrape_marker"),
        ("under this scheme.Under this Uttar Pradesh old age pension scheme, the Government will", "starts_mid_sentence"),
        ("Assistance is given to Law GraduatesDifferently-abled PersonFinancial Assistance for books.", "glued_words"),
        ("No, you are not eligible, since you are already in receipt of one of the Scholarships.", "faq_yes_no"),
        ("the objective of the scheme is to give an education allowance to every child in need.", "starts_mid_sentence"),
        ("To be eligible for Saraswati Cycle Yojana", "template_stub"),
        ('Newly" button and submit a new application. Step 03: Click on the Update button.', "ui_fragment"),
    ])
    def test_rejects_junk(self, answer, reason):
        from yojana_sahayak.quality import clean_fact
        text, why = clean_fact(answer, "Some Scheme")
        assert text == "" and why == reason

    def test_accepts_and_trims_good_fact(self):
        from yojana_sahayak.quality import clean_fact
        text, why = clean_fact(
            "Individuals aged 60-79 receive ₹2,500 per month, while those aged 80 and above "
            "receive ₹3,000 per month. Payments are made", "Old Age Assistance")
        assert why == ""
        assert text.endswith("per month.")


# ── Retriever (validate-then-dedup, cache) ────────────────────────────────────

class TestRetriever:
    def _rec(self, scheme, field, answer):
        return {"scheme_name": scheme, "field": field, "messages": [
            {"role": "user", "content": f"Tell me about {scheme}"},
            {"role": "assistant", "content": answer}]}

    def test_dedup_happens_after_validation(self, tmp_path):
        """A noisy first record must not block a clean later record for the same key."""
        from yojana_sahayak.rag.retriever import SchemeRetriever
        path = tmp_path / "longtail.jsonl"
        recs = [
            self._rec("Test Weaver Support Scheme", "benefits", "NowCheck EligibilityJunk"),
            self._rec("Test Weaver Support Scheme", "benefits",
                      "Handloom weavers receive a grant of ₹10,000 for new looms and free training "
                      "at the district weaving centre."),
        ]
        path.write_text("\n".join(json.dumps(r) for r in recs), encoding="utf-8")
        r = SchemeRetriever(longtail_paths=[str(path)], cache_dir=None)
        r.build_index()
        lt = [d for d in r.docs if d["kind"] == "longtail"]
        assert len(lt) == 1 and "₹10,000" in lt[0]["text"]
        assert r.stats["longtail_rejects"]["scrape_marker"] == 1

    def test_retrieve_returns_kb_with_sources(self):
        from yojana_sahayak.rag.retriever import SchemeRetriever
        r = SchemeRetriever(longtail_paths=[], cache_dir=None)
        res = r.retrieve("free LPG gas connection for poor women", top_k=50)
        assert 1 <= len(res) <= 20
        assert res[0]["scheme_id"] == "pm-ujjwala"
        assert res[0]["source_url"].startswith("https://")

    def test_index_cache_roundtrip(self, tmp_path):
        from yojana_sahayak.rag.retriever import SchemeRetriever
        a = SchemeRetriever(longtail_paths=[], cache_dir=tmp_path)
        a.build_index()
        assert list(tmp_path.glob("*.faiss"))
        b = SchemeRetriever(longtail_paths=[], cache_dir=tmp_path)
        b.build_index()
        assert b.doc_count == a.doc_count


# ── Routing and answers ───────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def pipeline():
    from yojana_sahayak.agent.pipeline import YojanaPipeline
    from yojana_sahayak.rag.retriever import SchemeRetriever
    return YojanaPipeline(SchemeRetriever(longtail_paths=[], cache_dir=None))


class TestRouting:
    @pytest.mark.parametrize("q,kind", [
        ("hello", "greeting"), ("Hi there", "greeting"), ("namaste ji", "greeting"),
        ("what can you do?", "greeting"), ("aap kaun ho", "greeting"),
        ("thanks!", "thanks"), ("धन्यवाद", "thanks"),
        ("Hello, PM Kisan ka paisa kab aayega?", ""), ("help me apply for PM Awas", ""),
        ("namaste, ujjwala ke liye kaun eligible hai", ""),
    ])
    def test_greeting_kind(self, q, kind):
        from yojana_sahayak.agent.responder import greeting_kind
        assert greeting_kind(q) == kind

    def test_named_scheme_answers_requested_field(self, pipeline):
        r = pipeline.run(text_input="How do I apply for Ayushman Bharat?")
        assert (r.intent, r.schemes, r.field, r.lang) == ("scheme", ["pm-jay"], "application_process", "en")
        assert "14555" in r.answer and r.sources[0]["url"] == "https://pmjay.gov.in"

    def test_hindi_question_gets_devanagari_answer(self, pipeline):
        r = pipeline.run(text_input="पीएम किसान में कितना पैसा मिलता है")
        assert r.lang == "hi" and "₹6,000" in r.answer
        assert sum("ऀ" <= ch <= "ॿ" for ch in r.answer) > 50

    def test_language_override(self, pipeline):
        r = pipeline.run(text_input="पीएम किसान में कितना पैसा मिलता है", lang="en")
        assert r.lang == "en" and "₹6,000 per year" in r.answer

    def test_followup_uses_session_and_sessions_are_isolated(self, pipeline):
        from yojana_sahayak.agent.responder import ConversationState
        a, b = ConversationState(), ConversationState()
        pipeline.run(text_input="PM Kisan ke liye kaun eligible hai?", state=a)
        pipeline.run(text_input="Mudra loan kya hai?", state=b)
        ra = pipeline.run(text_input="aur iske liye documents kya chahiye?", state=a)
        rb = pipeline.run(text_input="kitna milega?", state=b)
        assert (ra.intent, ra.schemes, ra.field) == ("followup", ["pm-kisan"], "application_process")
        assert (rb.intent, rb.schemes, rb.field) == ("followup", ["pm-mudra"], "benefits")

    def test_followup_needs_context(self, pipeline):
        r = pipeline.run(text_input="aur iske liye documents kya chahiye?")
        assert r.intent in ("clarify", "out_of_domain")

    def test_unrelated_question_after_scheme_is_not_followup(self, pipeline):
        from yojana_sahayak.agent.responder import ConversationState
        st = ConversationState()
        pipeline.run(text_input="PM Kisan kya hai", state=st)
        assert pipeline.run(text_input="What is the capital of France?", state=st).intent == "out_of_domain"

    def test_discovery(self, pipeline):
        r = pipeline.run(text_input="मैं एक विधवा महिला हूं, मेरे लिए कौन सी योजना है")
        assert r.intent == "discovery" and r.schemes[0] == "widow-pension"
        assert r.suggestions

    def test_discovery_respects_age(self):
        from yojana_sahayak.agent.discovery import match_schemes, profile_from_text
        ids = [m.scheme.id for m in match_schemes(profile_from_text("I am 70 years old, need pension"))]
        assert "old-age-pension" in ids and "apy" not in ids  # APY is for ages 18–40

    def test_discovery_skips_other_target_groups(self):
        from yojana_sahayak.agent.discovery import match_schemes, profile_from_text
        ids = [m.scheme.id for m in match_schemes(profile_from_text("main kisan hoon loan chahiye"))]
        assert ids[0] == "kcc" and "pm-svanidhi" not in ids and "pm-vishwakarma" not in ids

    def test_compare(self, pipeline):
        r = pipeline.run(text_input="PM Kisan aur Ayushman me kya fark hai")
        assert r.intent == "compare" and r.schemes == ["pm-kisan", "pm-jay"]

    def test_clarify_vs_out_of_domain(self, pipeline):
        assert pipeline.run(text_input="yojana batao").intent == "clarify"
        assert pipeline.run(text_input="What is the capital of France?").intent == "out_of_domain"

    def test_empty_input(self, pipeline):
        assert pipeline.run(text_input="   ").intent == "empty"
        assert pipeline.run().intent == "empty"

    def test_mgnrega_points_to_new_act(self, pipeline):
        r = pipeline.run(text_input="MGNREGA mein kitne din ka kaam milta hai", lang="en")
        assert r.schemes == ["vb-g-ram-g"] and "125 days" in r.answer


# ── LLM output cleaning ───────────────────────────────────────────────────────

class TestGenerator:
    def test_degenerate_detects_loop(self):
        from yojana_sahayak.llm.generator import is_degenerate
        assert is_degenerate("milega Rs. 500 har mahine milega Rs. 500 har mahine milega Rs. 500 har mahine")

    def test_degenerate_detects_noise_and_empty(self):
        from yojana_sahayak.llm.generator import is_degenerate
        assert is_degenerate("sEligibilityApplication ProcessDocuments Required blah blah")
        assert is_degenerate("")

    def test_normal_reduplication_kept(self):
        from yojana_sahayak.llm.generator import clean_model_output
        text = "पैसा धीरे धीरे हर महीने खाते में आता है और यह योजना बहुत उपयोगी है।"
        assert clean_model_output(text) == text

    def test_extractive_preserves_amounts(self):
        from yojana_sahayak.llm.generator import extractive_answer
        fact = "Shishu up to Rs. 50,000, Kishor Rs. 50,001-5 lakh, Tarun Rs. 5-10 lakh."
        assert extractive_answer(fact) == fact


# ── TTS (best-effort) ─────────────────────────────────────────────────────────

class TestTTS:
    def test_speech_text(self):
        from yojana_sahayak.tts.speaker import speech_text
        assert speech_text("Visit https://pmkisan.gov.in for ₹6,000") == "Visit for Rs. 6,000"

    def test_no_backend_returns_none(self, monkeypatch):
        from yojana_sahayak.tts import speaker
        monkeypatch.setattr(speaker, "backend", lambda: "none")
        assert speaker.synthesize("नमस्ते") is None

    def test_failure_returns_none(self, monkeypatch):
        from yojana_sahayak.tts import speaker
        monkeypatch.setattr(speaker, "backend", lambda: "espeak")
        monkeypatch.setattr(speaker.shutil, "which", lambda _: "/nonexistent/espeak-ng")
        assert speaker.synthesize("hello") is None

    def test_language_detection(self):
        from yojana_sahayak.tts.speaker import detect_language
        assert detect_language("पीएम किसान के लिए कौन एलिजिबल है") == "hi"
        assert detect_language("PM Kisan ke liye kaun eligible hai?") == "en"


# ── Web UI escaping ───────────────────────────────────────────────────────────

class TestUIEscaping:
    def test_user_text_is_inert(self):
        pytest.importorskip("gradio")
        from yojana_sahayak.demo import _user_text
        out = _user_text('<img src=x onerror=alert(1)> ![x](http://evil/p.png)')
        assert "<img" not in out and "&lt;img" in out
        assert "![x](" not in out


# ── MCP server ────────────────────────────────────────────────────────────────

class TestMCP:
    def test_get_scheme_details(self):
        from yojana_sahayak.mcp.server import get_scheme_details
        r = get_scheme_details("PM Kisan", "benefits", "hi")
        assert r["scheme_id"] == "pm-kisan" and "₹6,000" in r["benefits"]
        assert "error" in get_scheme_details("PM Kisan", "bogus")
        assert "error" in get_scheme_details("Yojana")
        assert "error" in get_scheme_details("")

    def test_ambiguous_name_is_flagged(self):
        from yojana_sahayak.mcp.server import get_scheme_details
        assert get_scheme_details("PM Awas")["ambiguous"] is True

    def test_check_eligibility(self):
        from yojana_sahayak.mcp.server import check_eligibility
        r = check_eligibility("Atal Pension", "income tax payer, 30")
        assert r["available"] and r["results"][0]["age_range"] == [18, 40]
        assert check_eligibility("Nonexistent Scheme XYZ")["available"] is False

    def test_find_schemes_for_profile(self):
        from yojana_sahayak.mcp.server import find_schemes_for_profile
        r = find_schemes_for_profile("widow from a poor family", age=45)
        assert r["matches"][0]["scheme_id"] == "widow-pension"

    def test_search_top_k_clamped(self):
        from yojana_sahayak.mcp.server import search_schemes
        assert len(search_schemes("pension", top_k=500)) <= 10
        assert len(search_schemes("pension", top_k=0)) >= 1

    def test_stdout_is_pure_jsonrpc(self):
        pytest.importorskip("mcp")
        proc = subprocess.Popen(
            [sys.executable, "-m", "yojana_sahayak.mcp.server"], cwd=ROOT,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        try:
            def send(o):
                proc.stdin.write(json.dumps(o) + "\n")
                proc.stdin.flush()
            send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": "2025-06-18", "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"}}})
            send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            send({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
                "name": "search_schemes", "arguments": {"query": "PM Kisan", "top_k": 1}}})
            lines = queue.Queue()
            def read_lines():
                for line in proc.stdout:
                    lines.put(line)
                lines.put("")
            threading.Thread(target=read_lines, daemon=True).start()
            seen = set()
            while 2 not in seen:
                line = lines.get(timeout=180)
                assert line, "server exited"
                seen.add(json.loads(line).get("id"))   # raises if not JSON
        finally:
            proc.kill()
            proc.wait(timeout=15)


# ── Curation pipeline ─────────────────────────────────────────────────────────

class TestCuration:
    @staticmethod
    def _rec(user, answer, scheme="PM Kisan", lang="en", field="eligibility"):
        return {"language": lang, "scheme_name": scheme, "field": field, "messages": [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": user},
            {"role": "assistant", "content": answer}]}

    def test_exact_dedup_removes_identical(self):
        from yojana_sahayak.data_pipeline.curate import exact_dedup
        a = self._rec("Who is eligible?", "Farmers with land are eligible here.")
        kept, removed = exact_dedup([a, dict(a), self._rec("Different?", "A wholly different answer text.")])
        assert (removed, len(kept)) == (1, 2)

    def test_minhash_catches_near_duplicates(self):
        from yojana_sahayak.data_pipeline.curate import near_dedup_minhash
        base = "Farmers owning cultivable land are eligible for this scheme today."
        rows = [self._rec("Eligibility?", base), self._rec("Eligibility?", base + " Apply now."),
                self._rec("Benefits?", "You receive six thousand rupees every single year.")]
        kept, removed = near_dedup_minhash(rows, threshold=0.7)
        assert removed >= 1 and len(kept) <= 2

    def test_scheme_level_split_is_disjoint_after_normalisation(self):
        from yojana_sahayak.data_pipeline.curate import scheme_level_split
        rows = [self._rec(f"q{i}", f"answer number {i} with enough length here",
                          scheme=("Scheme %d" if i % 2 else "scheme  %d!") % (i % 10))
                for i in range(100)]
        train, evalset = scheme_level_split(rows, eval_frac=0.2, seed=0)
        from yojana_sahayak.quality import normalize_scheme_name as n
        assert {n(r["scheme_name"]) for r in train}.isdisjoint({n(r["scheme_name"]) for r in evalset})
        assert len(train) + len(evalset) == len(rows)

    def test_contamination_detects_leak(self):
        from yojana_sahayak.data_pipeline.curate import detect_contamination
        shared = self._rec("Eligibility?", "Farmers with cultivable land qualify for this.")
        report = detect_contamination([shared, self._rec("Benefits?", "Six thousand rupees per year is paid.")],
                                      [dict(shared)])
        assert report["exact_leak"] == 1 and report["exact_leak_pct"] == 100.0

    def test_heuristic_filter_drops_stubs(self):
        from yojana_sahayak.data_pipeline.curate import heuristic_filter
        good = self._rec("Eligibility?", "Farmers with cultivable land are eligible here.")
        short = self._rec("Eligibility?", "ok")
        stub = self._rec("Eligibility?", "To be eligible for PM Kisan:")
        kept, removed = heuristic_filter([good, short, stub])
        assert removed == 2 and kept == [good]

    def test_generate_pairs_cleans_and_labels(self):
        from yojana_sahayak.data_pipeline.generate_qa import generate_pairs
        pairs = generate_pairs({"name": "Test Pension", "benefits":
                                "Monthly pension of ₹1,000 is paid.   Sign Out Apply Now",
                                "eligibility": ""})
        assert pairs and all("Sign Out" not in p["messages"][2]["content"] for p in pairs)
        assert {p["language"] for p in pairs} <= {"en", "hinglish"}
        assert all(p["field"] != "eligibility" for p in pairs)  # empty field → no stub pairs


# ── Offline mode ──────────────────────────────────────────────────────────────

def test_offline_detection(tmp_path, monkeypatch):
    from yojana_sahayak import offline
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path))
    assert offline.hf_model_cached("org/model") is False
    snap = tmp_path / "models--org--model" / "snapshots" / "abc"
    snap.mkdir(parents=True)
    (snap / "config.json").write_text("{}")
    assert offline.hf_model_cached("org/model") is True


# ── Golden evaluation ─────────────────────────────────────────────────────────

def test_golden_set_pass_rate():
    from yojana_sahayak.evaluate import run
    report = run()
    assert report["pass_rate"] >= 0.95, report["failures"][:5]
