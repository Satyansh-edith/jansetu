"""Centralized configuration. Everything here is side-effect free at import time."""

import os
from pathlib import Path

# Load .env if present (no-op when python-dotenv is absent)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _env_bool(name: str, default: bool) -> bool:
    return _env(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# ── Paths ─────────────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = Path(_env("YS_DATA_DIR", str(PROJECT_ROOT / "data")))

KB_PATH = str(DATA_DIR / "schemes_kb.json")
# Long-tail facts (scraped corpus). Both files are optional; git-ignored.
LONGTAIL_PATHS = [str(DATA_DIR / "train_clean.jsonl"), str(DATA_DIR / "eval_clean.jsonl")]
# The current scraped corpus is too noisy to answer from (misaligned fields,
# UI fragments; see DEVELOPMENT.md), so it is OFF by default. Re-extract
# the data (data_pipeline/extract.py) and re-run the quality report before
# enabling: YS_ENABLE_LONGTAIL=1.
ENABLE_LONGTAIL = _env_bool("YS_ENABLE_LONGTAIL", False)
INDEX_CACHE_DIR = Path(_env("YS_INDEX_CACHE", str(DATA_DIR / ".index_cache")))
FEEDBACK_PATH = Path(_env("YS_FEEDBACK_PATH", str(DATA_DIR / "feedback" / "feedback.jsonl")))
GOLDEN_PATH = str(PROJECT_ROOT / "eval" / "golden.jsonl")

# ── HuggingFace ───────────────────────────────────────────────────────────────
HF_USERNAME = "Subh24ai"
HF_DATASET = f"{HF_USERNAME}/yojana-sahayak-instruct"
HF_MODEL_MERGED = f"{HF_USERNAME}/yojana-sahayak-qwen2.5-1.5b-merged"
HF_MODEL_QLORA = f"{HF_USERNAME}/yojana-sahayak-qwen2.5-1.5b-qlora"
BASE_MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
LOCAL_MLX_DIR = PROJECT_ROOT / "mlx-yojana"


def resolve_mlx_model() -> str:
    """Local 4-bit MLX model if converted, else the HF merged model (downloads once)."""
    return str(LOCAL_MLX_DIR) if LOCAL_MLX_DIR.is_dir() else HF_MODEL_MERGED


# ── ASR ───────────────────────────────────────────────────────────────────────
# Backend: "auto" (MLX on Apple Silicon, faster-whisper elsewhere), "mlx", "faster-whisper".
ASR_BACKEND = _env("YS_ASR_BACKEND", "auto")
WHISPER_MODEL = _env("YS_WHISPER_MODEL", "mlx-community/whisper-large-v3-turbo")
FASTER_WHISPER_MODEL = _env("YS_FASTER_WHISPER_MODEL", "small")
ASR_LANGUAGES = ("hi", "en")       # anything else detected (e.g. Urdu) → re-run as Hindi
SAMPLE_RATE = 16000
RECORD_DURATION_SEC = 6

# ── TTS ───────────────────────────────────────────────────────────────────────
# Backend: "auto" (macOS say → espeak-ng → none), "say", "espeak", "none".
TTS_BACKEND = _env("YS_TTS_BACKEND", "auto")
TTS_KEEP_FILES = 50                 # rolling cache of generated audio files

# ── Retrieval ─────────────────────────────────────────────────────────────────
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
RAG_TOP_K = 3
# Cosine thresholds for accepting a semantic match as "about a scheme".
# Multilingual MiniLM scores Devanagari queries lower, hence two thresholds.
# Calibrated on eval/golden.jsonl — re-run `python -m yojana_sahayak.evaluate`
# after changing them.
RELEVANCE_MIN_LATIN = 0.55
RELEVANCE_MIN_DEVANAGARI = 0.45
# Below these, a query with scheme-domain words gets a clarifying question
# instead of a refusal.
CLARIFY_MIN = 0.30

# ── Conversation ──────────────────────────────────────────────────────────────
MAX_HISTORY_TURNS = 5
MAX_COMPARE_SCHEMES = 3
MAX_DISCOVERY_RESULTS = 5

# ── Optional LLM phrasing (long-tail facts only) ──────────────────────────────
# Curated KB answers never go through the model. The fine-tuned 1.5B model is
# prone to looping, so it is off by default; when on, it only rephrases
# long-tail facts and falls back to the fact on degenerate output.
USE_LLM_GENERATION = _env_bool("YS_USE_LLM", False)
LLM_MAX_TOKENS = 120
LLM_TEMPERATURE = 0.0
SYSTEM_PROMPT = (
    "You are Yojana Sahayak, a helpful assistant for Indian government welfare schemes. "
    "Rules:\n"
    "1. Answer ONLY using the Reference provided. Do not add information not in the Reference.\n"
    "2. Be direct and brief — 2 to 4 sentences maximum. Stop immediately after answering.\n"
    "3. Reply in the same language the user used (Hindi, English, or Hinglish).\n"
    "4. If the Reference does not contain the answer, say exactly: "
    "'Mujhe is baare mein specific jankari nahi hai.' Do NOT guess or make up information.\n"
    "5. Never output lists, bullet points, or step numbers. Plain sentences only."
)

# ── Web UI ────────────────────────────────────────────────────────────────────
GRADIO_SERVER_NAME = _env("GRADIO_SERVER_NAME", "127.0.0.1")
GRADIO_SERVER_PORT = int(_env("GRADIO_SERVER_PORT", "7860"))

# ── Data-quality markers ──────────────────────────────────────────────────────
# Web-scrape / navigation artifacts. Any text containing one is rejected from
# the index (never truncated-and-kept).
SCRAPE_MARKERS = (
    "sEligibility", "Application ProcessDocuments Required",
    "Frequently Asked Questions", "Sources And References",
    "Something went wrong", "Was this helpful", "Are you sure",
    "sign out", "Sign Out", "CancelSign", "Sign OutEng", "NowDocuments Required",
    "NowCheck", "Check Eligibility", "Apply Now", "﻿",
)

# Phrases the fine-tuned model hallucinates. Applied ONLY to model output,
# never to curated or retrieved facts (several are ordinary Hindi phrases).
LLM_NOISE_MARKERS = (
    "इस प्रकार,", "Is prakar,", "Hamaare eligibility", "hamaare eligibility",
    "Additional eligibility", "उप-संस्करण", "यहाँ दिखाया गया", "उन्हें देखना और चुनना",
    "विश्वसनीयताओं", "उप-सेवान", "फॉलो करना और उन्हें", "कार्यक्रम: और", "असलेले",
    "इन दो प्राचीन", "प्राचीन व्यक्ति",
)
