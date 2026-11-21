# 01 · Decisions and scope

## 1.1 Decisions

Each decision is binding on every task. A task that violates one is rejected even if its validation passes.

| ID | Decision | Rationale | Consequence if reversed |
|---|---|---|---|
| **DEC-01** | The campaign writes only `Quantum-L9/l9-semantic-compiler-engine`. `.github`, `l9-conformance`, `l9-harness`, `l9-ci-core`, `l9-repo-template` and `Cursor-Governance` are read-only. | The operator's instruction, and the only scope in which the campaign has authority. | Every metric becomes unattributable; the PR spans repositories that cannot be reviewed together. |
| **DEC-02** | The single executable measurement subject is the vendored `tests/specimens/l9-state-711da68` node (its own `source.tar.gz` and driver); `202a630` is a read-only baseline comparator whose `STATE_FIXTURE_CASES.yaml` is byte-identical (sha256 `90e55346…`). The compiler is not its own subject. | The compiler declares no `law_index`, no `fixture_case_refs`; its own build reports `none_declared`. | D1/D2/D3 measure nothing. |
| **DEC-03** | Displacement (D1, D2, D3) is the terminal value. "The suite renders" is a milestone, not a result. | The operator's intent is the elimination of hand-written tests, not the existence of a renderer. | The campaign can converge on a capability that changes nothing. |
| **DEC-04** | Generated tests must execute against the subject's real source in this campaign, not merely be rendered. | A rendered, unexecuted suite is an untested claim. | "Executable tests" remains an adjective. |
| **DEC-05** | Coverage and displacement records are closure artifacts, not logs. They are written into the birth closure and verified after write. | Evidence that is not in the artifact does not travel with the node. | The measurement is unreproducible outside the campaign's shell history. |
| **DEC-06** | Birth-ready consumes the conformance receipt's `observation_or_outcome.birth_gate`. It never re-derives passability from its own inputs. | Two derivations of one predicate will diverge; the runner owns the observation. | The compiler can claim birth-ready over a failed or unresolved gate. |
| **DEC-07** | Authority ceiling is `candidate_authority_rehearsal`. v3.40.0 is `candidate_not_admitted`; no admission, promotion or release claim is made. | `resources/conformance/BINDING.yaml` says so; `semantics.lock.yaml` is `assumed_admitted_bundle` under explicit user instruction. | The campaign manufactures authority it does not have. |
| **DEC-08** | No new global schema and no new runner inside the compiler. Where a schema field is missing, resolve by declared path inside the compiler and refuse with a typed diagnostic; record the upstream gap as an unknown. | Owner boundaries: `.github` owns global schema, `l9-conformance` owns execution. | The compiler becomes a second authority and the PR cannot be accepted. |
| **DEC-09** | Publication is one PR through `make pr`, after W5 approval. No merge, no deploy, no force-push, no workflow edits. | `Cursor-Governance` publication rules. | The campaign mutates shared state beyond its authority. |

## 1.2 Scope

**In scope.** Test derivation from declared law; executable conformance on the subject; per-law coverage and displacement records inside the closure; birth-gate consumption; post-write verification; derivation-profile identity; interim fixture-ref resolution; invariant placement; the measurement harness; one PR.

**Out of scope, explicitly.** Admitting v3.40.0; changing `l9-conformance` or its runner; changing `.github` schemas or projections; adding a second subject; writing product law into `repository-spec.yaml`; rewriting the subject's law classification; merge, release, deploy; performance work; documentation beyond what the PR needs.

## 1.3 Non-goals that look like goals

Three plausible objectives are rejected here so that no task drifts into them.

*Making the compiler's own suite generated.* The compiler is not fixture-backed, so this would require inventing a `law_index` for the compiler itself. That is law origination, forbidden by ownership.

*Making every law executable.* Five executable laws in the subject carry no assertion, and at least three of them (`STATE-GATE-001`, `STATE-EVENT-OPT-001`, and arguably `STATE-AMBIGUITY-001`) describe architectural or deferral properties that the interface surface cannot observe. The campaign's obligation is honest disposition, not forced assertion.

*Replacing the conformance runner.* Execution stays with `l9-conformance`'s runner invoked as a tool; the compiler composes and the runner judges.

## 1.4 Scope boundary as a test

A change belongs to this campaign if and only if all four hold:

1. It lands in `l9-semantic-compiler-engine`.
2. It changes what the compiler derives, emits, records, or refuses about tests.
3. It can be validated by a command in `16_EXECUTION_ENVELOPE.md`.
4. Reverting it would change D1, D2 or D3 on the subject, or would let a false birth-ready claim through.

If a proposed change fails (4), it is refactoring and does not belong in the PR.

## v1.2.0 corrections

This is an executable compiler-only candidate rehearsal. Operator activation authorizes one bounded PR attempt through the current governance owner; it does not authorize merge. Coordinate resolution, not filename/path inference, is already the current law. The independent runner receipt is an output of the built suite, not an input to creating it. See DEC-06/08/09 in the revised campaign source.
