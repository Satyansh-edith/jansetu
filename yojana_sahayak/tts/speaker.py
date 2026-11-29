"""
Offline text-to-speech, best-effort.

Backends (``YS_TTS_BACKEND``, default ``auto``):
  * ``say``    — macOS system voices: Lekha (hi-IN) for Hindi, Rishi (en-IN) for English
  * ``espeak`` — espeak-ng on Linux/Windows/Docker (voices ``hi`` and ``en-in``)
  * ``none``   — no audio

``synthesize`` never raises: if speech fails, the caller still shows the text
answer. Generated files live in one temp folder that keeps only the newest
``TTS_KEEP_FILES`` files, so a long-running server does not fill the disk.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from functools import lru_cache
from pathlib import Path

from yojana_sahayak.config import TTS_BACKEND, TTS_KEEP_FILES
from yojana_sahayak.text import detect_language as _detect_script_language

log = logging.getLogger(__name__)

_VOICES = {
    "say": {"hi": "Lekha", "en": "Rishi"},
    "espeak": {"hi": "hi", "en": "en-in"},
}
_AUDIO_DIR = Path(tempfile.gettempdir()) / "yojana_sahayak_tts"


def detect_language(text: str) -> str:
    """'hi' if the text is mainly Devanagari, else 'en' (voice selection)."""
    return "hi" if _detect_script_language(text) == "hi" else "en"


@lru_cache(maxsize=1)
def backend() -> str:
    if TTS_BACKEND != "auto":
        return TTS_BACKEND
    if sys.platform == "darwin" and shutil.which("say"):
        return "say"
    if _espeak_executable():
        return "espeak"
    return "none"


def _espeak_executable() -> str | None:
    executable = shutil.which("espeak-ng") or shutil.which("espeak")
    if executable:
        return executable
    if sys.platform == "win32":
        for variable in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
            root = os.environ.get(variable)
            if root:
                candidate = Path(root) / "eSpeak NG" / "espeak-ng.exe"
                if candidate.is_file():
                    return str(candidate)
    return None


@lru_cache(maxsize=4)
def _say_voice_available(voice: str) -> bool:
    try:
        out = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=10)
        return any(line.split()[0] == voice for line in out.stdout.splitlines() if line.strip())
    except Exception:
        return False


def speech_text(text: str) -> str:
    """Make text speakable: drop URLs, expand symbols the voices misread."""
    text = re.sub(r"https?://\S+|www\.\S+", "", text)
    text = text.replace("₹", "Rs. ").replace("–", " to ").replace("→", " ")
    return re.sub(r"\s+", " ", text).strip()


def _cleanup() -> None:
    files = sorted(_AUDIO_DIR.glob("*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[TTS_KEEP_FILES:]:
        old.unlink(missing_ok=True)


def synthesize(text: str, lang: str | None = None,
               output_path: str | None = None) -> str | None:
    """Speak ``text`` to a WAV file. Returns its path, or None if TTS is unavailable."""
    be = backend()
    text = speech_text(text or "")
    if be == "none" or not text:
        return None
    lang = lang or detect_language(text)
    if output_path is None:
        _AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        output_path = str(_AUDIO_DIR / f"{uuid.uuid4().hex}.wav")
    try:
        if be == "say":
            voice = _VOICES["say"]["hi" if lang == "hi" else "en"]
            cmd = ["say"]
            if _say_voice_available(voice):
                cmd += ["-v", voice]
            # "--" stops option parsing so text starting with "-" is spoken, not parsed.
            cmd += ["--file-format=WAVE", "--data-format=LEI16@22050", "-o", output_path, "--", text]
        elif be == "espeak":
            exe = _espeak_executable()
            if not exe:
                return None
            voice = _VOICES["espeak"]["hi" if lang == "hi" else "en"]
            cmd = [exe, "-v", voice, "-s", "150", "-w", output_path, "--", text]
        else:
            return None
        subprocess.run(cmd, check=True, capture_output=True, timeout=60)
        _cleanup()
        return output_path
    except Exception as exc:  # best-effort: never break the answer
        log.warning("TTS failed (%s): %s", be, exc)
        return None


def play(audio_path: str | None) -> None:
    """Play an audio file through the speakers (CLI only)."""
    if not audio_path:
        return
    if sys.platform == "win32":
        import winsound
        try:
            winsound.PlaySound(audio_path, winsound.SND_FILENAME)
        except RuntimeError as exc:
            log.warning("Audio playback failed: %s", exc)
        return
    player = shutil.which("afplay") or shutil.which("aplay") or shutil.which("paplay")
    if player:
        subprocess.run([player, audio_path], check=False)
