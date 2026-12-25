PYTHON := $(shell command -v python3.12 || command -v python3.11 || command -v python3)
PY = .venv/bin/python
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
	$(PY) -m aisle.server
.PHONY: autopilot resume stop status preview cost
autopilot resume stop status preview cost: $(PY)
	$(PY) -m aisle.autopilot $@
