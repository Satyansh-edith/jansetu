"""
Offline speech recognition.

Backends (chosen by ``YS_ASR_BACKEND``, default ``auto``):
  * ``mlx``            — MLX Whisper large-v3-turbo on Apple Silicon (fastest on Mac)
  * ``faster-whisper`` — CTranslate2 Whisper on Linux/Windows/CPU (used in Docker)

Language: Whisper auto-detects; if it picks anything other than Hindi or
English (Hindi speech is often detected as Urdu, which comes out in Urdu
script), the clip is re-decoded with ``language="hi"``.
"""

from __future__ import annotations

import logging
import platform
import tempfile
import time
from functools import lru_cache

from yojana_sahayak.asr.rewrite import rewrite_query  # noqa: F401  (re-export)
from yojana_sahayak.config import (
    ASR_BACKEND, ASR_LANGUAGES, FASTER_WHISPER_MODEL, RECORD_DURATION_SEC,
    SAMPLE_RATE, WHISPER_MODEL,
)

log = logging.getLogger(__name__)


class ASRUnavailable(RuntimeError):
    """No speech-recognition backend is installed."""


def _has(module: str) -> bool:
    import importlib.util
    return importlib.util.find_spec(module) is not None


@lru_cache(maxsize=1)
def backend() -> str:
    choice = ASR_BACKEND
    if choice == "auto":
        is_apple_silicon = platform.system() == "Darwin" and platform.machine() == "arm64"
        if is_apple_silicon and _has("mlx_whisper"):
            return "mlx"
        if _has("faster_whisper"):
            return "faster-whisper"
        return "none"
    return choice


def audio_duration(path: str) -> float | None:
    try:
        import soundfile as sf
        return float(sf.info(path).duration)
    except Exception:
        return None


@lru_cache(maxsize=1)
def _faster_whisper_model():
    from faster_whisper import WhisperModel
    log.info("Loading faster-whisper model '%s' (CPU, int8)...", FASTER_WHISPER_MODEL)
    return WhisperModel(FASTER_WHISPER_MODEL, device="cpu", compute_type="int8")


MIN_SPEECH_SEC = 0.3        # less voiced audio than this = "nothing was said"
_NO_SPEECH_PROB = 0.6       # Whisper's own per-segment silence score


def speech_seconds(audio_path: str) -> float | None:
    """Seconds of voiced audio (energy above an adaptive noise floor).

    Whisper hallucinates on silence/noise ("Thank you.", "You", "धन्यवाद"), so
    clips without real speech are rejected before decoding. None = unreadable
    format (let Whisper/ffmpeg try).
    """
    try:
        import numpy as np
        import soundfile as sf
        audio, sr = sf.read(audio_path, dtype="float32", always_2d=True)
    except Exception:
        return None
    mono = audio.mean(axis=1)
    frame = max(1, int(sr * 0.025))
    n = len(mono) // frame
    if n == 0:
        return 0.0
    rms = np.sqrt((mono[: n * frame].reshape(n, frame) ** 2).mean(axis=1))
    floor = float(np.percentile(rms, 10))
    voiced = rms > max(0.006, 4 * floor)
    return float(voiced.sum()) * frame / sr


def _run(audio_path: str, language: str | None) -> tuple[str, str]:
    """Return (text, detected_language). Empty text if Whisper marks it as silence."""
    be = backend()
    if be == "mlx":
        import mlx_whisper
        out = mlx_whisper.transcribe(
            audio_path, path_or_hf_repo=WHISPER_MODEL, language=language,
            task="transcribe", word_timestamps=False, condition_on_previous_text=False,
        )
        segs = out.get("segments") or []
        if segs and all(sg.get("no_speech_prob", 0) > _NO_SPEECH_PROB for sg in segs):
            return "", out.get("language") or (language or "")
        return out["text"].strip(), out.get("language") or (language or "")
    if be == "faster-whisper":
        segments, info = _faster_whisper_model().transcribe(
            audio_path, language=language, task="transcribe", beam_size=5,
            vad_filter=True, condition_on_previous_text=False,
        )
        segs = [sg for sg in segments if sg.no_speech_prob <= _NO_SPEECH_PROB]
        return " ".join(sg.text.strip() for sg in segs).strip(), info.language
    raise ASRUnavailable(
        "No ASR backend installed. On Apple Silicon: pip install 'yojana-sahayak[mac]'. "
        "Elsewhere: pip install 'yojana-sahayak[cpu]'."
    )


def transcribe(audio_path: str, language: str | None = None, check_speech: bool = True) -> dict:
    """
    Transcribe an audio file.

    Args:
        audio_path: Path to an audio file (WAV recommended).
        language: Force a language code, or None to auto-detect (hi/en only).

    Returns:
        dict with 'text', 'language', 'latency_s', 'duration_s' and 'rtf'.
    """
    start = time.time()
    duration = audio_duration(audio_path)
    voiced = speech_seconds(audio_path)
    if check_speech and voiced is not None and voiced < MIN_SPEECH_SEC:
        log.info("No speech detected (%.2fs voiced)", voiced)
        return {"text": "", "language": language or "", "latency_s": round(time.time() - start, 3),
                "duration_s": duration, "rtf": None, "no_speech": True}
    text, lang = _run(audio_path, language)
    if language is None and lang not in ASR_LANGUAGES:
        log.info("ASR detected '%s'; re-decoding as Hindi", lang)
        text, lang = _run(audio_path, "hi")
    elapsed = time.time() - start
    return {
        "text": text,
        "language": lang,
        "latency_s": round(elapsed, 3),
        "duration_s": round(duration, 2) if duration else None,
        "rtf": round(elapsed / duration, 4) if duration else None,
    }


def record_mic(duration: int = RECORD_DURATION_SEC) -> str:
    """Record from the default microphone to a temporary WAV; caller deletes it."""
    import numpy as np  # noqa: F401
    import sounddevice as sd
    from scipy.io import wavfile

    print(f"  Recording {duration}s... SPEAK NOW")
    try:
        audio = sd.rec(int(duration * SAMPLE_RATE), samplerate=SAMPLE_RATE,
                       channels=1, dtype="float32")
        sd.wait()
    except Exception as exc:
        raise RuntimeError(f"Microphone recording failed: {exc}. Ensure microphone access is allowed.") from exc
    print("  ✓ Recording done")
    audio_int16 = (audio * 32767).astype("int16")
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        # Write to the existing handle; Windows may lock an open named file.
        wavfile.write(tmp, SAMPLE_RATE, audio_int16)
    return tmp.name
