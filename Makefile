.PHONY: install install-llm llm-serve llm-pull llm-licenses test test-llm model-bench run eval portal report lint api web web-build

# The leading "-" ignores this environment's pyenv-pip-rehash post-install hook, which
# exits 1 ("cannot rehash: /opt/pyenv/shims isn't writable") after a successful install.
# The import check on the next line is the real pass/fail gate.
install:
	-pip install -e ".[dev]"
	@python3 -c "import vericlaim, pydantic, jsonschema, pytest" && echo "vericlaim installed OK"

# Optional local-model layer (CLAUDE.md rule 7) -- never required by `install` above.
# Models are served by a local Ollama server: `make llm-serve`, then `make llm-pull` (pulls
# the ids in config/models.yaml and saves their licenses). No API key, nothing leaves the machine.
install-llm:
	-pip install -e ".[llm]"
	@python3 -c "import yaml" && echo "LLM extras installed OK"

# Local model store: models/ollama (gitignored; on a small disk, make it a symlink to a big
# one). Always passed explicitly so a system-wide OLLAMA_MODELS can't redirect it.
OLLAMA_MODELS_DIR ?= $(CURDIR)/models/ollama
OLLAMA_ENV = OLLAMA_MODELS=$(OLLAMA_MODELS_DIR) OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=true
LLM_MODELS = $(shell python3 -c "import yaml; c = yaml.safe_load(open('config/models.yaml')); print(' '.join(sorted({r[k] for r in c.values() for k in ('model', 'fallback') if r.get(k)})))" 2>/dev/null)

# Starts the local model server on loopback, one model in RAM at a time, cloud models off.
llm-serve:
	# OLLAMA_VULKAN=0: this machine has no real GPU; Ollama otherwise picks the llvmpipe
	# software 'GPU' and runs ~50x slower than the plain CPU backend.
	$(OLLAMA_ENV) OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_VULKAN=0 GGML_VK_VISIBLE_DEVICES=-1 ollama serve

# Pulls every model config/models.yaml names, then refreshes models/licenses/.
llm-pull:
	@for m in $(LLM_MODELS); do $(OLLAMA_ENV) ollama pull $$m || exit 1; done
	@$(MAKE) --no-print-directory llm-licenses

# Writes the license text Ollama ships with each configured model to models/licenses/.
llm-licenses:
	@mkdir -p models/licenses
	@for m in $(LLM_MODELS); do f=models/licenses/$$(echo $$m | tr ':/' '__').LICENSE.txt; \
		$(OLLAMA_ENV) ollama show --license $$m > $$f && echo "wrote $$f"; done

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
# Metrics are pinned to the rule-based picture reading so results/metrics.json is the same
# on every machine, model or not. Measure the model path with: VERICLAIM_VISION=llm make eval
eval:
	VERICLAIM_VISION=$(or $(VERICLAIM_VISION),rules) python -m eval.run_eval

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

# Local API for the portal (submit a claim, read results): stdlib only, 127.0.0.1:8000.
api:
	python -m vericlaim.api

# frontend/ (M14): Next.js + TypeScript + Tailwind, static export (no server/API needed).
# First run needs `npm install` once inside frontend/. predev/prebuild regenerate
# frontend/src/data/*.json from the real pipeline (eval/export_frontend_data.py).
web:
	cd frontend && npm run dev

web-build:
	cd frontend && npm run build
