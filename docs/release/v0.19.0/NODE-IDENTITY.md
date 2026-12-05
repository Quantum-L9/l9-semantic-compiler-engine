# Node byte-identity: 6fa635d (0.18.0) against the v0.19.0 release head

Record: [`node-identity.json`](node-identity.json) (`l9.semantic-compiler.node-identity/v1`). Run at release-branch head
`ccd1300`, which contains DEP-C (#107), G10 (#105), G1-C (#106), T2 (#104) and T3 merged from `main@4bd4a71`.

## Result

| Comparison | Files compared | Identical | Differ |
|---|---|---|---|
| version_restamped (base with `SemanticCompiler.version = "0.19.0"` vs head) | 158 | 156 | 2: the two G1-C closure files below |
| raw (base as committed vs head) | 158 | 130 | 28: 26 version-coupled only, plus the same 2 G1-C files |

What is byte-identical to 0.18.0 apart from the compiler version stamp:

- the realized Node package (`build/node/**`), including the generated `asgi.py` and `composition.py`;
- the ProductManifest, the ImplementationIR and its receipt, and the node artifact manifest and compilation receipt;
- the conformance IR, the fixture IR, the conformance suite and the node copy under `conformance/node/**`;
- the State ec92985 `repo-contracts` output (it embeds no version and changes no byte);
- every step's exit status, stdout and stderr. Head exits: `state-node-build` 0, `state-node-build-birth-ready` 0,
  `state-ec92985-repo-contracts` 0, `content-to-record-product-build` 2 (exit 2 is "compiled, not resolved", for its six declared Unknowns).

What is **not** byte-identical, and why: the birth-closure evidence of a Node built with `--birth-ready`. W4-STATE G1-C
(#106, CHANGELOG "Closure harness data files") makes two additive changes:

| File | Change at head (with the version equal) |
|---|---|
| `conformance/closure.json` | new `driver_factory.data_files: [{path: contracts/STATE_HARNESS_SURFACE.yaml, sha256: sha256:138ac82a…}]` |
| `birth-requirements.json` | new `unknowns: [{code: harness_data_files_undeclared, field: driver_factory.data_files, declared: [contracts/STATE_HARNESS_SURFACE.yaml], detail: …}]` |

No other line differs in either file. These are closure and requirement evidence, not the realized Node: the closure's
`artifact_manifest_digest`, `ir_digest` and `fixture_ir_digest` are unchanged with the version equal. The harness does not
waive them: it reports them as `unclassified` and exits 1, and this section is the explanation.

## Method

`docs/release/v0.19.0/node_identity.py prove --base 6fa635d --head HEAD` does the following:

1. Exports both commits with `git archive`. The repository is only read.
2. Freezes one input set using the head's own test helpers:

   | Case | Command | Inputs |
   |---|---|---|
   | `state-node-build` | `node-build --target-binding l9.binding/python-gate-node@1` | State with the birth overlays (`test_node_birth._birth_args`) |
   | `state-node-build-birth-ready` | `node-build --birth-ready --source-revision aaaa…` | State with the declarations State owns (`test_birth_ready._declared`, `STATE_RUNTIME`) |
   | `state-ec92985-repo-contracts` | `repo-contracts` | `tests/specimens/l9-state-ec92985` |
   | `content-to-record-product-build` | `product-lock` then `product-build` | `tests/specimens/content-to-record` and its canonical authority store |

   For the last two, the WorkflowSpec gets the head's `overlay_calculus_ref`, exactly as the head's tests apply it. G10
   made `workflow.calculus_ref` required, and the raw specimens omit it. Both compilers get the overlaid bytes, so the
   inputs are identical.
3. Runs the base, the head, and the version-restamped base (the base export with only its `SemanticCompiler.version`
   literal set to `0.19.0`), each over the same inputs and into the same output path. No output path can differ.
4. Compares the trees byte for byte, and classifies each changed line of the raw comparison:
   - `version`: equal once `0.18.0` becomes `0.19.0`;
   - `derived`: equal once sha256 digests are masked;
   - `unclassified`: anything else, never coerced.

## Every artifact whose bytes change only through `compiler_version`, by field

The G1-C files above are excluded here. For every file listed, every changed line is a version field, or a digest or
identity that is equal once digests are masked. The unclassified set is empty. The version_restamped comparison shows
that each of these files is byte-identical once the version input is equal.

| Artifact (case/path) | Version fields | Fields derived from them |
|---|---|---|
| `content-to-record-product-build/build/product-manifest.yaml` | `compiler_version` | `manifest_digest` |
| `state-node-build-birth-ready/_step0.stdout` | - | `artifact_manifest_digest`, `node_manifest_digest` |
| `state-node-build-birth-ready/build/conformance/conformance-ir.json` | `compiler_version` | `closure_digest`, `fixture_ir_digest` |
| `state-node-build-birth-ready/build/conformance/fixture-ir.json` | `compiler_version` | `closure_digest` |
| `state-node-build-birth-ready/build/conformance/node/.l9/node-runtime.json` | - | `implementation_ir_digest` |
| `state-node-build-birth-ready/build/conformance/node/evidence/artifact-manifest.yaml` | - | `digest`, `implementation_ir_digest`, `manifest_digest`, `target_ir_digest` |
| `state-node-build-birth-ready/build/conformance/node/evidence/compilation-receipt.yaml` | `version` | `digest`, `receipt_digest`, `receipt_identity` |
| `state-node-build-birth-ready/build/conformance/node/src/l9_state_node/asgi.py` | - | `generated-header ImplementationIR digest` |
| `state-node-build-birth-ready/build/conformance/node/src/l9_state_node/composition.py` | - | `IMPLEMENTATION_IR_DIGEST`, `generated-header ImplementationIR digest` |
| `state-node-build-birth-ready/build/conformance/suite/l9_conformance_cases.json` | - | `closure_digest` |
| `state-node-build-birth-ready/build/implementation/implementation-ir.receipt.yaml` | `version` | `digest`, `receipt_digest`, `receipt_identity` |
| `state-node-build-birth-ready/build/implementation/implementation-ir.yaml` | `compiler_version` | `manifest_digest` |
| `state-node-build-birth-ready/build/node/.l9/node-runtime.json` | - | `implementation_ir_digest` |
| `state-node-build-birth-ready/build/node/evidence/artifact-manifest.yaml` | - | `digest`, `implementation_ir_digest`, `manifest_digest`, `target_ir_digest` |
| `state-node-build-birth-ready/build/node/evidence/compilation-receipt.yaml` | `version` | `digest`, `receipt_digest`, `receipt_identity` |
| `state-node-build-birth-ready/build/node/src/l9_state_node/asgi.py` | - | `generated-header ImplementationIR digest` |
| `state-node-build-birth-ready/build/node/src/l9_state_node/composition.py` | - | `IMPLEMENTATION_IR_DIGEST`, `generated-header ImplementationIR digest` |
| `state-node-build-birth-ready/build/product/product-manifest.yaml` | `compiler_version` | `manifest_digest` |
| `state-node-build/build/implementation/implementation-ir.receipt.yaml` | `version` | `digest`, `receipt_digest`, `receipt_identity` |
| `state-node-build/build/implementation/implementation-ir.yaml` | `compiler_version` | `manifest_digest` |
| `state-node-build/build/node/.l9/node-runtime.json` | - | `implementation_ir_digest` |
| `state-node-build/build/node/evidence/artifact-manifest.yaml` | - | `digest`, `implementation_ir_digest`, `manifest_digest`, `target_ir_digest` |
| `state-node-build/build/node/evidence/compilation-receipt.yaml` | `version` | `digest`, `receipt_digest`, `receipt_identity` |
| `state-node-build/build/node/src/l9_state_node/asgi.py` | - | `generated-header ImplementationIR digest` |
| `state-node-build/build/node/src/l9_state_node/composition.py` | - | `IMPLEMENTATION_IR_DIGEST`, `generated-header ImplementationIR digest` |
| `state-node-build/build/product/product-manifest.yaml` | `compiler_version` | `manifest_digest` |

**Clock fields: none.** No compared output carries a wall-clock value. `executed_at_instant`
(`passes/provider_compatibility.py`) is not on any node path exercised here.

### Committed outputs regenerated for the version, outside this harness

- `AGENTS.md`, `CLAUDE.md`: `compiler_version` and the `l9.product-manifest/l9.semantic-compiler` input digest, from
  `python -m l9_semantic_compiler self-host` (fixed_point PASS; re-run at the merged head: no change).
- `tests/specimens/content-to-record/compiled/product-manifest.yaml`: `compiler_version` and `manifest_digest`, from
  `product-lock` then `product-build` with the 0.19.0 compiler at `bbf5c2d` on the raw specimen. That command is no
  longer reproducible at the head: G10 refuses the raw WorkflowSpec at Stage 1. The merged evidence test requires the
  committed `compiler` block to equal a fresh compile and the committed `workflow_spec_digest` to be the raw specimen's,
  and this file satisfies both.
- `tests/test_rehearse_product.py`: the `conformance_ir` pin, taken from the test's own output at the head.

### Version-coupled test pins regenerated for 0.19.0

| Test pin | Proof |
|---|---|
| `tests/test_dependency_realization_seam.py` `BASE_NODE_CLOSURE_FILES` (moved: `closure.json`, `conformance-ir.json`, `fixture-ir.json`, `suite/l9_conformance_cases.json`; unchanged: `suite/conftest.py`, `suite/l9_conformance_eval.py`, `suite/test_l9_conformance.py`), `BASE_NODE_REQUIREMENTS`, `BASE_NODE_MANIFEST` | [`seam-restamp-proof.json`](seam-restamp-proof.json): with only `SemanticCompiler.version` set to `0.18.0`, the head's closure reproduces **every** 0.18.0 pin (files, requirements, manifest: all match); at `0.19.0` exactly the files listed as moved, the requirements and the manifest change. The pins now hold the tool-produced 0.19.0 values; the assertion is unchanged. |
| `tests/test_rehearse_product.py` `conformance_ir` | the value the test itself produces at the head; the IR embeds `compiler_version` |

## Reproduce

```bash
python docs/release/v0.19.0/node_identity.py prove --base 6fa635d --head HEAD \
  --work "$(mktemp -d)/w" --record /tmp/node-identity.json   # exits 1: the two G1-C files above
```
