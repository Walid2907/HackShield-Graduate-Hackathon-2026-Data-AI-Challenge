.PHONY: install test run eval portal report lint api web web-build

# The leading "-" ignores this environment's pyenv-pip-rehash post-install hook, which
# exits 1 ("cannot rehash: /opt/pyenv/shims isn't writable") after a successful install.
# The import check on the next line is the real pass/fail gate.
install:
	-pip install -e ".[dev]"
	@python3 -c "import vericlaim, pydantic, jsonschema, pytest" && echo "vericlaim installed OK"

test:
	pytest -q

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
