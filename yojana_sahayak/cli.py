"""
Command-line interface for JanSetu.

    yojana-cli --text "PM Kisan ke liye kaun eligible hai?"
    yojana-cli --chat                  # interactive text conversation (keeps context)
    yojana-cli --voice                 # interactive voice loop (mic → answer → speech)
    yojana-cli --gradio [--share] [--host 0.0.0.0] [--port 7860]
    yojana-cli --mcp                   # MCP server on stdio
    yojana-cli --build-index           # build / refresh the retrieval index cache
    yojana-cli --eval                  # run the golden evaluation set
    yojana-cli --doctor [--fix]        # pre-flight check before a demo
"""

import os

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import argparse  # noqa: E402
import logging  # noqa: E402
import re  # noqa: E402
import sys  # noqa: E402


def _plain(markdown: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"\1", markdown)


def _print_result(result) -> None:
    print("\n" + _plain(result.answer))
    from yojana_sahayak.agent import answer as A
    for s in (result.sources or [])[:3]:
        if s.get("url") and result.intent != "discovery":
            print("  · " + A.source_line(s["url"], s.get("as_of"), result.lang))
    if result.suggestions:
        print("\n  Try: " + " | ".join(result.suggestions))


def main() -> None:
    # Redirected Windows terminals otherwise default to a legacy code page.
    if sys.platform == "win32":
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(
        description="JanSetu — offline assistant for Indian government schemes")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--text", type=str, help="Answer one typed question")
    mode.add_argument("--chat", action="store_true", help="Interactive text conversation")
    mode.add_argument("--voice", action="store_true", help="Interactive voice loop")
    mode.add_argument("--gradio", action="store_true", help="Launch the web app")
    mode.add_argument("--mcp", action="store_true", help="Run the MCP server (stdio)")
    mode.add_argument("--build-index", action="store_true", help="Build the retrieval index cache")
    mode.add_argument("--eval", action="store_true", help="Run the golden evaluation set")
    mode.add_argument("--doctor", action="store_true", help="Pre-flight check before a demo")
    ap.add_argument("--fix", action="store_true", help="Doctor: download missing models (needs internet)")
    ap.add_argument("--lang", choices=["auto", "hi", "en"], default="auto", help="Answer language")
    ap.add_argument("--share", action="store_true", help="Gradio: create a public share link")
    ap.add_argument("--host", default=None, help="Gradio: bind address (default 127.0.0.1)")
    ap.add_argument("--port", type=int, default=None, help="Gradio: port (default 7860)")
    ap.add_argument("-v", "--verbose", action="store_true", help="Show debug logs")
    args = ap.parse_args()

    logging.basicConfig(stream=sys.stderr, level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")

    if args.doctor:
        from yojana_sahayak.doctor import run as doctor_run
        sys.exit(doctor_run(fix=args.fix))

    # Never touch the network once models are cached (must run before HF/Gradio imports).
    from yojana_sahayak.offline import enable_offline_if_ready
    enable_offline_if_ready()

    if args.mcp:
        from yojana_sahayak.mcp.server import main as mcp_main
        mcp_main()
        return
    if args.gradio:
        from yojana_sahayak.demo import launch_gradio
        launch_gradio(share=args.share, server_name=args.host, server_port=args.port)
        return
    if args.eval:
        sys.argv = [sys.argv[0]]
        from yojana_sahayak.evaluate import main as eval_main
        eval_main()
        return
    if args.build_index:
        from yojana_sahayak.rag.retriever import SchemeRetriever
        r = SchemeRetriever()
        r.build_index()
        print(f"Index ready: {r.doc_count} documents. Stats: {r.stats}")
        return

    from yojana_sahayak.agent.pipeline import YojanaPipeline
    from yojana_sahayak.agent.responder import ConversationState
    pipeline = YojanaPipeline()

    if args.text:
        _print_result(pipeline.run(text_input=args.text, lang=args.lang))
        return

    if args.chat:
        state = ConversationState()
        print("JanSetu — type a question (Hindi/English), 'new' to reset, Ctrl+C to exit.")
        try:
            while True:
                q = input("\n> ").strip()
                if q.lower() in ("new", "reset"):
                    state.reset()
                    print("(new conversation)")
                    continue
                if q:
                    _print_result(pipeline.run(text_input=q, state=state, lang=args.lang))
        except (KeyboardInterrupt, EOFError):
            print()
        return

    if args.voice:
        from yojana_sahayak.asr.whisper import record_mic
        from yojana_sahayak.tts.speaker import play
        state = ConversationState()
        print("JanSetu — voice mode. Press ENTER, speak for 6 seconds. Ctrl+C to exit.")
        try:
            while True:
                input("\n  Press ENTER to speak...")
                path = record_mic()
                try:
                    result = pipeline.run(audio_path=path, state=state, lang=args.lang, speak=True)
                finally:
                    os.unlink(path)
                print(f"  Heard: {result.query_clean or '—'}")
                _print_result(result)
                play(result.tts_audio)
        except (KeyboardInterrupt, EOFError):
            print()
        return

    ap.print_help()


if __name__ == "__main__":
    main()
