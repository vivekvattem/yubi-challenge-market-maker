PYTHON ?= python3
export PYTHONPATH := src
.PHONY: run test bench evaluate sample
run:
	$(PYTHON) -m unittest discover -s tests -q
	$(PYTHON) -m yubi_mm.cli run --input data/sample/sample.jsonl

test:
	$(PYTHON) -m unittest discover -s tests -v

bench:
	$(PYTHON) -m yubi_mm.cli bench

evaluate:
	$(PYTHON) -m yubi_mm.cli evaluate

sample:
	$(PYTHON) -m yubi_mm.cli sample --steps 100 --output data/sample

.PHONY: verify
verify:
	$(PYTHON) scripts/verify.py

.PHONY: run-optimized
run-optimized:
	$(PYTHON) -m unittest discover -s tests -q
	$(PYTHON) scripts/run_optimized.py --input data/sample/sample.jsonl
