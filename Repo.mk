# l9-semantic-compiler-engine repository-owned Make implementation
# (Repository Execution V2, Quantum-L9/l9-ci-core).
#
# REPOSITORY-OWNED: hand-maintained, never generated, never rewritten by the
# repository-execution reconcile. The root Makefile is the generated make-v2
# facade; it routes setup / validate / check / test-fast / test to the repo-*
# leaves below.
#
# Only the five repo-* leaves are the portable organization ABI. This file
# implements no organization governance and no publication: those belong to
# Cursor-Governance (`make pr`) and are neither implemented nor proxied here.
#
# Tool versions are Core-owned. requirements-ci.txt mirrors
# .github/actions/install-consumer-ci/toolchain-lock.json in l9-ci-core; do not
# invent versions here.
PYTHON ?= python3

.PHONY: repo-setup repo-validate repo-check repo-test-fast repo-test

# ---------------------------------------------------------------------------
# Portable make-v2 ABI.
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

# make-v2's bounded pull-request selection. Core's required check runs this,
# not repo-test, on pull requests, merge groups and pushes; its expense judge
# accepts only literal test paths here (`pytest tests` is REPO_TEST_FULL).
# The selection is the compiler kernel and its contracts: IR, compile and
# incremental passes, guards and the failure taxonomy, seeds and self-hosting,
# recovery and hardening, reference integrity, the authority and stage gates,
# schema pins/capabilities/candidate grammar, conformance and fixture IR, and
# packaging. Each file runs whole; nothing is skipped or deselected. The
# end-to-end product, node-birth, synthesis and rehearsal suites (most of the
# ~10 minute wall time) run only in repo-test.
repo-test-fast: ## Run the bounded pull-request test selection
	@$(PYTHON) -m pytest -q -p no:cacheprovider tests/test_core.py tests/test_compile.py tests/test_incremental.py tests/test_guards.py tests/test_failures.py tests/test_seeds.py tests/test_selfhost.py tests/test_observation.py tests/test_recovery.py tests/test_hardening.py tests/test_reference_integrity.py tests/test_declared_sources.py tests/test_driver_factory.py tests/test_target_contract_index.py tests/test_tooling_profile.py tests/test_packaging.py tests/test_repository_operations.py tests/test_candidate_authority.py tests/test_build_stage_gate.py tests/test_conformance_ir.py tests/test_conformance_stages.py tests/test_fixture_ir.py tests/test_fixture_lowering.py tests/test_f1_corpus.py tests/test_pytest_suite.py tests/test_port_substitution.py tests/test_operator_source_projection.py tests/test_schema_pins.py tests/test_schema_capabilities.py tests/test_schema_selection_soundness.py tests/test_schema_derivation.py tests/test_schema_coordinate_mutations.py tests/test_schema_candidate_v2.py tests/test_schema_candidate_dispatch.py tests/test_schema_candidate_synthesis.py tests/test_build_schema_grammar_candidate.py tests/test_candidate_grammar_openness.py tests/test_candidate_kernel_additions.py tests/test_candidate_legacy_collision.py tests/test_candidate_projection_work_budget.py tests/test_experimental_grammar_projection.py tests/test_authority_pin_move.py tests/test_a04b_revision_coherence.py

# The whole suite. Core's required check runs it only on events it does not
# judge for expense (workflow_dispatch); run it locally before a release.
repo-test: ## Run the full pytest suite
	@$(PYTHON) -m pytest -q tests
