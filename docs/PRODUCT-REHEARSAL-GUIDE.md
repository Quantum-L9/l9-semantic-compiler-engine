# Using the compiler on a real product

This guide is for a downstream product team or agent. It names the exact commands, inputs, outputs and evidence of the workflow the compiler already ships. Nothing here adds a capability.

Every result below is compiler-local evidence. A compiler rehearsal is not a conformance verdict. Only the independent runner (l9-conformance) issues a conformance receipt, and the compiler claims no independent assurance.

## 0. Install

```bash
python -m pip install 'l9-semantic-compiler @ git+https://github.com/Quantum-L9/l9-semantic-compiler-engine@<commit>'
l9-semantic-compiler --help
```

To build a byte-reproducible wheel from a checkout, pin the build time to the commit:

```bash
SOURCE_DATE_EPOCH=$(git log -1 --format=%ct) python -m pip wheel --no-deps -w dist .
```

To work from a checkout, run `python -m pip install -e '.[dev]'`. The `tools/` scripts below run from a checkout (`--compiler-root .`) and are not part of the wheel.

## 1. Inputs a product declares

Paths are relative to the product root.

| Input | Default path | Required by |
|---|---|---|
| ProductTopology | `product-topology.yaml` | every stage |
| RepositorySpec | `repository-spec.yaml` (binds the topology digest) | every stage |
| WorkflowSpec | `workflow-spec.yaml` | every stage |
| Authority lock | `semantics.lock.yaml` | every stage |
| Contract catalog | `contracts/compiler-core.yaml` | every stage |
| Fixture cases (`l9.fixture-ir/v1`) | `conformance.fixture_case_refs` in the topology, digest-bound | generated behavioural suite |
| Harness surface | `conformance.harness_surface_ref` in the topology, digest-bound | generated suite, independent runner |
| Conformance driver | `module:factory` in the product source | suite execution |

Declared digests chain: fixture bytes → topology `fixture_case_refs[].digest` → RepositorySpec topology digest. An input whose bytes differ from its declared digest is refused (`product_file_digest_mismatch`, `product_topology_exact_binding_current`). It is never silently accepted.

## 2. Prepare a disposable copy

```bash
python tools/rehearse_product.py --compiler-root . --prepare-into <work> <product-or-specimen>
```

This prints the prepared root. The copy carries the compiler's admitted authority tree, the extracted source and a lock pinned to the compiler's authority revision. The source is never written.

## 3. Compile stages

With `--source-root`, each stage takes all five inputs from that root.

```bash
l9-semantic-compiler product-build        --source-root <root> --output-dir <out>/product
l9-semantic-compiler implementation-build --source-root <root> --output-dir <out>/implementation
l9-semantic-compiler repo-contracts       --source-root <root> --output-dir <out>/contracts
l9-semantic-compiler birth-closure        --source-root <root> --source-revision <40-hex product commit> --output-dir <out>/closure
l9-semantic-compiler node-build           --source-root <root> --source-revision <40-hex product commit> --output-dir <out>/node   # node products only
l9-semantic-compiler package-build        --source-root <root> --output-dir <out>/package-build   # a binding that declares an installable package (ADR-0013)
```

`birth-closure` and `node-build` also accept `--birth-ready`, a strict mode that refuses a closure binding a node artifact that misses any canonically applicable runtime, packaging, registration or contract obligation.

| Stage | Outputs | Success | Typed refusal |
|---|---|---|---|
| `product-build` | `product-topology.ir.yaml`, `repository-spec.ir.yaml`, `workflow-spec.ir.yaml`, `product-manifest.yaml`, and `conformance-stages.yaml` (what Stages 8 and 12 came to, with every reason) | exit 0, `resolved: true` | exit 2 with `unresolved` and `unresolved_detail` (for example the unprovenanced roots) |
| `implementation-build` | `implementation-ir.yaml`, its receipt, and `implementation-residuals.yaml` (what the lowered parts of the WorkflowSpec leave to the product, and `sections_not_covered`, the parts the lowering does not read; compiler-owned, ADR-0013) | `status: realizable` | `typed_failure` plus `diagnostics` (for example a missing target binding for the product kind) |
| `repo-contracts` | `.l9/*`, `AGENTS.md`, `ARCHITECTURE.md`, `README.md`, `llm.txt`, `.l9/repo-contracts.json` | `status: emitted` | the projection is reported `not_admitted` per output and never presented as admitted. A projection that is declared without an output is refused with exit 2, also with `--check`; the documents are still written or compared, and `documents` says which |
| `package-build` | `product/`, `implementation/`, `package/{pyproject.toml, <import package>/__init__.py, evidence/}` | `status: built_unrealized` (never `realized`) | `typed_failure` plus `diagnostics`: an IR that is not v2 or not realizable, an unresolved `python_ecosystem` predicate, an unresolved `packaging` field, a public surface whose contract or capability the product does not have, an import no declared package supplies |
| `package-build` for a `website` (ADR-0024) | the same directories; `package/` holds the complete site source and `evidence/` | `status: built_unrealized`, with `routes` and `site_realization_contract` | an input, template or asset that is not at its declared digest, an input without an owner or revision, a route and a served file that differ |
| `birth-closure` | `conformance/closure.json`, `fixture-ir.json`, `conformance-ir.json`, `suite/` | `closure_compiled` | without `--source-revision` it refuses with `source_revision_not_supplied`: the closure binds the exact product commit |
| `birth-closure` for a `dependency` that declares conformance cases (ADR-0014) | the same files with `suite/l9_local_call_cases.json` only, plus `subject/`, `subject-manifest.yaml`, `subject-evidence.json` and `package/`; `birth-package/` beside `conformance/` | `closure_compiled` | needs no conformance driver and no harness surface; the fixture document binds its surfaces under `local_call_surfaces`. The closure is `l9.conformance-closure/v3` ([ADR-0025](adr/0025-closure-v3-consumed-packages-and-admitted-authority.md)). A product that composes with another one takes `--consumed-package <dir>`, as `package-build` does, and the closure gets `consumed/<n>/` |

`implementation-build` chooses `--target-binding` itself when exactly one catalog entry applies, and reports `target_binding_selection`. Pass `--target-binding` to override.

## 4. Generated behavioural suite (compiler rehearsal)

```bash
python tools/build_rehearsal_venv.py <venv> <root>/repository-spec.yaml <venv-receipt> \
  --harness-pin l9-conformance@<40-hex>
python tools/rehearse_product.py --compiler-root . --driver <module:factory> \
  --python <venv>/bin/python --venv-receipt <venv-receipt> --out <out>/rehearsal <specimen>
```

The output is `rehearsal_record.json`: per-case outcomes, obligations resolved or unresolved, and the suite digest. A run with any unresolved obligation reports `rehearsal_failed` by design.

## 5. Independent conformance (l9-conformance)

```bash
mkdir -p <run> && cp -r <out>/closure/conformance <run>/closure && cp -r <root> <run>/product
(cd <run> && <venv>/bin/l9-conformance-run)
```

The runner writes `<run>/receipt.json` with `overall_verdict` and its sha256. Exit codes: 0 pass, 1 non-pass receipt, 2 refused.

## 6. Do the generated tests detect wrong behaviour? (mutation witness)

```bash
python tools/mutation_witness.py --compiler-root . --python <venv>/bin/python \
  --venv-receipt <venv-receipt> --out <out>/mutation <catalog.yaml>
```

A catalog names exactly-once text mutations of the product source, each with `expect: killed|survives`. Include at least one control. Output: `mutation_witness.json`, with status `witness_passed` or `witness_failed`. Example: [`tests/fixtures/mutation/l9-state-354a177.yaml`](../tests/fixtures/mutation/l9-state-354a177.yaml).

## 7. What does a change regenerate? (evolution witness)

```bash
python tools/evolution_witness.py --out <out>/evolution <catalog.yaml>
```

A catalog names bounded successors of a frozen predecessor, with expected changed and unchanged artifact keys. Output: `evolution_witness.json`, reporting determinism and the delta for each successor. Example: [`tests/fixtures/evolution/l9-state-354a177.yaml`](../tests/fixtures/evolution/l9-state-354a177.yaml).

## 8. Current results on real products

| Product | Stages | Generated suite | Independent runner | Blocking |
|---|---|---|---|---|
| l9-state @354a177 | implementation realizable; repo-contracts emitted; birth-closure compiled; product-build names 3 unrealized roots | 74 cases: 73 pass, 1 unresolved; 24 of 31 obligations pass, 7 unresolved; mutation and evolution witnesses passed | `error` (receipt `sha256:0d664a46…`) | harness-surface@2 admission and State `data_files` (G1-D) |
| l9.semantic-compiler (this repository's own product) | repo-contracts emitted; implementation-build refused: no target binding for kind `dependency` at 575ed15e | not possible: no fixture cases declared | not run | `python-dependency-package` binding admission (Quantum-L9/.github#305) |
| content-to-record (candidate specimen) | product-build names its 6 declared material unknowns; implementation-build refused by the resolved-manifest gate | not possible: no fixture cases or implementation | not run | owner resolution of its declared unknowns |

Evidence and denominators are in [`docs/evidence/sce-sprint/README.md`](evidence/sce-sprint/README.md).
