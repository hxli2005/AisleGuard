PYTHON := $(shell command -v python3.12 || command -v python3.11 || command -v python3)
PY = .venv/bin/python
PORT ?= 8765
.PHONY: setup test gold preflight demo
setup: $(PY)
.venv/bin/python:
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
	@echo 'Offline • setup demo dispatch-offline dispatch-report dispatch-bundle gold test verify bench-offline report replay status preview cost'
	@echo 'Optional experiments • dispatch-install dispatch-dev dispatch-grid dispatch-freeze dispatch-test dispatch-reproduce dispatch-check dispatch-browser'
	@echo 'Pinned public evaluations • sprp diva faraday'
	@echo 'Subscription • preflight (read only), autopilot resume stop'

.PHONY: verify-archive ci
verify-archive: $(PY)
	$(PY) scripts/verify_archive.py
ci: verify

# WareMax is optional. The demo and receipt audit need only stock Python.
D = .venv-dispatch/bin/python
JOBS ?= 4
.PHONY: dispatch-install dispatch-pilot dispatch-dev dispatch-grid dispatch-freeze dispatch-test \
        dispatch-reproduce dispatch-events dispatch-report dispatch-replay dispatch-points \
        dispatch-model dispatch-offline dispatch-check dispatch-browser dispatch-demo
dispatch-install:
	./scripts/dispatch_setup.sh
$(D):
	./scripts/dispatch_setup.sh
dispatch-pilot: $(D)
	$(D) -m dispatch.pilot
dispatch-dev: $(D)
	nice -n 10 $(D) -m dispatch dev --methods auction fixed4 merge --replica -j $(JOBS)
dispatch-grid: $(D)
	nice -n 10 $(D) -m dispatch grid --replica -j $(JOBS)
dispatch-freeze: $(D)
	$(D) -m dispatch freeze
dispatch-test: $(D)
	nice -n 10 $(D) -m dispatch test -j $(JOBS)
dispatch-reproduce: $(D)
	nice -n 10 $(D) -m dispatch test --replica -j $(JOBS)
dispatch-events: $(D)
	nice -n 10 $(D) -m dispatch events
dispatch-report: $(PY)
	$(PY) -m dispatch report
	$(PY) -m dispatch.publish
dispatch-replay: $(D)
	nice -n 10 $(D) -m dispatch replay -j $(JOBS)
dispatch-points: $(D)
	nice -n 10 $(D) -m dispatch points -j $(JOBS)
dispatch-model: $(D)
	$(D) -m dispatch.live --replica $(MODEL_OPT_IN)
dispatch-offline: verify
	$(PY) -m dispatch.verify
dispatch-check: $(D)
	$(D) -m unittest tests.test_dispatch -v
	$(D) -m dispatch.verify --native
dispatch-browser: $(PY)
	$(PY) -m dispatch.browser
dispatch-demo: demo

.PHONY: dispatch-bundle dispatch-cohort
dispatch-bundle: $(PY)
	$(PY) scripts/review_bundle.py
dispatch-cohort: $(D)
	$(D) -m dispatch.cohort
