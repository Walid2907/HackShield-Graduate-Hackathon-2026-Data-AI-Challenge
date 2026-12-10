.PHONY: install test run eval lint api web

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

lint:
	ruff check backend eval

api:
	@echo "API not built this session (see PLAN.md Deferred)."

web:
	@echo "Frontend not built this session (see PLAN.md Deferred)."
