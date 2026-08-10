.PHONY: clean verify

clean:
	@echo "Cleaning hygiene artefacts..."
	@find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null; true
	@find . -name "*.pyc" -delete 2>/dev/null; true
	@find . -name ".DS_Store" -delete 2>/dev/null; true
	@find . -name ".pytest_cache" -type d -exec rm -rf {} + 2>/dev/null; true
	@rm -f .verify/*.png 2>/dev/null; true
	@rm -rf .verification 2>/dev/null; true
	@rm -rf tests/simulation/results/*.json 2>/dev/null; true
	@echo "Clean done."

verify:
	@echo "No verify target yet — run: PYTHONPATH=. python3 -m unittest discover -s tests -v"
