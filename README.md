# 🇮🇳 JanSetu — जनसेतु

**Vercel frontend:** A standalone web catalogue is ready to deploy from this repository. See [VERCEL.md](VERCEL.md) for exact settings and feature boundaries.

> **Navigator development plan:** See [README_NAVIGATOR_PLAN.md](README_NAVIGATOR_PLAN.md) for the project review, feature milestones, acceptance criteria, and run/test/debug workflow.


An **offline, bilingual (Hindi + English) voice assistant for Indian government welfare schemes**.
Citizens can ask by voice or text — in Hindi, Hinglish or English — and get a short, sourced
answer about **who is eligible, what they get and how to apply**. People who don't know any
scheme names can simply describe themselves ("मैं विधवा हूं", "I am a farmer") and get a ranked
list of schemes that may fit them.

Runs entirely on the device after setup: no cloud APIs, no API keys.

**Ways to use it:** 🖥️ web app (voice + text) · ⌨️ CLI (one-shot, chat, voice loop) · 🤖 MCP server for AI agents

## Expanded catalogue — 29 November 2026

The curated dataset now contains **37 schemes: 29 central and 8 state**, with Hindi and English descriptions, eligibility summaries, benefits, application guidance and official source URLs.

New central entries: PM Vidyalaxmi, PM Shram Yogi Maan-Dhan, National Family Benefit Scheme and Rashtriya Vayoshri Yojana.

New state entries: Ladli Behna (Madhya Pradesh), Majhi Ladki Bahin (Maharashtra), Kanya Sumangala (Uttar Pradesh), SUBHADRA (Odisha), Pudhumai Penn (Tamil Nadu), Kanyashree and Swasthya Sathi (West Bengal), and Student Credit Card (Bihar).

Select your state in Find schemes or mention its full name in chat. State recommendations require a matching residence; named-scheme information remains available to everyone. Other states are selectable but have no curated state entries yet. New entries retain source-check dates and review notes; application windows and full eligibility are not automatically verified. Older records were not reverified during this expansion.

## Session profile and explained recommendations

In the web app or CLI chat, describe yourself first, then add a need: **“I am a farmer” → “I need a loan.”** The assistant retains the profile within that conversation and recalculates suggestions. The discovery form sets the same session profile used by chat; submitting the form replaces the earlier profile.

- Review remembered details with **`my profile`**; clear them with **`reset profile`** or **New conversation**.
- Correct facts explicitly, for example **“I am not a farmer, I am a student”** or **“My age is 35.”** Common English, Hindi and Hinglish negations are supported. New positive occupations are added unless the previous occupation is explicitly denied.
- Applicant and daughter's ages are stored separately. Common family references avoid assigning a relative's occupation or widow status to the applicant.
- Results show the profile used, match reasons, missing basic details, an official source URL and the catalogue date. Review flags are visible. Ambiguous follow-ups ask which suggested scheme you mean.

These are **potential matches**, not confirmed eligibility. Parsing is vocabulary-based; income amounts, complete state-specific eligibility rules, general household profiles and verified eligibility evaluation remain roadmap work. The profile is session-only; one-shot CLI calls and MCP profile discovery are independent requests. Reset clears active conversation memory; it does not delete earlier feedback records submitted with thumbs-up/down.

```mermaid
flowchart TD
    U["🗣️ Citizen<br/>Hindi · Hinglish · English"] --> W["🖥️ Web app / ⌨️ CLI"]
    AG["🤖 AI agent (Claude, Cursor…)"] --> MCP["🔧 MCP server<br/>5 tools · stdio"]

    W -->|voice| ASR["🎙️ Whisper (offline)<br/>MLX on Mac · faster-whisper on Linux/Windows<br/>auto language: hi/en"]
    W -->|text| RW
    ASR --> RW["✏️ ASR correction<br/>whole-word only"]
    RW --> R{"🧭 Router"}

    R -->|greeting| G["Canned intro"]
    R -->|scheme named| KB["📚 Curated KB<br/>37 schemes × 4 fields × hi/en<br/>source + as-of date"]
    R -->|"follow-up (iske…)"| KB
    R -->|"describes self / need"| D["🔎 Discovery<br/>profile → ranked schemes"]
    R -->|paraphrase| S["🔍 Semantic search<br/>FAISS + multilingual MiniLM"]
    S --> KB
    R -->|unclear / off-topic| C["Clarify or politely refuse"]

    KB --> A["✅ Answer in user's language<br/>+ source + helpline"]
    D --> A
    A --> T["🔊 TTS (offline)<br/>macOS say · espeak-ng"]

    MCP --> KB
    MCP --> D
    MCP --> S
```

---

## What makes the answers trustworthy

* **Curated facts, not generation.** Answers come from a hand-checked knowledge base
  ([`data/schemes_kb.json`](data/schemes_kb.json)) — 29 central and 8 state schemes, each with eligibility,
  benefits, how-to-apply and description **in Devanagari Hindi and English**, an official source URL,
  a helpline and an as-of date. No language model invents text.
* **Every answer shows its source** and reminds the user to confirm before applying.
* **Facts web-checked on 2026-11-23** for all 25 schemes, including recent changes (MGNREGA →
  VB-G RAM G with 125 days from 1 July 2026; Ayushman cover for all citizens 70+; Mudra Tarun Plus
  up to ₹20 lakh; PM SVANidhi ₹15k/25k/50k; PMAY-Urban 2.0 grant for EWS; free ration until 2028).
  Entries with recent or pending changes carry a `review` note in the KB.
* **Honest fallbacks.** Unclear questions get a clarifying question; schemes outside the KB get
  "not verified yet — check myscheme.gov.in" instead of a guess.

## Measured accuracy

Routing + answer accuracy is measured by [`yojana_sahayak/evaluate.py`](yojana_sahayak/evaluate.py):

| Set | Items | Pass | Notes |
|-----|------:|-----:|-------|
| [`eval/golden.jsonl`](eval/golden.jsonl) | 131 | **100%** | Developed alongside the code (not blind) |
| [`eval/holdout.jsonl`](eval/holdout.jsonl) | 45 | **95.6%** | Written later; **75.6% on first blind run**, then general fixes |

Rechecked on 29 November 2026 for the session-profile changes: **130 tests passed**, golden **131/131**, holdout **43/45**. The two existing holdout failures remain; details and browser verification are recorded in [the implementation progress log](README_NAVIGATOR_PLAN.md#validation-of-this-slice).

Each item checks intent (scheme / follow-up / discovery / compare / greeting / clarify /
out-of-domain), the scheme, the field asked about, and the answer language. Covered: Hindi,
Hinglish and English; Whisper-style misspellings; greetings mixed with questions; follow-ups;
comparisons; need-based discovery; off-topic questions. Answer latency is ~1–15 ms (text);
TTS adds ~0.8 s on macOS.

---

## Install & run

### Prerequisites
| | macOS | Linux | Windows |
|---|---|---|---|
| Hardware | Apple Silicon, 8 GB RAM | x86-64, 8 GB RAM | Windows 10/11 x64, 8 GB RAM |
| Python | 3.11 recommended | 3.11 recommended | **64-bit Python 3.11** |
| System tools | `brew install ffmpeg` | `sudo apt install ffmpeg espeak-ng` | FFmpeg + optional eSpeak NG (see below) |
| Internet | Required for initial model download | Required for initial model download | Required for initial model download |

Allow several GB of disk space for packages and models. GPU/CUDA is not required for the CPU setup.

### First-time setup — macOS (Apple Silicon)
```bash
git clone https://github.com/Satyansh-edith/jansetu.git
cd jansetu
python3.11 -m venv .v2env
source .v2env/bin/activate
pip install -e ".[all,mac]"        # app + web UI + MCP + tests + Apple speech models
yojana-cli --doctor --fix          # downloads the models once, then checks everything
```
If the doctor flags the Hindi voice: System Settings → Accessibility → Spoken Content →
System Voice → Manage Voices → tick **Hindi (Lekha)** and **English (India) (Rishi)**.

### First-time setup — Linux
```bash
git clone https://github.com/Satyansh-edith/jansetu.git
cd jansetu
python3 -m venv .v2env
source .v2env/bin/activate
pip install -e ".[all,cpu]"         # faster-whisper instead of MLX
sudo apt install ffmpeg espeak-ng
yojana-cli --doctor --fix
```

### First-time setup — Windows (PowerShell)
Install [Git for Windows](https://git-scm.com/download/win) and [Python 3.11 x64](https://www.python.org/downloads/windows/).
Install the [Microsoft Visual C++ x64 runtime](https://aka.ms/vs/17/release/vc_redist.x64.exe) if it is not already present; the [Whisper CPU runtime requires it on Windows](https://opennmt.net/CTranslate2/installation.html).
Run these commands in PowerShell. Calling the virtual environment's Python directly avoids activation-policy changes:

```powershell
git clone https://github.com/Satyansh-edith/jansetu.git
cd jansetu
py -3.11 -m venv .v2env
.\.v2env\Scripts\python.exe -m pip install --upgrade pip
.\.v2env\Scripts\python.exe -m pip install -e ".[all,cpu,mic]"
.\.v2env\Scripts\python.exe -m yojana_sahayak.cli --doctor --fix
.\.v2env\Scripts\python.exe -m yojana_sahayak.cli --gradio
```

- Install a Windows build of [FFmpeg](https://ffmpeg.org/download.html#build-windows), add its `bin` folder to your user PATH, and reopen PowerShell. Check `ffmpeg -version` and `ffprobe -version`. These support browser audio conversion.
- For spoken Hindi/English answers, install the x64 MSI from [eSpeak NG releases](https://github.com/espeak-ng/espeak-ng/releases). JanSetu detects it on PATH or in the standard `Program Files\eSpeak NG` directory. Without it, answers still appear as text.
- Accept your browser's microphone permission for `http://127.0.0.1:7860`. If recording fails, enable microphone access for desktop apps in Windows Settings → Privacy & security → Microphone.
- The first run downloads multilingual search and Whisper models. Subsequent runs use their local cache. Python dependencies use the CPU backend; do not install the Apple-only `mac` extra on Windows.
- CLI voice mode uses the `mic` extra above. To use it, replace `--gradio` with `--voice`. WAV playback uses Windows' built-in sound API.

To start again from the project folder:

```powershell
.\.v2env\Scripts\python.exe -m yojana_sahayak.cli --gradio
```

To test on Windows:

```powershell
.\.v2env\Scripts\python.exe -m pytest tests/ -q
.\.v2env\Scripts\python.exe -m ruff check yojana_sahayak tests
```

The [Windows compatibility workflow](.github/workflows/windows.yml) installs the CPU dependencies, runs the full suite, builds the UI, and checks speech-model loading on a native Windows runner. A successful run does not replace testing your physical microphone/speakers.

### Every time you run it — macOS / Linux
```bash
cd jansetu
source .v2env/bin/activate
yojana-cli --gradio                 # wait for "✓ ready … offline mode", then open the link
```
Open **http://127.0.0.1:7860** in Chrome, Edge or Safari. Stop the app with `Ctrl+C`.
After the first setup everything works with **Wi-Fi off** — once all models are cached the app
switches to offline mode by itself (no network calls, no analytics, system fonts only).

Shortcuts: `make demo` (web app) · `make chat` (terminal chat) · `make doctor` · `make test` · `make eval`.

### Docker
```bash
docker build -t yojana-sahayak .
docker run --rm -p 7860:7860 yojana-sahayak   # web app on http://localhost:7860
docker run -i --rm yojana-sahayak python -m yojana_sahayak.mcp.server   # MCP over stdio
```
Models and the index are downloaded/built at image build time; the container runs offline.
> Build status: every build step succeeds (dependencies, model downloads, index build inside the
> image), but the image is large (~5 GB, mostly PyTorch) — give Docker Desktop at least 15 GB of
> free disk. A full end-to-end container run is still on the roadmap.

---

## 🎬 Demo in 5 minutes (interview / presentation)

**Before the meeting** (2 min): close other apps that use port 7860, then
```bash
source .v2env/bin/activate
yojana-cli --doctor        # every line must be ✅ — it even speaks a question and checks the answer
yojana-cli --gradio        # wait for "✓ ready … offline mode", open http://127.0.0.1:7860
```
Allow microphone access in the browser once (Chrome/Safari allow it on `127.0.0.1`). Turn Wi-Fi
off if you want to prove it is offline.

**Script** (each step shows one capability):

| # | Do | What it shows |
|---|----|---------------|
| 1 | Click chip **"पीएम किसान में कितना पैसा मिलता है?"** | Hindi answer in Devanagari + Hindi voice, source and helpline under the answer |
| 2 | Type **`aur iske documents?`** | Conversation memory: the follow-up resolves to PM-KISAN's application process |
| 3 | Type **`How do I apply for Ayushman Bharat?`** | Answers follow the user's language (English) |
| 4 | Press 🎤, say **"मैं विधवा हूं, मेरे लिए कौन सी योजना है"**, stop | Offline Whisper → discovery: schemes for a person who doesn't know any scheme name |
| 5 | Tab **🔎 Find schemes** → tick *Farmer*, need *Loan* → Show | Structured eligibility matching (KCC first; street-vendor loans filtered out) |
| 6 | Type **`PM Kisan aur Ayushman me kya fark hai`** | Side-by-side comparison |
| 7 | Type **`What is the capital of France?`** then **`yojana batao`** | Polite refusal vs. a clarifying question — it never guesses |
| 8 | Open **⏱ Technical details** | Per-stage latency (answers in milliseconds, speech ~1–2 s) |
| 9 | Terminal: `make eval` | 131/131 golden, 43/45 held-out — and why the blind number (75.6%) is reported too |

**Talking points:** curated facts instead of LLM generation (why: the fine-tuned 1.5B model
hallucinated; wrong welfare info harms people) · Devanagari-safe token matching (the regex bug
that turned "योजना" into "योजनाा") · data curation found 74% of the training corpus was empty
template stubs and 61% eval leakage · silence detection so Whisper doesn't hallucinate
"Thank you" · honest held-out evaluation.

If something misbehaves live: **🗑 New conversation** resets memory; if the mic is blocked, type
or use the upload button next to the mic; `yojana-cli --chat` is a terminal fallback.

---

## How to use

### Web app — step by step
**Ask by typing** (tab **💬 पूछें / Ask**)
1. Type a question in Hindi, Hinglish or English — e.g. `PM Kisan ke liye kaun eligible hai?` —
   and press **Enter** or **पूछें ➤**. Or click one of the **सुझाव / Try asking** chips.
2. The answer appears with its **source, as-of date and helpline**, and is read aloud in the
   **🔊 Listen** player.
3. Ask a follow-up without repeating the scheme: `aur iske documents?`, `kitna milega?`.
   The chips below the chat change to the natural next questions.

**Ask by voice**
1. In **🎤 बोलकर पूछें**, click **Record** (allow the microphone the first time).
2. Speak your question, then click **Stop** — the answer comes automatically. What was heard is
   shown in your chat bubble (🎤 …). You can also upload an audio file with the ⬆ button.

**Find schemes without knowing their names** (tab **🔎 योजना खोजें / Find schemes**)
1. Tick who you are (farmer, widow, student, street vendor…), optionally age and gender.
2. Tick what you need (loan, pension, house, health…) → **योजनाएं दिखाएं / Show schemes**.
3. You're taken back to the chat with a ranked list; click a suggestion to see eligibility.
   (You can also just type it: `main kisan hoon, loan chahiye`.)

**Other controls**
* **जवाब की भाषा / Answer language**: *Auto* answers in the question's language; *हिंदी* or
  *English* forces one.
* **🗑 नई बातचीत / New conversation** clears the chat and the follow-up memory.
* **⏱ Technical details** shows timings and how the question was understood.
* 👍/👎 on an answer is saved locally to `data/feedback/feedback.jsonl`.
* **ℹ️ About** lists coverage, privacy and the disclaimer.

**Original schemes (25), plus 12 additions listed above:** PM-KISAN · Ayushman Bharat PM-JAY · Ujjwala · VB-G RAM G (ex-MGNREGA) ·
PM Awas Gramin / Urban · Mudra · Kisan Credit Card · Sukanya Samriddhi · Atal Pension · PMJJBY ·
PMSBY · Jan Dhan · Old-age / Widow / Disability pension · Matru Vandana · PM Vishwakarma ·
Fasal Bima · PM SVANidhi · Post-Matric Scholarship (SC) · Free ration (NFSA) · PM Surya Ghar ·
Stand-Up India · PMKVY. For anything else the app says so and points to myscheme.gov.in.

### Web app options
```bash
yojana-cli --gradio --port 7861     # different port (if 7860 is busy)
yojana-cli --gradio --host 0.0.0.0  # reachable from other devices on your Wi-Fi (e.g. a phone)
yojana-cli --gradio --share         # temporary public link (needs internet)
```
By default the app is only reachable from this computer (`127.0.0.1`).

### Command line
```bash
yojana-cli --text "PM Kisan ke liye kaun eligible hai?"   # one question
yojana-cli --text "पीएम किसान" --lang en                  # force the answer language
yojana-cli --chat                    # conversation with follow-ups; type 'new' to reset
yojana-cli --voice                   # press Enter, speak 6 s, hear the answer
yojana-cli --doctor                  # pre-flight check (add --fix to download missing models)
yojana-cli --eval                    # accuracy on the golden set
yojana-cli --build-index             # rebuild the search index after editing the KB
yojana-cli --mcp                     # MCP server on stdio
```
Add `-v` to any command for debug logs.

### MCP server (for AI agents)
Add to Claude Desktop / Cursor MCP settings (use your real path):
```json
{
  "mcpServers": {
    "yojana-sahayak": {
      "command": "/path/to/yojana-sahayak-assistant/.v2env/bin/python",
      "args": ["-m", "yojana_sahayak.mcp.server"]
    }
  }
}
```

| Tool | Purpose |
|------|---------|
| `get_scheme_details(scheme_name, field?, language?)` | Verified facts for a named scheme (alias-aware, flags ambiguity) |
| `check_eligibility(scheme_name, user_context?, language?)` | Criteria + age range + gender restriction |
| `find_schemes_for_profile(description, age?, language?)` | Discovery with reasons per match |
| `search_schemes(query, top_k)` | Semantic search (top_k 1–10) |
| `list_schemes()` | Covered schemes and KB date |

stdout carries JSON-RPC only; all logs go to stderr.

---

## Configuration

All settings are optional environment variables (see [`.env.example`](.env.example)):

| Variable | Default | Meaning |
|----------|---------|---------|
| `GRADIO_SERVER_NAME` / `GRADIO_SERVER_PORT` | `127.0.0.1` / `7860` | Web bind address |
| `YS_ASR_BACKEND` | `auto` | `mlx` (Mac) or `faster-whisper` |
| `YS_TTS_BACKEND` | `auto` | `say`, `espeak` or `none` |
| `YS_FASTER_WHISPER_MODEL` | `small` | Whisper size on Linux/Windows |
| `YS_ENABLE_LONGTAIL` | `0` | Also answer from the scraped corpus (see below) |
| `YS_USE_LLM` | `0` | Let the fine-tuned model rephrase long-tail facts |
| `YS_ALLOW_DOWNLOADS` | `0` | `1` disables automatic offline mode (allow model downloads) |

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `command not found: yojana-cli` | Activate the environment: `source .v2env/bin/activate` |
| `port 7860 … in use` | Another app is running — stop it, or `yojana-cli --gradio --port 7861` |
| A ❌ in `--doctor` for a model | Connect to the internet once and run `yojana-cli --doctor --fix` |
| Mic button does nothing / "No microphone" | Allow the microphone for `127.0.0.1` in the browser (🔒 in the address bar) and in macOS System Settings → Privacy → Microphone for your browser |
| "I couldn't hear you clearly" | Speak closer to the mic for at least a second; very short or silent clips are rejected on purpose |
| Answer is read in an English accent | Install the **Lekha** voice (see setup) — `--doctor` checks it |
| First start is slow | Normal: models load once (~5–10 s); later questions answer in milliseconds |
| Strange answer after many questions | Click **🗑 New conversation** to clear follow-up memory |

---

## Updating scheme facts

Edit [`data/schemes_kb.json`](data/schemes_kb.json) (each scheme: `aliases`, `audience`, `needs`,
`requires`, age/gender limits, `source_url`, `helpline`, `summary` and four fields in `en`/`hi`),
bump `as_of`, then:
```bash
make test && make eval          # KB completeness + aliases + golden accuracy
```
The search index rebuilds automatically when the KB changes (cached in `data/.index_cache/`).

---

## Data, training and known limitations

**Scraped long tail (disabled by default).** The original corpus (39,957 template QA pairs from
myscheme.gov.in PDFs) was audited: after an index-time quality gate
([`quality.py`](yojana_sahayak/quality.py)) only ~60 facts survive, and many of those are
still misaligned (fields containing contact blocks or UI text). Serving them would risk wrong
answers, so `YS_ENABLE_LONGTAIL=0`. The extraction code was fixed (section-aware parsing,
sentence-safe truncation, junk cleaning, no stub templates, scheme-level split) — re-run
`extract → generate_qa → curate` on freshly downloaded PDFs before enabling it.

**Curation** ([`curate.py`](yojana_sahayak/data_pipeline/curate.py)): heuristic + stub filter,
exact dedup, MinHash/LSH near-dedup, optional semantic dedup, scheme-level split on normalised
names, and a train↔eval contamination audit. Output: `data/curated/` with
`curation_report.json` and `DATASET_CARD.md`.

| Curation run on the original corpus | Rows |
|---|---:|
| Input (train + eval) | 39,957 |
| Removed: empty / junk / **template stubs** | 29,763 (74%) |
| Removed: exact duplicates | 2,933 |
| Removed: near-duplicates (MinHash/LSH) | 243 |
| **Curated train / eval** | **6,315 / 703** (1,749 / 204 schemes) |
| Eval rows leaked verbatim from train | 61.4% → **0%** |
| Eval schemes also in train | 100% → **0%** |
| Eval near-duplicates of train (shared templates) | 6.1% |

**Fine-tuned model.** [Qwen2.5-1.5B QLoRA](https://huggingface.co/Subh24ai/yojana-sahayak-qwen2.5-1.5b-qlora).
Its reported perplexity (1.15) / eval loss (0.2076) were measured on a split that shared 61% of
rows and 100% of schemes with training, so they reflect memorisation. The model is **not used**
for curated answers; retraining on the curated split is a roadmap item.

**Other limits:** state coverage limited to seven states; ASR accuracy
was benchmarked on 5 utterances only (WER 24%) and needs a larger test set; the Docker image
uses CPU Whisper `small` and espeak-ng, whose Hindi voice is robotic compared with macOS Lekha.

---

## Project structure

```
yojana_sahayak/
├── config.py              # settings (env-overridable, no import side effects)
├── text.py                # Devanagari-safe tokenising, language detection
├── kb.py                  # curated KB loader, alias + field resolution
├── quality.py             # data-quality gate shared by index and curation
├── agent/
│   ├── pipeline.py        # ASR → rewrite → respond → TTS; per-session state
│   ├── responder.py       # routing: greeting/scheme/compare/follow-up/discovery/search/clarify
│   ├── discovery.py       # profile extraction + scheme matching
│   └── answer.py          # bilingual wording
├── asr/{whisper,rewrite}.py
├── rag/retriever.py       # FAISS over KB (+ optional long tail), cached index
├── tts/speaker.py         # say / espeak-ng, best-effort
├── llm/generator.py       # optional MLX model phrasing with fallbacks
├── mcp/server.py          # MCP tools
├── demo.py                # Gradio web app
├── evaluate.py            # golden-set evaluation
├── doctor.py              # pre-flight check (yojana-cli --doctor)
├── offline.py             # automatic offline mode once models are cached
├── cli.py
└── data_pipeline/{extract,generate_qa,curate}.py
data/
├── schemes_kb.json         # ← the curated knowledge base (source of every answer)
├── asr_benchmark.json      # small Whisper benchmark (5 utterances)
├── curated/                # curation output + DATASET_CARD.md (generated)
└── train_clean.jsonl, eval_clean.jsonl   # raw scraped corpus (git-ignored)
eval/{golden,holdout}.jsonl  # accuracy test sets
tests/test_core.py           # 102 regression tests
scripts/setup_mlx_model.py   # convert the fine-tuned model to MLX (optional LLM)
notebooks/                   # QLoRA fine-tuning notebook (Kaggle)
DEVELOPMENT.md               # architecture, workflows, how to extend — for contributors
```

## Testing
```bash
make doctor   # demo-readiness check
make test     # pytest (unit + MCP stdio + golden ≥ 95%)
make eval     # golden + holdout reports in eval/
make lint
```

See [DEVELOPMENT.md](DEVELOPMENT.md) for the architecture, how to add a scheme, and release checks.

## Roadmap — before a public launch

1. **Confirm KB facts on the official portals.** All 25 schemes were web-checked on 2026-11-23
   against PIB releases, official portals and news reports (`checked` field in the KB); items
   in `review` are recent or pending changes. A human should still sign off before a public launch.
2. **Re-scrape the long tail** (fresh PDFs → `extract → generate_qa → curate`) and enable
   `YS_ENABLE_LONGTAIL` only if the quality report is clean.
3. **ASR benchmark** with ≥ 100 real utterances from different speakers and regions.
4. **Finish the Docker smoke test** — all build steps pass; run the container end to end on a
   machine with enough free disk.
5. **Retrain the fine-tuned model** on the curated split with honest metrics, or retire it.
6. **KB review cadence** — scheme rules change several times a year.
7. State schemes, and WhatsApp / IVR channels for users without a smartphone browser.

## Links
* Dataset: [Subh24ai/yojana-sahayak-instruct](https://huggingface.co/datasets/Subh24ai/yojana-sahayak-instruct)
* Model: [QLoRA](https://huggingface.co/Subh24ai/yojana-sahayak-qwen2.5-1.5b-qlora) · [merged](https://huggingface.co/Subh24ai/yojana-sahayak-qwen2.5-1.5b-merged)
* Author: [Subhash Gupta](https://linkedin.com/in/subhash24gupta) · [GitHub](https://github.com/Subh24ai)

## License & disclaimer
Apache 2.0. Scheme information comes from official government portals. **This is not an official
government service** — always confirm on the official site or helpline before applying.
