"""
Gradio web app for Yojana Sahayak.

    python -m yojana_sahayak.cli --gradio            # local only (127.0.0.1)
    python -m yojana_sahayak.cli --gradio --share    # public link (needs internet)

Design notes
  * Hindi-first, bilingual UI; answer language follows the question (or the toggle).
  * One tap to ask by voice: recording stops → the question is answered.
  * Every user / ASR / data string is escaped before rendering.
  * Conversation memory is per browser session (gr.State), never shared.
  * Handlers never leave a spinner behind: failures become a friendly message,
    and a TTS failure still shows the text answer.
"""

from __future__ import annotations

import html
import json
import logging
import re
import time

import gradio as gr

from yojana_sahayak.agent import answer as A
from yojana_sahayak.agent.discovery import (
    AUDIENCE_LABELS, NEED_LABELS, Profile, match_schemes,
)
from yojana_sahayak.agent.pipeline import YojanaPipeline
from yojana_sahayak.agent.responder import ConversationState
from yojana_sahayak.config import (
    FEEDBACK_PATH, GRADIO_SERVER_NAME, GRADIO_SERVER_PORT, MAX_DISCOVERY_RESULTS,
)
from yojana_sahayak.kb import load_kb

log = logging.getLogger(__name__)

_pipeline: YojanaPipeline | None = None

LANG_CHOICES = ["Auto", "हिंदी", "English"]
_LANG_CODE = {"Auto": "auto", "हिंदी": "hi", "English": "en"}

EXAMPLES = [
    "पीएम किसान में कितना पैसा मिलता है?",
    "Ayushman card kaise banega?",
    "मैं विधवा हूं, मेरे लिए कौन सी योजना है?",
    "Ujjwala gas connection ke liye kaun eligible hai?",
    "I am a farmer, which schemes can I get?",
    "मुद्रा लोन के लिए क्या कागज़ चाहिए?",
]

HEADER = """
<div class="ys-header">
  <div class="ys-title">🇮🇳 योजना सहायक <span>Yojana Sahayak</span></div>
  <div class="ys-sub">सरकारी योजनाओं की जानकारी — बोलकर या लिखकर पूछें ·
  Ask about government schemes by voice or text</div>
</div>
"""

PLACEHOLDER = """
<div class="ys-welcome">
  <div style="font-size:2.4rem">🙏</div>
  <p><b>नमस्ते!</b> किसी योजना के बारे में पूछें, या अपने बारे में बताएं।</p>
  <p class="ys-muted">Ask about a scheme, or tell me about yourself — e.g. "I am a farmer".</p>
</div>
"""

CSS = """
.gradio-container { max-width: 980px !important; margin: 0 auto !important; }
.ys-header { padding: 14px 16px; border-radius: 12px; margin-bottom: 6px;
  background: linear-gradient(90deg, #ff9933 0%, #ffffff 50%, #138808 100%); }
.ys-title { font-size: 1.45rem; font-weight: 800; color: #1e293b; }
.ys-title span { font-size: 0.95rem; font-weight: 600; color: #334155; margin-left: 6px; }
.ys-sub { font-size: 0.9rem; color: #1e293b; margin-top: 2px; }
.ys-welcome { text-align: center; padding: 1.5rem 1rem; }
.ys-muted { color: #64748b; font-size: 0.85rem; }
.ys-note { font-size: 0.8rem; color: #64748b; }
@media (max-width: 640px) { .ys-title { font-size: 1.2rem; } }
"""


# ── Helpers ───────────────────────────────────────────────────────────────────

def _get_pipeline() -> YojanaPipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = YojanaPipeline()
    return _pipeline


_MD_SPECIAL = re.compile(r"([\\`*_\[\]()#!|>~])")


def _user_text(text: str) -> str:
    """Escape user / ASR text so it renders literally (no HTML, no Markdown)."""
    return _MD_SPECIAL.sub(r"\\\1", html.escape(text or "", quote=False))


def _bot_text(result) -> str:
    """Answer Markdown (from our own KB — still HTML-escaped) plus source line."""
    body = html.escape(result.answer, quote=False)
    srcs = [s for s in (result.sources or []) if s.get("url")]
    if srcs and result.intent not in ("discovery",):
        lines = []
        for s in srcs[:3]:
            line = A.source_line(s["url"], s.get("as_of"), result.lang)
            if s.get("helpline"):
                line += (" · हेल्पलाइन " if result.lang == "hi" else " · Helpline ") + s["helpline"]
            lines.append(html.escape(line))
        body += "\n\n<sub>📄 " + "<br>📄 ".join(lines) + "<br>⚠️ " + \
                html.escape(A.DISCLAIMER[result.lang]) + "</sub>"
    return body


def _latency_html(result) -> str:
    parts = []
    if not result.asr_skipped:
        parts.append(f"🎙️ ASR {result.asr_latency:.2f}s")
    parts.append(f"📚 Answer {result.answer_latency * 1000:.0f}ms")
    if result.tts_latency:
        parts.append(f"🔊 TTS {result.tts_latency:.2f}s")
    parts.append(f"⚡ Total {result.total_latency:.2f}s")
    meta = f"intent: {result.intent}" + (f" · field: {result.field}" if result.field else "")
    return f"<div class='ys-note'>{' · '.join(parts)}<br>{html.escape(meta)}</div>"


def _suggestions(items: list[str]):
    return gr.Dataset(samples=[[s] for s in items], visible=bool(items))


def _answer_turn(history, state, lang_choice, text=None, audio=None):
    """Shared body for text and voice turns. Returns final UI values."""
    history = list(history or [])
    pipe = _get_pipeline()
    try:
        result = pipe.run(text_input=text, audio_path=audio, state=state,
                          lang=_LANG_CODE.get(lang_choice, "auto"), speak=True)
    except Exception:
        log.exception("Turn failed")
        if history and history[-1]["role"] == "assistant":
            history[-1]["content"] = A.ERROR["hi"] + " / " + A.ERROR["en"]
        return history, state, None, "", _suggestions([])

    if audio is not None and history:
        heard = result.query_clean or result.query_raw
        history[-2]["content"] = "🎤 " + (_user_text(heard) if heard else "…")
    if history and history[-1]["role"] == "assistant":
        history[-1]["content"] = _bot_text(result)
    else:
        history.append({"role": "assistant", "content": _bot_text(result)})
    return history, state, result.tts_audio, _latency_html(result), _suggestions(result.suggestions)


# ── Event handlers ────────────────────────────────────────────────────────────

def on_text(text, history, state, lang_choice):
    text = (text or "").strip()
    if not text:
        yield history, state, "", gr.update(), gr.update(), gr.update()
        return
    history = list(history or []) + [
        {"role": "user", "content": _user_text(text)},
        {"role": "assistant", "content": "⏳ …"},
    ]
    yield history, state, "", gr.update(), gr.update(), gr.update()
    history, state, audio, lat, sugg = _answer_turn(history, state, lang_choice, text=text)
    yield history, state, "", audio, lat, sugg


def on_voice(audio_path, history, state, lang_choice):
    if not audio_path:
        yield history, state, None, gr.update(), gr.update(), gr.update()
        return
    history = list(history or []) + [
        {"role": "user", "content": "🎤 …"},
        {"role": "assistant", "content": "⏳ …"},
    ]
    yield history, state, None, gr.update(), gr.update(), gr.update()
    history, state, audio, lat, sugg = _answer_turn(history, state, lang_choice, audio=audio_path)
    yield history, state, None, audio, lat, sugg


def on_suggestion(sample, history, state, lang_choice):
    text = sample[0] if isinstance(sample, (list, tuple)) else str(sample)
    yield from on_text(text, history, state, lang_choice)


def on_discover(audiences, age, needs, gender, history, state, lang_choice):
    aud_codes = {code for code, (en, hi) in AUDIENCE_LABELS.items() if f"{hi} / {en}" in (audiences or [])}
    need_codes = {code for code, (en, hi) in NEED_LABELS.items() if f"{hi} / {en}" in (needs or [])}
    age_val = int(age) if age else None
    g = {"महिला / Female": "female", "पुरुष / Male": "male"}.get(gender, "any")
    if g == "female":
        aud_codes.add("woman")
    if age_val is not None and age_val >= 60:
        aud_codes.add("senior")
    profile = Profile(audiences=aud_codes, needs=need_codes, age=age_val, gender=g)
    lang = "en" if _LANG_CODE.get(lang_choice) == "en" else "hi"
    history = list(history or [])
    summary = ", ".join(sorted((audiences or []) + (needs or []))) or "—"
    history.append({"role": "user", "content": "🔎 " + _user_text(
        ("मेरी जानकारी: " if lang == "hi" else "About me: ") + summary +
        (f" · {age_val}" if age_val else ""))})
    if profile.is_empty():
        msg = ("कृपया कम से कम एक विकल्प चुनें।" if lang == "hi"
               else "Please choose at least one option.")
        history.append({"role": "assistant", "content": msg})
        return history, state, gr.Tabs(selected="ask"), None, _suggestions([])
    matches = match_schemes(profile, limit=MAX_DISCOVERY_RESULTS)
    if not matches:
        text = speech = ("इस जानकारी से मेरी सूची में कोई योजना नहीं मिली। कुछ और विकल्प चुनें, "
                         "या myscheme.gov.in पर खोजें।" if lang == "hi" else
                         "No scheme in my list matches these answers. Try other options, "
                         "or search myscheme.gov.in.")
        sugg = []
    else:
        text, speech = A.discovery_answer(matches, lang)
        sugg = [A.suggestions_for(m.scheme, lang)[0] for m in matches[:3]]
    history.append({"role": "assistant", "content": html.escape(text, quote=False)})
    from yojana_sahayak.tts.speaker import synthesize
    audio = synthesize(speech, lang=lang)   # never stale: always this result's audio (or none)
    return history, state, gr.Tabs(selected="ask"), audio, _suggestions(sugg)


def on_like(data: gr.LikeData, history):
    """Store 👍/👎 with the question and answer (local file, no user identifiers)."""
    try:
        idx = data.index if isinstance(data.index, int) else data.index[0]
        question = next((history[i]["content"] for i in range(idx - 1, -1, -1)
                         if history[i]["role"] == "user"), "")
        FEEDBACK_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(FEEDBACK_PATH, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": int(time.time()), "liked": data.liked,
                                 "question": question, "answer": data.value},
                                ensure_ascii=False) + "\n")
    except Exception:
        log.exception("Could not record feedback")


def on_clear(state):
    state = ConversationState()
    return [], state, None, "", _suggestions([])


# ── UI ────────────────────────────────────────────────────────────────────────

def _about_html() -> str:
    kb = load_kb()
    retr = _get_pipeline().retriever
    retr.build_index()
    longtail = retr.stats.get("longtail_schemes", 0)
    return f"""
<div class="ys-note" style="font-size:0.9rem;line-height:1.6">
<p><b>{len(kb.schemes)} major central schemes</b> are covered with checked facts in Hindi and
English (knowledge base v{kb.version}, as of {A.month_label(kb.as_of, 'en')}).
{f"{longtail} more schemes are searchable from the scraped myscheme.gov.in corpus." if longtail else ""}
Every answer shows its official source — rules change, so please confirm before applying.</p>
<p><b>How it works:</b> speech → offline Whisper → spelling fixes → scheme / follow-up / discovery
routing → curated facts (no AI guessing) → offline text-to-speech.</p>
<p><b>Privacy:</b> runs on this computer; nothing is sent to the internet. If you press 👍/👎,
the question and answer are saved locally to improve the app.</p>
<p><b>This is not an official government service.</b> For official help use the scheme helpline
or your nearest Common Service Centre.</p>
</div>"""


def build_app() -> gr.Blocks:
    aud_choices = [f"{hi} / {en}" for code, (en, hi) in AUDIENCE_LABELS.items() if code != "urban"]
    need_choices = [f"{hi} / {en}" for _, (en, hi) in NEED_LABELS.items()]

    with gr.Blocks(title="Yojana Sahayak · योजना सहायक") as demo:
        state = gr.State(ConversationState())
        gr.HTML(HEADER)
        lang = gr.Radio(LANG_CHOICES, value="Auto", label="जवाब की भाषा / Answer language",
                        container=False)

        with gr.Tabs() as tabs:
            with gr.Tab("💬 पूछें / Ask", id="ask"):
                chatbot = gr.Chatbot(
                    height=480, layout="bubble", buttons=["copy"],
                    placeholder=PLACEHOLDER, label="Yojana Sahayak", show_label=False,
                    feedback_options=("Like", "Dislike"),
                )
                suggestions = gr.Dataset(
                    components=[gr.Textbox(visible=False)], samples=[[e] for e in EXAMPLES],
                    label="सुझाव / Try asking", samples_per_page=6,
                )
                with gr.Row(equal_height=True):
                    text_in = gr.Textbox(
                        placeholder="अपना सवाल लिखें… / Type your question…",
                        show_label=False, scale=5, autofocus=True, submit_btn="पूछें ➤",
                    )
                mic = gr.Audio(
                    sources=["microphone", "upload"], type="filepath",
                    label="🎤 बोलकर पूछें — रिकॉर्ड करें और रोकें, जवाब अपने आप आएगा / "
                          "Tap to record, stop to get the answer",
                )
                audio_out = gr.Audio(label="🔊 जवाब सुनें / Listen", autoplay=True,
                                     interactive=False, type="filepath")
                with gr.Accordion("⏱ तकनीकी जानकारी / Technical details", open=False):
                    latency = gr.HTML("")
                clear = gr.Button("🗑 नई बातचीत / New conversation", size="sm", variant="secondary")

            with gr.Tab("🔎 योजना खोजें / Find schemes", id="find"):
                gr.Markdown("अपने बारे में चुनें — हम आपके लिए योजनाएं ढूंढेंगे। "
                            "*Tell us about yourself and we'll list schemes you may qualify for.*")
                f_aud = gr.CheckboxGroup(aud_choices, label="आप कौन हैं? / Who are you?")
                with gr.Row():
                    f_age = gr.Number(label="उम्र / Age", precision=0, minimum=0, maximum=120)
                    f_gender = gr.Radio(["महिला / Female", "पुरुष / Male", "बताना नहीं / Prefer not"],
                                        label="लिंग / Gender", value="बताना नहीं / Prefer not")
                f_need = gr.CheckboxGroup(need_choices, label="आपको क्या चाहिए? / What do you need?")
                f_btn = gr.Button("योजनाएं दिखाएं / Show schemes", variant="primary")

            with gr.Tab("ℹ️ जानकारी / About", id="about"):
                about = gr.HTML()

        outs = [chatbot, state, text_in, audio_out, latency, suggestions]
        text_in.submit(on_text, [text_in, chatbot, state, lang], outs)
        voice_outs = [chatbot, state, mic, audio_out, latency, suggestions]
        mic.stop_recording(on_voice, [mic, chatbot, state, lang], voice_outs)
        mic.upload(on_voice, [mic, chatbot, state, lang], voice_outs)
        suggestions.click(on_suggestion, [suggestions, chatbot, state, lang], outs)
        f_btn.click(on_discover, [f_aud, f_age, f_need, f_gender, chatbot, state, lang],
                    [chatbot, state, tabs, audio_out, suggestions])
        chatbot.like(on_like, [chatbot], None)
        clear.click(on_clear, [state], [chatbot, state, audio_out, latency, suggestions])
        demo.load(_about_html, None, about)
    return demo


def _theme() -> gr.themes.Base:
    """Soft theme with system fonts only — the default pulls Montserrat from Google Fonts,
    which is a network request (and a slow, broken font) when offline."""
    system = ["ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Noto Sans",
              "Noto Sans Devanagari", "sans-serif"]
    return gr.themes.Soft(primary_hue="orange", secondary_hue="green", font=system,
                          font_mono=["ui-monospace", "SFMono-Regular", "Menlo", "monospace"])


def launch_gradio(share: bool = False, server_name: str | None = None,
                  server_port: int | None = None) -> None:
    from yojana_sahayak.offline import enable_offline_if_ready
    offline = enable_offline_if_ready()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    host = server_name or GRADIO_SERVER_NAME
    port = server_port or GRADIO_SERVER_PORT

    print("Starting Yojana Sahayak — loading knowledge base, search index and speech models…")
    t = time.time()
    status = _get_pipeline().warmup(speech=True)   # first question is fast, voice included
    voice = "ready" if status.get("asr") else "unavailable (text only)"
    speech = "ready" if status.get("tts") else "unavailable (no audio)"
    print(f"  ✓ ready in {time.time() - t:.0f}s · voice input {voice} · spoken answers {speech} · "
          f"{'offline mode' if offline else 'online (models not fully cached)'}", flush=True)
    print(f"  → open http://{'127.0.0.1' if host == '0.0.0.0' else host}:{port}\n", flush=True)

    demo = build_app()
    demo.queue(default_concurrency_limit=2)
    demo.launch(share=share, server_name=host, server_port=port, css=CSS, theme=_theme(),
                quiet=True, show_error=False, footer_links=[])


if __name__ == "__main__":
    launch_gradio()
