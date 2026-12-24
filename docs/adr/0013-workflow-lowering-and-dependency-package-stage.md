# ADR-0013: Workflow lowering as an internal stage, and the dependency package stage

## Status

Proposed (candidate). Source: campaign COG-SEMANTIC-REBIRTH-01, compiler train stage B,
2026-12-22. Builds on [ADR-0012](0012-authority-pin-v3.62.0-and-admitted-implementation-ir-v2.md).

## Context

- Two generic passes existed and nothing called them. `passes/workflow_lowering.py` lowers an
  admitted WorkflowSpec to a pass-pipeline / state form. `passes/python_dependency.py` emits the
  installable Python package of a consumer-composed dependency from `l9.implementation-ir/v2`.
- `compile_product` wrapped the WorkflowSpec as a raw payload. What a WorkflowSpec leaves to the
  product (pass bodies, guard predicates, prose transition rules, the outcome classifier, unbound
  inputs) was reported nowhere.
- Stage 15 existed only for the Python Gate Node binding (`node-build`). A `dependency` product
  could reach a realizable ImplementationIR v2 (ADR-0012) and then had no stage that used it.

## Decision

### 1. Workflow lowering runs inside `compile_product` and is not published

- `compile_product` calls `lower_workflow(document, source_digest=<the root's source digest>)`
  right after Stage 1 validation.
- The result has no admitted schema (`l9.semantic-compiler.internal/workflow-lowering/v1`,
  `compiler_internal_not_admitted`; `publish_lowered_workflow` always refuses). It is held on
  `ProductBuild.workflow_lowering`, beside the build and excluded from equality, like the stage
  verdicts. `write_product_build` does not write it. It is not copied into the ProductManifest,
  the workflow IR, the ImplementationIR or any receipt.
- A WorkflowSpec that Stage 1 accepts and lowering refuses is a typed refusal
  (`WorkflowLoweringRefused`, `INVALID_SPEC`) with the lowering's own diagnostics. Every command
  that builds a product refuses the same way.
- The same holds for a YAML value the lowering must bind by digest but that has no canonical JSON
  form (an unquoted date, a set), in a pass, a transition, an outcome definition or a state class:
  it is refused naming the field, through `passes/parse.py` `require_canonical_values`. It is not
  given a spelling, because the digest would then bind bytes the document does not state. Such a
  value in a section the lowering does not read changes nothing.
- A signal counts as routed only when a declared transition carries it out of the state its pass
  runs in (`from_state`). A pass that declares no states keeps its `signal_routing` obligations.
- What the lowering does not read is stated. Extra keys of a pass or a transition are bound by
  digest to its obligation; every other unread declaration is named in `sections_not_covered`.

### 2. Residual obligations are Stage 14 evidence in a compiler-owned document

- `l9.schema/implementation-ir@1` and `@2` list obligations of four kinds only: actions, ports,
  adapters and the composition root. Their `unresolved` list is validated against those. Neither
  has a slot for a workflow obligation, so none is added to the IR.
- `compile_implementation` builds `ImplementationBuild.residuals`, and `write_implementation_build`
  writes it as `implementation-residuals.yaml` beside the IR and its receipt. Schema
  `l9.semantic-compiler.implementation-residuals/v1`, status `compiler_owned_not_admitted`.
- The document holds: the ImplementationIR schema and digest it belongs to; the lowering's
  identity (schema, status, digest, source, pass count, pass-body seam ids, unreachable states) and
  the publication refusal; the WorkflowSpec declarations the lowering does not cover; every
  residual obligation verbatim, each marked `unresolved`; counts by kind; `realization:
  not_claimed`; its own digest. It does not hold the lowered states, passes or transitions.
- The Stage 14 receipt names the document's digest (`verification_basis.residual_obligations`).
  `verify_implementation_build` checks the document against its own digest, the IR digest and the
  receipt, so a missing or replaced document fails. `clear_implementation_build` removes it.
- `implementation-build` reports `residual_obligations` (digest, counts, unreachable states)
  beside `status` and lists the document in `files`. `status` and the exit code still speak only for the IR's own obligations: a
  product is not made unresolved by a pass body it has yet to write, and it is not called
  realized either.
- The IR and every generated node file keep their bytes. The receipt gains the entry above, so its
  digest moves, and with it the node receipt that cites it.

### 3. `package-build`: Stages 13-15 for a binding that declares an installable package

- New command `l9-semantic-compiler package-build`, the peer of `node-build`. It takes the same
  inputs (`--source-root`, the five declaration inputs, `--authority-root`, `--target-binding`).
  It writes `<out>/product`, `<out>/implementation` and `<out>/package`.
- `compile_package` (`product/compiler.py`) is the peer of `compile_node`. It re-verifies the
  Stage 14 output (receipt, digest, pending-admission label, every canonical rule), then calls
  `emit_python_dependency_package`. The emitter decides applicability by what the binding declares
  (`python_dependency.applies`) and refuses, with its own typed errors, an IR that is not v2, not
  consumer-composed or not realizable.
- `<out>/package` holds the two generated files (`pyproject.toml`, the import package's
  `__init__.py`) plus `evidence/artifact-manifest.yaml`
  (`l9.semantic-compiler.package-artifact-manifest/v1`) and `evidence/compilation-receipt.yaml`.
  The manifest carries the emitter's record whole, the binding selection, and a reference to the
  residuals document. All four are one transactional artifact plan.
  `write_package_build`, `verify_package_build` and `clear_package_build` follow the node stage:
  a stray entry is refused, an altered file fails verification, and a refused rebuild leaves no
  earlier evidence, whatever refused it. An output subdirectory that is, contains or lies in the
  product source root is refused. `node-build` shares both checks.
- Product source is read and verified, never written or copied. The manifest lists the residual
  source the product supplies: the bound files, the other packages' initializers and every module
  the bound files import, by the import closure `node-build` packages with
  (`passes/packaging.py`). An import that no declared package supplies is refused.
- Stage 14 owns the rules of a public surface (ADR-0012): its shape, its unique id and a contract
  that an inbound port carries; the manifest gate resolves that port's contracts. It relates no
  capability, so `compile_package` and `package-build` refuse a `capability_ref` the topology does
  not declare, naming the surface. `package-build` writes nothing until Stage 14 has accepted.
- The report status is `built_unrealized` and `realized` is always `false`. The binding reserves
  realization for final conformance.

### 4. The binding's declared selection is evaluated at Stage 15, not folded into Stage 14

- The binding's rule realizes the installable artifact only when its own `python_ecosystem`
  predicate resolves. That predicate is therefore an input of Stage 15. `compile_package` evaluates
  the binding's declared `selection` block over the resolved ProductManifest and the pinned
  catalogs (`select_declared_binding`), with admission `admitted`: the binding is read from the
  byte-pinned catalog and a pending-admission IR is refused first.
- ADR-0012 stands. Stage 14 on the admitted route still does not evaluate the selection, so an IR
  is not made unresolved by `distribution_form` (declared unknown) or by the carried
  `gate_exposure` requirement. Stage 15 records both, and each public surface's missing
  implementation link, as `unresolved_realizations`.
- A predicate that does not resolve is refused before emission, naming the predicate's verdict and
  the manifest paths the binding reads.

### 5. The ProductManifest carries declared `build.target_binding_refs`

- Defect: the binding's selection reads `build.target_binding_refs` of the manifest, both to
  resolve the ecosystem and to refuse a second implementation binding. The manifest had no `build`
  section, so the first path never resolved and the second never refused.
- Fix: when the ProductTopology declares `build.target_binding_refs`, the manifest carries
  `build: {target_binding_refs: [...]}` verbatim. `l9.schema/product-manifest@1` admits `build`.
- A manifest whose topology does not declare the field keeps its shape and digest. No specimen,
  fixture or golden in this repository declares it.

### 6. The manifest's own distribution plan is unchanged

`compile_product` still passes `ecosystem_resolution=None` to the manifest-level
`distribution_plan`. The ecosystem is resolved by a target binding's own predicate, and Stage 13
does not know the target binding: the stage commands choose it after the manifest is built. The
emitter computes its own plan from the selected binding and does not read the manifest's. No
manifest digest moves for this reason.

## Not decided here

- **Exported callables.** `implementation-ir@2` gives a public surface no link to its
  implementation. The generated `__init__` lists the declared surfaces and exports no callable.
  The link is the Foundation's to define.
- **A schema for the lowered workflow.** No admitted schema or behavior contract licenses a
  published pass-pipeline / state IR, and `workflow-spec@1` does not define pass or transition item
  structure. Until one exists the lowered form stays internal and no pass body is generated.
- **The distribution plan's owner label.** An unresolved plan still names the candidate
  `Quantum-L9/.github#316` as the owner of ecosystem resolution (`passes/distribution_plan.py`
  `ECOSYSTEM_OWNER`). The binding is admitted at the current pin; the label is left as it is.
- **`birth-closure` for a dependency** (closed by
  [ADR-0014](0014-dependency-conformance-closure.md)). It still lowers a non-node product from v1 (ADR-0012) and
  does not call the package stage.
- **The release.** No version or CHANGELOG change is made here.

## Consequences

- Every output directory in which `implementation-build`, `node-build` or `package-build` writes
  an ImplementationIR gains one file, `implementation-residuals.yaml`, and its receipt names it.
  `birth-closure` writes no ImplementationIR and is unchanged.
- A product whose WorkflowSpec cannot be lowered is refused at `product-build` where it compiled
  before. Every WorkflowSpec in this repository lowers.
- A product that declares `build.target_binding_refs` gets a different manifest digest, and so a
  different ImplementationIR and receipt.
- A `dependency` with a realizable ImplementationIR v2 and a resolved `packaging` block gets an
  installable package surface from one command.

## Evidence

- `src/l9_semantic_compiler/product/compiler.py` (`ProductBuild.workflow_lowering`,
  `implementation_residuals`, `read_implementation_residuals`, `compile_package`,
  `write_package_build`, `verify_package_build`, `_declared_target_binding_refs`); `cli.py`
  (`package-build`); `passes/render.py`
- `tests/test_package_build.py`; `tests/test_workflow_lowering.py`;
  `tests/test_python_dependency_package.py`; `tests/test_python_dependency_package_install.py`
