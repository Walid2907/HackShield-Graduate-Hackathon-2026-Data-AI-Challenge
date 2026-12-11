.PHONY: install install-llm test test-llm model-bench run eval portal report lint api web web-build

# The leading "-" ignores this environment's pyenv-pip-rehash post-install hook, which
# exits 1 ("cannot rehash: /opt/pyenv/shims isn't writable") after a successful install.
# The import check on the next line is the real pass/fail gate.
install:
	-pip install -e ".[dev]"
	@python3 -c "import vericlaim, pydantic, jsonschema, pytest" && echo "vericlaim installed OK"

# Optional local-model layer (CLAUDE.md rule 7) -- never required by `install` above.
# Models are served by a local Ollama server: `ollama serve`, then pull the ids listed in
# config/models.yaml (`ollama pull qwen2.5:3b` ...). No API key, nothing leaves the machine.
install-llm:
	-pip install -e ".[llm]"
	@python3 -c "import yaml" && echo "LLM extras installed OK"

# Fully offline/deterministic -- never needs a model, excludes @pytest.mark.llm.
test:
	pytest -q -m "not llm"

# Live local-model calls: needs `ollama serve` running and config/models.yaml's models pulled.
test-llm:
	pytest -q -m llm

# /pick-model: benchmarks every model pulled into the local Ollama server, writes
# results/model-benchmark.json + .md. Needs `ollama serve` running.
model-bench:
	python3 -m eval.model_bench

# vericlaim/cli.py lands in M3 (specialist agents are the first thing worth running end-to-end).
run:
	python -m vericlaim.cli $(CLAIM)

# eval/run_eval.py lands in M11 (mini eval bench).
eval:
	python -m eval.run_eval

# eval/portal.py lands in M13 (static review portal + eval dashboard). Needs `make eval`
# to have run at least once (reads results/metrics.json).
portal:
	python -m eval.portal

# docs/build_report.py: the short PDF presentation BRIEF.md's livrables ask for.
# Needs `pip install reportlab` once (not a vericlaim runtime dependency, not installed by
# `make install`) and `make eval` to have run at least once (reads results/metrics.json).
report:
	python3 docs/build_report.py

lint:
	ruff check backend eval

api:
	@echo "API not built this session (see PLAN.md Deferred)."

# frontend/ (M14): Next.js + TypeScript + Tailwind, static export (no server/API needed).
# First run needs `npm install` once inside frontend/. predev/prebuild regenerate
# frontend/src/data/*.json from the real pipeline (eval/export_frontend_data.py).
web:
	cd frontend && npm run dev

web-build:
	cd frontend && npm run build
