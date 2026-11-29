"""
End-to-end pipeline:  voice/text → ASR → rewrite → route/answer → TTS.

The pipeline object holds only shared, stateless resources (models, index).
Conversation memory lives in a ``ConversationState`` that the caller owns —
one per browser session or CLI loop — so users never see each other's context.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from dataclasses import field as dc_field

from yojana_sahayak.agent import answer as A
from yojana_sahayak.agent.responder import (
    COMPARE, EMPTY, FOLLOWUP, SCHEME, ConversationState, Response, respond,
)
from yojana_sahayak.text import answer_language, detect_language

log = logging.getLogger(__name__)

MAX_QUERY_CHARS = 500   # questions are short; cap pasted essays


@dataclass
class PipelineResult:
    query_raw: str = ""
    query_clean: str = ""
    asr_language: str = ""
    answer: str = ""            # display text (Markdown)
    speech: str = ""            # what TTS reads
    lang: str = "hi"
    intent: str = ""
    schemes: list = dc_field(default_factory=list)
    field: str = ""
    sources: list = dc_field(default_factory=list)
    suggestions: list = dc_field(default_factory=list)
    tts_audio: str | None = None
    error: str = ""
    asr_latency: float = 0.0
    answer_latency: float = 0.0
    tts_latency: float = 0.0
    total_latency: float = 0.0
    asr_skipped: bool = False


class YojanaPipeline:
    def __init__(self, retriever=None):
        self._retriever = retriever

    @property
    def retriever(self):
        if self._retriever is None:
            from yojana_sahayak.rag.retriever import SchemeRetriever
            self._retriever = SchemeRetriever()
        return self._retriever

    def warmup(self, speech: bool = False) -> dict:
        """Load everything up front so the first user question is fast.

        Returns which parts are ready, e.g. {"index": True, "asr": True, "tts": True}.
        """
        status = {"index": False, "asr": None, "tts": None}
        self.retriever.build_index()
        self.retriever.retrieve("PM Kisan", top_k=1)
        status["index"] = True
        if speech:
            import os
            import tempfile

            import numpy as np
            import soundfile as sf
            try:
                from yojana_sahayak.asr.whisper import transcribe
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                    pass  # Close the handle before a library opens it on Windows.
                try:
                    sf.write(tmp.name, np.zeros(16000, dtype="float32"), 16000)
                    transcribe(tmp.name, language="hi", check_speech=False)  # loads the model
                finally:
                    os.unlink(tmp.name)
                status["asr"] = True
            except Exception as exc:
                log.warning("ASR warm-up failed: %s", exc)
                status["asr"] = False
            from yojana_sahayak.tts.speaker import synthesize
            status["tts"] = synthesize("नमस्ते", lang="hi") is not None
        return status

    def run(self, audio_path: str | None = None, text_input: str | None = None,
            state: ConversationState | None = None, lang: str = "auto",
            speak: bool = False) -> PipelineResult:
        """
        Answer one user turn.

        Args:
            audio_path: recorded question (voice mode).
            text_input: typed question (text mode; takes precedence over audio).
            state: the caller's conversation state (updated in place).
            lang: answer language — "auto", "hi" or "en".
            speak: synthesize the answer to ``result.tts_audio``.
        """
        result = PipelineResult()
        t0 = time.time()

        if text_input is not None and text_input.strip():
            result.query_raw = text_input.strip()[:MAX_QUERY_CHARS]
            result.asr_skipped = True
        elif audio_path:
            from yojana_sahayak.asr.whisper import transcribe
            t = time.time()
            try:
                asr = transcribe(audio_path)
                result.query_raw, result.asr_language = asr["text"], asr["language"]
            except Exception as exc:
                log.exception("ASR failed")
                result.error = f"asr: {exc}"
            result.asr_latency = time.time() - t
            if not result.query_raw:
                out_lang = lang if lang in ("hi", "en") else "hi"
                result.lang, result.intent = out_lang, EMPTY
                result.answer = result.speech = A.NO_SPEECH[out_lang]
                result.total_latency = round(time.time() - t0, 3)
                return result
        else:
            out_lang = lang if lang in ("hi", "en") else "hi"
            result.lang, result.intent = out_lang, EMPTY
            result.answer = result.speech = A.EMPTY[out_lang]
            return result

        from yojana_sahayak.asr.rewrite import rewrite_query
        result.query_clean = rewrite_query(result.query_raw)

        t = time.time()
        try:
            resp: Response = respond(result.query_clean, self.retriever, state, lang)
        except Exception as exc:
            log.exception("Answering failed")
            out_lang = answer_language(detect_language(result.query_clean), lang)
            resp = Response("error", out_lang, A.ERROR[out_lang], A.ERROR[out_lang])
            result.error = f"answer: {exc}"
        result.answer_latency = time.time() - t

        result.answer, result.speech, result.lang = resp.display, resp.speech, resp.lang
        result.intent, result.schemes, result.field = resp.intent, resp.schemes, resp.field
        result.sources, result.suggestions = resp.sources, resp.suggestions

        if state is not None:
            keep = resp.schemes if resp.intent in (SCHEME, COMPARE, FOLLOWUP) else []
            if keep:
                state.discovery_scheme_ids = []
            state.remember(result.query_clean, resp.speech, keep, resp.field)

        if speak:
            from yojana_sahayak.tts.speaker import synthesize
            t = time.time()
            result.tts_audio = synthesize(result.speech, lang=result.lang)
            result.tts_latency = time.time() - t

        result.total_latency = round(time.time() - t0, 3)
        return result
