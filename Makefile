.PHONY: setup check test lint selfaudit

# Install contributor tools and turn on the pre-commit hook.
setup:
	python3 -m pip install -r requirements-dev.txt
	git config core.hooksPath .githooks

# Every check: lint, format, dead code, architecture, size budget, wiring, unit and regression tests.
check:
	scripts/check.sh

test:
	python3 -m unittest discover -s tests -t .

lint:
	ruff check . && ruff format --check .

# Run the audit on this repository and render both reports into /tmp.
selfaudit:
	python3 ai-readiness-audit/scripts/collect_stats.py . --out /tmp/self-audit.json
	python3 ai-readiness-audit/scripts/render_report.py --stats /tmp/self-audit.json --html /tmp/self-audit.html --md /tmp/self-audit.md
