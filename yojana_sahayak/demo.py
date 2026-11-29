"""
Gradio web app for JanSetu.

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
import shutil
import time

import gradio as gr

from yojana_sahayak.agent import answer as A
from yojana_sahayak.agent.discovery import (
    AUDIENCE_LABELS, NEED_LABELS, Profile,
)
from yojana_sahayak.agent.pipeline import YojanaPipeline
from yojana_sahayak.agent.responder import ConversationState, discover
from yojana_sahayak.config import (
    FEEDBACK_PATH, GRADIO_SERVER_NAME, GRADIO_SERVER_PORT,
)
from yojana_sahayak.kb import load_kb
from yojana_sahayak.ui import CSS, HEADER, LOADER_SCRIPT, PLACEHOLDER
from yojana_sahayak.locations import STATES, normalize_state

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
    audio_path = result.tts_audio if shutil.which("ffprobe") else None
    return history, state, audio_path, _latency_html(result), _suggestions(result.suggestions)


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
    if hasattr(sample, "value"):
        sample = sample.value
    if isinstance(sample, (list, tuple)) and sample:
        text = str(sample[0])
    elif isinstance(sample, dict) and "value" in sample:
        text = str(sample["value"])
    else:
        text = str(sample or "")
    yield from on_text(text, history, state, lang_choice)


def on_discover(audiences, age, needs, gender, history, state, lang_choice, residence=None):
    aud_codes = {code for code, (en, hi) in AUDIENCE_LABELS.items() if f"{hi} / {en}" in (audiences or [])}
    need_codes = {code for code, (en, hi) in NEED_LABELS.items() if f"{hi} / {en}" in (needs or [])}
    age_val = int(age) if age is not None else None
    g = {"महिला / Female": "female", "पुरुष / Male": "male"}.get(gender, "any")
    if g == "female":
        aud_codes.add("woman")
    if age_val is not None and age_val >= 60:
        aud_codes.add("senior")
    profile = Profile(audiences=aud_codes, needs=need_codes, age=age_val, gender=g,
                      state=normalize_state(residence))
    lang = "en" if _LANG_CODE.get(lang_choice) == "en" else "hi"
    history = list(history or [])
    summary = ", ".join(sorted((audiences or []) + (needs or []))) or "—"
    if profile.state:
        summary += " · " + profile.state
    history.append({"role": "user", "content": "🔎 " + _user_text(
        ("मेरी जानकारी: " if lang == "hi" else "About me: ") + summary +
        (f" · {age_val}" if age_val else ""))})
    if profile.is_empty():
        msg = ("कृपया कम से कम एक विकल्प चुनें।" if lang == "hi"
               else "Please choose at least one option.")
        history.append({"role": "assistant", "content": msg})
        return history, state, gr.update(selected="ask"), None, _suggestions([])
    state = state or ConversationState()
    result = discover(profile, lang, state)
    text, speech, sugg = result.display, result.speech, result.suggestions
    state.remember(summary, speech, [], "")
    history.append({"role": "assistant", "content": html.escape(text, quote=False)})
    from yojana_sahayak.tts.speaker import synthesize
    audio = synthesize(speech, lang=lang) if shutil.which("ffprobe") else None
    return history, state, gr.update(selected="ask"), audio, _suggestions(sugg)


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
    return [], state, None, "", _suggestions(EXAMPLES)


# ── UI ────────────────────────────────────────────────────────────────────────

def _about_html() -> str:
    kb = load_kb()
    retr = _get_pipeline().retriever
    retr.build_index()
    longtail = retr.stats.get("longtail_schemes", 0)
    longtail_line = (f"<li>🔍 <b>{longtail}</b> additional schemes searchable from the "
                     f"scraped myscheme.gov.in corpus.</li>" if longtail else "")
    return f"""
<div class="ys-about-card">
  <span class="ys-eyebrow">BUILT FOR ACCESSIBILITY</span>
  <h2>Information that opens doors.</h2>
  <p>योजनाओं को समझें। अपना अगला कदम जानें।<br>
  Understand benefits, eligibility, documents, and how to apply — in your own language.</p>
  <div class="ys-stats">
    <div><strong>{len(kb.schemes)}</strong><span>Central &amp; state schemes</span></div>
    <div><strong>02</strong><span>Hindi &amp; English</span></div>
    <div><strong>Local</strong><span>On-device answers</span></div>
  </div>
  <h3>Grounded in scheme information</h3>
  <p>Knowledge base v{html.escape(kb.version)} · Updated {A.month_label(kb.as_of, 'en')}.</p>
  <ul>{longtail_line}<li>Scheme answers include official source links. Check current rules before applying.</li>
  <li>Ask a question, explore the answer, then use follow-up suggestions to learn more.</li>
  <li>Text and voice are supported. Voice availability depends on installed speech models.</li></ul>
  <div class="ys-disclaimer"><b>Independent information assistant.</b> This is not an official government
  service. For official help, contact the scheme helpline or your nearest Common Service Centre (CSC).</div>
</div>"""


def build_app() -> gr.Blocks:
    aud_choices = [f"{hi} / {en}" for code, (en, hi) in AUDIENCE_LABELS.items() if code != "urban"]
    need_choices = [f"{hi} / {en}" for _, (en, hi) in NEED_LABELS.items()]

    with gr.Blocks(title="JanSetu · जनसेतु") as demo:
        state = gr.State(ConversationState())

        # ── Header ──
        gr.HTML(HEADER)

        with gr.Tabs(elem_id="ys-tabs") as tabs:
            with gr.Tab("पूछें / Ask assistant", id="ask"):
                with gr.Row(elem_classes=["ys-workspace"]):
                    with gr.Column(scale=3, min_width=320, elem_classes=["ys-main-panel"]):
                        gr.HTML("<div class='ys-panel-heading'><span>आपका सहायक / Your assistant</span><span class='ys-small'>HINDI · ENGLISH</span></div>")
                        chatbot = gr.Chatbot(
                            height=390, layout="bubble", buttons=["copy"],
                            placeholder=PLACEHOLDER, label="JanSetu", show_label=False,
                            feedback_options=("Like", "Dislike"), elem_classes=["ys-chat-wrap"],
                        )
                        with gr.Row(equal_height=True, elem_classes=["ys-input-row"]):
                            text_in = gr.Textbox(
                                placeholder="अपना सवाल लिखें… / Ask about a scheme…",
                                show_label=False, scale=5, submit_btn="पूछें / Ask",
                                container=False, elem_id="ys-question",
                            )
                        gr.HTML("<p class='ys-input-hint'>Enter to send · हिंदी, English या Hinglish में पूछें</p>")
                        suggestions = gr.Dataset(
                            components=[gr.Textbox(visible=False)], samples=[[e] for e in EXAMPLES],
                            label="शुरू करें / A little inspiration", samples_per_page=6,
                            elem_id="ys-suggestions",
                        )
                        clear = gr.Button("नई बातचीत / New conversation", size="sm",
                                          variant="secondary", elem_classes=["ys-clear-btn"])
                    with gr.Column(scale=1, min_width=280, elem_classes=["ys-side-panel"]):
                        gr.HTML("<div class='ys-section-heading'><span class='ys-eyebrow'>MAKE IT YOURS</span><h3>आपकी भाषा, आपका तरीका।</h3><p>Your language. Your way.</p></div>")
                        lang = gr.Radio(LANG_CHOICES, value="Auto", label="जवाब की भाषा / Answer language",
                                        elem_classes=["ys-language"])
                        gr.HTML("<div class='ys-section-heading ys-voice-heading'><span class='ys-eyebrow'>VOICE ASSISTANT</span><h3>बोलकर पूछें</h3><p>Record your question and stop.<br>Your answer will appear in the chat.</p></div>")
                        mic = gr.Audio(sources=["microphone", "upload"], type="filepath",
                                       label="रिकॉर्ड करें / Record or upload", elem_classes=["ys-mic-wrap"])
                        audio_out = gr.Audio(label="जवाब सुनें / Listen to the answer", autoplay=True,
                                             interactive=False, type="filepath")
                        with gr.Accordion("Response details / तकनीकी जानकारी", open=False):
                            latency = gr.HTML("")
                        gr.HTML("<div class='ys-tip'><b>Your conversation remembers</b><p>Describe yourself, then ask for the support you need. You can correct a detail in your next message.</p><p>Type <b>my profile</b> to review your details or <b>reset profile</b> to clear them. नई बातचीत से जानकारी भी मिट जाएगी।</p></div>")

            # ══════════════════════════════════════════════════════════════
            # TAB 2 · Discover / Find schemes
            # ══════════════════════════════════════════════════════════════
            with gr.Tab("योजना खोजें / Find schemes", id="find"):
                gr.HTML("""
                <div class="ys-discover-intro">
                  <span class="ys-eyebrow">PERSONALISED DISCOVERY</span><h2>आपके लिए सही योजना।</h2><b>अपने बारे में बताएं</b> और हम आपके लिए सही सरकारी योजनाएं ढूंढेंगे।<br>
                  <span style="font-size:0.85rem;color:#64748b">
                  Tell us about yourself — we'll match government schemes you may qualify for.
                  </span>
                </div>""")

                f_aud = gr.CheckboxGroup(
                    aud_choices,
                    label="👤  आप कौन हैं? / Who are you?",
                    elem_classes=["ys-choice-group"],
                )
                f_state = gr.Dropdown(
                    choices=[(f"{hi} / {en}", en) for en, hi in STATES.items()],
                    value=None, label="राज्य / State or Union Territory",
                    info="Choose your residence to include covered state schemes. Coverage is still expanding.",
                )
                with gr.Row():
                    f_age = gr.Number(
                        label="🎂  उम्र / Age",
                        precision=0, minimum=0, maximum=120,
                    )
                    f_gender = gr.Radio(
                        ["महिला / Female", "पुरुष / Male", "बताना नहीं / Prefer not"],
                        label="⚧  लिंग / Gender",
                        value="बताना नहीं / Prefer not",
                        elem_classes=["ys-choice-group"],
                    )
                f_need = gr.CheckboxGroup(
                    need_choices,
                    label="🎯  आपको क्या चाहिए? / What do you need?",
                    elem_classes=["ys-choice-group"],
                )
                f_btn = gr.Button(
                    "योजनाएं दिखाएं / Find my schemes",
                    variant="primary",
                    size="lg",
                )

            # ══════════════════════════════════════════════════════════════
            # TAB 3 · About
            # ══════════════════════════════════════════════════════════════
            with gr.Tab("जानकारी / About", id="about"):
                about = gr.HTML()

        gr.HTML("<footer class='ys-footer'><span>जनसेतु <b> / </b> Making information accessible.</span><span>Independent assistant · Verify details with official sources.</span></footer>")

        # ── Wire events ──
        outs       = [chatbot, state, text_in,  audio_out, latency, suggestions]
        voice_outs = [chatbot, state, mic,       audio_out, latency, suggestions]

        text_in.submit(on_text,       [text_in,  chatbot, state, lang], outs)
        mic.stop_recording(on_voice,  [mic,      chatbot, state, lang], voice_outs)
        mic.upload(on_voice,          [mic,      chatbot, state, lang], voice_outs)
        suggestions.click(on_suggestion, [suggestions, chatbot, state, lang], outs)
        f_btn.click(
            on_discover,
            [f_aud, f_age, f_need, f_gender, chatbot, state, lang, f_state],
            [chatbot, state, tabs, audio_out, suggestions],
        )
        chatbot.like(on_like, [chatbot], None)
        clear.click(on_clear, [state], [chatbot, state, audio_out, latency, suggestions]).then(
            lambda: ("", None), None, [text_in, mic])
        demo.load(_about_html, None, about)

    return demo


def _theme() -> gr.themes.Base:
    """Soft theme with system fonts only — the default pulls Montserrat from Google Fonts,
    which is a network request (and a slow, broken font) when offline."""
    system = ["ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Noto Sans",
              "Noto Sans Devanagari", "sans-serif"]
    return gr.themes.Base(primary_hue="emerald", secondary_hue="slate", neutral_hue="slate", font=system,
                          font_mono=["ui-monospace", "SFMono-Regular", "Menlo", "monospace"])


def launch_gradio(share: bool = False, server_name: str | None = None,
                  server_port: int | None = None) -> None:
    from yojana_sahayak.offline import enable_offline_if_ready
    offline = enable_offline_if_ready()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    host = server_name or GRADIO_SERVER_NAME
    port = server_port or GRADIO_SERVER_PORT

    print("Starting JanSetu — loading knowledge base, search index and speech models…")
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
                quiet=True, show_error=False, footer_links=[], head=LOADER_SCRIPT)


if __name__ == "__main__":
    launch_gradio()
