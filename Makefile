RUN := uv run --locked

install:
	uv sync --locked

lint:
	$(RUN) ruff check .

format:
	$(RUN) ruff check --fix .
	$(RUN) ruff format .

format-check:
	$(RUN) ruff format --check .

types:
	$(RUN) mypy

test:
	$(RUN) pytest -q

mutation:
	$(RUN) mutmut run
	test -z "$$($(RUN) mutmut results)"

check: lint format-check types test
