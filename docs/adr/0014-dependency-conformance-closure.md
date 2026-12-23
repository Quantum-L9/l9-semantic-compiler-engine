# ADR-0014: The dependency conformance closure: bound source subject and local-call/v2 cases

## Status

Proposed. Source: campaign COG-SEMANTIC-REBIRTH-01, compiler train stage C, 2026-12-22, with one
operator ruling of the same date (decision 1). Builds on
[ADR-0012](0012-authority-pin-v3.62.0-and-admitted-implementation-ir-v2.md) and
[ADR-0013](0013-workflow-lowering-and-dependency-package-stage.md). For a dependency that declares
conformance cases it replaces two rules of [ADR-0007](0007-birth-closure.md): the required
conformance driver (decision 2) and the refusal of `--birth-ready` (decision 8).

The emitted form is defined by l9-conformance ADR-002 (l9-conformance PR #38, `f8410be`), section
"Contract for the compiler (normative)". That ADR is itself Proposed.

## Context

- l9-conformance ADR-002 lets the runner qualify a `dependency`: closure
  `l9.conformance-closure/v2`, a digest-bound source subject, and the data-only suite binding
  `local-call/v2` that the runner executes with its own code. It refuses every node or Gate field.
- `birth-closure` could not produce one. It lowered a dependency from ImplementationIR v1, always
  demanded a conformance driver and a harness surface, rendered a `pytest/v2` suite, and bound no
  subject.
- Two passes had no caller: `lower_declared_witnesses` and the `local-call/v1` suite renderer.
- The conformance IR carried the product's own law only, so a run under a profile with other
  obligations would be refused by the runner's coverage rule.

## Decision

### 1. `birth-closure` lowers a non-node product from the contract its binding declares

- **Operator ruling, 2026-12-22 (explicit yes):** `birth-closure` switches to
  `l9.implementation-ir/v2` for Dependency products. This closes the first open item of ADR-0012.
- The switch is `compile_implementation(..., binding_declared_ir=True)` in the non-node branch. The
  node branch does not pass it, and its closure is byte-identical.
- The frozen refusal shape
  (`tests/test_dependency_realization_seam.py::test_cli_dependency_refusal_shape_is_frozen`)
  loses exactly one refusal and gains none:
  `(implementation, implementation_not_realizable, l9.binding/python-dependency-package@1#composition_root)`.
  The ruling covers nothing else.

### 2. A dependency that declares conformance cases gets the v2 closure

- Cases are declared when the topology has `conformance.fixture_case_refs` or the WorkflowSpec has
  `validation.witnesses`. Such a dependency needs no conformance driver and no harness surface. A
  declared harness surface is read and validated, never driven.
- A dependency that declares neither keeps the frozen report, driver and harness-surface refusals
  included. Under the v2 contract those two lines name inputs the closure does not have. Removing
  them is **not** covered by the ruling; see "Open for the operator".
- The code is `product/dependency_closure.py`. Everything the Proposed contract decides is there and
  in three passes: `local_call_table`, `dependency_subject`, `profile_obligations`.

### 3. The subject is product source plus the package build

- `package-build`'s Stage 15 (`compile_package`) runs inside the closure. Its output is written to
  `conformance/package/`.
- `conformance/subject/` holds the Python modules of the declared packages, product bytes copied
  unchanged, plus the generated import-package `__init__`. `subject-manifest.yaml`
  (`l9-conformance/source-subject-manifest@0`) binds every file.
- The manifest has no origin field, and the closure's field set is closed. So
  `conformance/subject-evidence.json` (compiler-owned, not admitted) states for each file
  `compiler_generated` with its artifact and binding, or `product_authored` with whether committed
  bytes attest it (CNV-17). It also lists generated files that are not importable source
  (`pyproject.toml`) and files beside the source that the declared layout does not ship. The birth
  requirements bind it by digest.
- Refused: a symlink, a missing initializer or residual file, a layout with no single source
  directory, and product source at a generated path with other bytes. That last case includes a
  stale generated file: conformance must not run bytes the repository does not hold.
- `--source-revision` must be a 40-hex commit or `<repository>@<commit>`, and the source checkout
  must hold that commit. Every product-authored file of the subject must have the bytes the
  commit holds, and every module the commit holds in a declared package must be in the subject. An older, unknown or uncommitted source is refused; no closure names a commit it is not
  the source of. The product's directory in the commit is found by content (`source_revision.py`).
- A commit that holds the product in a subfolder belongs to the repository enclosing it, not to the
  product's. Such a revision must be given as `<enclosing repository>@<commit>`; a bare commit, or
  the product's own id, is refused (`source_revision_repository_not_named`). The closure and the
  subject manifest then name that repository and commit, `source_path` includes the subfolder, and
  the evidence records it as `source_subtree`. Git objects do not name their repository, so its name
  is the caller's statement; the commit, the subfolder and every byte are checked. A caller that
  compiles a payload from another repository should always name it, also when the payload is at the
  top: a bare commit states that the commit is the product's own repository's.
- `birth-closure` removes an earlier run's `conformance/`, `birth-package/` and
  `birth-requirements.json` before it compiles. An output entry that is, contains or lies in the
  product source tree, or that holds an input, is refused before that entry is touched. `node-build`
  and `package-build` use the same check (`cli._claim_output`), and the writer repeats it.

### 4. Cases are lowered, never completed

- The product's fixture document supplies `witnesses`, `fixture_cases`, `law_index` and
  `local_call_surfaces: {<public surface id>: <module>:<callable>}`.
- The surface binding is declared, never inferred. The Foundation admits no surface-to-callable link
  (ADR-0013), and a shared contract ref is not one. The document's raw digest is what a profile pins,
  so the binding is pinned with the cases. The target must be one top-level definition of a subject
  module.
- `given` steps become `setup`; the `when` operations become `calls`; `$from` and `$observed` are
  carried. A negative outcome is an assertion on a typed result value.
- A case the table cannot state (a parallel group, an invocation context, a port fixture, a harness
  control, an observation, `result_contract_is`, `count_where`, an unbound surface, another
  reference form) is `unresolved` with the reasons in `blocked_by`, in the fixture IR, the
  conformance IR and the table alike.
- An under-declared witness in the fixture document (no expected result, no cited law) refuses the
  closure. A fixture case needs an assertion, none is invented, and dropping the witness would let
  its law pass on the remaining cases.
- WorkflowSpec witnesses are not lowered into the table: the closure binds the fixture document, and
  they are not in it. A case names a witness by id, or by provenance `witness:<id>`. It carries the
  witness only when it is executable and states the input and expectations the witness declares.
  Every other witness is listed unresolved with its reasons in the birth requirements.

### 5. The conformance IR carries every obligation of every bound profile

- `profile_obligations` reads the profile bytes the lock materialized, verifies their digest again,
  and adds one `law_index` entry per obligation: `law_ref`, `statement` and `verification_class`
  verbatim, with the profile at its bound revision and digest as the source. The existing derivation
  then yields one obligation per law.
- A law the product also states keeps the product's entry; a different verification class refuses.
- `law_kind` is a closed vocabulary that no source maps a profile obligation to. A ref to a versioned
  canonical artifact is recorded `admitted_contract`; any other ref the product does not state
  refuses.

### 6. The fixture IR departs from its schema in one recorded respect

- `l9.schema/fixture-ir` (@1 and @2) requires at least one `interface_surface.actions` entry and
  admits no other case operation. The runner refuses an action for a dependency.
- The emitted document has `actions: []` and operations that are public surface ids. Every rule of
  the schema is checked with the surfaces standing where the schema has actions. The gap is recorded
  in the birth requirements as `fixture_ir_states_no_programmatic_surface`, owner
  `Quantum-L9/.github`.
- A dependency that declares `interfaces.actions` is refused, not silently reduced.

### 7. The `local-call/v1` renderer is removed

Nothing called it, the runner does not accept it, and rendered test code is what ADR-002 rules out.
Its tests now hold the same properties on the `local-call/v2` table. Execution verdicts belong to the
runner and are tested with it.

### 8. Birth-ready and the repository files of a dependency

- A dependency closure also writes `<out>/birth-package/`: `Repo.mk`, `.l9/ci.json` and the
  `repo-contracts` output, through the projections `node-build` uses. `ci_consumer` already admitted
  the kind. `repo_mk` takes the kind and drops node wording, node extras and the node binding
  citation. No birth binding is admitted for the kind, so the files cite
  `unresolved`, as `repo-contracts` does.
- `repo-check` names the declared implementation and validation roots for mypy (`typed_roots`), after
  `--` so that no root can be read as an option. Core's stamped `mypy.ini` names no path, so the bare
  `mypy` emitted before exited 2 and failed every birth. A root is named only when mypy finds Python
  under it: an empty root, an absent root, a root under `docs/` (excluded by Core's `mypy.ini`) and a
  root whose Python lies only where mypy never looks are left out, because one such root fails the
  whole check. The same commit therefore gives the same bytes from a clone.
- `repo-setup` provides the declared development tools, because `repo-check` and `repo-test` need them.
  A dependency installs its `dev` extra. A node distribution does not carry `dev`, by its owner's
  recorded decision ("The node distribution carries only runtime extras"), which decides what is
  shipped and not what the repository installs to check itself. A node's `repo-setup` therefore names
  the `dev` requirements beside the distribution, and the distribution is unchanged.
- The generated node entrypoint declares as `Any` each constructed object that may be generic: every
  external class or factory, whose type parameters the compiler does not know, and a product class or
  function that is generic by its own definition. Strict mypy rejects the bare assignment. Every other
  object keeps its inferred type. The digests of the node manifest and closure change with these
  files.
- `--birth-ready` applies the kind-neutral rules of ADR-0010 (no manifest gap, no blocking Unknown,
  every birth artifact, no waived class). The node rules have no subject here and are not evaluated.
- It currently refuses every dependency on `repository.role`: no admitted record determines a
  repository role for the kind. That is the Foundation's to decide.

## Open for the operator

**The frozen report's driver and harness-surface lines.** For a dependency that declares no
conformance case, the truthful report replaces two refusals with one:

- remove `(driver, conformance_driver_not_declared, repository_structure.conformance_driver)`;
- remove `(product_files, product_file_ref_unresolved, harness_surface)`;
- add `(product_files, fixture_case_documents_not_one, conformance.fixture_case_refs)`.

In code it is the removal of `declares_cases` and the condition that uses it. For the compiler's own
dependency it also adds `conformance_profile_not_bound` (its self-host profile is not a lock-bound
one), `source_revision_not_a_source_coordinate` for the test's short revision, and
`interface_actions_not_expressible` and `no_public_programmatic_surface`, all true of that product
today.

## Not decided here

- **A programmatic surface in the fixture IR** (decision 6), the **repository role** and the **birth
  binding** of the kind (decision 8), the **law kind** of a profile obligation (decision 5), and the
  **surface-to-callable link** (decision 4). Owner: `Quantum-L9/.github`.
- **A generated file in a born dependency.** Once installed and committed, the generated
  `__init__` counts as product-authored for `repository_structure_realized`: the attestation reader
  (`_attested_paths`) knows the node manifest only. The gate's verdict is right either way.
- **The release.** No version or CHANGELOG change is made here.

## Consequences

- The runner loads and executes a compiled dependency closure. Verdicts stay
  `candidate_authority_rehearsal`.
- A dependency that used to be asked for a driver although it declares cases is now asked for what
  the closure needs.
- `birth-closure` writes `<out>/birth-package/` for a dependency and removes a stale one on refusal.
- A born dependency whose generated `__init__` is stale is refused until the package build's file is
  installed again.
- `resolved` for a product with its own source needs that source committed in a git checkout whose
  HEAD holds the bound topology (CNV-17), for every kind. The factory's input is always such a
  checkout.

## Evidence

- `src/l9_semantic_compiler/product/dependency_closure.py`; `product/birth_closure.py`;
  `product/rehearsal.py`; `passes/local_call_table.py`; `passes/dependency_subject.py`;
  `passes/profile_obligations.py`; `passes/fixture_lowering.py`; `passes/birth_ready.py`;
  `passes/node_birth.py`; `tools/runner_workdir.py`
- `tests/test_dependency_closure.py`; `tests/test_dependency_closure_runner.py` (the real runner,
  `L9_CONFORMANCE_PYTHON`); `tests/test_born_dependency_phases.py` (a born repository's phases,
  `L9_CI_CORE_SOURCE`); `tests/test_w2_rg08_witness_local_call.py`;
  `tests/test_dependency_realization_seam.py`
