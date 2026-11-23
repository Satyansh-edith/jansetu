.PHONY: doctor install install-mac install-cpu test lint eval index demo chat voice mcp curate docker-build docker-run clean

# ── Setup ─────────────────────────────────────────────────────────────────────
install:            ## core + web app + MCP + dev tools
	pip install -e ".[all]"

install-mac: install ## + Apple Silicon speech (MLX Whisper)
	pip install -e ".[mac]"

install-cpu: install ## + Linux/Windows speech (faster-whisper; also: apt install espeak-ng)
	pip install -e ".[cpu]"

doctor:             ## pre-flight check before a demo (all ✅ = ready)
	python -m yojana_sahayak.cli --doctor

# ── Run ───────────────────────────────────────────────────────────────────────
demo:
	python -m yojana_sahayak.cli --gradio

chat:
	python -m yojana_sahayak.cli --chat

voice:
	python -m yojana_sahayak.cli --voice

mcp:
	python -m yojana_sahayak.mcp.server

index:
	python -m yojana_sahayak.cli --build-index

# ── Quality ───────────────────────────────────────────────────────────────────
test:
	pytest tests/

lint:
	ruff check yojana_sahayak/ tests/

eval:               ## golden set must stay ≥ 95%
	python -m yojana_sahayak.evaluate --min-pass 0.95
	python -m yojana_sahayak.evaluate --golden eval/holdout.jsonl --out eval/holdout_report.json

curate:
	python -m yojana_sahayak.data_pipeline.curate \
		--input data/train_clean.jsonl data/eval_clean.jsonl --out data/curated

# ── Docker ────────────────────────────────────────────────────────────────────
docker-build:
	docker build -t yojana-sahayak .

docker-run:
	docker run --rm -p 7860:7860 yojana-sahayak

# ── Clean ─────────────────────────────────────────────────────────────────────
clean:
	find . -type d -name __pycache__ -not -path "./.v2env/*" -exec rm -rf {} +
	rm -rf .pytest_cache dist build *.egg-info data/.index_cache
