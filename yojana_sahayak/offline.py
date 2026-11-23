"""
Offline mode.

After the one-time model download, the app must never touch the network:
no Hugging Face "is there a newer version?" calls, no Gradio analytics.
``enable_offline_if_ready()`` turns that on automatically when every
required model is already in the local cache. Call it before importing
huggingface_hub / transformers / gradio (the CLI does this first thing).
"""

from __future__ import annotations

import os
import platform
from pathlib import Path

from yojana_sahayak.config import EMBEDDING_MODEL, FASTER_WHISPER_MODEL, WHISPER_MODEL


def _hf_cache() -> Path:
    home = os.environ.get("HF_HOME")
    if os.environ.get("HF_HUB_CACHE"):
        return Path(os.environ["HF_HUB_CACHE"])
    return Path(home) / "hub" if home else Path.home() / ".cache" / "huggingface" / "hub"


def hf_model_cached(repo_id: str) -> bool:
    snap = _hf_cache() / f"models--{repo_id.replace('/', '--')}" / "snapshots"
    return snap.is_dir() and any(p.is_dir() and any(p.iterdir()) for p in snap.iterdir())


def asr_model_repo() -> str:
    is_apple = platform.system() == "Darwin" and platform.machine() == "arm64"
    if is_apple:
        return WHISPER_MODEL
    name = FASTER_WHISPER_MODEL
    return name if "/" in name else f"Systran/faster-whisper-{name}"


def required_models() -> dict[str, bool]:
    return {EMBEDDING_MODEL: hf_model_cached(EMBEDDING_MODEL),
            asr_model_repo(): hf_model_cached(asr_model_repo())}


def enable_offline_if_ready() -> bool:
    """Force offline mode if all models are cached. Returns True if enabled."""
    os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    if os.environ.get("YS_ALLOW_DOWNLOADS") == "1":
        return False
    if all(required_models().values()):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        return True
    return False
