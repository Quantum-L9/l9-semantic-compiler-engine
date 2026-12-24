# ADR-0007: Birth closure — conformance closure and birth requirements for every birth

## Status

Proposed (candidate). Source: campaign L9-NODE-PIPELINE-01, lane K. Operator requirement: the
compiler emits the conformance suite for every product that needs one and refuses to compile when a
required suite cannot be built. The suite is a permanent stage of every birth, not a one-off fix
for State. The binding below is compiler-local and `candidate_not_admitted`.

## Context

Before 0.16.0 the production Stages 8 and 12 (`passes/conformance.py`) never compiled. Either the
lock pinned no IR schemas (`schema_unbound`), or a pinned schema with declared fixture cases was
refused with `fixture_lowering_unavailable_until_fixture_ir_schema_bytes_are_bound`. The working
lowering, fixture-IR and conformance-IR derivation, and the pytest/v2 renderer existed only on the
test-only rehearsal path (`product/rehearsal.py`). The factory's activation conformance stage
(`l9-repo-template` `birth_conformance.py`) therefore always ended `UNRESOLVED: NO_PRODUCER`.

The birth class was a factory input too. `make birth` needed `CLASS=org_seeded_self_governed`,
because `.github` `policies/repo-classes.yml` defaults to `default`, which seeds a governance
workflow caller.

## Decision

New command `l9-semantic-compiler birth-closure --output-dir DIR --target-binding B
[--source-revision REV] [product inputs]`, module `product/birth_closure.py`. It writes:

| File | Content |
| --- | --- |
| `DIR/birth-requirements.json` | `l9.semantic-compiler.birth-requirements/v1`: `product_ref`, `product_kind`, `archetype_ref`, `birth_class {value, basis, unknown?}`, `conformance {required, basis, required_classes, profile_refs, admission_candidates[], closure}`, `compiler` |
| `DIR/conformance/closure.json` | `l9.conformance-closure/v1` (the factory's existing contract): `ir`, `ir_digest`, `fixture_ir`, `suite_dir`, `artifact_dir`, `artifact_manifest`, `artifact_manifest_digest`, `source_revision`, plus `product_ref`, `fixture_ir_digest`, `suite_files[{path,sha256}]`, `suite_binding`, `driver_factory`, `profile_refs`, `authority_revision`, `authority_status`, `schema_binding`, `product_manifest_closure_digest`, `compiler` |
| `DIR/conformance/conformance-ir.json` | `l9.conformance-ir/v1` (Stage 12), canonical JSON |
| `DIR/conformance/fixture-ir.json` | lowered `l9.fixture-ir/v1` (Stage 8), canonical JSON |
| `DIR/conformance/suite/*` | pytest/v2 suite (`conftest.py`, `l9_conformance_cases.json`, `l9_conformance_eval.py`, `test_l9_conformance.py`) |
| `DIR/conformance/node/**` | the `node-build` package plus `evidence/artifact-manifest.yaml` and `evidence/compilation-receipt.yaml` |

Digest bases: `ir_digest` and each `suite_files[].sha256` cover raw file bytes. `fixture_ir_digest`
is the semantic digest the conformance IR's `subject.fixture_ir_digest` binds.
`artifact_manifest_digest` equals the node compilation receipt's `output.digest`.

- **Requirement.** Conformance is required exactly when the ProductTopology declares
  `conformance.final_conformance_required: true`. A required closure is built in full or refused
  (exit 2, `UNSATISFIED_PRECONDITION`, `diagnostics.refusals[]` naming every typed refusal: product
  gate, conformance files, harness surface, fixtures, conformance, driver, node). It is never
  omitted. A product that does not require conformance gets `birth-requirements.json` only
  (`status: conformance_not_required`).
- **Derivation.** Stages 1-6 run exactly as the rehearsal runs them, followed by Stages 13-15
  (`node-build`). The only new derivation is packaging.
- **Schemas.** `l9.binding/conformance-closure@1` (`resources/conformance/BINDING.yaml`) binds
  byte-exact copies of `fixture_ir`, `conformance_ir` and `harness_surface` from
  `Quantum-L9/.github@41df652b` (v3.40.0, ADDITIVE SUCCESSOR CANDIDATE, ADR-037). Each copy is
  verified against its SHA-256 digest before use (git blob recorded as provenance), and a mismatch refuses. The closure records
  `authority_status: candidate_not_admitted`. Admission of the schemas needs a successor binding.
- **Driver.** New optional RepositorySpec field `repository_structure.conformance_driver`
  (`module:factory`), checked statically by `resolve_driver_factory` and never imported. A required
  closure without one is refused (`conformance_driver_not_declared`), because the rendered suite
  cannot execute without it. **Replaced for a dependency that declares conformance cases** by
  [ADR-0014](0014-dependency-conformance-closure.md), decision 2: its suite has no driver.
- **Source revision.** `--source-revision` is required for a required closure
  (`source_revision_not_supplied`). The closure binds the exact source the caller compiled.
- **Admission candidates.** One candidate per `conformance.required_classes` entry, scoped by
  `{product_kind, archetype_ref}` (the scope l9-conformance catalog profiles declare). A profile ref
  comes only from a declared `conformance.profile_refs` binding or from a structured
  `unknowns.non_material[].decided_profile_identities.by_class` record. Otherwise `profile_ref:
  null` with a typed `fixture_profile_identity_undeclared` Unknown. Conflicting decisions refuse. A
  candidate is what `.github` must admit, never admission itself.
- **Birth class.** RepositorySpec `repository.birth_class` when declared (validated as a class
  name), else `org_seeded_self_governed` for `product.kind: node`, else a typed
  `birth_class_undeclared` Unknown. No other kind is defaulted.
- **Hygiene.** The output directory must lie outside the product source tree. Every prior output
  is removed before a run, so a refusal leaves no stale closure.
- **Unchanged.** `product-build` Stage 8/12 semantics are untouched, so a ProductManifest still
  records its own Stage 8/12 status. `node-build` still never reports `realized` (ADR-0001).

## Consequences

- The factory can run the l9-conformance runner against a compiled, digest-bound closure for every
  born node. When a closure cannot exist, the birth fails at compile time, naming the gap.
- State at l9-wip `6d74be1` is refused with two product-declaration gaps:
  `conformance_driver_not_declared`, and a node-build `UNRESOLVED_REFERENCE` (the inbound Gate
  adapter's `implementation_ref` names a module, not its registration callable). Stages 1-6 compile
  cleanly. The fix belongs to the product source.
- Runs over this closure are at most candidate-authority rehearsals until the schemas and profiles
  are admitted (L9-EVIDENCE-001, L9-PROMOTION-001).

## Evidence

- `src/l9_semantic_compiler/product/birth_closure.py`, `passes/birth_requirements.py`,
  `resources/conformance/`, `cli.py` (`birth-closure`)
- `tests/test_birth_closure.py`: the A10 State specimen with a modelled registration coordinate and
  a declared driver builds a complete, byte-deterministic closure; an undeclared driver, a missing
  source revision and an unbuildable node each refuse; a non-required product gets requirements only.

## Additive note (2026-12-05, W4-STATE G1-C): harness data files

- **New optional field.** `driver_factory.data_files: [{path, sha256}]`. It names the product files outside
  `harness_root` that the conformance harness reads. `path` is product-relative and contained, with no symlink on
  it. `sha256` is `sha256:<hex>` of the raw bytes, the same basis as `suite_files`. Entries are sorted and unique,
  and the field is omitted when there are none, so such closures are byte-identical to before. The shape matches
  l9-conformance@42dcd69a (#12: `closure.harness_request`, `harness.lay_out`).
- **Where entries come from.** Only admitted product declarations, today `conformance.harness_surface_ref`,
  resolved through the RepositorySpec's authoritative `source_surfaces` (`product_file_resolution`). No admitted
  declaration names the other files a harness reads. So every closure's birth requirements record
  `conformance.unknowns: [harness_data_files_undeclared]`, which names only declared files. The compiler never reads
  a driver's source to infer its inputs.
- **Consequence for State.** State's driver also reads `product-topology.yaml` and
  `contracts/STATE_HARNESS_CONTRACTS.yaml`, which nothing declares, so it still fails at the runner. A generic
  RepositorySpec declaration of harness data files is routed to `Quantum-L9/.github`; its consumer is a later
  lane. A real l9-state closure also requires l9-state to declare `workflow.calculus_ref` (G10-P).

## Amendment 2026-12-05: the Node stage is for `node` only (DEP-C, directive D11)

Additive; nothing above changes for `product.kind: node`.

- **Binding selection is product-kind aware** (`passes/binding_selection.py`). A binding applies
  when it is a `class: target` entry whose `applies_to.product_kind` is the product's kind; its
  target technology and transport are the binding's own, never a compiler constant. For `node` the
  admitted catalog still resolves exactly `l9.binding/python-gate-node@1`. A kind with no applicable
  binding is a typed `UNRESOLVED_REFERENCE` naming the kind and the catalog revision; for
  `dependency` against the admitted catalog @95015fcb it also names `Quantum-L9/.github#305`, where
  the dependency binding is pending admission. There is no fallback to another kind's binding.
  *Amended by ADR-0015:* `l9.binding/python-dependency-package@1` is admitted since v3.55.0
  (`88f6f96c`), so under an older lock the refusal names that release, and its diagnostics key is
  `admitted_since`, not `pending_admission`.
- **Birth closure is product-kind aware.** Stages 13-15 (`compile_node`), strict birth-ready and
  the closure's `artifact_*` fields run or appear only for `node`. For any other kind the closure:
  - never invokes node-build, never requires Gate transport and never emits constellation identity
    (no Gate registration, no `node_id`);
  - refuses a product that exposes Gate actions through an inbound adapter or a transport contract
    (stage `kind`, `dependency_declares_gate_actions`; basis: `product_kinds.yaml` forbids implicit
    Gate registration and remote invocation as canonical consumption for a dependency);
  - checks the binding first (`check_target_binding`, run for every kind before any other stage)
    and raises a typed error, never an aggregate refusal: the `UNRESOLVED_REFERENCE` above when
    no admitted binding applies to a non-node kind, `TARGET_CAPABILITY_INSUFFICIENT` when an
    explicit binding applies to another kind (for `node` too), `TARGET_BINDING_MISSING` when a
    non-node kind names a binding the catalog does not hold. Each carries `field:
    --target-binding` and `product_kind`, the keys the factory caller keys on;
  - otherwise lowers the product (Stages 13-14) under its binding and refuses on any realization
    blocker (stage `implementation`);
  - refuses `--birth-ready` (stage `birth_ready`), because ADR-0010 acceptance is defined over a
    node artifact. **Replaced for a dependency that declares conformance cases** by
    [ADR-0014](0014-dependency-conformance-closure.md), decision 8.
- **Required conformance is unchanged.** When `final_conformance_required` is true the closure is
  still built in full or refused, for every kind; it is never omitted.
- **No dependency binding is admitted here.** The only dependency binding is a test-only fixture,
  `tests/fixtures/synthetic_dependency_catalog/synthetic_dependency_binding.yaml`, appended to an
  in-memory catalog by `tests/test_dependency_realization_seam.py`; the CLI and every real compile
  never read it.
- **Evidence:** `tests/test_dependency_realization_seam.py`. The node selection and node closure
  files are byte-identical to digests captured at the stack base `085a58c` (G1-C on G10 on T2), and `birth-closure` for a node
  writes identical bytes with `--target-binding l9.binding/python-gate-node@1` and with the flag
  omitted. With the synthetic binding, the
  compiler's own `dependency` topology is lowered and then refused for genuine product facts (no
  declared conformance driver; its compile port has no bound implementation), never at a node stage.

**Additive note (DEP-C, audit F107-1 on #107).** "Exposes Gate actions" above also covers a
`gate_action` public entry mode: a non-node product whose `consumption.public_entry_modes` contains
`gate_action` is refused at stage `kind` with code `dependency_declares_gate_actions` (for a
dependency), its `field` naming `consumption.public_entry_modes`, beside `adapters.inbound` and
`communication.transport_contract_refs`. This is the way a node declares its Gate action surface,
and `product_kinds.yaml` forbids a dependency implicit Gate registration. `deployment_unit` is not
part of this check.
