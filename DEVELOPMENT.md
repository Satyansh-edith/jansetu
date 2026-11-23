# Development guide

How Yojana Sahayak is built, why it is built that way, and how to change it safely.
For installing and using the app, see [README.md](README.md).

---

## 1. Dev setup

```bash
python -m venv .v2env && source .v2env/bin/activate
pip install -e ".[all,mac]"      # Apple Silicon   (Linux/Windows: ".[all,cpu]" + apt install espeak-ng)
yojana-cli --doctor --fix        # one-time model download, then full self-check
make test                        # 102 tests, ~40 s
make eval                        # golden + holdout accuracy
make lint
```

Useful commands:

| Command | What it does |
|---------|--------------|
| `yojana-cli --chat -v` | Text conversation with debug logs (fastest way to try a change) |
| `yojana-cli --text "…" --lang en` | One question, forced answer language |
| `yojana-cli --gradio` | Web app on http://127.0.0.1:7860 |
| `yojana-cli --build-index` | Rebuild the FAISS cache and print index stats |
| `python -m yojana_sahayak.evaluate --golden eval/holdout.jsonl --out eval/holdout_report.json` | Score any eval file |

---

## 2. Architecture

```
voice ──► asr/whisper.py ──► asr/rewrite.py ──┐
text  ────────────────────────────────────────┤
                                              ▼
                          agent/pipeline.py  (YojanaPipeline.run)
                                              │
                                              ▼
                          agent/responder.py (respond)  ◄── ConversationState (per session)
          ┌───────────────┬──────────────┬────┴─────────┬───────────────┬──────────────┐
      greeting      named scheme(s)   follow-up      discovery       semantic       clarify /
      / thanks       kb.find_schemes  (last scheme)  agent/discovery  rag/retriever  out-of-domain
                          └──────────────┴──────────────┴───────────────┘
                                              │
                          agent/answer.py  (bilingual wording, sources, suggestions)
                                              │
                          tts/speaker.py  (best-effort audio)
```

### Routing order (`agent/responder.py → respond`)
1. **Empty** input → prompt to ask.
2. **Greeting / thanks**: only if *nothing substantive* remains after removing greeting and
   filler words, or the remainder is a meta question ("what can you do").
3. **Named scheme(s)**: `kb.find_schemes` matches aliases on whole tokens, longest match first.
   One scheme → answer the detected field (or an overview). Several → comparison.
4. **Follow-up, explicit**: a back-reference pronoun (iske / isme / this / it / इसके…) with a
   previous scheme in the session.
5. **Discovery**: the user describes themselves or a need → `discovery.match_schemes`.
6. **Follow-up, implicit**: a short (≤ 7 words) field question ("kitna milega?") right after a
   scheme answer. Not used for "what is …" questions.
7. **Semantic search** over the index, with script-aware thresholds. A curated hit is answered
   from the KB; a long-tail hit (only if enabled) is shown with an English-only note and a
   field-mismatch disclosure.
8. **Clarify** if the question has scheme-domain words, otherwise **out of domain**.

### Module map

| File | Responsibility |
|------|----------------|
| `config.py` | Every setting; env-overridable; no work at import time |
| `text.py` | Devanagari-safe tokenising (`words`, `find_phrase`), language detection |
| `kb.py` | Loads `data/schemes_kb.json`; alias resolution; field detection (`detect_field`) |
| `quality.py` | Data-quality gate (`clean_fact`) with reject reasons; shared by the index and curation |
| `agent/pipeline.py` | One user turn: ASR → rewrite → respond → TTS; timings; never raises on answer errors |
| `agent/responder.py` | Routing (above), `ConversationState`, `Response` |
| `agent/discovery.py` | Free text → `Profile` (audiences, needs, age, gender) → ranked schemes |
| `agent/answer.py` | All user-facing wording in `hi` and `en` |
| `rag/retriever.py` | FAISS over KB (+ optional long tail); cached index |
| `asr/whisper.py` | MLX / faster-whisper backends; speech-energy check; hi/en auto-detect with Hindi re-decode |
| `asr/rewrite.py` | Whole-token ASR correction dictionary |
| `tts/speaker.py` | `say` / `espeak-ng`; returns `None` on failure; rolling file cleanup |
| `llm/generator.py` | Optional MLX phrasing of long-tail facts, with degeneracy fallbacks |
| `mcp/server.py` | MCP tools (plain functions + FastMCP wiring) |
| `demo.py` | Gradio app |
| `evaluate.py` | Golden-set scoring |
| `doctor.py` | Pre-flight check: deps, cached models, voices, sample answers, spoken round-trip |
| `offline.py` | Sets `HF_HUB_OFFLINE` etc. once all models are cached (call before HF/Gradio imports) |
| `data_pipeline/` | `extract` (PDF → fields), `generate_qa` (fields → QA pairs), `curate` (dedup, split, audit) |

---

## 3. Design decisions (and why)

| Decision | Reason |
|----------|--------|
| **Answers come from a curated KB, not an LLM** | The fine-tuned 1.5B model looped and invented scrape artifacts, and wrong welfare information harms real people. The KB is checkable, bilingual, and instant. |
| **Token matching, never `re` word boundaries on Hindi** | Python's `\b` / `\w` treat Devanagari vowel signs as non-word characters, so regex boundaries break inside words. The old substring rewrite turned every "योजना" into "योजनाा". Use `text.words` + `find_phrase`. |
| **Nukta-insensitive matching** | Users and ASR write both "ज़रूरी" and "जरूरी". `words()` strips the nukta. |
| **Long tail off by default** | The scraped corpus is mostly template stubs and misaligned fields (74% removed by curation; ~60 facts pass the gate). |
| **Conversation state belongs to the caller** | One pipeline (models, index) is shared; each browser session or CLI loop owns a `ConversationState`, so users never see each other's context. |
| **stdout is sacred in MCP mode** | stdio transport uses stdout for JSON-RPC. All diagnostics use `logging` (stderr). A test asserts every stdout line is JSON. |
| **TTS is best-effort** | A missing voice or binary must never hide the text answer. |
| **No speech → no transcription** | Whisper invents "Thank you." / "You" on silence and noise. `whisper.speech_seconds` rejects clips with < 0.3 s of voiced audio (adaptive noise floor), and segments Whisper itself marks as silence are dropped. |
| **Offline by default after setup** | Interviews and field use can't depend on Wi-Fi. Models are checked in the local cache; the theme uses system fonts (Gradio's default font comes from Google Fonts). The only remaining external request is Gradio's `async` iframe-resizer script, which fails harmlessly offline. |
| **Warm-up at launch** | `pipeline.warmup(speech=True)` loads the index, Whisper and TTS before the first user, so the first question isn't slow. |
| **Escape everything rendered in the UI** | User text, ASR text and data are HTML- and Markdown-escaped (`demo._user_text`, `demo._bot_text`). |
| **Honest evaluation** | Write held-out questions *before* tuning and report the blind number (holdout: 75.6% blind → 95.6% after general fixes). |

---

## 4. The knowledge base (`data/schemes_kb.json`)

```jsonc
{
  "id": "pm-kisan",                      // stable id used everywhere (eval files, MCP)
  "requires": ["farmer"],                // user must be one of these (discovery ranks low otherwise)
  "name": {"en": "PM-KISAN (…)", "hi": "पीएम-किसान (…)"},  // text before " (" is the short name
  "aliases": ["pm kisan", "पीएम किसान", …],  // lower-case Roman + Devanagari; whole-token matched
  "audience": ["farmer"],                // discovery: who it is for
  "needs": ["income"],                   // discovery: what it provides
  "min_age": 18, "max_age": null, "gender": "any" | "female",
  "source_url": "https://…", "helpline": "155261" | null,
  "review": ["what changed recently"],   // optional: facts to re-check first
  "summary": {"en": "…", "hi": "…"},     // one line, used in discovery lists and comparisons
  "fields": {                            // all four required, both languages
    "description": {...}, "eligibility": {...}, "benefits": {...}, "application_process": {...}
  }
}
```

**Tags** (defined in `agent/discovery.py`):
* audience: `farmer fisher livestock woman girl_child senior widow disabled student sc_st street_vendor artisan rural_worker entrepreneur pregnant poor youth urban everyone`
* needs: `income health housing gas loan business savings pension insurance crop_insurance education employment food electricity banking skills`

**Writing rules for facts:** 1–3 plain sentences per field (they are spoken aloud); no URLs in
the text (the source is shown separately); include the helpline in `application_process`;
real Devanagari Hindi, not Hinglish; when an amount changes often, say so and point to the
official source instead of stating a stale number.

---

## 5. Common changes

### Add or update a scheme
1. Edit `data/schemes_kb.json` (copy an existing entry). Bump the top-level `as_of` / `version`.
2. Add golden items for it in `eval/golden.jsonl` (each field, Hindi + English, one discovery query).
3. `make test && make eval`. `TestKB` checks completeness, that every alias resolves, and that
   every suggestion chip routes back to the same scheme. The index rebuilds automatically
   (its cache key hashes the KB file).

### A query is routed wrong
* **Wrong scheme / no scheme:** add an alias to the scheme.
* **Wrong field:** add a keyword to `_FIELD_KEYWORDS` in `kb.py`. Multi-word phrases outrank
  single words; ties resolve eligibility > benefits > application > description.
* **Wrong answer language:** `text.detect_language` compares Hinglish vs English grammar
  words. Add only *grammar* words, never scheme names that English speakers also use.
* **Discovery misses:** add vocabulary to `AUDIENCE_KEYWORDS` / `NEED_KEYWORDS` in `discovery.py`.
* Always add the failing query to `eval/golden.jsonl` first, then fix, then confirm `eval/holdout.jsonl`
  did not regress.

### Add an ASR correction
Add `"wrong": "right"` to `ASR_CORRECTIONS` in `asr/rewrite.py`. **The key must not be a real
word** (the old dictionary changed "किसी" → "किसे" and "आवाज़" → "आवास"). Add the correct
sentence that could contain it to `TestRewrite.CORRECT_SENTENCES`.

### Tune thresholds
`RELEVANCE_MIN_LATIN`, `RELEVANCE_MIN_DEVANAGARI` and `CLARIFY_MIN` in `config.py`. Re-run both
eval sets; they are the only calibration data.

### Change answer wording
Edit `agent/answer.py`. Keep `hi` and `en` in sync and keep spoken text free of symbols the
voices misread (`tts.speaker.speech_text` already maps `₹` and strips URLs).

### Add an ASR or TTS backend
Add a branch to `asr/whisper.backend()` / `_run()` or `tts/speaker.backend()` / `synthesize()`,
with a new `YS_*_BACKEND` value. Contract: ASR returns `(text, language)`; TTS returns a WAV path
or `None` and never raises.

### Add an MCP tool
Write a plain function in `mcp/server.py` that returns a dict (so it can be unit-tested), then
wrap it with `@mcp.tool` via `_dump`. Never `print` to stdout.

---

## 6. Evaluation workflow

* `eval/golden.jsonl`: development set; must stay ≥ 95% (enforced by `test_golden_set_pass_rate`).
* `eval/holdout.jsonl`: written after development. When you make a bigger change, **write ~20
  new held-out questions before tuning**, run once, and record that blind number.
* Item format: `{"query", "intent"?, "schemes"?, "field"?, "lang"?, "context"?: [previous turns]}`.
  Leaving `intent` out accepts any answering intent; `schemes[0]` must be top-1 for
  scheme/follow-up and top-3 otherwise.
* Reports go to `eval/*_report.json` (git-ignored).

---

## 7. Data pipeline (long tail and training data)

```bash
python -m yojana_sahayak.data_pipeline.extract --pdf-dir raw_pdfs --out data/schemes_raw.json
python -m yojana_sahayak.data_pipeline.generate_qa --input data/schemes_raw.json --out data/generated
python -m yojana_sahayak.data_pipeline.curate --input data/generated/train.jsonl data/generated/eval.jsonl --out data/curated
```
* `extract`: splits on known myscheme headings and cuts long sections at sentence ends.
* `generate_qa`: cleans navigation junk, skips empty fields (no stub answers), labels Roman-Hindi
  templates `hinglish`, and splits by scheme.
* `curate`: heuristic + stub filter → exact dedup → MinHash/LSH → optional `--semantic` →
  scheme-level split → contamination audit → `curation_report.json` + `DATASET_CARD.md`.

To serve the long tail: point `LONGTAIL_PATHS` at the new files, run
`YS_ENABLE_LONGTAIL=1 yojana-cli --build-index -v`, read the reject stats, spot-check facts, and
only then enable it in production.

---

## 8. Web app notes (`demo.py`, Gradio 6)

* Handlers are generators: first `yield` shows the user message and a "⏳" placeholder, the last
  replaces it. Every path must end with a real message; no exception may escape.
* `gr.State(ConversationState())` gives each browser session its own memory.
* Inline `<script>` in `gr.HTML` is not reliable; use native components (`gr.Dataset` for chips).
* `launch(footer_links=[])` hides Gradio's footer; the discovery form returns its own audio so the
  player never replays an older answer.
* UI is checked headless with Playwright (desktop 1366 px and mobile 390 px): no console errors.
* 👍/👎 is written to `data/feedback/feedback.jsonl`. It contains question text; treat it as user
  data.

---

## 9. Release checklist

- [ ] `yojana-cli --doctor` all ✅ (run with Wi-Fi off too)
- [ ] `make test`, `make eval`, `make lint` all green; holdout did not regress
- [ ] KB `as_of` updated; every `review` item re-checked against its source
- [ ] Web app smoke test: Hindi voice question, English text question, follow-up, discovery form,
      👍 feedback, "New conversation"
- [ ] MCP smoke test from a real client (Claude Desktop / Cursor)
- [ ] `docker build` + `docker run -p 7860:7860` + one text and one voice question
- [ ] README numbers (scheme count, accuracy, test count) match reality
