# l9-semantic-compiler-engine repository-owned Make implementation
# (Repository Execution V2, Quantum-L9/l9-ci-core).
#
# REPOSITORY-OWNED: hand-maintained, never generated, never rewritten by the
# repository-execution reconcile. The root Makefile is the generated make-v1
# facade; it routes setup / validate / check / test to the repo-* leaves below.
#
# Only the four repo-* leaves are the portable organization ABI. This file
# implements no organization governance and no publication: those belong to
# Cursor-Governance (`make pr`) and are neither implemented nor proxied here.
#
# Tool versions are Core-owned. requirements-ci.txt mirrors
# .github/actions/install-consumer-ci/toolchain-lock.json in l9-ci-core; do not
# invent versions here.
PYTHON ?= python3

.PHONY: repo-setup repo-validate repo-check repo-test

# ---------------------------------------------------------------------------
# Portable make-v1 ABI.
# ---------------------------------------------------------------------------
repo-setup: ## Install the Core-pinned toolchain and the compiler package
	@$(PYTHON) -m pip install --only-binary :all: -r requirements-ci.txt
	@$(PYTHON) -m pip install -e '.[dev]'

# Structural validation of the self-hosted seed contracts (product-topology,
# repository-spec, workflow-spec). Read-only: no generated artifact is written.
repo-validate: ## Validate the seed contracts (no mutation)
	@$(PYTHON) -m l9_semantic_compiler validate-seeds

# Resolve ruff and mypy through the interpreter, never PATH, so the pinned
# toolchain installed by repo-setup is the one that runs. mypy scope is the
# [tool.mypy] table in pyproject.toml (the installable package under src/).
repo-check: ## ruff check, ruff format --check, mypy
	@$(PYTHON) -m ruff check .
	@$(PYTHON) -m ruff format --check .
	@$(PYTHON) -m mypy

repo-test: ## Run the pytest suite
	@$(PYTHON) -m pytest -q tests
