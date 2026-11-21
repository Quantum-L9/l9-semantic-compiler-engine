# 03 · Authority and owner map

## 3.1 Who owns what

| Owner | Owns | Campaign access | Seam the campaign touches |
|---|---|---|---|
| `Quantum-L9/.github` | global semantic law, projections, fixture and conformance schemas | read-only | reads `fixture_ir@1`, `conformance_ir@1`, `birth-closure` contract text and the seven architect projections |
| `Quantum-L9/l9-semantic-compiler-engine` | compilation, derivation, rendering, closure composition, product requirements | **writable** | every task in this pack |
| `Quantum-L9/l9-conformance` | fixture identity, fixture admission, profile resolution, executable conformance, receipts | read-only | its pinned `run_closure` (b9d8153) executes the compiler-emitted suite in the rehearsal venv; its `verify_receipt` checks the receipt; the compiler consumes, never re-derives, the receipt's `birth_gate` |
| product semantic owner (the subject's owner) | the laws, their classification, the interface surface, the driver | no write access from this campaign | reads the subject's `law_index` and fixture cases; reports classification defects as unknowns |
| `Quantum-L9/l9-harness` | replay mechanics | read-only | none in this campaign |
| `Quantum-L9/l9-ci-core` | required checks | read-only | the PR must satisfy existing checks; no workflow is edited |
| `Quantum-L9/Cursor-Governance` | publication governance | read-only | `make pr`, `make campaign-check-input` |

The rule that follows: **the compiler may decide how to derive, render, record and refuse. It may not decide what is lawful, what is admitted, or whether conformance passed.**

## 3.2 Three authority coordinates, one authority (C-08)

Three different revisions of the same authority are live at the pin, and none of them is an admission:

| Coordinate | Where it appears | Meaning |
|---|---|---|
| `Quantum-L9/.github@31b4f4f6…` | `semantics.lock.yaml: baseline_revision` | the baseline the lock was authored against |
| `Quantum-L9/.github@41df652b…` | `resources/conformance/BINDING.yaml: revision` | the v3.40.0 candidate binding, `candidate_not_admitted` |
| `Quantum-L9/.github@44e02a09…` | `tests/test_rehearsal_state.py: AUTHORITY` | the revision the state rehearsal declares |

The campaign does not collapse these into one. It declares the ceiling in `campaign/CAMPAIGN_SOURCE.yaml` and in the receipt: `candidate_authority_rehearsal`, on the v3.40.0 candidate binding. A result produced under this ceiling is a rehearsal result. It may not be described as admitted, conformant, certified or releasable, and the closeout must repeat the ceiling verbatim.

`UNK-008` owns the admission timing, which belongs to an authority outside this campaign. The campaign proceeds without it, because a candidate-authority rehearsal is exactly what a candidate binding is for.

## 3.3 Ownership of the measurement

The measurement instrument lives in the compiler (`tools/displacement_probe.py`) because the compiler is the only writable repository, and because the metric is a property of what the compiler emits. The instrument is development-only: it is not packaged into the wheel, not imported by `src/`, and not a product surface. `TASK-007` enforces this with a packaging check, not a promise.

The subject is read-only and stays read-only. The instrument may extract `source.tar.gz` into a temporary directory and mutate the extracted copy. It may not write into `tests/specimens/`.

## 3.4 Forbidden moves

These are refusals, not preferences. A PR containing any of them is rejected on sight.

1. A new global schema, contract version or `SC-*` invariant in the compiler.
2. A second conformance runner, or a fork of the existing one.
3. Law originated in `repository-spec.yaml` or in a compiler constant.
4. A generated expectation computed from the implementation under test.
5. A metric computed by the code it measures, without an independently recomputable receipt.
6. Editing the subject's laws, classification or fixture cases to make a number look better.
7. Any write to another repository, including a "small fix" to a schema.

## v1.2.0 owner clarification

The global ProductTopology file-resolution contract requires exact `coordinate` source entries. The State specimen supplies them. `l9-conformance` owns and computes `observation_or_outcome.birth_gate`; this compiler campaign consumes only a verified post-run receipt and never adds a competing birth-gate algorithm. Cursor-Governance owns `make pr`; compiler Repo.mk owns local setup/test/validate.
