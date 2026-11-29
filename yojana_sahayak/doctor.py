"""
Pre-flight check — run before every demo:

    yojana-cli --doctor          # check everything (offline)
    yojana-cli --doctor --fix    # also download any missing model (needs internet once)

Verifies dependencies, models in the local cache, voices, the knowledge base,
real answers to sample questions, and a full voice round-trip
(speech synthesis → Whisper → answer). Exit code 0 means demo-ready.
"""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time

OK, WARN, FAIL = "✅", "⚠️ ", "❌"


class Report:
    def __init__(self):
        self.failed = 0
        self.warned = 0

    def line(self, status: str, label: str, detail: str = "") -> None:
        if status == FAIL:
            self.failed += 1
        elif status == WARN:
            self.warned += 1
        print(f"  {status} {label}" + (f" — {detail}" if detail else ""))


def _has(mod: str) -> bool:
    return importlib.util.find_spec(mod) is not None


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def run(fix: bool = False) -> int:
    from yojana_sahayak.config import GRADIO_SERVER_PORT
    from yojana_sahayak.offline import enable_offline_if_ready, required_models

    r = Report()
    print("\nJanSetu — pre-flight check\n")

    # 1. Environment ------------------------------------------------------------
    print("Environment")
    v = sys.version_info
    r.line(OK if v >= (3, 10) else FAIL, f"Python {v.major}.{v.minor}", "" if v >= (3, 10) else "need ≥ 3.10")
    for mod, label, hint in [
        ("sentence_transformers", "sentence-transformers", "pip install -e ."),
        ("faiss", "faiss", "pip install -e ."),
        ("gradio", "gradio (web app)", "pip install -e '.[demo]'"),
        ("mcp", "mcp (MCP server)", "pip install -e '.[mcp]'"),
    ]:
        r.line(OK if _has(mod) else FAIL, label, "" if _has(mod) else hint)
    from yojana_sahayak.asr.whisper import backend as asr_backend
    asr_mod = {"mlx": "mlx_whisper", "faster-whisper": "faster_whisper"}.get(asr_backend())
    if asr_mod and not _has(asr_mod):
        asr_mod = None
    r.line(OK if asr_mod else FAIL, f"speech recognition ({asr_mod or 'none'})",
           "" if asr_mod else "pip install -e '.[mac]'  (or '.[cpu]' on Linux/Windows)")
    ffmpeg_hint = {"Darwin": "brew install ffmpeg", "Windows": "Install FFmpeg and add its bin folder to PATH"}.get(
        platform.system(), "sudo apt install ffmpeg")
    r.line(OK if shutil.which("ffmpeg") else WARN, "ffmpeg",
           "" if shutil.which("ffmpeg") else ffmpeg_hint + " (for uploaded audio)")
    r.line(OK if shutil.which("ffprobe") else WARN, "ffprobe",
           "" if shutil.which("ffprobe") else ffmpeg_hint + " (for Gradio audio output)")

    # 2. Models -----------------------------------------------------------------
    print("\nModels (local cache)")
    missing = [m for m, ok in required_models().items() if not ok]
    if missing and fix:
        os.environ["YS_ALLOW_DOWNLOADS"] = "1"
        for m in missing:
            print(f"  … downloading {m}")
            try:
                from huggingface_hub import snapshot_download
                snapshot_download(m)
            except Exception as exc:
                r.line(FAIL, f"download {m}", str(exc))
    for m, ok in required_models().items():
        r.line(OK if ok else FAIL, m, "" if ok else "missing — run: yojana-cli --doctor --fix (needs internet)")
    offline = enable_offline_if_ready()
    r.line(OK if offline else WARN, "offline mode",
           "on — no network calls" if offline else "off until all models are cached")

    # 3. Voices -----------------------------------------------------------------
    print("\nText-to-speech")
    from yojana_sahayak.tts.speaker import backend as tts_backend
    be = tts_backend()
    r.line(OK if be != "none" else WARN, f"TTS backend: {be}",
           "" if be != "none" else "answers will be text-only (install eSpeak NG on Linux/Windows)")
    if be == "say":
        voices = subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout
        names = {line.split()[0] for line in voices.splitlines() if line.strip()}
        for voice, lang in (("Lekha", "Hindi"), ("Rishi", "English (India)")):
            r.line(OK if voice in names else WARN, f"{lang} voice '{voice}'",
                   "" if voice in names else "System Settings → Accessibility → Spoken Content → "
                                             "System Voice → Manage Voices")

    # 4. Knowledge base and answers --------------------------------------------
    print("\nKnowledge base & answers")
    try:
        from yojana_sahayak.kb import load_kb
        kb = load_kb()
        r.line(OK, f"{len(kb.schemes)} schemes, facts as of {kb.as_of}")
    except Exception as exc:
        r.line(FAIL, "knowledge base", str(exc))
        return _finish(r)

    from yojana_sahayak.agent.pipeline import YojanaPipeline
    from yojana_sahayak.agent.responder import ConversationState
    t = time.time()
    pipe = YojanaPipeline()
    status = pipe.warmup(speech=bool(asr_mod))
    r.line(OK, f"index + models loaded in {time.time() - t:.1f}s")
    checks = [
        ("PM Kisan ke liye kaun eligible hai?", "scheme", "pm-kisan", "hi"),
        ("How do I apply for Ayushman Bharat?", "scheme", "pm-jay", "en"),
        ("मैं एक विधवा महिला हूं, मेरे लिए कौन सी योजना है", "discovery", "widow-pension", "hi"),
        ("PM Kisan aur Ayushman me kya fark hai", "compare", "pm-kisan", "hi"),
        ("hello", "greeting", None, None),
        ("What is the capital of France?", "out_of_domain", None, None),
    ]
    for q, intent, scheme, lang in checks:
        res = pipe.run(text_input=q)
        good = res.intent == intent and (scheme is None or (res.schemes and res.schemes[0] == scheme)) \
            and (lang is None or res.lang == lang)
        r.line(OK if good else FAIL, f"“{q}”", f"{res.intent} {res.schemes[:1]}" if not good else "")
    st = ConversationState()
    pipe.run(text_input="Mudra loan kya hai?", state=st)
    fu = pipe.run(text_input="aur iske documents?", state=st)
    r.line(OK if fu.schemes[:1] == ["pm-mudra"] else FAIL, "follow-up remembers the scheme")

    # 5. Voice round-trip -------------------------------------------------------
    print("\nVoice round-trip")
    if status.get("tts") and status.get("asr"):
        from yojana_sahayak.tts.speaker import synthesize
        wav = synthesize("पीएम किसान में कितना पैसा मिलता है", lang="hi",
                         output_path=os.path.join(tempfile.gettempdir(), "ys_doctor.wav"))
        t = time.time()
        res = pipe.run(audio_path=wav)
        ok = res.schemes[:1] == ["pm-kisan"] and res.field == "benefits"
        r.line(OK if ok else FAIL, f"spoken Hindi question answered in {time.time() - t:.1f}s",
               f"heard “{res.query_clean}”")
        os.unlink(wav)
    else:
        r.line(WARN, "skipped", f"ASR ready: {status.get('asr')}, TTS ready: {status.get('tts')}")

    # 6. Port ---------------------------------------------------------------------
    print("\nWeb app")
    free = _port_free(GRADIO_SERVER_PORT)
    r.line(OK if free else WARN, f"port {GRADIO_SERVER_PORT}",
           "free" if free else "in use — stop the other app or use --port 7861")
    return _finish(r)


def _finish(r: Report) -> int:
    print()
    if r.failed:
        print(f"{FAIL} {r.failed} problem(s) — fix the items marked ❌ before the demo.")
        return 1
    note = f" ({r.warned} warning(s))" if r.warned else ""
    print(f"{OK} Demo-ready{note}. Start with:  yojana-cli --gradio")
    return 0
