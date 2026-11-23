# ============================================================================
# Yojana Sahayak — web app (default) or MCP server, fully offline at runtime.
# Linux backends: faster-whisper (ASR) + espeak-ng (TTS). MLX is macOS-only.
# ============================================================================
FROM python:3.11-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    TOKENIZERS_PARALLELISM=false \
    GRADIO_SERVER_NAME=0.0.0.0 \
    GRADIO_SERVER_PORT=7860 \
    GRADIO_ANALYTICS_ENABLED=False \
    YS_FASTER_WHISPER_MODEL=small

RUN apt-get update && apt-get install -y --no-install-recommends \
        libsndfile1 ffmpeg espeak-ng curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY yojana_sahayak/ yojana_sahayak/
RUN pip install --no-cache-dir ".[demo,mcp,cpu]"

# Only the curated knowledge base + eval set are needed at runtime.
COPY data/schemes_kb.json data/schemes_kb.json
COPY eval/ eval/

# Download models and build the index at build time, then run offline.
RUN python -c "from sentence_transformers import SentenceTransformer as S; S('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2')" \
 && python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')" \
 && python -m yojana_sahayak.cli --build-index
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1

RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
    CMD curl -fs http://localhost:7860/ > /dev/null || exit 1

CMD ["python", "-m", "yojana_sahayak.cli", "--gradio"]

# MCP server:  docker run -i --rm yojana-sahayak python -m yojana_sahayak.mcp.server
# One query:   docker run --rm yojana-sahayak python -m yojana_sahayak.cli --text "PM Kisan"
