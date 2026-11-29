# 🇮🇳 How JanSetu Works — Complete Architectural & Operational Guide

**JanSetu (जनसेतु)** is an offline, privacy-first, bilingual (Hindi & English) AI voice and text assistant engineered to help Indian citizens discover, understand, and apply for central government welfare schemes.

This document provides an in-depth breakdown of how the system works end-to-end, its architectural layers, routing mechanics, data pipeline, and operational workflows.

---

## 1. High-Level Architecture & Philosophy

### Core Philosophy: Curated Facts vs. LLM Generation
Most AI assistants rely on generative Large Language Models (LLMs) to synthesize answers. In the domain of welfare schemes, LLMs present serious risks:
- **Hallucination of amounts and criteria**: An LLM might invent eligibility thresholds or subsidy amounts, leading citizens to make critical financial decisions on false premises.
- **Outdated rules**: Government scheme parameters change frequently (e.g., Ayushman Bharat expanding to all seniors 70+, Mudra Tarun Plus expanding to ₹20 lakh).
- **Repetition & Loop issues**: Smaller on-device models fine-tuned on web crawls frequently get stuck in repetitive loops or output scrape artifacts.

**JanSetu takes a deterministic, knowledge-first approach**:
- All scheme answers come directly from a **curated, hand-verified Knowledge Base** (`data/schemes_kb.json`) checked against official government gazettes, PIB releases, and portals.
- Queries are mapped through an **8-stage hierarchical router** that prefers exact alias matching, structured discovery, and conversational context before falling back to semantic vector search.
- When an answer is given, it is presented with the **exact government source URL**, the **as-of date**, and official **helpline numbers**.
- If a scheme is outside the knowledge base or the query is ambiguous, the system **honestly clarifies or directs the user to myscheme.gov.in** rather than guessing.

```
+-----------------------------------------------------------------------------------+
|                                  USER INTERFACES                                  |
|   Gradio Web App (Browser)   |   CLI (Text / Voice Loop)   |   MCP Server (AI)   |
+-----------------------------------------------------------------------------------+
                                         |
                                         v
                         +-------------------------------+
                         |     Input Audio or Text       |
                         +-------------------------------+
                                         |
                       [Voice]           |           [Text]
                          v              |              v
           +-----------------------------+       (direct text)
           |  Offline ASR (Whisper)      |              |
           |  - Silence/Energy Gate      |              |
           |  - MLX / faster-whisper     |              |
           |  - Auto-decode (Hindi/Eng)  |              |
           +-----------------------------+              |
                          |                             |
                          +--------------+--------------+
                                         |
                                         v
                         +-------------------------------+
                         |   Whole-Token ASR Rewrite     |
                         |   (Devanagari-safe correction)|
                         +-------------------------------+
                                         |
                                         v
                         +-------------------------------+
                         |    Yojana Pipeline Router     |
                         |    (agent/responder.py)       |
                         +-------------------------------+
                                         |
         +-------------------------------+-------------------------------+
         |               |               |               |               |
         v               v               v               v               v
    [Greeting /    [Named Scheme    [Follow-up       [Profile        [Semantic
      Thanks]        Lookup]         Pronoun]       Discovery]        Search]
         |               |               |               |               |
   Canned Intro    Alias tokens      Iske/Isme/     Audiences &     FAISS Vector
   & Capabilities  Longest match    Last scheme       Needs tags      Retrieval
         |               |               |               |               |
         +---------------+---------------+---------------+---------------+
                                         |
                                         v
                         +-------------------------------+
                         |  Bilingual Answer Formatter   |
                         |  - Hindi Devanagari / English |
                         |  - Sources, As-of & Helpline  |
                         |  - Follow-up Suggestion Chips |
                         +-------------------------------+
                                         |
                                         v
                         +-------------------------------+
                         |    Offline TTS Synthesis      |
                         |    - macOS 'say' (Lekha/Rishi)|
                         |    - Linux 'espeak-ng'        |
                         +-------------------------------+
                                         |
                                         v
                         +-------------------------------+
                         |    UI Output / Audio Play     |
                         +-------------------------------+
```

---

## 2. Core Subsystems & Components

### A. The End-to-End Orchestrator (`agent/pipeline.py`)
The `YojanaPipeline` class coordinates a single user turn:
1. **Stateless Core**: The pipeline holds shared heavy resources (the FAISS retriever, sentence transformer encoder, Whisper ASR engine, TTS handles).
2. **Per-Session State (`ConversationState`)**: Memory is passed in by the caller (per browser tab in Gradio or CLI instance). Multiple users querying the same server instance never see or corrupt each other's conversation history.
3. **Resilience**: The pipeline wraps internal failures gracefully. An audio transcription error or TTS failure will never crash the system or swallow the text answer.
4. **Latency Profiling**: Tracks per-stage execution times (`asr_latency`, `answer_latency`, `tts_latency`, `total_latency`) displayed in the UI's technical inspection accordion.

---

### B. Intelligent 8-Step Routing Engine (`agent/responder.py`)
Every incoming query passes through a strict precedence hierarchy:

```mermaid
flowchart TD
    Start["User Query (Rewritten)"] --> CheckEmpty{"1. Is query empty?"}
    CheckEmpty -- Yes --> ResEmpty["Prompt user to speak or type"]
    CheckEmpty -- No --> CheckGreet{"2. Greeting / Thanks / Meta?"}

    CheckGreet -- Yes --> ResGreet["Canned greeting & capability intro"]
    CheckGreet -- No --> CheckNamed{"3. Named Scheme in text?"}

    CheckNamed -- 1 Scheme --> ResScheme["Exact scheme answer for field"]
    CheckNamed -- >1 Schemes --> ResCompare["Side-by-side scheme comparison"]
    CheckNamed -- No --> CheckFollowup{"4. Explicit Follow-up Pronoun?<br/>('iske', 'isme', 'this', 'its')"}

    CheckFollowup -- Yes --> ResFollowup["Answer field for previous scheme"]
    CheckFollowup -- No --> CheckDiscovery{"5. Self description or Need?<br/>('main kisan hoon', 'ghar chahiye')"}

    CheckDiscovery -- Yes --> ResDiscovery["Rank schemes by structured profile"]
    CheckDiscovery -- No --> CheckShortField{"6. Short Field Question?<br/>(<= 7 words: 'kitna milega?')"}

    CheckShortField -- Yes --> ResFollowup2["Answer field for previous scheme"]
    CheckShortField -- No --> CheckSemantic{"7. Semantic Search (FAISS)<br/>Score >= Threshold?"}

    CheckSemantic -- Yes --> ResSemantic["Answer from KB or Long-Tail"]
    CheckSemantic -- No --> CheckClarify{"8. Contains scheme keywords?"}

    CheckClarify -- Yes --> ResClarify["Clarifying question + myscheme link"]
    CheckClarify -- No --> ResOOD["Polite out-of-domain refusal"]
```

1. **Empty Query**: Prompts the user to type or speak.
2. **Greeting / Thanks / Meta**: Checks if only greeting or courtesy words remain (e.g. "Namaste", "Thank you", "Who are you"). If substantive words accompany the greeting (e.g., "Namaste, PM Kisan ka paisa kab aayega?"), it proceeds down the tree.
3. **Named Scheme(s)**: Token-level alias matching (`kb.find_schemes`). Matches longest alias first. If multiple schemes appear (e.g., "PM Kisan aur Ayushman Bharat me kya fark hai"), it triggers a structured comparison.
4. **Explicit Follow-up**: Detects back-referencing pronouns (`iske`, `iska`, `iski`, `isme`, `this`, `it`) when a previous scheme exists in `ConversationState`.
5. **Discovery (Profile Matching)**: Unstructured query where the user describes who they are or what they need without naming a scheme.
6. **Implicit Follow-up**: Short phrases (≤ 7 words, e.g. "kitna milega?", "documents?") asked right after a scheme answer resolve to that scheme's respective field.
7. **Semantic Search**: FAISS vector search across scheme embeddings using script-aware thresholds (0.55 for Latin, 0.45 for Devanagari).
8. **Clarification vs. Out-of-Domain**: If query contains welfare keywords ("yojana", "pension", "apply", "labh") but is unclear, asks for clarification and points to `myscheme.gov.in`. If completely off-topic ("What is the capital of France?"), politely declines.

---

### C. Curated Knowledge Base (`kb.py` & `data/schemes_kb.json`)
The foundation of the assistant's factual accuracy.
- **Coverage**: 25 major central welfare schemes: PM-KISAN, Ayushman Bharat PM-JAY, Pradhan Mantri Ujjwala Yojana, VB-G RAM G (formerly MGNREGA), PM Awas Yojana (Gramin & Urban), PM Mudra Yojana, Kisan Credit Card, Sukanya Samriddhi Yojana, Atal Pension Yojana, PMJJBY, PMSBY, PM Jan Dhan Yojana, National Social Assistance Program (Old Age, Widow, Disability), PM Matru Vandana Yojana, PM Vishwakarma, PM Fasal Bima Yojana, PM SVANidhi, Post-Matric Scholarship (SC), Free Ration (NFSA), PM Surya Ghar Muft Bijli Yojana, Stand-Up India, PMKVY.
- **Fields**: Each entry has 4 mandatory fields in both Hindi (Devanagari) and English:
  - `description` (योजना क्या है / About)
  - `eligibility` (कौन पात्र है / Who is eligible)
  - `benefits` (क्या मिलता है / Benefits)
  - `application_process` (आवेदन कैसे करें / How to apply)
- **Field Intent Detection (`detect_field`)**: Uses weighted token and phrase matching:
  - Multi-word phrases outrank single words ("apply kar sakte" = 3 vs "apply" = 1; "kaise milega" = 3 vs "milega" = 1).
  - Tie-breaking hierarchy: `eligibility` > `benefits` > `application_process` > `description`.
- **Contextual Disambiguation**: "PM Awas Yojana" matches both Gramin (rural) and Urban variants; the resolver inspects surrounding tokens for rural cues ("gaon", "gramin", "dehat") or urban cues ("city", "shahar", "nagar") to select the exact scheme.

---

### D. Devanagari-Safe Natural Language Processing (`text.py`)
Standard NLP libraries break when processing Indian languages:
- **The Regex Trap**: In Python `re`, `\b` (word boundary) and `\w` (word char) treat Devanagari vowel signs (matras like ा, ि, ी, ु, ू) as non-word characters. As a result, boundary replacement regexes split inside words, corrupting text (e.g., turning "योजना" into "योजनाा").
- **Custom Tokenizer**: `text.words()` and `tokens_with_separators()` use explicit Unicode ranges (`A-Za-z0-9ऀ-ॣ०-ॿ`) excluding the danda punctuation (।, ॥).
- **Nukta Normalization**: Normalizes Hindi characters with diacritical dots (`strip_nukta`), ensuring "ज़रूरी" and "जरूरी" compare as identical.
- **Language & Script Detection (`detect_language`)**:
  - Counts Devanagari codepoints; if ≥ 30% of alphabetic chars are Devanagari, classifies as `hi`.
  - For Latin-script text, compares frequency of Hinglish grammatical markers (`hai`, `ke`, `liye`, `kaun`, `milega`) against English grammatical markers (`the`, `what`, `who`, `how`) to distinguish Hinglish from English.

---

### E. Profile Extraction & Scheme Discovery (`agent/discovery.py`)
When a citizen does not know scheme names, the discovery engine matches their demographic and situational profile:
1. **Audience Tags**: Farmer, Fisher, Livestock/Dairy, Woman, Girl Child, Senior (60+), Widow, Person with Disability, Student, SC/ST, Street Vendor, Artisan, Rural Laborer, Small Business Entrepreneur, Pregnant/Maternal, BPL/Poor, Youth/Job Seeker, Urban.
2. **Needs Tags**: Income support, Healthcare/Hospital, Housing, Cooking Gas, Loans, Savings, Pension, Insurance, Crop Insurance, Education/Scholarship, Employment/Work, Food/Ration, Electricity/Solar, Bank Account, Skill Training.
3. **Structured Scoring Formula**:
   $$\text{Score} = 3.0 \times |\text{Needs Match}| + 2.0 \times |\text{Audience Match}|$$
   - Hard constraints: Minimum and maximum age criteria, gender exclusions (e.g. women-only schemes excluded for men).
   - Penalty dampening ($0.3\times$): Scheme requires a specific prerequisite not affirmed by user (e.g., disability pension requires explicit disability).
   - Transparency: Every recommended scheme comes with explicit reasons explaining why it matched the citizen's profile.

---

### F. Semantic Retrieval Engine (`rag/retriever.py`)
- **Embedding Model**: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (encodes semantic meaning across Hindi, Hinglish, and English into 384-dimensional dense vectors).
- **Vector Index**: FAISS `IndexFlatIP` (Exact Inner Product on normalized vectors, computing Cosine Similarity).
- **Index Cache**: Cached on disk at `data/.index_cache/<hash>.faiss` with SHA-1 fingerprinting of the KB content and embedding configuration, making cold restarts instantaneous.
- **Quality Gate**: Prevents low-confidence matches from fabricating answers.

---

### G. Speech Processing Pipeline (`asr/` and `tts/`)

#### 1. Automatic Speech Recognition (ASR)
- **Engines**:
  - Apple Silicon macOS: `mlx-whisper` running `mlx-community/whisper-large-v3-turbo` on Apple Neural Engine / Metal GPU.
  - Linux / Windows / Docker: `faster-whisper` running quantized `small` model (int8) on CPU.
- **Voice Activity & Energy Detection (`speech_seconds`)**:
  - Whisper models are notorious for hallucinating text (such as "Thank you.", "You", "धन्यवाद") on silence, static, or background hiss.
  - JanSetu computes RMS energy over 25ms frames against an adaptive 10th-percentile noise floor.
  - Clips with < 0.3s of voiced energy are rejected upfront as "no speech heard", without invoking Whisper.
- **Urdu Script Re-decode Protection**:
  - Whisper frequently detects conversational Hindi as Urdu (`ur`), which outputs text in Arabic/Persian script.
  - When detected language is outside `("hi", "en")`, the pipeline forces a second decode pass with `language="hi"`.
- **Whole-Token Correction Dictionary (`asr/rewrite.py`)**:
  - Corrects common acoustic misrecognitions (e.g., "पी-एम किसान" → "पीएम किसान", "आइसमान" → "आयुष्मान", "उज्जुला" → "उज्ज्वला").
  - Matches whole tokens only, preventing inadvertent modification of valid words.

#### 2. Text-to-Speech (TTS)
- **Engines**:
  - macOS: Built-in `say` command with high-quality regional voices:
    - Hindi: **Lekha** (`hi_IN`)
    - English (India): **Rishi** (`en_IN`)
  - Linux / Docker: `espeak-ng` with `hi` and `en-in` voices.
- **Formatting Sanitization**: Strips URLs, expands symbols into pronounceable speech ("₹" → "Rs. ", "–" → " to ").
- **Non-blocking Best-Effort Delivery**: Synthesizes into temporary WAV files managed by a rolling 50-file cache. If speech fails, the text answer is still rendered seamlessly.

---

### H. Model Context Protocol (MCP) Server (`mcp/server.py`)
Enables external AI agents (such as Claude Desktop, Cursor, or autonomous agent teams) to use JanSetu as an authoritative welfare scheme knowledge tool over `stdio`:

| MCP Tool | Function & Parameters | Returns |
| :--- | :--- | :--- |
| `get_scheme_details` | `scheme_name: str, field?: str, language?: str` | Verified facts, official URL, helpline, and recent revision notices. |
| `check_eligibility` | `scheme_name: str, user_context?: str, language?: str` | Specific eligibility rules, age bounds, gender rules, and criteria comparison advice. |
| `find_schemes_for_profile`| `description: str, age?: int, language?: str` | Ranked schemes matching profile with explicit match reasons. |
| `search_schemes` | `query: str, top_k?: int` | Semantic search across scheme facts. |
| `list_schemes` | *no arguments* | List of all 25 curated schemes and knowledge base as-of date. |

*Protocol Hygiene*: stdio is reserved exclusively for JSON-RPC messages; all logging is redirected to stderr.

---

## 3. Evaluation & Verification Benchmarks

System routing and answer quality are validated through continuous automated benchmarks in `yojana_sahayak/evaluate.py`:

| Test Suite | File | Count | Accuracy | Focus Area |
| :--- | :--- | :---: | :---: | :--- |
| **Golden Test Set** | `eval/golden.jsonl` | 131 | **100%** | Comprehensive regression suite covering all 25 schemes, 4 fields, Hindi/Hinglish/English queries, and conversational follow-ups. |
| **Held-Out Test Set** | `eval/holdout.jsonl` | 45 | **95.6%** | Blind real-world phrasing, edge cases, combined greeting-questions, and out-of-domain traps. (Initial blind run: 75.6%). |
| **Unit Test Suite** | `tests/test_core.py` | 102 | **100%** | ASR token rewrite safety, Devanagari regex immunity, KB completeness, alias disambiguation, MCP tool contracts. |

---

## 4. How to Run the Project

### Environment Setup
The project requires **Python 3.10 – 3.12** (Python 3.11 tested and recommended).

```bash
# 1. Activate the environment
source .v2env/bin/activate

# 2. Check system readiness with Doctor
yojana-cli --doctor

# 3. Launch the Web Interface
yojana-cli --gradio
```
Access the web application at **http://127.0.0.1:7860**.

### Command Line Options

```bash
# One-shot text query
yojana-cli --text "PM Kisan ke liye kaun eligible hai?"

# Interactive terminal chat with memory
yojana-cli --chat

# Interactive voice loop (microphone -> answer -> speaker)
yojana-cli --voice

# Pre-flight demo self-test (checks models, cache, audio, sample queries)
yojana-cli --doctor

# Run evaluation benchmarks
make eval

# Run unit tests
make test

# Launch MCP server for AI clients
yojana-cli --mcp
```

---

## 5. Summary Matrix of Files & Directories

| Path | Primary Function |
| :--- | :--- |
| `data/schemes_kb.json` | The authoritative knowledge base containing 25 verified welfare schemes. |
| `yojana_sahayak/agent/pipeline.py` | Orchestrates single-turn execution from audio/text to formatted output. |
| `yojana_sahayak/agent/responder.py` | The 8-stage decision tree routing queries to the correct response handler. |
| `yojana_sahayak/agent/discovery.py` | Natural language profile extraction and structured scheme ranking. |
| `yojana_sahayak/agent/answer.py` | Bilingual wording templates, source links, and suggestion chip generators. |
| `yojana_sahayak/kb.py` | Knowledge base loader, alias indexing, and field intent classifier. |
| `yojana_sahayak/text.py` | Devanagari-safe tokenization, nukta stripping, and script/language detection. |
| `yojana_sahayak/rag/retriever.py` | FAISS vector retrieval engine over multilingual MiniLM embeddings. |
| `yojana_sahayak/asr/whisper.py` | Offline speech-to-text with voice energy detection and language re-decode. |
| `yojana_sahayak/asr/rewrite.py` | Whole-token acoustic correction dictionary for speech recognition. |
| `yojana_sahayak/tts/speaker.py` | Best-effort text-to-speech audio synthesis using native system voices. |
| `yojana_sahayak/mcp/server.py` | FastMCP server exposing scheme retrieval tools over standard I/O. |
| `yojana_sahayak/demo.py` | Gradio 6 web interface with audio recording, tabs, and session state. |
| `yojana_sahayak/doctor.py` | Pre-flight diagnostics checking python dependencies, models, audio, and ports. |

