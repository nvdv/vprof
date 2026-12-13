.PHONY: build build-ui build-py lint lint-py lint-js typecheck typecheck-py typecheck-js check test test-py test-js e2e

build-ui:
	npm run build

build-py:
	uv build

build: build-ui build-py

lint-py:
	uv run ruff check vprof examples

lint-js:
	npm run lint

lint: lint-py lint-js

typecheck-py:
	uv run ty check --python-version 3.11 vprof examples
	uv run ty check --python-version 3.12 vprof examples

typecheck-js:
	npm run typecheck

typecheck: typecheck-py typecheck-js

check: lint typecheck

test-py:
	uv run python -m vprof.tests unit

test-js:
	npm test

e2e:
	uv run --with flask python -m vprof.tests e2e

test: test-py test-js e2e
