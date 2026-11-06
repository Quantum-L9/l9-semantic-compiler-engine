# Repository implementation for Core Repository Execution V2 (make-v1).
#
# The root Makefile is the Core-owned make-v1 facade, reproduced byte-for-byte
# from Quantum-L9/l9-ci-core tools/l9_repo/facades/make-v1.mk; it defines
# help/setup/validate/check/test and includes this file. Everything this
# repository runs lives here. Do not redefine a facade target in this file.
#
#   make setup     repo-setup     .venv with the package installed editable (+dev)
#   make validate  repo-validate  seed contracts structurally valid (validate-seeds)
#   make check     repo-check     static: every module under src/ and tests/ compiles
#   make test      repo-test      the pytest suite (pyproject testpaths)
#
# Core runs all four phases in order. Each later phase also depends on
# repo-setup so a single local `make test` works from a clean checkout; the
# stamp keeps that dependency to one install per pyproject.toml change.
PYTHON ?= python3
VENV := .venv
VENV_PY := $(VENV)/bin/python
SETUP_STAMP := $(VENV)/.l9-repo-setup.stamp

.PHONY: repo-setup repo-validate repo-check repo-test

$(SETUP_STAMP): pyproject.toml
	@if [ ! -x "$(VENV_PY)" ]; then "$(PYTHON)" -m venv "$(VENV)"; fi
	@"$(VENV_PY)" -m pip install --disable-pip-version-check --quiet -e '.[dev]'
	@touch "$@"

repo-setup: $(SETUP_STAMP) ## Create .venv and install the package editable with dev extras
	@"$(VENV_PY)" -c 'import l9_semantic_compiler'

repo-validate: repo-setup ## Validate seed contracts (python -m l9_semantic_compiler validate-seeds)
	@"$(VENV_PY)" -m l9_semantic_compiler validate-seeds

repo-check: repo-setup ## Static check: byte-compile every module under src/ and tests/
	@"$(VENV_PY)" -m compileall -q src tests

repo-test: repo-setup ## Run the pytest suite
	@"$(VENV_PY)" -m pytest -q
