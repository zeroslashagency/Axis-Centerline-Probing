# Homebrew's 3.12 is pinned explicitly: the system python3 on this machine
# produces no stdout, so `python3 -m unittest` looks like a silent pass.
PYTHON := /opt/homebrew/bin/python3.12

.PHONY: clean verify test test-ui sim

test:
	@PYTHONPATH=. $(PYTHON) -m unittest discover -s tests -p "test_*.py"

# Node harnesses drive the real front-end modules against the live API, so the
# server has to be up first:  PYTHONPATH=. $(PYTHON) -m src.api.server
# Override the target with CALIB_API if it is not on 127.0.0.1:5001.
test-ui:
	@node tests/integration/test_calibrator_ui.mjs
	@node tests/integration/test_entry_semantics.mjs

# Monte Carlo validation study; writes JSON + summary into
# tests/simulation/results/ (git-ignored). Pass ARGS="--quick" for a short run.
sim:
	@PYTHONPATH=. $(PYTHON) tests/simulation/run_study.py $(ARGS)

verify: test
	@echo "Unit + integration suite passed. UI harnesses: make test-ui (needs the server)."

clean:
	@echo "Cleaning hygiene artefacts..."
	@find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null; true
	@find . -name "*.pyc" -delete 2>/dev/null; true
	@find . -name ".DS_Store" -delete 2>/dev/null; true
	@find . -name ".pytest_cache" -type d -exec rm -rf {} + 2>/dev/null; true
	@rm -f .verify/*.png 2>/dev/null; true
	@rm -rf .verification 2>/dev/null; true
	@rm -rf tests/simulation/results/*.json tests/simulation/results/*.txt 2>/dev/null; true
	@find plans -name "*.plan-url" -delete 2>/dev/null; true
	@echo "Clean done."
