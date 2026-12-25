PYTHON := $(shell command -v python3.12 || command -v python3.11 || command -v python3)
PY = .venv/bin/python
PORT ?= 8765
.PHONY: setup test gold preflight demo
setup: $(PY)
$(PY):
	$(PYTHON) -m venv --without-pip .venv
test: $(PY)
	$(PY) -m unittest discover -v
gold: $(PY)
	$(PY) -m aisle.gold
preflight: $(PY)
	$(PY) -m aisle.budget
demo: $(PY)
	$(PY) -m aisle.server --port $(PORT)
.PHONY: autopilot resume stop status preview cost
autopilot resume stop status preview cost: $(PY)
	$(PY) -m aisle.autopilot $@

.PHONY: verify bench-offline report replay browser upstream diva faraday sprp help
verify: test
	$(PY) -m aisle.benchmark verify
	$(PY) -m aisle.audit audit
	$(PY) -m aisle.audit replay
bench-offline: $(PY)
	$(PY) -m aisle.benchmark bench
	$(PY) -m aisle.benchmark verify
report: $(PY)
	$(PY) -m aisle.report
replay: $(PY)
	$(PY) -m aisle.audit replay
browser: $(PY)
	$(PY) -m aisle.browser
upstream: $(PY)
	$(PY) -m aisle.upstream SPRP-SS faraday-industrial-benchmark diva
	UV_CACHE_DIR=.cache/uv uv pip install --target .cache/public-python -r requirements-public.lock
diva: $(PY)
	PYTHONPATH=.cache/public-python $(PY) -m aisle.diva --split dev
	@for n in 0 1 2 6; do PYTHONPATH=.cache/public-python $(PY) -m aisle.diva --split test --depth $$n || exit 1; done
faraday: $(PY)
	$(PY) -m aisle.faraday
sprp: $(PY)
	$(PY) -m aisle.audit sprp
help:
	@echo 'Offline • setup demo gold test verify bench-offline report replay status preview cost'
	@echo 'Optional public downloads • upstream (curl, uv), browser (npm, Chrome)'
	@echo 'Pinned public evaluations • sprp diva faraday'
	@echo 'Subscription • preflight (read only), autopilot resume stop'

.PHONY: verify-archive ci
verify-archive: $(PY)
	$(PY) scripts/verify_archive.py
ci: verify
