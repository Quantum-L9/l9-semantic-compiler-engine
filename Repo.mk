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
# invent versions here. The package's own dependencies are locked in uv.lock
# (docs/DEPENDENCY-LOCK.md).
PYTHON ?= python3

.PHONY: repo-setup repo-validate repo-check repo-test-fast repo-test

# ---------------------------------------------------------------------------
# Portable make-v2 ABI.
# ---------------------------------------------------------------------------
# Runtime and test dependencies install from uv.lock, never from an open range
# (docs/DEPENDENCY-LOCK.md). Core's runner provides Python but no uv, so uv is
# installed first, at the Core-owned version requirements-ci.txt carries.
#   --locked    fails when uv.lock no longer matches pyproject.toml; nothing is re-resolved
#   --no-build  wheels only, as --only-binary :all: was
#   --inexact   keeps what the environment already holds (pip, uv)
# The environment is the one $(PYTHON) runs in, not a .venv uv would create here.
# The Core-owned tools follow from requirements-ci.txt (--no-config: uv pip would
# otherwise apply [tool.uv] exclude-dependencies and install none of them), then
# the package itself, editable, with no dependency resolution at all.
UV_REQUIREMENT := $(shell sed -n '/^uv==[0-9][0-9.]*$$/p' requirements-ci.txt)
REPO_ENV = $$($(PYTHON) -c 'import sys; print(sys.prefix)')

repo-setup: ## Install the locked dependencies (uv.lock), the Core-pinned toolchain and the compiler package
	@test -n "$(UV_REQUIREMENT)" || { echo "repo-setup: requirements-ci.txt carries no uv==<version> line" >&2; exit 2; }
	@$(PYTHON) -m pip install --quiet --disable-pip-version-check --only-binary :all: "$(UV_REQUIREMENT)"
	@UV_PROJECT_ENVIRONMENT="$(REPO_ENV)" UV_PYTHON_DOWNLOADS=never $(PYTHON) -m uv sync --locked --inexact --no-build --no-install-project --extra dev --extra solver
	@$(PYTHON) -m uv pip install --no-config --python "$(REPO_ENV)" --only-binary :all: -r requirements-ci.txt
	@$(PYTHON) -m uv pip install --no-config --python "$(REPO_ENV)" --no-deps --editable .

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

# Test modules deliberately NOT in repo-test-fast; each still runs in repo-test.
# tests/test_ci_selection_guard.py (itself fast-selected) fails when a
# tests/test_*.py is in neither list, so a new module cannot silently drop out
# of the required check. Every entry carries its reason on the comment line
# directly above it, with the seconds its tests took together: on 2026-12-31 in
# a run of the whole suite with four workers on four cores, or as its author
# measured them later. That run took 10 minutes; before the change to parallel
# runs the suite took 119 minutes in one process. A module under ~6 s
# with no external runtime belongs in repo-test-fast instead; the modules listed
# here before that day were not moved when they became faster.
REPO_TEST_SLOW :=
# Expense, 13 s: cross-repository acceptance: compiles the l9-state candidate product end to end.
REPO_TEST_SLOW += tests/test_acceptance_l9_state.py
# Expense, 9.8 s: authority identity regressions.
REPO_TEST_SLOW += tests/test_authority_identity.py
# Expense, 71 s: every behavior construct at the largest document its text allows, lowered from a deep stack.
REPO_TEST_SLOW += tests/test_behavior_limits.py
# Expense, 34 s: node-birth closure: conformance closure for every factory birth.
REPO_TEST_SLOW += tests/test_birth_closure.py
# Expense, 46 s: node-birth acceptance: the strict birth-ready predicate and one-command CLI.
REPO_TEST_SLOW += tests/test_birth_ready.py
# Expense, 28 s: synthesis suite: candidate CLI end to end.
REPO_TEST_SLOW += tests/test_candidate_synthesis_cli.py
# Expense, 7.1 s: synthesis suite: typed-failure boundaries.
REPO_TEST_SLOW += tests/test_candidate_typed_boundaries.py
# External runtime: stamps a born dependency from an l9-ci-core checkout (L9_CI_CORE_SOURCE) and runs its emitted phases in a fresh venv, which needs a package index; skips without the checkout, 10.5 s when provisioned.
REPO_TEST_SLOW += tests/test_born_dependency_phases.py
# External runtime: the same for a born node; its setup also installs the declared Gate SDK.
REPO_TEST_SLOW += tests/test_born_node_phases.py
# Expense, 11 s: a dependency closure that names its compiled package and what it consumes, through the CLI, one product compile per case.
REPO_TEST_SLOW += tests/test_composed_closure.py
# Expense, 9.4 s: end-to-end product: catalog-declared provenance over compiled products.
REPO_TEST_SLOW += tests/test_composition_provenance.py
# Expense, 3.9 s: decided workflow guards: two synthetic packages built through the CLI, then compiled against.
REPO_TEST_SLOW += tests/test_decided_guard_packages.py
# Expense, 92 s: repo-contracts, node-build and birth-closure of the State specimen, once per malformed declaration; the check itself is in tests/test_declared_shapes.py.
REPO_TEST_SLOW += tests/test_declared_shapes_commands.py
# Expense, 77 s: dependency closure: birth-closure through the CLI on a synthetic dependency product, one product compile per case.
REPO_TEST_SLOW += tests/test_dependency_closure.py
# External runtime: loads and executes the compiled dependency closure with l9-conformance (L9_CONFORMANCE_PYTHON); skips without it, 16.5 s when provisioned.
REPO_TEST_SLOW += tests/test_dependency_closure_runner.py
# Expense, 12 s: json-schema-2 candidate: every damaged keyword of two specimens and fixed-seed random documents; the short cases of each are in tests/test_enforcing_json_schema.py.
REPO_TEST_SLOW += tests/test_enforcing_json_schema_sweep.py
# Expense, 3.8 s: dependency closure: birth-closure of a package with generated behavior.
REPO_TEST_SLOW += tests/test_generated_behavior_closure.py
# Expense, 30 s: implementation-build, node-build and repo-contracts given a compiled package, against package-build, through the CLI.
REPO_TEST_SLOW += tests/test_consumed_package_commands.py
# External runtime: generated behavior judged by l9-conformance (L9_CONFORMANCE_PYTHON); skips without it, 27 s when provisioned.
REPO_TEST_SLOW += tests/test_generated_behavior_conformance.py
# Expense, 133 s: dependency package: generated public surfaces built, installed and called.
REPO_TEST_SLOW += tests/test_generated_behavior_dependency.py
# Expense, 25 s: node-birth: Gate Nodes with generated behavior compiled end to end; two cases also need an external runtime (L9_GATE_RUNTIME_PYTHON).
REPO_TEST_SLOW += tests/test_generated_behavior_node.py
# Expense, 19 s: node-birth: the names and malformed fields of such a node, each compiled from a product of its own.
REPO_TEST_SLOW += tests/test_generated_behavior_node_names.py
# Expense, 19 s: node-birth: conformance harness roots over generated nodes.
REPO_TEST_SLOW += tests/test_harness_roots.py
# Expense, 23 s: end-to-end product: Stage 14 ImplementationIR over resolved manifests.
REPO_TEST_SLOW += tests/test_implementation.py
# Expense, 68 s: json-schema-2 candidate: every nesting at 256 levels and the documents that used to outgrow the self-check; one short case of each is in tests/test_json_schema_2_candidate.py and tests/test_enforcing_json_schema.py.
REPO_TEST_SLOW += tests/test_json_schema_2_bounds.py
# Expense, 6.1 s: a product compiled against the compiled package of another one, through the CLI.
REPO_TEST_SLOW += tests/test_consumed_packages.py
# Expense, 29 s: the relation a consumed product is declared with, and what the output says of it, through every command that takes a package.
REPO_TEST_SLOW += tests/test_consumed_relation.py
# Expense, 7.7 s: admitted generated behavior: products built end to end without a gate.
REPO_TEST_SLOW += tests/test_admitted_behavior_route.py
# Expense, 10 s: a synthetic HTTP service compiled once per case, imported and asked; its boundary and its fixed HTTP side are in tests/test_http_service_runtime.py.
REPO_TEST_SLOW += tests/test_http_service_package.py
# Expense, 10 s: closes a synthetic dependency twice; one more test runs the external l9-conformance runner (L9_CONFORMANCE_PYTHON). The module that is written is tested in tests/test_local_call_module.py.
REPO_TEST_SLOW += tests/test_local_call_module_closure.py
# External runtime: a synthetic service with declared adapters on a real PostgreSQL (L9_STORE_PYTHON, L9_POSTGRES_BIN); skips without them, 25 s when provisioned. The declarations themselves are in tests/test_port_realization.py.
REPO_TEST_SLOW += tests/test_port_realization_postgres.py
# External runtime: two contracts of the Foundation on a generated store, on a real PostgreSQL (L9_STORE_PYTHON, L9_POSTGRES_BIN); skips without them, 15 s when provisioned. The declarations themselves are in tests/test_slot_store.py.
REPO_TEST_SLOW += tests/test_slot_store_postgres.py
# External runtime: the same on a replica set of MongoDB (L9_STORE_PYTHON, and L9_MONGO_URI or docker; docker alone for the three members); skips without them, 3 min when provisioned.
REPO_TEST_SLOW += tests/test_slot_store_mongodb.py
# External runtime: what a commit answers with and writes at once, on a real PostgreSQL (L9_STORE_PYTHON, L9_POSTGRES_BIN); skips without them, 2 s when provisioned. The declarations themselves are in tests/test_store_lowerings.py.
REPO_TEST_SLOW += tests/test_store_lowerings_postgres.py
# External runtime: the same on a replica set of MongoDB (L9_STORE_PYTHON, and L9_MONGO_URI or docker); skips without them, 3 s when provisioned.
REPO_TEST_SLOW += tests/test_store_lowerings_mongodb.py
# External runtime: a read that answers with pages, on a real PostgreSQL that sorts by a language (L9_STORE_PYTHON, L9_POSTGRES_BIN); skips without them, 8 s when provisioned. The declarations themselves are in tests/test_store_pages.py.
REPO_TEST_SLOW += tests/test_store_pages_postgres.py
# External runtime: the same on a replica set of MongoDB (L9_STORE_PYTHON, and L9_MONGO_URI or docker); skips without them, 5 s when provisioned.
REPO_TEST_SLOW += tests/test_store_pages_mongodb.py
# External runtime: what a changed declaration adds to a store that holds data, on a real PostgreSQL with the old and the new program (L9_STORE_PYTHON, L9_POSTGRES_BIN); skips without them, 16 s when provisioned. The comparison itself is in tests/test_store_upgrade.py.
REPO_TEST_SLOW += tests/test_store_upgrade_postgres.py
# External runtime: the same on a replica set of MongoDB, the scripts by mongosh (L9_STORE_PYTHON and docker); skips without them, 75 s when provisioned.
REPO_TEST_SLOW += tests/test_store_upgrade_mongodb.py
# Expense, 2.1 s: two conformance closures of a synthetic service. The emitters themselves are in tests/test_node_deploy.py.
REPO_TEST_SLOW += tests/test_service_deploy.py
# Expense, 8 s: a node and a service built with a right and a wrong lock; the locks themselves are short texts.
REPO_TEST_SLOW += tests/test_locked_ranges.py
# Expense, 7 s: some 205,000 pairs of range and version against the library packaging.
REPO_TEST_SLOW += tests/test_version_ranges.py
# Expense, 3.5 s: the same service with an adapter generated from a composition, against a second synthetic package.
REPO_TEST_SLOW += tests/test_composed_service.py
# Expense, 2.7 s: the closure of that service through the CLI; two cases also need l9-conformance (L9_CONFORMANCE_PYTHON).
REPO_TEST_SLOW += tests/test_service_closure.py
# Expense, 18 s: that service with a lock through the CLI, installed from its closure and started; one case also needs l9-conformance (L9_CONFORMANCE_PYTHON).
REPO_TEST_SLOW += tests/test_service_lock.py
# Expense, 5 s: some 400,000 pairs of version spellings against the library packaging, and one synthetic package that is consumed.
REPO_TEST_SLOW += tests/test_distribution_version.py
# Expense, 15 s with its products: a synthetic service with a generated sign-in built once per case, and a product of every other kind built twice.
REPO_TEST_SLOW += tests/test_sign_in_ports.py
# Expense, 3 s: the audit cases of that field, each a service built through the CLI.
REPO_TEST_SLOW += tests/test_sign_in_ports_audit.py
# Expense, 6 s: the strict closure of the same service through the CLI, stopped at every stage.
REPO_TEST_SLOW += tests/test_service_strict_closure.py
# Expense, 17 s with its products: what must not read as fulfilled; three cases are strict closures through the CLI.
REPO_TEST_SLOW += tests/test_service_requirement_proof.py
# Expense, 14 s: package-build, node-build and implementation-build of synthetic products through the CLI.
REPO_TEST_SLOW += tests/test_unrealized_declarations.py
# Expense, 21 s: a refused service, dependency and node through the CLI, and every reader of a finished output given the partial one.
REPO_TEST_SLOW += tests/test_partial_build.py
# Expense, 13 s: each place where a build command refuses, through the CLI, one product compile per case.
REPO_TEST_SLOW += tests/test_refused_declarations.py
# Expense, 4 s: builds of two synthetic services through the CLI, stopped before the ImplementationIR.
REPO_TEST_SLOW += tests/test_known_unbound_operations.py
# Expense, 23 s: the source digest: a wheel, a second compiler and every build command through the CLI of both.
REPO_TEST_SLOW += tests/test_compiler_source.py
# Expense, 9 s: a copy of the compiler with a file it cannot read, run by its own interpreter once for each command.
REPO_TEST_SLOW += tests/test_damaged_installation.py
# Expense, 28 s: every build command, sound and refused, with something else in the place of its partial output.
REPO_TEST_SLOW += tests/test_partial_obstacles.py
# Expense, 40 s: about 500 product builds, one for each shape of each section the kind check reads.
REPO_TEST_SLOW += tests/test_kind_sections.py
# Expense, 9 s: the product manifest of six synthetic products against the admitted schema, and the builds through the CLI.
REPO_TEST_SLOW += tests/test_conformance_record.py
# Expense, 4 s: a service with a refused or a not-run stage through two build commands (audit finding F300-1).
REPO_TEST_SLOW += tests/test_audit_300.py
# Expense, 12 s: a date without quotes in each declaration of three synthetic products, through the CLI.
REPO_TEST_SLOW += tests/test_unquoted_dates.py
# Expense, 55 s: the same closure with a declared witness suite, one build per refusal; two cases need l9-conformance.
REPO_TEST_SLOW += tests/test_witness_suite.py
# Expense, 33 s: target-binding selection through the four build commands: one product compile per refusal.
REPO_TEST_SLOW += tests/test_named_target_binding.py
# Expense, 25 s: node-birth: birth-ready node package; one case also needs an external runtime (L9_GATE_RUNTIME_PYTHON).
REPO_TEST_SLOW += tests/test_node_birth.py
# Expense, 7.4 s: node-birth: distribution pyproject over generated nodes.
REPO_TEST_SLOW += tests/test_node_distribution.py
# Expense, 12 s: node-birth: declared lifecycle and CLI boundaries over generated nodes.
REPO_TEST_SLOW += tests/test_node_lifecycle.py
# Expense, 16 s: node-birth: emitted repository contracts of the birth package.
REPO_TEST_SLOW += tests/test_node_repo_contracts.py
# Expense, 34 s: dependency package: Stages 13-15 through the CLI (package-build) on a synthetic product; one case builds a wheel and installs it into a fresh venv.
REPO_TEST_SLOW += tests/test_package_build.py
# Expense, 8.4 s: pattern-derivation lock group: a node and a dependency compiled under three locks each.
REPO_TEST_SLOW += tests/test_pattern_derivation_lock.py
# Expense, 14 s: end-to-end product: source-class dispatch over compiled products.
REPO_TEST_SLOW += tests/test_payload_validation_protocol.py
# Expense, 14 s: end-to-end product: per-class conformance profiles and fixture cases.
REPO_TEST_SLOW += tests/test_per_class_conformance.py
# Expense, 4.3 s: a lock derived per ledger case, with the exact ledger of the pinned release.
REPO_TEST_SLOW += tests/test_profile_ledger.py
# Expense, 94 s: end-to-end product: the full product build suite.
REPO_TEST_SLOW += tests/test_product.py
# Expense, 25 s: end-to-end product: the projection suite.
REPO_TEST_SLOW += tests/test_projection.py
# Expense, 1.7 s: end-to-end product: source-class-scoped projection compiles.
REPO_TEST_SLOW += tests/test_projection_source_classes.py
# Expense, 4.1 s: dependency package: builds a wheel from the emitted tree and installs it into a fresh venv (offline; the venv bootstraps its own pip).
REPO_TEST_SLOW += tests/test_python_dependency_package_install.py
# Expense, 31 s: node-birth: Stage 15 Python Gate Node package; two cases also need an external runtime (L9_GATE_RUNTIME_PYTHON).
REPO_TEST_SLOW += tests/test_python_node.py
# Expense, 9.0 s: end-to-end product: sealed structural closure over compile_node output.
REPO_TEST_SLOW += tests/test_realization_closure.py
# Expense, 120 s: chains and a shared dependency of compiled packages, each layer built through the CLI.
REPO_TEST_SLOW += tests/test_recursive_composition.py
# Expense, 10 s: rehearsal suite: conformance rehearsal on published l9-state candidates.
REPO_TEST_SLOW += tests/test_rehearsal_state.py
# Expense, 13 s: continuation witness (CONSTELLATION-ADVANCE SCE-A3): compiles the l9-state specimen twice.
REPO_TEST_SLOW += tests/test_sce_a3_continuation_witness.py
# Expense, 12 s: authority activation (SCE-BEHAVIORAL-REALIZATION-01 C1): one product compile per lock case and per prior-pin replay.
REPO_TEST_SLOW += tests/test_sce_br01_authority_activation.py
# Expense, 37 s: stage-store index witness (CONSTELLATION-ADVANCE SCE-08): 5 timed cold/warm rounds per fixture.
REPO_TEST_SLOW += tests/test_sce08_stage_store_index.py
# Expense, 27 s: single-product-build witness (CONSTELLATION-ADVANCE SCE-09 P1): State birth-closures on two paths.
REPO_TEST_SLOW += tests/test_sce09_single_product_build.py
# Expense, 40 s: synthesis suite: non-admitted candidate binding.
REPO_TEST_SLOW += tests/test_schema_synthesis_binding.py
# Expense, 12 s: synthesis suite: schema-synthesis diagnostics.
REPO_TEST_SLOW += tests/test_schema_synthesis_diagnostic.py
# Expense, 37 s: synthesis suite: synthesis prototype end to end.
REPO_TEST_SLOW += tests/test_schema_synthesis_end_to_end.py
# Expense, 21 s: website package-build through the CLI, one site compile per case.
REPO_TEST_SLOW += tests/test_static_site.py
# Expense, 48 s: stage handover: recorded package builds and closures of three synthetic products through the CLI.
REPO_TEST_SLOW += tests/test_stage_handover.py
# Expense, 30 s: the node build a closure takes, each refusal with a product of its own.
REPO_TEST_SLOW += tests/test_node_stage_handover.py
# Expense, 25 s: stage handover: what a stage did not find, recorded package builds of the same products through the CLI.
REPO_TEST_SLOW += tests/test_stage_handover_absence.py
# External runtime: needs an l9-state checkout (L9_STATE_SOURCE), its interpreter and mongod; the repository's most expensive test when provisioned (skips without it, 1.7 s).
REPO_TEST_SLOW += tests/test_state_runtime_acceptance.py
# Expense, 53 s: gated topology inputs: one l9-state product compile per declared provider or role case.
REPO_TEST_SLOW += tests/test_topology_inputs_build.py
# Expense, 4.6 s: W2-3 birth before realization: compiles the A10 State specimen and its birth closure.
REPO_TEST_SLOW += tests/test_w2_3_birth_before_realization.py

# Both test targets run in parallel (pytest-xdist, requirements-ci.txt), one worker
# for each processor this process may use. `make test TEST_WORKERS=1` uses one
# worker and TEST_WORKERS=0 none, which is the plain serial run. A file is never
# split (--dist=loadfile), so a module fixture is built once, as in a serial run.
# Each worker is a process of its own with its own temporary directory: a test
# that shares anything else (a fixed port, a file in the tree) fails here.
TEST_WORKERS ?= auto

# make-v2's bounded pull-request selection. Core's required check runs this,
# not repo-test, on pull requests, merge groups and pushes; its expense judge
# accepts only literal test paths here (`pytest tests` is REPO_TEST_FULL).
# The selection is the compiler kernel and its contracts: IR, compile and
# incremental passes, guards and the failure taxonomy, seeds and self-hosting,
# recovery and hardening, reference integrity, the authority and stage gates,
# schema pins/capabilities/candidate grammar, conformance and fixture IR, and
# packaging, plus the cheap node-output and rehearsal-plumbing modules and the
# CI selection guard. Each file runs whole; nothing is skipped or deselected.
# Every other test module is listed, with its reason, in REPO_TEST_SLOW above
# and runs only in repo-test.
# One test module per line, sorted; insert new modules in sorted position, never below the fixed final line (tests/test_ci_selection_guard.py).
repo-test-fast: ## Run the bounded pull-request test selection
	@$(PYTHON) -m pytest -q -p no:cacheprovider -n $(TEST_WORKERS) --dist=loadfile \
		tests/audit/test_audit_103_unknowns_classification.py \
		tests/audit/test_audit_104_runner_workdir_refusal.py \
		tests/audit/test_audit_107_gate_entry_mode.py \
		tests/audit/test_audit_115_precondition_after_p2.py \
		tests/audit/test_audit_123_json_placeholder_non_json.py \
		tests/audit/test_audit_126_candidate_basis.py \
		tests/audit/test_audit_92_runtime_shape.py \
		tests/audit/test_audit_99_frontier.py \
		tests/scu_2026_12_audit/test_audit_112_a0_census_citations.py \
		tests/scu_2026_12_audit/test_audit_114_p1_closure_census.py \
		tests/scu_2026_12_audit/test_audit_117_p2_v2_consts_fail_closed_on_omission.py \
		tests/scu_2026_12_audit/test_audit_117_p2_v2_normative_consts.py \
		tests/scu_2026_12_audit/test_audit_117_p2_v2_record_consts_at_site.py \
		tests/scu_2026_12_audit/test_audit_120_a4_contrary_identifier_values.py \
		tests/scu_2026_12_audit/test_audit_120_a4_negated_declaration.py \
		tests/scu_2026_12_audit/test_audit_120_a4_unknown_declaration.py \
		tests/scu_2026_12_audit/test_audit_131_w2_1_budget_basis.py \
		tests/scu_2026_12_audit/test_audit_133_w2_2_probe_digests.py \
		tests/scu_2026_12_audit/test_audit_135_self_projection_digest.py \
		tests/scu_2026_12_audit/test_audit_143_w2_8_e1_revision.py \
		tests/test_a04b_revision_coherence.py \
		tests/test_adapter_composition.py \
		tests/test_agent_instructions_claude.py \
		tests/test_alias_expansion.py \
		tests/test_authority_pin_move.py \
		tests/test_authority_pin_move_v3_47.py \
		tests/test_authority_pin_move_v3_48.py \
		tests/test_authority_pin_move_v3_55.py \
		tests/test_authority_pin_move_v3_62.py \
		tests/test_authority_pin_move_v3_63.py \
		tests/test_authority_pin_move_v3_64.py \
		tests/test_authority_pin_move_v3_66.py \
		tests/test_authority_pin_move_v3_67.py \
		tests/test_authority_pin_move_v3_67_1.py \
		tests/test_behavior_contract.py \
		tests/test_behavior_contract_cases.py \
		tests/test_behavior_pilot_c3.py \
		tests/test_binding_without_gate_transport.py \
		tests/test_build_rehearsal_venv.py \
		tests/test_build_rehearsal_venv_harness.py \
		tests/test_build_schema_grammar_candidate.py \
		tests/test_build_specimen.py \
		tests/test_build_stage_gate.py \
		tests/test_candidate_authority.py \
		tests/test_candidate_grammar_openness.py \
		tests/test_candidate_kernel_additions.py \
		tests/test_candidate_legacy_collision.py \
		tests/test_candidate_projection_work_budget.py \
		tests/test_cli_stage_source_root.py \
		tests/test_compile.py \
		tests/test_composition_root_consumer_lifecycle.py \
		tests/test_conformance_ir.py \
		tests/test_conformance_run_subject.py \
		tests/test_conformance_stages.py \
		tests/test_content_to_record_specimen.py \
		tests/test_core.py \
		tests/test_decided_guard.py \
		tests/test_declared_shapes.py \
		tests/test_declared_sources.py \
		tests/test_dependency_lock.py \
		tests/test_dependency_realization_seam.py \
		tests/test_driver_factory.py \
		tests/test_enforcing_json_schema.py \
		tests/test_evolution_witness.py \
		tests/test_experimental_grammar_projection.py \
		tests/test_f1_corpus.py \
		tests/test_failures.py \
		tests/test_fixture_ir.py \
		tests/test_fixture_ir_v1_unchanged.py \
		tests/test_fixture_ir_v2.py \
		tests/test_fixture_lowering.py \
		tests/test_foundation_requests.py \
		tests/test_generated_suite_traceability.py \
		tests/test_guards.py \
		tests/test_hardening.py \
		tests/test_harness_data_files.py \
		tests/test_harness_surface_v2_data_files.py \
		tests/test_http_service_runtime.py \
		tests/test_incremental.py \
		tests/test_json_schema_2_candidate.py \
		tests/test_law_ir_document.py \
		tests/test_law_ir_solver_oracle.py \
		tests/test_local_call_module.py \
		tests/test_locked_ranges_machines.py \
		tests/test_mi_activation_i1_local_sat.py \
		tests/test_mi_activation_lane_a.py \
		tests/test_mic_d_enf_stage_enforcement.py \
		tests/test_missing_node_inputs.py \
		tests/test_mutation_witness.py \
		tests/test_narrow_except.py \
		tests/test_no_witness_product.py \
		tests/test_node_deploy.py \
		tests/test_node_deploy_locked_install.py \
		tests/test_node_docs.py \
		tests/test_node_output_attestation.py \
		tests/test_node_packaging.py \
		tests/test_nonnode_architecture_spec.py \
		tests/test_observation.py \
		tests/test_operating_rules.py \
		tests/test_operator_source_projection.py \
		tests/test_package_digest.py \
		tests/test_packaging.py \
		tests/test_phase_f2_declaration_claims.py \
		tests/test_port_obligation_ir_conformance.py \
		tests/test_port_realization.py \
		tests/test_port_substitution.py \
		tests/test_post_build_conformance_gates.py \
		tests/test_product_authored_source.py \
		tests/test_provider_compatibility.py \
		tests/test_pytest_suite.py \
		tests/test_python_behavior.py \
		tests/test_python_dependency_package.py \
		tests/test_python_node_lint.py \
		tests/test_realized_source.py \
		tests/test_recovery.py \
		tests/test_reference_integrity.py \
		tests/test_rehearse_product.py \
		tests/test_rehearse_product_gate.py \
		tests/test_release_build.py \
		tests/test_release_identity.py \
		tests/test_repo_test_fast_insertion_only.py \
		tests/test_repository_operations.py \
		tests/test_repository_spec_product_ref.py \
		tests/test_runner_workdir.py \
		tests/test_sce02_negative_controls.py \
		tests/test_sce06_authority_convergence.py \
		tests/test_sce_gdr_01_baseline.py \
		tests/test_sce_gdr_e1_missing_input.py \
		tests/test_sce_gdr_e3_templated_text.py \
		tests/test_sce_repin_reference_closure_admitted.py \
		tests/test_schema_candidate_dispatch.py \
		tests/test_schema_candidate_synthesis.py \
		tests/test_schema_candidate_v2.py \
		tests/test_schema_candidate_v2_typed_map.py \
		tests/test_schema_capabilities.py \
		tests/test_schema_coordinate_mutations.py \
		tests/test_schema_derivation.py \
		tests/test_schema_pins.py \
		tests/test_schema_selection_soundness.py \
		tests/test_scu_a3_pattern_port_obligations.py \
		tests/test_scu_a4_obligation_binding_satisfaction.py \
		tests/test_scu_impl_ir_v2_candidate.py \
		tests/test_scu_p0_auditor_admission_witness.py \
		tests/test_scu_p2_computed_closure.py \
		tests/test_scu_p3_successor_consumption.py \
		tests/test_scu_w2_rg02_dependency_selection.py \
		tests/test_scu_w2_rg06_repository_projection.py \
		tests/test_seeds.py \
		tests/test_selfhost.py \
		tests/test_service_requirement_entries.py \
		tests/test_service_requirements.py \
		tests/test_shared_yaml.py \
		tests/test_slot_store.py \
		tests/test_stage13_declaration_shape.py \
		tests/test_store_lowerings.py \
		tests/test_store_pages.py \
		tests/test_store_upgrade.py \
		tests/test_structural_requirements.py \
		tests/test_suite_baseline.py \
		tests/test_target_contract_index.py \
		tests/test_tooling_profile.py \
		tests/test_topology_provider_inputs.py \
		tests/test_trailing_line_feed.py \
		tests/test_unrealized_block_lists.py \
		tests/test_w2_3_structure_realized.py \
		tests/test_w2_rg03_distribution_plan.py \
		tests/test_w2_rg08_witness_local_call.py \
		tests/test_witness_state_projection_not_declared.py \
		tests/test_witness_state_unmodified.py \
		tests/test_workflow_lowering.py \
		tests/test_workflow_spec_seed_schema.py \
		tests/test_ci_selection_guard.py

# The whole suite. It does not run on a pull request: Core's nightly full suite
# runs it every night (nightly-full-suite.yml in Quantum-L9/l9-ci-core), and
# Core's release engine runs it before a release unless a nightly receipt proves
# the exact commit (tools/l9_release, suite_receipt). Receipt reuse on pull
# requests has nothing to reuse here: every run so far was on a new head.
# --durations and -rfEs print the 50 slowest tests and every skip reason. They
# change no verdict. They were added 2026-12-29 because the same 6,996 tests took
# 1,994 s on 2026-12-26 and 3,579 s on 2026-12-25, and skips fell from 134 to 28
# between 2026-12-26 and 2026-12-28, with nothing in the log to say why. The time
# was one parser reading the same pinned documents again in every compile
# (tests/shared_yaml.py).
#
# The generated store is tried on a real PostgreSQL by an interpreter of its own, from
# uv.lock's group store-acceptance. It is made here and not in repo-setup, so no pull
# request pays for it. In CI a missing interpreter or server fails the test, never skips it.
STORE_ENV = $(CURDIR)/.venv-store
repo-test: export L9_STORE_PYTHON ?= $(STORE_ENV)/bin/python
repo-test: export L9_STORE_ACCEPTANCE_REQUIRED ?= $(if $(GITHUB_ACTIONS),1,)
repo-test: ## Run the full pytest suite
	@UV_PROJECT_ENVIRONMENT="$(STORE_ENV)" UV_PYTHON_DOWNLOADS=never $(PYTHON) -m uv sync --quiet --locked --no-build --only-group store-acceptance --python "$$($(PYTHON) -c 'import sys; print(sys.executable)')"
	@$(PYTHON) -m pytest -q -n $(TEST_WORKERS) --dist=loadfile --durations=50 -rfEs tests
